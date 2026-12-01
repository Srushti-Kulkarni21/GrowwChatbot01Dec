/* Groww MF Facts Assistant — chat UI (vanilla JS, no dependencies) */
(() => {
  "use strict";

  const $ = (selector, root = document) => root.querySelector(selector);

  const els = {
    sidebar: $("#sidebar"),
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
  };

  const state = {
    pending: false,
    started: false,
    history: [],
    requestSeq: 0,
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
    advice: "Facts-only guardrail",
    performance: "Facts-only guardrail",
    pii: "Privacy guardrail",
    out_of_scope: "Coverage note",
    not_found: "Coverage note",
    too_long: "Coverage note",
    scope: "Coverage note",
  };

  /* ------------------------------------------------------------------ */
  /* Helpers                                                             */
  /* ------------------------------------------------------------------ */

  function escapeHtml(value) {
    return String(value ?? "").replace(/[&<>"']/g, (char) => {
      switch (char) {
        case "&": return "&amp;";
        case "<": return "&lt;";
        case ">": return "&gt;";
        case '"': return "&quot;";
        default: return "&#39;";
      }
    });
  }

  function renderAnswer(text) {
    const safe = escapeHtml(text);
    return safe
      .split(/\n{2,}/)
      .map((block) =>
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
    els.input.style.height = `${Math.min(els.input.scrollHeight, 160)}px`;
  }

  /* ------------------------------------------------------------------ */
  /* Message rendering                                                   */
  /* ------------------------------------------------------------------ */

  function addUserMessage(text) {
    const node = document.createElement("article");
    node.className = "msg user";
    node.innerHTML = `
      <div class="avatar" aria-hidden="true">You</div>
      <div class="bubble">${escapeHtml(text)}</div>
    `;
    els.messages.appendChild(node);
    scrollToBottom();
  }

  function addTyping() {
    const node = document.createElement("article");
    node.className = "msg assistant";
    node.innerHTML = `
      <div class="avatar" aria-hidden="true">g</div>
      <div class="bubble">
        <div class="msg-name">Facts assistant</div>
        <div class="typing" aria-label="Searching official pages">
          <span></span><span></span><span></span>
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
        <span class="citation-icon" aria-hidden="true">
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
            <path d="M10 13a5 5 0 0 0 7.5.5l2-2a5 5 0 0 0-7-7l-1.2 1.2"/>
            <path d="M14 11a5 5 0 0 0-7.5-.5l-2 2a5 5 0 0 0 7 7l1.2-1.2"/>
          </svg>
        </span>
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
      <div class="trace">
        <details>
          <summary>How this answer was built</summary>
          <ol class="stages">${stageItems}</ol>
          ${hitItems ? `<p class="trace-sub">Retrieved context</p><ul class="hits">${hitItems}</ul>` : ""}
        </details>
      </div>
    `;
  }

  function addAssistantMessage(data) {
    const kind = data.kind || "answer";
    const node = document.createElement("article");
    node.className = `msg assistant${REFUSAL_KINDS.has(kind) ? " refusal" : ""}`;

    const metaParts = [
      `<span>Last updated from sources: ${escapeHtml(data.last_updated || "—")}</span>`,
      `<span class="sep" aria-hidden="true"></span>`,
      `<span>${escapeHtml(data.used_fallback ? "Composed from sources" : data.model || "Grounded answer")}</span>`,
    ];

    node.innerHTML = `
      <div class="avatar" aria-hidden="true">g</div>
      <div class="bubble">
        <div class="msg-name">${escapeHtml(KIND_LABEL[kind] || "Facts assistant")}</div>
        <div class="answer">${renderAnswer(data.answer || "")}</div>
        ${citationHtml(data.citation)}
        <div class="answer-meta">
          ${metaParts.join("")}
          <button class="copy-btn" type="button" data-copy>Copy</button>
        </div>
        ${traceHtml(data)}
      </div>
    `;

    const copyBtn = node.querySelector("[data-copy]");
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
        await navigator.clipboard.writeText(payload);
        copyBtn.textContent = "Copied";
        window.setTimeout(() => { copyBtn.textContent = "Copy"; }, 1600);
      } catch {
        copyBtn.textContent = "Copy failed";
        window.setTimeout(() => { copyBtn.textContent = "Copy"; }, 1600);
      }
    });

    els.messages.appendChild(node);
    scrollToBottom();
  }

  function addErrorMessage(message) {
    const node = document.createElement("article");
    node.className = "msg assistant refusal";
    node.innerHTML = `
      <div class="avatar" aria-hidden="true">g</div>
      <div class="bubble">
        <div class="msg-name">Connection issue</div>
        <p class="error-note">${escapeHtml(message || "The assistant is unavailable right now. Please try again.")}</p>
        <button class="new-chat" type="button" data-retry>Try again</button>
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

  document.querySelectorAll("[data-question]").forEach((button) => {
    button.addEventListener("click", () => {
      const question = button.getAttribute("data-question") || "";
      closeSidebar();
      send(question);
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
    closeSidebar();
    els.input.focus();
    els.scroll.scrollTo({ top: 0, behavior: "smooth" });
  });

  function openSidebar() {
    els.sidebar.classList.add("open");
    els.scrim.classList.add("show");
    els.menuBtn.setAttribute("aria-expanded", "true");
  }

  function closeSidebar() {
    els.sidebar.classList.remove("open");
    els.scrim.classList.remove("show");
    els.menuBtn.setAttribute("aria-expanded", "false");
  }

  els.menuBtn.addEventListener("click", () => {
    if (els.sidebar.classList.contains("open")) closeSidebar();
    else openSidebar();
  });
  els.scrim.addEventListener("click", closeSidebar);

  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape") closeSidebar();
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
      els.statusText.title = health.llm_configured
        ? `LLM: ${health.llm_model}`
        : "No GROQ_API_KEY configured — answers are composed directly from sources.";
    } catch {
      els.statusText.textContent = "API offline";
      els.statusDot.classList.add("warn");
    }
  }

  autoGrow();
  els.input.focus();
  checkHealth();
})();
