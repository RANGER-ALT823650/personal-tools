import { convertToExcalidrawElements } from "@excalidraw/excalidraw";

/**
 * Normalize a lightweight AI skeleton element with tasteful hand-drawn defaults.
 */
function normalizeSkeleton(item) {
  const next = { ...item };

  if (next.type === "rectangle" || next.type === "diamond" || next.type === "ellipse") {
    if (next.strokeColor === undefined) next.strokeColor = "#1e293b";
    if (next.strokeWidth === undefined) next.strokeWidth = 2;
    if (next.roughness === undefined) next.roughness = 1;
    if (next.backgroundColor && next.fillStyle === undefined) {
      next.fillStyle = "solid";
    }
    if (next.type === "rectangle" && next.roundness === undefined) {
      next.roundness = { type: 3 };
    }
    if (typeof next.label === "string") {
      next.label = { text: next.label, fontSize: 18, strokeColor: "#1e293b" };
    } else if (next.label && typeof next.label === "object") {
      next.label = {
        fontSize: 18,
        strokeColor: "#1e293b",
        ...next.label,
      };
    }
  } else if (next.type === "text") {
    if (next.fontSize === undefined) next.fontSize = 20;
    if (next.strokeColor === undefined) next.strokeColor = "#1e293b";
  } else if (next.type === "arrow" || next.type === "line") {
    if (next.strokeColor === undefined) next.strokeColor = "#475569";
    if (next.strokeWidth === undefined) next.strokeWidth = 2;
    if (next.roughness === undefined) next.roughness = 1;
    if (typeof next.label === "string") {
      next.label = { text: next.label, fontSize: 15, strokeColor: "#475569" };
    }
  }

  return next;
}

/**
 * Apply an AI patch onto current Excalidraw elements.
 * Returns:
 *   - baseElements: elements after clear/delete/update (before adding new ones)
 *   - addedBatches: array of element arrays so UI can animate them appearing step by step
 *   - finalElements: full merged element list ready to persist
 *   - focusTargets: elements to scroll viewport to
 */
export function computePatchResult(currentElements, patch) {
  let working = patch.clear ? [] : currentElements.map((el) => ({ ...el }));

  // 1. Delete requested IDs (and their bound text elements)
  if (Array.isArray(patch.delete) && patch.delete.length > 0) {
    const delSet = new Set(patch.delete);
    working = working.filter((el) => {
      if (delSet.has(el.id)) return false;
      if (el.containerId && delSet.has(el.containerId)) return false;
      return true;
    });
    // Also clean dangling boundElements references
    working = working.map((el) => {
      if (!Array.isArray(el.boundElements) || el.boundElements.length === 0) {
        return el;
      }
      return {
        ...el,
        boundElements: el.boundElements.filter((b) => !delSet.has(b.id)),
      };
    });
  }

  // 2. Apply partial updates to existing elements
  const updatedIds = new Set();
  if (Array.isArray(patch.update) && patch.update.length > 0) {
    for (const upd of patch.update) {
      if (!upd || !upd.id) continue;
      updatedIds.add(upd.id);
      const { id, labelText, ...props } = upd;
      working = working.map((el) => {
        if (el.id === id) {
          return {
            ...el,
            ...props,
            version: (el.version || 1) + 1,
            versionNonce: Math.floor(Math.random() * 2_000_000_000),
          };
        }
        if (typeof labelText === "string" && el.type === "text" && el.containerId === id) {
          return {
            ...el,
            text: labelText,
            originalText: labelText,
            version: (el.version || 1) + 1,
            versionNonce: Math.floor(Math.random() * 2_000_000_000),
          };
        }
        return el;
      });
    }
  }

  // 3. Convert newly added skeleton elements, preserving cross-turn arrow bindings
  const rawAdd = Array.isArray(patch.add) ? patch.add.map(normalizeSkeleton) : [];
  let addedElements = [];
  let addedBatches = [];

  if (rawAdd.length > 0) {
    const newById = new Map(rawAdd.filter((i) => i.id).map((i) => [i.id, i]));
    const existingById = new Map(working.map((el) => [el.id, el]));

    // Ensure every arrow/line with start.id / end.id has finite x/y/width/height
    // before passing to convertToExcalidrawElements (prevents NaN coordinates in Excalidraw 0.18).
    const lookupShape = (id) => newById.get(id) || existingById.get(id);
    for (const item of rawAdd) {
      if (item.type === "arrow" || item.type === "line") {
        const s = item.start?.id ? lookupShape(item.start.id) : null;
        const e = item.end?.id ? lookupShape(item.end.id) : null;
        if (s && e) {
          const sw = s.width ?? 160;
          const sh = s.height ?? 80;
          const ew = e.width ?? 160;
          const eh = e.height ?? 80;
          const scx = (s.x ?? 0) + sw / 2;
          const scy = (s.y ?? 0) + sh / 2;
          const ecx = (e.x ?? 0) + ew / 2;
          const ecy = (e.y ?? 0) + eh / 2;
          const dx = ecx - scx;
          const dy = ecy - scy;
          const gap = 8;

          let sx = scx;
          let sy = scy;
          let ex = ecx;
          let ey = ecy;
          if (Math.abs(dx) >= Math.abs(dy)) {
            if (dx >= 0) {
              sx = (s.x ?? 0) + sw + gap;
              ex = (e.x ?? 0) - gap;
            } else {
              sx = (s.x ?? 0) - gap;
              ex = (e.x ?? 0) + ew + gap;
            }
          } else {
            if (dy >= 0) {
              sy = (s.y ?? 0) + sh + gap;
              ey = (e.y ?? 0) - gap;
            } else {
              sy = (s.y ?? 0) - gap;
              ey = (e.y ?? 0) + eh + gap;
            }
          }

          if (!Number.isFinite(item.x)) item.x = sx;
          if (!Number.isFinite(item.y)) item.y = sy;
          if (!Number.isFinite(item.width)) item.width = ex - sx;
          if (!Number.isFinite(item.height)) item.height = ey - sy;
        } else {
          if (!Number.isFinite(item.x)) item.x = 0;
          if (!Number.isFinite(item.y)) item.y = 0;
        }
      }
    }

    // Find existing shapes referenced by new arrows' start/end
    const referencedIds = new Set();
    for (const item of rawAdd) {
      if (item.start?.id && !newById.has(item.start.id) && existingById.has(item.start.id)) {
        referencedIds.add(item.start.id);
      }
      if (item.end?.id && !newById.has(item.end.id) && existingById.has(item.end.id)) {
        referencedIds.add(item.end.id);
      }
    }

    const proxySkeletons = [];
    for (const refId of referencedIds) {
      const refEl = existingById.get(refId);
      proxySkeletons.push({
        id: refEl.id,
        type: refEl.type,
        x: refEl.x,
        y: refEl.y,
        width: refEl.width,
        height: refEl.height,
      });
    }

    const convertedAll = convertToExcalidrawElements([...proxySkeletons, ...rawAdd], {
      regenerateIds: false,
    });

    // Separate proxy updates (to steal their new boundElements) from truly new elements
    const proxyBoundMap = new Map();
    for (const el of convertedAll) {
      if (referencedIds.has(el.id)) {
        if (Array.isArray(el.boundElements) && el.boundElements.length > 0) {
          proxyBoundMap.set(el.id, el.boundElements);
        }
      } else {
        addedElements.push(el);
      }
    }

    // Merge new arrow bindings back onto the existing referenced elements
    if (proxyBoundMap.size > 0) {
      working = working.map((el) => {
        if (!proxyBoundMap.has(el.id)) return el;
        const existingBound = Array.isArray(el.boundElements) ? el.boundElements : [];
        const existingBoundIds = new Set(existingBound.map((b) => b.id));
        const extra = proxyBoundMap.get(el.id).filter((b) => !existingBoundIds.has(b.id));
        if (extra.length === 0) return el;
        return {
          ...el,
          boundElements: [...existingBound, ...extra],
          version: (el.version || 1) + 1,
          versionNonce: Math.floor(Math.random() * 2_000_000_000),
        };
      });
    }

    // Group addedElements into logical visual batches (shape + its bound text appear together)
    const textByContainer = new Map();
    const standalone = [];
    for (const el of addedElements) {
      if (el.type === "text" && el.containerId) {
        textByContainer.set(el.containerId, el);
      } else {
        standalone.push(el);
      }
    }
    addedBatches = standalone.map((el) => {
      const boundText = textByContainer.get(el.id);
      return boundText ? [el, boundText] : [el];
    });
  }

  const finalElements = [...working, ...addedElements];

  // Determine focus targets
  let focusTargets = [];
  if (Array.isArray(patch.focusIds) && patch.focusIds.length > 0) {
    const idSet = new Set(patch.focusIds);
    focusTargets = finalElements.filter((el) => idSet.has(el.id));
  } else if (addedElements.length > 0) {
    focusTargets = addedElements;
  } else if (updatedIds.size > 0) {
    focusTargets = finalElements.filter((el) => updatedIds.has(el.id));
  }

  return {
    baseElements: working,
    addedBatches,
    finalElements,
    focusTargets,
  };
}
