/* Groww MF Facts Assistant — chat UI (vanilla JS, no dependencies) */
(() => {
  "use strict";

  const $ = (selector, root = document) => root.querySelector(selector);
  const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];

  const els = {
    root: document.documentElement,
    rail: $("#sidebar"),
    railClose: $("#rail-close"),
    menuBtn: $("#menu-btn"),
    scrim: $("#scrim"),
    newChat: $("#new-chat"),
    composer: $("#composer"),
    input: $("#input"),
    send: $("#send"),
    messages: $("#messages"),
    welcome: $("#welcome"),
    scroll: $("#chat-scroll"),
    statusText: $("#status-text"),
    statusDot: $(".status .dot"),
    themeToggle: $("#theme-toggle"),
    drawer: $("#sources-drawer"),
    sourcesOpen: $("#sources-open"),
    sourcesTop: $("#sources-top"),
    sourcesClose: $("#sources-close"),
    chipRow: $("#chip-row"),
  };

  const state = {
    pending: false,
    started: false,
    history: [],
    requestSeq: 0,
    panel: null,
    opener: null,
  };

  const REFUSAL_KINDS = new Set([
    "advice",
    "performance",
    "pii",
    "out_of_scope",
    "not_found",
    "too_long",
    "scope",
  ]);

  const KIND_LABEL = {
    answer: "Facts assistant",
    greeting: "Facts assistant",
    about: "Facts assistant",
    advice: "Facts-only guardrail",
    performance: "Facts-only guardrail",
    pii: "Privacy guardrail",
    out_of_scope: "Coverage note",
    not_found: "Coverage note",
    too_long: "Coverage note",
    scope: "Coverage note",
  };

  const ICONS = {
    copy:
      '<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="9" y="9" width="12" height="12" rx="2"/><path d="M5 15V5a2 2 0 0 1 2-2h10"/></svg>',
    chevron:
      '<svg class="trace-chevron" width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><path d="M9 6l6 6-6 6"/></svg>',
    link:
      '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M10 13a5 5 0 0 0 7.5.5l2-2a5 5 0 0 0-7-7l-1.2 1.2"/><path d="M14 11a5 5 0 0 0-7.5-.5l-2 2a5 5 0 0 0 7 7l1.2-1.2"/></svg>',
    alert:
      '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9"/><path d="M12 8v5M12 16.5h.01"/></svg>',
  };

  /* ------------------------------------------------------------------ */
  /* Helpers                                                             */
  /* ------------------------------------------------------------------ */

  function escapeHtml(value) {
    return String(value ?? "").replace(/[&<>"']/g, (char) => {
      switch (char) {
        case "&":
          return "&amp;";
        case "<":
          return "&lt;";
        case ">":
          return "&gt;";
        case '"':
          return "&quot;";
        default:
          return "&#39;";
      }
    });
  }

  function renderAnswer(text) {
    const safe = escapeHtml(text);
    return safe
      .split(/\n{2,}/)
      .map(
        (block) =>
          `<p>${block
            .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
            .replace(/`([^`]+)`/g, "<code>$1</code>")
            .replace(/\n/g, "<br>")}</p>`
      )
      .join("");
  }

  function scrollToBottom(behavior = "smooth") {
    requestAnimationFrame(() => {
      els.scroll.scrollTo({ top: els.scroll.scrollHeight, behavior });
    });
  }

  function setPending(pending) {
    state.pending = pending;
    els.send.disabled = pending;
    els.input.disabled = pending;
    els.send.setAttribute("aria-busy", String(pending));
  }

  function autoGrow() {
    els.input.style.height = "auto";
    els.input.style.height = `${Math.min(els.input.scrollHeight, 150)}px`;
  }

  /* ------------------------------------------------------------------ */
  /* Panels (mobile rail + sources drawer)                               */
  /* ------------------------------------------------------------------ */

  function syncScrim() {
    els.scrim.classList.toggle("show", Boolean(state.panel));
  }

  const narrow = window.matchMedia("(max-width: 1120px)");

  function syncRailInert() {
    els.rail.inert = narrow.matches && !els.rail.classList.contains("open");
  }

  narrow.addEventListener("change", syncRailInert);

  function closePanel() {
    const active = document.activeElement;
    const wasInside = els.rail.contains(active) || els.drawer.contains(active);
    const opener = state.opener;
    els.rail.classList.remove("open");
    els.drawer.classList.remove("open");
    els.drawer.setAttribute("aria-hidden", "true");
    els.drawer.inert = true;
    els.menuBtn.setAttribute("aria-expanded", "false");
    state.panel = null;
    syncScrim();
    syncRailInert();
    if (wasInside) {
      const target = opener && opener.isConnected && opener.offsetParent ? opener : els.menuBtn;
      target.focus();
      state.opener = null;
    }
  }

  function openPanel(name) {
    closePanel();
    state.opener = document.activeElement;
    state.panel = name;
    if (name === "rail") {
      els.rail.classList.add("open");
      els.rail.inert = false;
      els.menuBtn.setAttribute("aria-expanded", "true");
      els.railClose.focus();
    } else {
      els.drawer.classList.add("open");
      els.drawer.setAttribute("aria-hidden", "false");
      els.drawer.inert = false;
      els.sourcesClose.focus();
    }
    syncScrim();
    syncRailInert();
  }

  els.menuBtn.addEventListener("click", () => {
    if (state.panel === "rail") closePanel();
    else openPanel("rail");
  });

  els.railClose.addEventListener("click", closePanel);
  els.scrim.addEventListener("click", closePanel);

  els.sourcesOpen.addEventListener("click", () => openPanel("drawer"));
  els.sourcesTop?.addEventListener("click", () => openPanel("drawer"));
  els.sourcesClose.addEventListener("click", closePanel);

  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && state.panel) closePanel();
  });

  /* ------------------------------------------------------------------ */
  /* Theme                                                               */
  /* ------------------------------------------------------------------ */

  function applyTheme(theme, persist = true) {
    els.root.setAttribute("data-theme", theme);
    if (persist) {
      try {
        localStorage.setItem("groww-theme", theme);
      } catch {
        /* storage unavailable */
      }
    }
    const label = theme === "dark" ? "Switch to light theme" : "Switch to dark theme";
    els.themeToggle.setAttribute("aria-label", label);
    els.themeToggle.setAttribute("title", label);
  }

  els.themeToggle.addEventListener("click", () => {
    applyTheme(els.root.getAttribute("data-theme") === "dark" ? "light" : "dark");
  });

  applyTheme(els.root.getAttribute("data-theme") || "dark", false);

  /* ------------------------------------------------------------------ */
  /* Message rendering                                                   */
  /* ------------------------------------------------------------------ */

  function addUserMessage(text) {
    const node = document.createElement("article");
    node.className = "msg user";
    node.innerHTML = `<div class="bubble">${escapeHtml(text)}</div>`;
    els.messages.appendChild(node);
    scrollToBottom();
  }

  function addTyping() {
    const node = document.createElement("article");
    node.className = "msg assistant";
    node.innerHTML = `
      <div class="avatar" aria-hidden="true">g</div>
      <div class="body">
        <div class="who"><span class="who-name">Facts assistant</span></div>
        <div class="thinking" aria-label="Searching official pages">
          <span class="thinking-dots"><span></span><span></span><span></span></span>
          Searching 5 official pages…
        </div>
      </div>
    `;
    els.messages.appendChild(node);
    scrollToBottom();
    return node;
  }

  function citationHtml(citation) {
    if (!citation || !citation.url) return "";
    return `
      <a class="citation" href="${escapeHtml(citation.url)}" target="_blank" rel="noopener noreferrer">
        <span class="citation-icon" aria-hidden="true">${ICONS.link}</span>
        <span class="citation-body">
          <span class="citation-label">${escapeHtml(citation.label || "Official source")}</span>
          <span class="citation-title">${escapeHtml(citation.title || "Source")}</span>
          <span class="citation-url">${escapeHtml(citation.domain || citation.url)}</span>
        </span>
        <span class="citation-arrow" aria-hidden="true">↗</span>
      </a>
    `;
  }

  function traceHtml(data) {
    const stages = Array.isArray(data.trace) ? data.trace : [];
    const hits = Array.isArray(data.retrieved) ? data.retrieved : [];
    if (!stages.length) return "";

    const stageItems = stages
      .map(
        (stage) => `
          <li class="stage">
            <span class="stage-name">${escapeHtml(stage.stage)}</span>
            <span class="stage-detail">${escapeHtml(stage.detail)}</span>
            ${stage.ms ? `<span class="stage-ms">${Number(stage.ms)} ms</span>` : ""}
          </li>`
      )
      .join("");

    const hitItems = hits
      .slice(0, 4)
      .map(
        (hit) => `
          <li class="hit">
            <strong>${escapeHtml(hit.section)}</strong> · ${escapeHtml(hit.scheme)}
            <span class="hit-score">${Number(hit.score || 0).toFixed(2)}</span><br>
            ${escapeHtml(hit.snippet)}
          </li>`
      )
      .join("");

    return `
      <details class="trace">
        <summary>${ICONS.chevron} How this answer was built</summary>
        <ol class="stages">${stageItems}</ol>
        ${hitItems ? `<p class="trace-sub">Retrieved context</p><ul class="hits">${hitItems}</ul>` : ""}
      </details>
    `;
  }

  function copyText(text) {
    try {
      const area = document.createElement("textarea");
      area.value = text;
      area.setAttribute("readonly", "");
      area.style.position = "fixed";
      area.style.top = "-1000px";
      area.style.opacity = "0";
      document.body.appendChild(area);
      area.select();
      const ok = document.execCommand("copy");
      area.remove();
      if (ok) return Promise.resolve(true);
    } catch {
      /* fall through to the async clipboard */
    }
    return navigator.clipboard
      .writeText(text)
      .then(() => true)
      .catch(() => false);
  }

  function addAssistantMessage(data) {
    const kind = data.kind || "answer";
    const refusal = REFUSAL_KINDS.has(kind);
    const node = document.createElement("article");
    node.className = "msg assistant";

    const answerBlock = refusal
      ? `<div class="notice">${ICONS.alert}<div>${renderAnswer(data.answer || "")}</div></div>`
      : `<div class="answer">${renderAnswer(data.answer || "")}</div>`;

    const modelLabel = data.used_fallback
      ? "Composed from sources"
      : data.model || "Grounded answer";

    node.innerHTML = `
      <div class="avatar" aria-hidden="true">g</div>
      <div class="body">
        <div class="who">
          <span class="who-name">${escapeHtml(KIND_LABEL[kind] || "Facts assistant")}</span>
          ${kind === "answer" || kind === "greeting" || kind === "about" ? '<span class="who-kind">Facts-only</span>' : ""}
        </div>
        ${answerBlock}
        ${citationHtml(data.citation)}
        <div class="msg-meta">
          <span>Last updated from sources: ${escapeHtml(data.last_updated || "—")}</span>
          <span class="sep" aria-hidden="true"></span>
          <span>${escapeHtml(modelLabel)}</span>
          <button class="meta-btn" type="button" data-copy>${ICONS.copy}<span>Copy</span></button>
        </div>
        ${traceHtml(data)}
      </div>
    `;

    const copyBtn = node.querySelector("[data-copy]");
    const copyLabel = copyBtn.querySelector("span");
    copyBtn.addEventListener("click", async () => {
      const citation = data.citation || {};
      const payload = [
        data.answer || "",
        "",
        `Source: ${citation.url || ""}`,
        `Last updated from sources: ${data.last_updated || ""}`,
        "Facts-only. No investment advice.",
      ].join("\n");
      try {
        const ok = await copyText(payload);
        copyLabel.textContent = ok ? "Copied" : "Copy failed";
      } catch {
        copyLabel.textContent = "Copy failed";
      }
      window.setTimeout(() => {
        copyLabel.textContent = "Copy";
      }, 1600);
    });

    els.messages.appendChild(node);
    scrollToBottom();
  }

  function addErrorMessage(message) {
    const node = document.createElement("article");
    node.className = "msg assistant";
    node.innerHTML = `
      <div class="avatar" aria-hidden="true">g</div>
      <div class="body">
        <div class="who"><span class="who-name">Connection issue</span></div>
        <div class="notice">
          ${ICONS.alert}
          <div>
            <div>${escapeHtml(message || "The assistant is unavailable right now. Please try again.")}</div>
            <button class="btn-ghost retry" type="button" data-retry>Try again</button>
          </div>
        </div>
      </div>
    `;
    node.querySelector("[data-retry]").addEventListener("click", () => {
      const lastUser = [...state.history].reverse().find((item) => item.role === "user");
      if (lastUser) send(lastUser.content);
    });
    els.messages.appendChild(node);
    scrollToBottom();
  }

  /* ------------------------------------------------------------------ */
  /* Send flow                                                           */
  /* ------------------------------------------------------------------ */

  async function send(rawText) {
    const question = String(rawText || "").trim();
    if (!question || state.pending) return;

    if (!state.started) {
      state.started = true;
      els.welcome.hidden = true;
    }

    addUserMessage(question);
    els.input.value = "";
    autoGrow();

    const priorHistory = state.history.slice(-6);
    state.history.push({ role: "user", content: question });

    setPending(true);
    const requestId = ++state.requestSeq;
    const typing = addTyping();

    try {
      const response = await fetch("/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message: question, history: priorHistory }),
      });

      const data = await response.json().catch(() => ({}));
      if (requestId !== state.requestSeq) return;
      if (!response.ok) {
        throw new Error(data.detail || `Request failed (${response.status}).`);
      }

      typing.remove();
      addAssistantMessage(data);
      state.history.push({ role: "assistant", content: data.answer || "" });
    } catch (error) {
      if (requestId !== state.requestSeq) return;
      typing.remove();
      addErrorMessage(error instanceof Error ? error.message : "Something went wrong.");
    } finally {
      if (requestId === state.requestSeq) {
        setPending(false);
        els.input.focus();
      }
    }
  }

  /* ------------------------------------------------------------------ */
  /* Events                                                              */
  /* ------------------------------------------------------------------ */

  els.composer.addEventListener("submit", (event) => {
    event.preventDefault();
    send(els.input.value);
  });

  els.input.addEventListener("input", autoGrow);

  els.input.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
      event.preventDefault();
      send(els.input.value);
    }
  });

  $$("[data-question]").forEach((button) => {
    button.addEventListener("click", () => {
      const question = button.getAttribute("data-question") || "";
      closePanel();
      send(question);
    });
  });

  $$("[data-fill]").forEach((button) => {
    button.addEventListener("click", () => {
      els.input.value = button.getAttribute("data-fill") || "";
      autoGrow();
      els.input.focus();
    });
  });

  els.newChat.addEventListener("click", () => {
    state.started = false;
    state.history = [];
    state.requestSeq += 1;
    setPending(false);
    els.messages.innerHTML = "";
    els.welcome.hidden = false;
    els.input.value = "";
    autoGrow();
    closePanel();
    els.input.focus();
    els.scroll.scrollTo({ top: 0, behavior: "smooth" });
  });

  /* ------------------------------------------------------------------ */
  /* Boot                                                                */
  /* ------------------------------------------------------------------ */

  async function checkHealth() {
    try {
      const response = await fetch("/api/health", { headers: { Accept: "application/json" } });
      const health = await response.json();
      if (!health.index_ready) {
        els.statusText.textContent = "Index not built";
        els.statusDot.classList.add("warn");
        return;
      }
      els.statusText.textContent = health.llm_configured
        ? `${health.chunks} chunks · 5 pages`
        : "5 pages · extractive mode";
      els.statusDot.classList.remove("warn");
      els.statusText.parentElement.title = health.llm_configured
        ? `LLM: ${health.llm_model}`
        : "No GROQ_API_KEY configured — answers are composed directly from sources.";
    } catch {
      els.statusText.textContent = "API offline";
      els.statusDot.classList.add("warn");
    }
  }

  autoGrow();
  els.input.focus();
  syncRailInert();
  checkHealth();
})();
