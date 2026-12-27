#!/usr/bin/env bash
# One-click Google Colab L4 launcher for Qwen4-35B-A3B (OpenAI-compatible API)
# Uses encrypted SSH port forwarding over `colab ssh --proxy-mode` (zero public URL).
#
# Usage:
#   ./start_colab_qwen4.sh start   # Provision L4, pull Qwen4 from HF, open localhost:18080
#   ./start_colab_qwen4.sh chat    # Interactive terminal chat via localhost:18080
#   ./start_colab_qwen4.sh status  # Show Colab session, tunnel, and API health
#   ./start_colab_qwen4.sh stop    # Close tunnel and release Colab L4 VM (stops billing!)

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SESSION_NAME="${COLAB_SESSION_NAME:-qwen4-l4}"
GPU_TYPE="${COLAB_GPU:-L4}"
FALLBACK_GPU="${COLAB_FALLBACK_GPU:-T4}"
LOCAL_PORT="${LOCAL_PORT:-18080}"
REMOTE_PORT="${REMOTE_PORT:-18081}"
SSH_KEY="${SSH_KEY:-$HOME/.ssh/id_ed25519}"
TUNNEL_PID_FILE="$SCRIPT_DIR/.tunnel.pid"
TIMING_FILE="$SCRIPT_DIR/.last_start_timing.json"

CMD="${1:-start}"

now_ms() {
  python3 -c 'import time; print(int(time.monotonic()*1000))'
}

elapsed_s() {
  python3 -c "print(f'{($2 - $1)/1000.0:.2f}')"
}

check_local_health() {
  curl -fsS --max-time 2 "http://127.0.0.1:${LOCAL_PORT}/health" 2>/dev/null | grep -qi "ok"
}

stop_tunnel() {
  if [[ -f "$TUNNEL_PID_FILE" ]]; then
    local pid
    pid="$(cat "$TUNNEL_PID_FILE" 2>/dev/null || true)"
    if [[ -n "$pid" ]] && kill -0 "$pid" 2>/dev/null; then
      kill "$pid" 2>/dev/null || true
    fi
    rm -f "$TUNNEL_PID_FILE"
  fi
  pkill -f "127.0.0.1:${LOCAL_PORT}:127.0.0.1:${REMOTE_PORT}" 2>/dev/null || true
}

start_tunnel() {
  stop_tunnel
  local colab_bin
  colab_bin="$(command -v colab)"
  local proxy_cmd="${colab_bin} ssh --proxy-mode -s ${SESSION_NAME} --identity ${SSH_KEY}"
  echo "[local] Opening encrypted SSH tunnel 127.0.0.1:${LOCAL_PORT} -> Colab 127.0.0.1:${REMOTE_PORT} ..."
  ssh -f -N \
    -o "ProxyCommand=${proxy_cmd}" \
    -o "StrictHostKeyChecking=no" \
    -o "UserKnownHostsFile=/dev/null" \
    -o "LogLevel=ERROR" \
    -o "ExitOnForwardFailure=yes" \
    -o "ServerAliveInterval=30" \
    -o "ServerAliveCountMax=3" \
    -i "${SSH_KEY}" \
    -L "127.0.0.1:${LOCAL_PORT}:127.0.0.1:${REMOTE_PORT}" \
    root@colab-runtime

  # Record tunnel PID
  local pid
  pid="$(pgrep -fn "127.0.0.1:${LOCAL_PORT}:127.0.0.1:${REMOTE_PORT}" || true)"
  if [[ -n "$pid" ]]; then
    echo "$pid" > "$TUNNEL_PID_FILE"
  fi

  for _ in $(seq 1 20); do
    if check_local_health; then
      echo "[local] Tunnel verified! Local OpenAI API: http://127.0.0.1:${LOCAL_PORT}/v1"
      return 0
    fi
    sleep 1
  done
  echo "[local] ERROR: Tunnel opened but http://127.0.0.1:${LOCAL_PORT}/health did not respond OK." >&2
  return 1
}

case "$CMD" in
  start)
    T_ALL_START="$(now_ms)"

    echo "[local] Step 1/3: Provisioning/checking Colab session '${SESSION_NAME}' (--gpu ${GPU_TYPE}) ..."
    T_PROV_START="$(now_ms)"
    SESSION_EXISTS=0
    for _ in 1 2 3; do
      STATUS_OUT="$(colab status -s "$SESSION_NAME" 2>&1 || true)"
      if echo "$STATUS_OUT" | grep -qiE "IDLE|BUSY|RUNNING|Hardware:|Variant:"; then
        SESSION_EXISTS=1
        break
      elif echo "$STATUS_OUT" | grep -qi "not found"; then
        SESSION_EXISTS=0
        break
      fi
      sleep 2
    done

    if [[ "$SESSION_EXISTS" -eq 1 ]]; then
      echo "[local] Reusing existing active session '${SESSION_NAME}'."
    else
      if ! COLAB_CLI_ASSIGN_RETRIES=1 colab new -s "$SESSION_NAME" --gpu "$GPU_TYPE"; then
        if [[ -n "$FALLBACK_GPU" && "$FALLBACK_GPU" != "$GPU_TYPE" ]]; then
          echo "[local] WARNING: Failed to allocate ${GPU_TYPE} (Colab 503/capacity). Falling back to ${FALLBACK_GPU} ..." >&2
          GPU_TYPE="$FALLBACK_GPU"
          COLAB_CLI_ASSIGN_RETRIES=1 colab new -s "$SESSION_NAME" --gpu "$GPU_TYPE"
        else
          exit 1
        fi
      fi
    fi
    T_PROV_END="$(now_ms)"
    PROV_S="$(elapsed_s "$T_PROV_START" "$T_PROV_END")"
    echo "[local] Session ready in ${PROV_S}s."

    echo "[local] Step 2/3: Pulling llama.cpp + Qwen4-35B-A3B from Hugging Face and starting server ..."
    T_SETUP_START="$(now_ms)"
    REMOTE_LOG="$SCRIPT_DIR/.last_remote_setup.log"
    colab exec --timeout 600 -s "$SESSION_NAME" -f "$SCRIPT_DIR/remote_setup_and_serve.py" | tee "$REMOTE_LOG"
    T_SETUP_END="$(now_ms)"
    SETUP_S="$(elapsed_s "$T_SETUP_START" "$T_SETUP_END")"

    echo "[local] Step 3/3: Establishing encrypted local SSH tunnel ..."
    T_TUN_START="$(now_ms)"
    start_tunnel
    T_TUN_END="$(now_ms)"
    TUN_S="$(elapsed_s "$T_TUN_START" "$T_TUN_END")"

    T_ALL_END="$(now_ms)"
    ALL_S="$(elapsed_s "$T_ALL_START" "$T_ALL_END")"

    # Save structured timing report
    python3 - "$REMOTE_LOG" "$TIMING_FILE" "$PROV_S" "$SETUP_S" "$TUN_S" "$ALL_S" <<'PY'
import json, sys
log_path, out_path, prov_s, setup_s, tun_s, all_s = sys.argv[1:]
remote_t = {}
with open(log_path, "r", errors="ignore") as f:
    for ln in f:
        if "REMOTE_TIMING_JSON:" in ln:
            raw = ln.split("REMOTE_TIMING_JSON:", 1)[1].strip()
            try:
                remote_t = json.loads(raw)
            except Exception:
                pass
report = {
    "provision_vm_s": float(prov_s),
    "remote_setup_wall_s": float(setup_s),
    "ssh_tunnel_s": float(tun_s),
    "total_startup_s": float(all_s),
    "remote_breakdown": remote_t,
}
with open(out_path, "w") as f:
    json.dump(report, f, indent=2)
print("\n=== Startup Timing Summary ===")
print(json.dumps(report, indent=2))
PY

    echo ""
    echo "============================================================"
    echo " Qwen4-35B-A3B on Colab ${GPU_TYPE} is READY!"
    echo " OpenAI Base URL : http://127.0.0.1:${LOCAL_PORT}/v1"
    echo " Interactive Chat: $SCRIPT_DIR/start_colab_qwen4.sh chat"
    echo " Stop & Release  : $SCRIPT_DIR/start_colab_qwen4.sh stop"
    echo "============================================================"
    ;;

  chat)
    if ! check_local_health; then
      echo "[local] Local endpoint not healthy on port ${LOCAL_PORT}. Run '$0 start' first." >&2
      exit 1
    fi
    exec python3 "$SCRIPT_DIR/chat_cli.py" --url "http://127.0.0.1:${LOCAL_PORT}/v1"
    ;;

  status)
    echo "=== Local Tunnel Health ==="
    if check_local_health; then
      echo "OK: http://127.0.0.1:${LOCAL_PORT}/health"
    else
      echo "DOWN: http://127.0.0.1:${LOCAL_PORT}/health"
    fi
    echo "=== Colab Session ==="
    colab status -s "$SESSION_NAME" 2>&1 || true
    echo "=== Colab Usage ==="
    colab usage 2>&1 || true
    ;;

  stop)
    echo "[local] Closing local SSH tunnel ..."
    stop_tunnel
    echo "[local] Releasing Colab session '${SESSION_NAME}' ..."
    colab stop -s "$SESSION_NAME" 2>&1 || true
    echo "[local] Done. Compute unit billing stopped."
    ;;

  *)
    echo "Usage: $0 {start|chat|status|stop}" >&2
    exit 2
    ;;
esac
