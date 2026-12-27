import React, { useCallback, useEffect, useRef, useState } from "react";
import { Excalidraw } from "@excalidraw/excalidraw";
import { computePatchResult } from "./patchEngine.js";

function sleep(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

export default function App() {
  const [excalidrawAPI, setExcalidrawAPI] = useState(null);
  const [connected, setConnected] = useState(false);
  const [isDrawing, setIsDrawing] = useState(false);
  const [note, setNote] = useState("连接本地白板服务中…");
  const [autoFollow, setAutoFollow] = useState(true);
  const [elementCount, setElementCount] = useState(0);

  const apiRef = useRef(null);
  const autoFollowRef = useRef(true);
  const applyingPatchRef = useRef(false);
  const syncTimerRef = useRef(null);
  const lastSyncedSignatureRef = useRef("");
  const patchQueueRef = useRef(Promise.resolve());

  useEffect(() => {
    apiRef.current = excalidrawAPI;
  }, [excalidrawAPI]);

  useEffect(() => {
    autoFollowRef.current = autoFollow;
  }, [autoFollow]);

  const computeSignature = (elements) => {
    const active = elements.filter((e) => !e.isDeleted);
    return active.map((e) => `${e.id}:${e.version}:${e.versionNonce}`).join("|");
  };

  const pushSceneToServer = useCallback(async (elements, customNote) => {
    const active = elements.filter((e) => !e.isDeleted);
    const sig = computeSignature(active);
    if (sig === lastSyncedSignatureRef.current && !customNote) return;
    lastSyncedSignatureRef.current = sig;
    setElementCount(active.filter((e) => !(e.type === "text" && e.containerId)).length);

    try {
      await fetch("/api/scene/sync", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          elements: active,
          ...(customNote ? { lastNote: customNote } : {}),
        }),
      });
    } catch (err) {
      console.error("[whiteboard] Sync failed:", err);
    }
  }, []);

  const applyPatchSequentially = useCallback(
    (patch) => {
      patchQueueRef.current = patchQueueRef.current.then(async () => {
        const api = apiRef.current;
        if (!api) return;

        applyingPatchRef.current = true;
        setIsDrawing(true);
        if (patch.note) setNote(patch.note);

        try {
          const current = api.getSceneElements();
          const { baseElements, addedBatches, finalElements, focusTargets } =
            computePatchResult(current, patch);

          if (patch.animate && addedBatches.length > 1) {
            let progressive = [...baseElements];
            api.updateScene({ elements: progressive });
            for (const batch of addedBatches) {
              await sleep(110);
              progressive = [...progressive, ...batch];
              api.updateScene({ elements: progressive });
            }
          } else {
            api.updateScene({ elements: finalElements });
          }

          const validFocusTargets = focusTargets.filter(
            (el) => Number.isFinite(el.x) && Number.isFinite(el.y)
          );
          if (patch.focus && autoFollowRef.current && validFocusTargets.length > 0) {
            await sleep(60);
            api.scrollToContent(validFocusTargets, {
              fitToViewport: true,
              viewportZoomFactor: 0.78,
              animate: true,
              duration: 450,
            });
          }

          await pushSceneToServer(finalElements, patch.note);
        } finally {
          // Small guard window so Excalidraw's immediate onChange doesn't echo back
          setTimeout(() => {
            applyingPatchRef.current = false;
            setIsDrawing(false);
          }, 250);
        }
      });
    },
    [pushSceneToServer]
  );

  // Initial load + SSE subscription once Excalidraw API is ready
  useEffect(() => {
    if (!excalidrawAPI) return;
    let cancelled = false;

    fetch("/api/scene")
      .then((r) => r.json())
      .then((data) => {
        if (cancelled) return;
        const elements = Array.isArray(data.elements) ? data.elements : [];
        if (elements.length > 0) {
          applyingPatchRef.current = true;
          excalidrawAPI.updateScene({ elements });
          lastSyncedSignatureRef.current = computeSignature(elements);
          setElementCount(
            elements.filter((e) => !e.isDeleted && !(e.type === "text" && e.containerId)).length
          );
          setTimeout(() => {
            excalidrawAPI.scrollToContent(elements, {
              fitToViewport: true,
              viewportZoomFactor: 0.82,
              animate: false,
            });
            applyingPatchRef.current = false;
          }, 120);
        }
        if (data.lastNote) setNote(data.lastNote);
      })
      .catch(() => {
        if (!cancelled) setNote("无法连接同步服务，请确认后台已启动");
      });

    const es = new EventSource("/api/events");
    es.addEventListener("connected", (evt) => {
      setConnected(true);
      try {
        const info = JSON.parse(evt.data);
        if (info.lastNote) setNote(info.lastNote);
      } catch {
        // ignore
      }
    });

    es.addEventListener("ai_patch", (evt) => {
      try {
        const patch = JSON.parse(evt.data);
        applyPatchSequentially(patch);
      } catch (err) {
        console.error("[whiteboard] Invalid patch payload:", err);
      }
    });

    es.onerror = () => {
      setConnected(false);
    };

    return () => {
      cancelled = true;
      es.close();
    };
  }, [excalidrawAPI, applyPatchSequentially]);

  const handleChange = useCallback(
    (elements) => {
      if (applyingPatchRef.current) return;
      if (syncTimerRef.current) clearTimeout(syncTimerRef.current);
      syncTimerRef.current = setTimeout(() => {
        pushSceneToServer(elements);
      }, 400);
    },
    [pushSceneToServer]
  );

  const handleFitAll = () => {
    const api = apiRef.current;
    if (!api) return;
    const elements = api.getSceneElements().filter((e) => !e.isDeleted);
    if (elements.length > 0) {
      api.scrollToContent(elements, {
        fitToViewport: true,
        viewportZoomFactor: 0.85,
        animate: true,
        duration: 400,
      });
    }
  };

  const handleClear = () => {
    const api = apiRef.current;
    if (!api) return;
    api.updateScene({ elements: [] });
    setNote("画布已清空");
    pushSceneToServer([], "画布已清空");
  };

  return (
    <div className="whiteboard-shell">
      <Excalidraw
        excalidrawAPI={(api) => setExcalidrawAPI(api)}
        onChange={handleChange}
        langCode="zh-CN"
        UIOptions={{
          canvasActions: {
            loadScene: true,
            saveToActiveFile: false,
            export: { saveFileToDisk: true },
          },
        }}
      />

      <div className="hud-pill">
        <span
          className={`hud-dot ${isDrawing ? "drawing" : connected ? "live" : ""}`}
          title={connected ? "已实时连接" : "断开重连中"}
        />
        <span className="hud-note">
          {isDrawing ? `正在绘制：${note}` : note}
        </span>
        <span className="hud-divider" />
        <span style={{ color: "#64748b", fontSize: 12, whiteSpace: "nowrap" }}>
          {elementCount} 块
        </span>
        <button
          className={`hud-btn ${autoFollow ? "active" : ""}`}
          onClick={() => setAutoFollow((v) => !v)}
          title="AI 画新内容时自动平移镜头跟随"
        >
          {autoFollow ? "镜头跟随: 开" : "镜头跟随: 关"}
        </button>
        <button className="hud-btn" onClick={handleFitAll}>
          全览
        </button>
        <button className="hud-btn" onClick={handleClear}>
          清空
        </button>
      </div>
    </div>
  );
}
