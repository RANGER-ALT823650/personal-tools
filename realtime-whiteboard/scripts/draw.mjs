#!/usr/bin/env node
import fs from "node:fs";

const BASE_URL = process.env.WHITEBOARD_URL || "http://127.0.0.1:4174";
const [, , cmd, ...rest] = process.argv;

async function readStdin() {
  const chunks = [];
  for await (const chunk of process.stdin) {
    chunks.push(chunk);
  }
  return Buffer.concat(chunks).toString("utf8");
}

async function main() {
  if (!cmd || cmd === "help") {
    console.log(`Usage:
  node scripts/draw.mjs inspect          # 查看当前画布上的元素摘要与坐标边界
  node scripts/draw.mjs clear            # 清空画布
  node scripts/draw.mjs focus id1 id2    # 将镜头平滑聚焦到指定元素
  node scripts/draw.mjs patch '<json>'   # 发送增量画图指令（也支持 --file 或 stdin 管道）
`);
    return;
  }

  if (cmd === "inspect") {
    const res = await fetch(`${BASE_URL}/api/scene?summary=1`);
    const data = await res.json();
    console.log(JSON.stringify(data, null, 2));
    return;
  }

  if (cmd === "clear") {
    const res = await fetch(`${BASE_URL}/api/ai/patch`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ clear: true, note: "画布已清空" }),
    });
    console.log(JSON.stringify(await res.json(), null, 2));
    return;
  }

  if (cmd === "focus") {
    const res = await fetch(`${BASE_URL}/api/ai/patch`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        focus: true,
        focusIds: rest,
        note: "镜头已聚焦",
      }),
    });
    console.log(JSON.stringify(await res.json(), null, 2));
    return;
  }

  if (cmd === "patch") {
    let raw = "";
    if (rest[0] === "--file" && rest[1]) {
      raw = fs.readFileSync(rest[1], "utf8");
    } else if (rest.length > 0) {
      raw = rest.join(" ");
    } else {
      raw = await readStdin();
    }
    const payload = JSON.parse(raw);
    const res = await fetch(`${BASE_URL}/api/ai/patch`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const out = await res.json();
    console.log(JSON.stringify(out, null, 2));
    return;
  }

  console.error(`Unknown command: ${cmd}`);
  process.exit(1);
}

main().catch((err) => {
  console.error("[draw.mjs] Error:", err.message);
  process.exit(1);
});
