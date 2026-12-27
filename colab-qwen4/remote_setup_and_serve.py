#!/usr/bin/env python3
"""Remote bootstrapper executed on the Google Colab L4 VM via `colab exec`.

Installs prebuilt llama.cpp CUDA binaries, downloads Unsloth Qwen4-35B-A3B-GGUF
(UD-IQ4_XS) directly from Hugging Face, and launches `llama-server` on
127.0.0.1:8080 with the 20B n-gram table offloaded to system RAM/mmap SSD.
"""

import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.request

LLAMA_TAG = os.environ.get("LLAMA_TAG", "b13710")
HF_REPO = os.environ.get("HF_REPO", "unsloth/Qwen4-35B-A3B-GGUF")
QUANT_DIR = os.environ.get("QUANT_DIR", "AUTO")
CTX_SIZE_ENV = os.environ.get("CTX_SIZE", "AUTO")
PORT = int(os.environ.get("LLAMA_PORT", "18081"))

WORK_DIR = "/content/qwen4_runtime"
LLAMA_DIR = f"{WORK_DIR}/llama_bin"
MODEL_DIR = f"{WORK_DIR}/models"
LOG_FILE = f"{WORK_DIR}/llama-server.log"
PID_FILE = f"{WORK_DIR}/llama-server.pid"

os.makedirs(LLAMA_DIR, exist_ok=True)
os.makedirs(MODEL_DIR, exist_ok=True)

timings = {}
t_total_start = time.monotonic()


def run(cmd, check=True, capture=False, env=None):
    print(f"[remote] $ {cmd if isinstance(cmd, str) else ' '.join(cmd)}", flush=True)
    return subprocess.run(
        cmd,
        shell=isinstance(cmd, str),
        check=check,
        text=True,
        capture_output=capture,
        env=env,
    )


def check_health(port: int, timeout: float = 2.0) -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=timeout) as r:
            if r.status == 200:
                body = r.read().decode("utf-8", errors="ignore")
                return "ok" in body.lower()
    except Exception:
        pass
    return False


# 1. GPU & host info check
t0 = time.monotonic()
smi = run(
    "nvidia-smi --query-gpu=name,memory.total,memory.free,driver_version --format=csv,noheader",
    check=False,
    capture=True,
)
print(f"[remote] GPU: {smi.stdout.strip()}", flush=True)
vram_mb_out = run(
    "nvidia-smi --query-gpu=memory.total --format=csv,noheader,nounits",
    check=False,
    capture=True,
).stdout.strip().splitlines()
vram_mb = int(vram_mb_out[0].strip()) if vram_mb_out and vram_mb_out[0].strip().isdigit() else 24000
gpu_name_out = run(
    "nvidia-smi --query-gpu=name --format=csv,noheader",
    check=False,
    capture=True,
).stdout.strip()
timings["gpu_name"] = gpu_name_out
timings["vram_total_mb"] = vram_mb

if QUANT_DIR == "AUTO":
    if vram_mb >= 22000:
        QUANT_DIR = "UD-IQ4_XS"
    else:
        QUANT_DIR = "UD-IQ2_S"

if CTX_SIZE_ENV == "AUTO":
    CTX_SIZE = 131072 if vram_mb >= 22000 else 32768
else:
    CTX_SIZE = int(CTX_SIZE_ENV)

timings["quant_dir"] = QUANT_DIR
print(f"[remote] Selected quant={QUANT_DIR}, target_ctx={CTX_SIZE} for VRAM={vram_mb} MiB", flush=True)
smi_full = run("nvidia-smi", check=False, capture=True).stdout
cuda_ver_match = re.search(r"CUDA Version:\s*([0-9]+\.[0-9]+)", smi_full)
cuda_ver = cuda_ver_match.group(1) if cuda_ver_match else "12.8"
print(f"[remote] Detected Driver CUDA Version: {cuda_ver}", flush=True)

mem_info = run("free -h", check=False, capture=True).stdout.strip()
disk_info = run("df -h /content", check=False, capture=True).stdout.strip()
print(f"[remote] Memory:\n{mem_info}", flush=True)
print(f"[remote] Disk:\n{disk_info}", flush=True)
timings["gpu_check_s"] = round(time.monotonic() - t0, 2)

# Fast-path: if llama-server is already healthy on this session, skip setup!
if check_health(PORT):
    print(f"[remote] llama-server is already healthy on 127.0.0.1:{PORT}!", flush=True)
    timings["already_running"] = True
    timings["total_remote_s"] = round(time.monotonic() - t_total_start, 2)
    print("REMOTE_TIMING_JSON:" + json.dumps(timings), flush=True)
    sys.exit(0)

# 2. Install prebuilt llama.cpp Ubuntu CUDA x64 binary
t0 = time.monotonic()
llama_server_bin = None
for root, _, files in os.walk(LLAMA_DIR):
    if "llama-server" in files:
        llama_server_bin = os.path.join(root, "llama-server")
        break

cuda_major = int(cuda_ver.split(".")[0])
cuda_minor = int(cuda_ver.split(".")[1])
# Prefer 12.8 unless driver >= 13.5
cuda_pkg = "13.5" if (cuda_major > 13 or (cuda_major == 13 and cuda_minor >= 5)) else "12.8"
base_gh = f"https://github.com/ggml-org/llama.cpp/releases/download/{LLAMA_TAG}"
llama_tgz = f"llama-{LLAMA_TAG}-bin-ubuntu-cuda-{cuda_pkg}-x64.tar.gz"
cudart_tgz = f"cudart-llama-{LLAMA_TAG}-bin-ubuntu-cuda-{cuda_pkg}-x64.tar.gz"

if not llama_server_bin:
    print(f"[remote] Downloading {llama_tgz} ...", flush=True)
    run(f"curl -fL --retry 3 -o {WORK_DIR}/{llama_tgz} {base_gh}/{llama_tgz}")
    run(f"tar -xzf {WORK_DIR}/{llama_tgz} -C {LLAMA_DIR}")
    os.remove(f"{WORK_DIR}/{llama_tgz}")
    for root, _, files in os.walk(LLAMA_DIR):
        if "llama-server" in files:
            llama_server_bin = os.path.join(root, "llama-server")
            break

if not llama_server_bin:
    raise RuntimeError("llama-server binary not found after extracting release archive")

bin_dir = os.path.dirname(llama_server_bin)
ld_env = os.environ.copy()
cuda_lib_candidates = [
    bin_dir,
    LLAMA_DIR,
    "/usr/local/cuda/lib64",
    "/usr/local/cuda-12/lib64",
    "/usr/local/cuda-12.8/lib64",
    "/usr/lib/x86_64-linux-gnu",
]
ld_env["LD_LIBRARY_PATH"] = ":".join(cuda_lib_candidates) + ":" + ld_env.get("LD_LIBRARY_PATH", "")

# Check BOTH llama-server AND libggml-cuda.so (ggml loads CUDA via dlopen!)
cuda_so = os.path.join(bin_dir, "libggml-cuda.so")
ldd_targets = [llama_server_bin] + ([cuda_so] if os.path.exists(cuda_so) else [])
need_cudart = False
for tgt in ldd_targets:
    ldd_out = run(f"ldd {tgt}", check=False, capture=True, env=ld_env).stdout
    if "not found" in ldd_out:
        need_cudart = True
        break

if need_cudart:
    print(f"[remote] Missing CUDA runtime libs for libggml-cuda.so; downloading {cudart_tgz} ...", flush=True)
    run(f"curl -fL --retry 3 -o {WORK_DIR}/{cudart_tgz} {base_gh}/{cudart_tgz}")
    run(f"tar -xzf {WORK_DIR}/{cudart_tgz} -C {bin_dir}")
    os.remove(f"{WORK_DIR}/{cudart_tgz}")
    # Also add any nested directory created inside bin_dir to LD_LIBRARY_PATH
    extra_dirs = [root for root, _, files in os.walk(bin_dir) if any(f.endswith(".so") or ".so." in f for f in files)]
    ld_env["LD_LIBRARY_PATH"] = ":".join(extra_dirs + cuda_lib_candidates) + ":" + ld_env.get("LD_LIBRARY_PATH", "")

# Verify CUDA device is actually detected by llama-server (never silently fall back to CPU!)
dev_out = run(f"{llama_server_bin} --list-devices", check=False, capture=True, env=ld_env)
print(f"[remote] llama-server --list-devices:\n{dev_out.stdout.strip()}", flush=True)
if "cuda" not in (dev_out.stdout + dev_out.stderr).lower():
    raise RuntimeError(f"CUDA backend failed to initialize in llama-server! stdout={dev_out.stdout} stderr={dev_out.stderr}")

timings["llama_cpp_install_s"] = round(time.monotonic() - t0, 2)

# 3. Download Qwen4-35B-A3B GGUF shards directly from Hugging Face
t0 = time.monotonic()
shard1_rel = f"{QUANT_DIR}/Qwen4-35B-A3B-{QUANT_DIR}-00001-of-00002.gguf"
shard2_rel = f"{QUANT_DIR}/Qwen4-35B-A3B-{QUANT_DIR}-00002-of-00002.gguf"
shard1_path = os.path.join(MODEL_DIR, shard1_rel)
shard2_path = os.path.join(MODEL_DIR, shard2_rel)

if not (os.path.exists(shard1_path) and os.path.exists(shard2_path)):
    # Install hf_xet / huggingface_hub for multi-hundred-MB/s GCP downloads
    if shutil.which("uv"):
        run("uv pip install --system -q -U huggingface_hub hf_xet hf_transfer")
    else:
        run(f"{sys.executable} -m pip install -q -U huggingface_hub hf_xet hf_transfer")

    os.environ["HF_XET_HIGH_PERFORMANCE"] = "1"
    os.environ["HF_HUB_DISABLE_PROGRESS_BARS"] = "1"
    os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
    from huggingface_hub import hf_hub_download

    for rel in (shard1_rel, shard2_rel):
        ts = time.monotonic()
        print(f"[remote] Pulling {HF_REPO} :: {rel} (HF_XET_HIGH_PERFORMANCE=1) ...", flush=True)
        local_f = hf_hub_download(
            repo_id=HF_REPO,
            filename=rel,
            local_dir=MODEL_DIR,
            token=False,
        )
        sz_gb = os.path.getsize(local_f) / 1e9
        dt = time.monotonic() - ts
        print(f"[remote] Downloaded {rel} ({sz_gb:.2f} GB) in {dt:.1f}s ({sz_gb*1000/max(dt,0.1):.0f} MB/s)", flush=True)
else:
    print("[remote] Model shards already present on local SSD.", flush=True)

timings["model_download_s"] = round(time.monotonic() - t0, 2)

# 4. Inspect llama-server supported flags and launch
t0 = time.monotonic()
help_txt = run(f"{llama_server_bin} --help", check=False, capture=True, env=ld_env).stdout

# Kill any stale llama-server
run("pkill -f llama-server || true", check=False)
time.sleep(1)

def build_cmd(ctx_size: int, ngl: int = 99):
    cmd = [
        llama_server_bin,
        "-m", shard1_path,
        "--host", "127.0.0.1",
        "--port", str(PORT),
        "-ngl", str(ngl),
        "-c", str(ctx_size),
        "-ctk", "q8_0",
        "-ctv", "q8_0",
        "-ot", "per_layer_token_embd=CPU",
        "--parallel", "1",
    ]
    if "--jinja" in help_txt:
        cmd.append("--jinja")
    if "--flash-attn" in help_txt or "-fa" in help_txt:
        # Newer llama.cpp takes `-fa on`, older takes `-fa`
        if "--flash-attn [on|off|auto]" in help_txt or "-fa, --flash-attn [" in help_txt or "on|off|auto" in help_txt:
            cmd.extend(["-fa", "on"])
        else:
            cmd.append("-fa")
    if "--load-mode" in help_txt:
        cmd.extend(["--load-mode", "mmap"])
    if "--lazy-mode" in help_txt:
        cmd.extend(["--lazy-mode", "on"])
    if "--no-warmup" in help_txt:
        cmd.append("--no-warmup")
    return cmd

started = False
actual_ctx = CTX_SIZE
actual_ngl = 99
if vram_mb >= 22000:
    candidates = [(CTX_SIZE, 99), (65536, 99), (32768, 99)]
else:
    candidates = [(CTX_SIZE, 99), (24576, 99), (16384, 99), (24576, 36), (16384, 34)]

seen = set()
for try_ctx, try_ngl in candidates:
    if try_ctx > CTX_SIZE or (try_ctx, try_ngl) in seen:
        continue
    seen.add((try_ctx, try_ngl))
    cmd = build_cmd(try_ctx, try_ngl)
    print(f"[remote] Starting llama-server (ctx={try_ctx}, ngl={try_ngl}): {' '.join(cmd)}", flush=True)
    log_fp = open(LOG_FILE, "w")
    proc = subprocess.Popen(
        cmd,
        stdout=log_fp,
        stderr=subprocess.STDOUT,
        env=ld_env,
        start_new_session=True,
    )
    with open(PID_FILE, "w") as pf:
        pf.write(str(proc.pid))

    deadline = time.monotonic() + 240
    last_hb = time.monotonic()
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            print(f"[remote] llama-server exited early (rc={proc.returncode}) with ctx={try_ctx}, ngl={try_ngl}", flush=True)
            break
        if check_health(PORT):
            started = True
            actual_ctx = try_ctx
            actual_ngl = try_ngl
            break
        if time.monotonic() - last_hb >= 10:
            print(f"[remote] ...still loading model ({int(time.monotonic() - t0)}s elapsed)", flush=True)
            last_hb = time.monotonic()
        time.sleep(2)

    if started:
        break
    else:
        log_fp.close()
        with open(LOG_FILE, "r", errors="ignore") as f:
            tail = f.read()[-2500:]
        print(f"[remote] llama-server log tail (ctx={try_ctx}, ngl={try_ngl}):\n{tail}", flush=True)
        run("pkill -f llama-server || true", check=False)
        time.sleep(2)

if not started:
    raise RuntimeError("Failed to start llama-server on all attempted configurations.")

timings["server_startup_s"] = round(time.monotonic() - t0, 2)
timings["actual_ctx_size"] = actual_ctx
timings["actual_ngl"] = actual_ngl
timings["total_remote_s"] = round(time.monotonic() - t_total_start, 2)

vram_after = run(
    "nvidia-smi --query-gpu=memory.used,memory.free,memory.total --format=csv,noheader",
    check=False,
    capture=True,
).stdout.strip()
print(f"[remote] llama-server READY on 127.0.0.1:{PORT} (ctx={actual_ctx}) | VRAM: {vram_after}", flush=True)
print("REMOTE_TIMING_JSON:" + json.dumps(timings), flush=True)
