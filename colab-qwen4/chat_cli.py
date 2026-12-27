#!/usr/bin/env python3
"""Simple streaming terminal chat client for the local Colab Qwen4 endpoint."""

import argparse
import json
import sys
import urllib.request


def stream_chat(base_url: str, messages: list[dict], temperature: float) -> str:
    url = f"{base_url.rstrip('/')}/chat/completions"
    payload = {
        "model": "qwen4-35b-a3b",
        "messages": messages,
        "temperature": temperature,
        "stream": True,
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    out_chunks = []
    in_thinking = False
    with urllib.request.urlopen(req, timeout=600) as resp:
        for raw_line in resp:
            line = raw_line.decode("utf-8", errors="ignore").strip()
            if not line.startswith("data:"):
                continue
            data_str = line[5:].strip()
            if data_str == "[DONE]":
                break
            try:
                obj = json.loads(data_str)
            except Exception:
                continue
            delta = obj.get("choices", [{}])[0].get("delta", {})
            rc = delta.get("reasoning_content")
            if rc:
                if not in_thinking:
                    sys.stdout.write("\033[90m[thinking] ")
                    in_thinking = True
                sys.stdout.write(rc)
                sys.stdout.flush()
            ct = delta.get("content")
            if ct:
                if in_thinking:
                    sys.stdout.write("\033[0m\n\n")
                    in_thinking = False
                sys.stdout.write(ct)
                sys.stdout.flush()
                out_chunks.append(ct)
    if in_thinking:
        sys.stdout.write("\033[0m")
    sys.stdout.write("\n")
    sys.stdout.flush()
    return "".join(out_chunks)


def main():
    ap = argparse.ArgumentParser(description="Interactive terminal chat with Qwen4 on Colab")
    ap.add_argument("--url", default="http://127.0.0.1:18080/v1")
    ap.add_argument("--temperature", type=float, default=0.7)
    ap.add_argument("--system", default="你是一个有帮助的中文助手。")
    args = ap.parse_args()

    messages = [{"role": "system", "content": args.system}]
    print(f"Connected to {args.url}. Commands: /clear, /exit")
    while True:
        try:
            user_input = input("\nYou > ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nBye.")
            break
        if not user_input:
            continue
        if user_input in ("/exit", "/quit"):
            break
        if user_input == "/clear":
            messages = [{"role": "system", "content": args.system}]
            print("[cleared]")
            continue
        messages.append({"role": "user", "content": user_input})
        print("\nQwen4 > ", end="", flush=True)
        try:
            reply = stream_chat(args.url, messages, args.temperature)
            messages.append({"role": "assistant", "content": reply})
        except Exception as e:
            print(f"\n[error] {e}", file=sys.stderr)
            messages.pop()


if __name__ == "__main__":
    main()
