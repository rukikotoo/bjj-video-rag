(() => {
  let currentPage = null;
  let cues = [];
  let mode = 0; // 0: bilingual, 1: zh only, 2: en only, 3: off
  let scale = 1.0;
  let lastCueIdx = -1;
  let overlay = null;
  let zhEl = null;
  let enEl = null;
  let toastEl = null;
  let toastTimer = null;

  const MODE_NAMES = ["双语字幕", "仅中文", "仅英文", "关闭字幕"];

  function getPageFromUrl() {
    const url = new URL(location.href);
    const p = parseInt(url.searchParams.get("p") || "1", 10);
    return Number.isFinite(p) && p >= 1 ? p : 1;
  }

  function showToast(msg) {
    if (!toastEl) return;
    toastEl.textContent = msg;
    toastEl.style.opacity = "1";
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => {
      if (toastEl) toastEl.style.opacity = "0";
    }, 2200);
  }

  function ensureOverlay() {
    const container =
      document.querySelector(".bpx-player-video-area") ||
      document.querySelector(".bilibili-player-video-wrap") ||
      document.querySelector("video")?.parentElement;
    if (!container) return false;

    if (overlay && overlay.parentElement === container) {
      updateFontSizes(container);
      return true;
    }

    if (overlay) overlay.remove();
    if (toastEl) toastEl.remove();

    overlay = document.createElement("div");
    overlay.id = "bjj-sub-overlay";
    zhEl = document.createElement("div");
    zhEl.className = "bjj-sub-zh";
    enEl = document.createElement("div");
    enEl.className = "bjj-sub-en";
    overlay.appendChild(zhEl);
    overlay.appendChild(enEl);

    toastEl = document.createElement("div");
    toastEl.id = "bjj-sub-toast";

    container.appendChild(overlay);
    container.appendChild(toastEl);
    updateFontSizes(container);
    return true;
  }

  function updateFontSizes(container) {
    if (!zhEl || !enEl || !container) return;
    const h = container.clientHeight || 540;
    const zhPx = Math.max(18, Math.round(h * 0.048 * scale));
    const enPx = Math.max(12, Math.round(h * 0.029 * scale));
    zhEl.style.fontSize = zhPx + "px";
    enEl.style.fontSize = enPx + "px";
  }

  async function loadPage(page) {
    currentPage = page;
    cues = [];
    lastCueIdx = -1;
    const pad = String(page).padStart(2, "0");
    const url = chrome.runtime.getURL(`subtitles/p${pad}.json`);
    try {
      const resp = await fetch(url);
      if (!resp.ok) throw new Error("not found");
      cues = await resp.json();
      ensureOverlay();
      showToast(`已加载 P${pad} 双语字幕 (${cues.length} 句) · Alt+B 切换模式`);
    } catch {
      ensureOverlay();
      if (zhEl) zhEl.textContent = "";
      if (enEl) enEl.textContent = "";
      showToast(`P${pad} 字幕暂未生成`);
    }
  }

  function findCue(t) {
    if (!cues.length) return -1;
    // Fast check near lastCueIdx
    if (lastCueIdx >= 0 && lastCueIdx < cues.length) {
      const c = cues[lastCueIdx];
      if (t >= c[0] && t <= c[1]) return lastCueIdx;
      if (lastCueIdx + 1 < cues.length) {
        const n = cues[lastCueIdx + 1];
        if (t >= n[0] && t <= n[1]) return lastCueIdx + 1;
      }
    }
    // Binary search
    let lo = 0, hi = cues.length - 1;
    while (lo <= hi) {
      const mid = (lo + hi) >> 1;
      if (t < cues[mid][0]) hi = mid - 1;
      else if (t > cues[mid][1]) lo = mid + 1;
      else return mid;
    }
    return -1;
  }

  function tick() {
    const p = getPageFromUrl();
    if (p !== currentPage) {
      loadPage(p);
    }

    const video = document.querySelector("video");
    if (video && ensureOverlay()) {
      if (mode === 3 || !cues.length) {
        zhEl.textContent = "";
        enEl.textContent = "";
      } else {
        const idx = findCue(video.currentTime);
        if (idx !== lastCueIdx) {
          lastCueIdx = idx;
        }
        if (idx >= 0) {
          const [, , zh, en] = cues[idx];
          zhEl.textContent = mode === 0 || mode === 1 ? zh : "";
          enEl.textContent = mode === 0 || mode === 2 ? en : "";
        } else {
          zhEl.textContent = "";
          enEl.textContent = "";
        }
      }
    }
    requestAnimationFrame(tick);
  }

  window.addEventListener("keydown", (e) => {
    if (!e.altKey) return;
    if (e.key.toLowerCase() === "b") {
      e.preventDefault();
      mode = (mode + 1) % 4;
      showToast(`字幕模式：${MODE_NAMES[mode]}`);
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      scale = Math.min(1.8, +(scale + 0.1).toFixed(1));
      ensureOverlay();
      showToast(`字幕缩放：${Math.round(scale * 100)}%`);
    } else if (e.key === "ArrowDown") {
      e.preventDefault();
      scale = Math.max(0.6, +(scale - 0.1).toFixed(1));
      ensureOverlay();
      showToast(`字幕缩放：${Math.round(scale * 100)}%`);
    }
  });

  requestAnimationFrame(tick);
})();
