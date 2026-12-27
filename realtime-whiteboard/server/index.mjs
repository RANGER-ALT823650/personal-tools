import http from "node:http";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const ROOT_DIR = path.resolve(__dirname, "..");
const DATA_DIR = path.join(ROOT_DIR, "data");
const SCENE_FILE = path.join(DATA_DIR, "scene.json");
const DIST_DIR = path.join(ROOT_DIR, "dist");
const PORT = Number(process.env.PORT || 4174);

fs.mkdirSync(DATA_DIR, { recursive: true });

let state = loadState();
let patchCounter = state.lastPatchId || 0;
const pendingPatches = [];
const sseClients = new Set();

function loadState() {
  try {
    if (fs.existsSync(SCENE_FILE)) {
      const parsed = JSON.parse(fs.readFileSync(SCENE_FILE, "utf8"));
      return {
        revision: parsed.revision || 0,
        lastPatchId: parsed.lastPatchId || 0,
        lastNote: parsed.lastNote || "等待想法输入…",
        updatedAt: parsed.updatedAt || new Date().toISOString(),
        elements: Array.isArray(parsed.elements) ? parsed.elements : [],
      };
    }
  } catch (err) {
    console.error("[server] Failed to load scene.json:", err.message);
  }
  return {
    revision: 0,
    lastPatchId: 0,
    lastNote: "等待想法输入…",
    updatedAt: new Date().toISOString(),
    elements: [],
  };
}

function saveState() {
  fs.writeFileSync(SCENE_FILE, JSON.stringify(state, null, 2), "utf8");
}

function broadcast(eventName, payload) {
  const chunk = `event: ${eventName}\ndata: ${JSON.stringify(payload)}\n\n`;
  for (const res of sseClients) {
    try {
      res.write(chunk);
    } catch {
      sseClients.delete(res);
    }
  }
}

function readJsonBody(req) {
  return new Promise((resolve, reject) => {
    let raw = "";
    req.on("data", (chunk) => {
      raw += chunk;
      if (raw.length > 10 * 1024 * 1024) {
        reject(new Error("Payload too large"));
      }
    });
    req.on("end", () => {
      if (!raw.trim()) return resolve({});
      try {
        resolve(JSON.parse(raw));
      } catch (err) {
        reject(new Error("Invalid JSON body"));
      }
    });
    req.on("error", reject);
  });
}

function sendJson(res, status, data) {
  res.writeHead(status, {
    "Content-Type": "application/json; charset=utf-8",
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Headers": "Content-Type",
    "Access-Control-Allow-Methods": "GET,POST,OPTIONS",
  });
  res.end(JSON.stringify(data));
}

function buildSceneSummary(elements) {
  const active = elements.filter((el) => !el.isDeleted);
  const textByContainer = new Map();
  for (const el of active) {
    if (el.type === "text" && el.containerId) {
      textByContainer.set(el.containerId, el.text || el.originalText || "");
    }
  }

  let minX = Infinity;
  let minY = Infinity;
  let maxX = -Infinity;
  let maxY = -Infinity;

  const items = [];
  for (const el of active) {
    // Skip bound text elements since they are attached to their container summary
    if (el.type === "text" && el.containerId) continue;

    const x = Math.round(el.x || 0);
    const y = Math.round(el.y || 0);
    const w = Math.round(el.width || 0);
    const h = Math.round(el.height || 0);

    minX = Math.min(minX, x);
    minY = Math.min(minY, y);
    maxX = Math.max(maxX, x + w);
    maxY = Math.max(maxY, y + h);

    const item = {
      id: el.id,
      type: el.type,
      x,
      y,
      w,
      h,
    };

    if (el.type === "text") {
      item.text = el.text || el.originalText || "";
    } else if (textByContainer.has(el.id)) {
      item.label = textByContainer.get(el.id);
    }

    if (el.backgroundColor && el.backgroundColor !== "transparent") {
      item.bg = el.backgroundColor;
    }
    if (el.type === "arrow" || el.type === "line") {
      if (el.startBinding?.elementId) item.from = el.startBinding.elementId;
      if (el.endBinding?.elementId) item.to = el.endBinding.elementId;
    }
    items.push(item);
  }

  return {
    revision: state.revision,
    lastNote: state.lastNote,
    connectedClients: sseClients.size,
    count: items.length,
    bounds:
      items.length > 0
        ? { minX, minY, maxX, maxY, width: maxX - minX, height: maxY - minY }
        : null,
    items,
  };
}

const MIME_TYPES = {
  ".html": "text/html; charset=utf-8",
  ".js": "application/javascript; charset=utf-8",
  ".mjs": "application/javascript; charset=utf-8",
  ".css": "text/css; charset=utf-8",
  ".json": "application/json; charset=utf-8",
  ".svg": "image/svg+xml",
  ".png": "image/png",
  ".woff2": "font/woff2",
  ".woff": "font/woff",
  ".ttf": "font/ttf",
};

function serveStatic(req, res, pathname) {
  if (!fs.existsSync(DIST_DIR)) {
    res.writeHead(404, { "Content-Type": "text/plain; charset=utf-8" });
    res.end("Frontend not built yet. Run `npm run dev:client` (port 5173) or `npm run build`.");
    return;
  }
  const safePath = path.normalize(pathname === "/" ? "/index.html" : pathname).replace(/^(\.\.[/\\])+/, "");
  let filePath = path.join(DIST_DIR, safePath);
  if (!fs.existsSync(filePath) || fs.statSync(filePath).isDirectory()) {
    filePath = path.join(DIST_DIR, "index.html");
  }
  const ext = path.extname(filePath).toLowerCase();
  res.writeHead(200, { "Content-Type": MIME_TYPES[ext] || "application/octet-stream" });
  fs.createReadStream(filePath).pipe(res);
}

const server = http.createServer(async (req, res) => {
  const url = new URL(req.url, `http://${req.headers.host}`);
  const pathname = url.pathname;

  if (req.method === "OPTIONS") {
    res.writeHead(204, {
      "Access-Control-Allow-Origin": "*",
      "Access-Control-Allow-Headers": "Content-Type",
      "Access-Control-Allow-Methods": "GET,POST,OPTIONS",
    });
    res.end();
    return;
  }

  try {
    if (req.method === "GET" && pathname === "/api/health") {
      return sendJson(res, 200, {
        ok: true,
        clients: sseClients.size,
        revision: state.revision,
        elements: state.elements.filter((e) => !e.isDeleted).length,
      });
    }

    if (req.method === "GET" && pathname === "/api/scene") {
      if (url.searchParams.get("summary") === "1") {
        return sendJson(res, 200, buildSceneSummary(state.elements));
      }
      return sendJson(res, 200, {
        revision: state.revision,
        lastPatchId: state.lastPatchId,
        lastNote: state.lastNote,
        updatedAt: state.updatedAt,
        elements: state.elements,
      });
    }

    if (req.method === "GET" && pathname === "/api/events") {
      res.writeHead(200, {
        "Content-Type": "text/event-stream; charset=utf-8",
        "Cache-Control": "no-cache, no-transform",
        Connection: "keep-alive",
        "Access-Control-Allow-Origin": "*",
      });
      res.write(`event: connected\ndata: ${JSON.stringify({ revision: state.revision, lastNote: state.lastNote })}\n\n`);
      sseClients.add(res);

      // Flush any patches queued while no browser was open
      if (pendingPatches.length > 0) {
        const queued = pendingPatches.splice(0, pendingPatches.length);
        for (const patch of queued) {
          res.write(`event: ai_patch\ndata: ${JSON.stringify(patch)}\n\n`);
        }
      }

      const heartbeat = setInterval(() => {
        try {
          res.write(": ping\n\n");
        } catch {
          clearInterval(heartbeat);
          sseClients.delete(res);
        }
      }, 20000);

      req.on("close", () => {
        clearInterval(heartbeat);
        sseClients.delete(res);
      });
      return;
    }

    if (req.method === "POST" && pathname === "/api/scene/sync") {
      const body = await readJsonBody(req);
      if (!Array.isArray(body.elements)) {
        return sendJson(res, 400, { error: "elements must be an array" });
      }
      state.elements = body.elements;
      state.revision += 1;
      state.updatedAt = new Date().toISOString();
      if (typeof body.lastNote === "string") {
        state.lastNote = body.lastNote;
      }
      saveState();
      return sendJson(res, 200, { ok: true, revision: state.revision });
    }

    if (req.method === "POST" && pathname === "/api/ai/patch") {
      const body = await readJsonBody(req);
      patchCounter += 1;
      const patch = {
        patchId: patchCounter,
        timestamp: new Date().toISOString(),
        note: body.note || "AI 正在更新画布…",
        clear: Boolean(body.clear),
        animate: body.animate !== false,
        focus: body.focus !== false,
        focusIds: Array.isArray(body.focusIds) ? body.focusIds : null,
        add: Array.isArray(body.add) ? body.add : [],
        update: Array.isArray(body.update) ? body.update : [],
        delete: Array.isArray(body.delete) ? body.delete : [],
      };
      state.lastPatchId = patchCounter;
      state.lastNote = patch.note;
      state.updatedAt = patch.timestamp;
      if (patch.clear) {
        state.elements = [];
      }
      saveState();

      if (sseClients.size > 0) {
        broadcast("ai_patch", patch);
      } else {
        pendingPatches.push(patch);
      }

      return sendJson(res, 200, {
        ok: true,
        patchId: patchCounter,
        deliveredTo: sseClients.size,
        queued: sseClients.size === 0,
      });
    }

    serveStatic(req, res, pathname);
  } catch (err) {
    sendJson(res, 500, { error: err.message });
  }
});

server.listen(PORT, "127.0.0.1", () => {
  console.log(`[ai-whiteboard] Sync server running at http://127.0.0.1:${PORT}`);
});
