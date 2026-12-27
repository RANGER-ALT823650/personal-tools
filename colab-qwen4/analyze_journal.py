#!/usr/bin/env python3
"""Zero-leak Apple Journal analyzer talking to a local OpenAI-compatible server.

PRIVACY INVARIANT:
- Reads Apple Journal SQLite DB strictly in read-only mode.
- Converts RTF blobs to plain text strictly IN MEMORY via macOS `textutil`.
- NEVER writes diary plaintext to disk and NEVER prints diary plaintext to stdout/stderr.
- Uploads in monthly batches if total tokens exceed safe single-shot context capacity.
- Outputs ONLY numeric stats, timing breakdown, and the model's final answer.
"""

import argparse
import datetime
import json
import pathlib
import sqlite3
import subprocess
import sys
import time
import urllib.request
from collections import defaultdict

DEFAULT_DB = str(pathlib.Path.home() / "Library/Group Containers/group.com.apple.moments/Library/moments.sqlite")
APPLE_EPOCH = datetime.datetime(2001, 1, 1, tzinfo=datetime.timezone.utc)


def rtf_to_text_in_memory(rtf_bytes: bytes | None) -> str:
    if not rtf_bytes:
        return ""
    if not rtf_bytes.startswith(b"{\\rtf"):
        return rtf_bytes.decode("utf-8", errors="ignore").strip()
    proc = subprocess.run(
        ["textutil", "-stdin", "-format", "rtf", "-convert", "txt", "-stdout"],
        input=rtf_bytes,
        capture_output=True,
        check=True,
    )
    return proc.stdout.decode("utf-8", errors="ignore").strip()


def load_entries_by_month(db_path: str) -> dict[str, list[tuple[str, str]]]:
    """Returns { 'YYYY-MM': [(date_str, formatted_entry_text), ...] } strictly in memory."""
    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    cur = conn.cursor()
    rows = cur.execute(
        """
        SELECT ZENTRYDATE, ZCREATEDDATE, ZTITLE, ZTEXT, ZRECENTLYDELETED, ZISFULLYREMOVED
        FROM ZJOURNALENTRYMO
        ORDER BY COALESCE(ZENTRYDATE, ZCREATEDDATE) ASC
        """
    ).fetchall()
    conn.close()

    local_tz = datetime.datetime.now().astimezone().tzinfo
    by_month: dict[str, list[tuple[str, str]]] = defaultdict(list)

    for edate, cdate, ztitle, ztext, rdel, frem in rows:
        if rdel or frem:
            continue
        ts = edate if edate is not None else cdate
        if ts is not None:
            dt = (APPLE_EPOCH + datetime.timedelta(seconds=ts)).astimezone(local_tz)
            ym = dt.strftime("%Y-%m")
            date_str = dt.strftime("%Y-%m-%d")
        else:
            ym = "unknown"
            date_str = "unknown-date"

        title = rtf_to_text_in_memory(ztitle)
        body = rtf_to_text_in_memory(ztext)
        if not title and not body:
            continue
        if title:
            entry_text = f"[{date_str}] {title}\n{body}"
        else:
            entry_text = f"[{date_str}]\n{body}"
        by_month[ym].append((date_str, entry_text))

    return dict(sorted(by_month.items()))


def get_server_ctx_size(base_url: str) -> int:
    root = base_url.rstrip("/").removesuffix("/v1")
    try:
        with urllib.request.urlopen(f"{root}/props", timeout=10) as r:
            props = json.loads(r.read().decode("utf-8"))
            n_ctx = props.get("default_generation_settings", {}).get("n_ctx")
            if isinstance(n_ctx, int) and n_ctx > 0:
                return n_ctx
    except Exception:
        pass
    return 65536


def count_tokens(base_url: str, text: str) -> int:
    root = base_url.rstrip("/").removesuffix("/v1")
    try:
        req = urllib.request.Request(
            f"{root}/tokenize",
            data=json.dumps({"content": text}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=60) as r:
            obj = json.loads(r.read().decode("utf-8"))
            toks = obj.get("tokens")
            if isinstance(toks, list):
                return len(toks)
    except Exception:
        pass
    # Conservative fallback estimate for Chinese text
    return int(len(text) * 0.9)


def call_chat(
    base_url: str,
    messages: list[dict],
    max_tokens: int = 6144,
    temperature: float = 0.4,
    enable_thinking: bool | None = None,
) -> dict:
    url = f"{base_url.rstrip('/')}/chat/completions"
    payload = {
        "model": "qwen4-35b-a3b",
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "stream": False,
    }
    if enable_thinking is not None:
        payload["chat_template_kwargs"] = {"enable_thinking": enable_thinking}
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    t0 = time.monotonic()
    with urllib.request.urlopen(req, timeout=900) as r:
        data = json.loads(r.read().decode("utf-8"))
    dt = time.monotonic() - t0
    choice = data["choices"][0]
    msg = choice["message"]
    content = (msg.get("content") or "").strip()
    reasoning_len = len(msg.get("reasoning_content") or "")
    usage = data.get("usage", {})
    timings = data.get("timings", {})
    return {
        "content": content,
        "finish_reason": choice.get("finish_reason"),
        "reasoning_chars": reasoning_len,
        "elapsed_s": round(dt, 2),
        "usage": usage,
        "prompt_per_second": round(timings.get("prompt_per_second", 0.0), 1),
        "predicted_per_second": round(timings.get("predicted_per_second", 0.0), 1),
    }


def main():
    ap = argparse.ArgumentParser(description="Analyze Apple Journal via local Qwen4 endpoint (zero plaintext leak)")
    ap.add_argument("--url", default="http://127.0.0.1:18080/v1")
    ap.add_argument("--db", default=DEFAULT_DB)
    ap.add_argument("--target-month", default=datetime.datetime.now().strftime("%Y-%m"))
    ap.add_argument(
        "--question",
        default="结合我的手记内容，分析一下我这个月可能构建了哪些项目，包括硬件啦、软件啦等等的。总结要点就行，不要太详细。",
    )
    ap.add_argument(
        "--scope",
        choices=["auto", "all-monthly", "target-month"],
        default="auto",
        help="auto: send all months in one shot if fits <=70% ctx, else monthly batches; all-monthly: always batch by month; target-month: only target month",
    )
    args = ap.parse_args()

    t_all = time.monotonic()
    stats = {"target_month": args.target_month, "scope": args.scope}

    # 1. Extract RTF -> plain text strictly in memory
    t0 = time.monotonic()
    by_month = load_entries_by_month(args.db)
    stats["extract_in_memory_s"] = round(time.monotonic() - t0, 2)

    month_blobs = {}
    month_meta = {}
    total_entries = 0
    total_chars = 0
    for ym, items in by_month.items():
        joined = f"=== {ym} 手记（共 {len(items)} 篇）===\n\n" + "\n\n---\n\n".join(txt for _, txt in items)
        month_blobs[ym] = joined
        total_entries += len(items)
        total_chars += len(joined)
        month_meta[ym] = {"entries": len(items), "chars": len(joined)}

    # 2. Check server context & exact token counts (numbers only!)
    t0 = time.monotonic()
    ctx_size = get_server_ctx_size(args.url)
    total_tokens = 0
    for ym, blob in month_blobs.items():
        toks = count_tokens(args.url, blob)
        month_meta[ym]["tokens"] = toks
        total_tokens += toks
    stats["tokenize_s"] = round(time.monotonic() - t0, 2)
    stats["server_ctx_size"] = ctx_size
    stats["total_entries"] = total_entries
    stats["total_chars"] = total_chars
    stats["total_tokens"] = total_tokens
    stats["months"] = month_meta

    today_str = datetime.datetime.now().strftime("%Y年%m月%d日")
    target_ym = args.target_month
    safe_single_limit = int(ctx_size * 0.70)

    mode = args.scope
    if mode == "auto":
        mode = "single-all" if total_tokens <= safe_single_limit else "all-monthly"
    stats["execution_mode"] = mode

    print(f"[analyze] Mode={mode} | server_ctx={ctx_size} | total_entries={total_entries} | total_tokens={total_tokens}", flush=True)
    for ym, m in month_meta.items():
        print(f"  {ym}: entries={m['entries']:2d}, chars={m['chars']:6d}, tokens={m['tokens']:6d}", flush=True)

    # 3. Run inference (NEVER print any diary text!)
    t_inf = time.monotonic()
    batch_timings = []

    if mode == "target-month":
        target_blob = month_blobs.get(target_ym, "")
        messages = [
            {
                "role": "system",
                "content": (
                    f"你是一位擅长复盘个人记录的助手。当前日期为 {today_str}，"
                    f"用户问题中的“这个月”指 {target_ym}。"
                    "请只基于提供的手记内容客观归纳，不要编造，回答简洁分点、突出要点。"
                ),
            },
            {
                "role": "user",
                "content": f"以下是我 {target_ym} 的手记纯文本：\n\n{target_blob}\n\n问题：{args.question}",
            },
        ]
        res = call_chat(args.url, messages, max_tokens=6144)
        batch_timings.append({"batch": target_ym, **{k: v for k, v in res.items() if k != "content"}})
        final_answer = res["content"]

    elif mode == "single-all":
        all_text = "\n\n\n".join(month_blobs[ym] for ym in sorted(month_blobs.keys()))
        messages = [
            {
                "role": "system",
                "content": (
                    f"你是一位擅长复盘个人记录的助手。当前日期为 {today_str}，"
                    f"用户问题中的“这个月”特指 {target_ym}（可参考更早月份作为项目背景/延续脉络，但结论必须明确聚焦 {target_ym} 当月构建或推进的项目）。"
                    "请严格基于手记事实归纳，不要编造，回答简洁分点、突出要点。"
                ),
            },
            {
                "role": "user",
                "content": f"以下是按月份整理的完整手记纯文本：\n\n{all_text}\n\n问题：{args.question}",
            },
        ]
        res = call_chat(args.url, messages, max_tokens=6144)
        batch_timings.append({"batch": "all_months_single_shot", **{k: v for k, v in res.items() if k != "content"}})
        final_answer = res["content"]

    else:
        # Monthly batch upload (Map-Reduce): keep summaries in memory, then answer with full target month + prior context
        prior_summaries = []
        for ym in sorted(month_blobs.keys()):
            if ym == target_ym:
                continue
            print(f"[analyze] Uploading monthly batch {ym} ({month_meta[ym]['tokens']} tokens)...", flush=True)
            msgs = [
                {
                    "role": "system",
                    "content": "你是一个信息提炼助手。请仅用极简要点（最多 5 行）列出本月手记中出现过的软硬件项目名称与核心方向，用于后续跨月上下文参考，不要输出无关内容。",
                },
                {
                    "role": "user",
                    "content": f"请提炼以下 {ym} 手记中提到的软硬件项目要点：\n\n{month_blobs[ym]}",
                },
            ]
            r = call_chat(args.url, msgs, max_tokens=1536, temperature=0.2, enable_thinking=False)
            batch_timings.append({"batch": ym, **{k: v for k, v in r.items() if k != "content"}})
            prior_summaries.append(f"【{ym} 项目脉络】\n{r['content']}")

        print(f"[analyze] Uploading final target month {target_ym} ({month_meta.get(target_ym, {}).get('tokens', 0)} tokens)...", flush=True)
        prior_ctx = "\n\n".join(prior_summaries)
        target_blob = month_blobs.get(target_ym, "")
        final_msgs = [
            {
                "role": "system",
                "content": (
                    f"你是一位擅长复盘个人记录的助手。当前日期为 {today_str}，"
                    f"用户问题中的“这个月”特指 {target_ym}。"
                    "你会收到此前月份的极简项目背景，以及本月完整手记。请重点围绕本月（"
                    f"{target_ym}）实际构建或推进的硬件、软件等项目进行要点总结，不要编造，不要过于冗长。"
                ),
            },
            {
                "role": "user",
                "content": (
                    f"=== 此前各月项目背景（仅供参考延续关系）===\n{prior_ctx}\n\n"
                    f"=== 本月（{target_ym}）完整手记 ===\n{target_blob}\n\n"
                    f"问题：{args.question}"
                ),
            },
        ]
        res = call_chat(args.url, final_msgs, max_tokens=6144, temperature=0.4)
        batch_timings.append({"batch": f"{target_ym}_final", **{k: v for k, v in res.items() if k != "content"}})
        final_answer = res["content"]

    stats["inference_total_s"] = round(time.monotonic() - t_inf, 2)
    stats["total_analyze_s"] = round(time.monotonic() - t_all, 2)
    stats["batches"] = batch_timings

    print("\n=== ANALYZE_TIMING_JSON ===")
    print(json.dumps(stats, ensure_ascii=False, indent=2))
    print("\n=== MODEL_FINAL_ANSWER_BEGIN ===")
    print(final_answer)
    print("=== MODEL_FINAL_ANSWER_END ===")


if __name__ == "__main__":
    main()
