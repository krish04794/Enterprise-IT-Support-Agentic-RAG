(() => {
  const sidebar = document.querySelector(".sidebar");
  const mobileMenuBtn = document.getElementById("mobileMenuBtn");
  const chatFeed = document.getElementById("chatFeed");
  const chatColumn = document.getElementById("chatColumn");
  const chatForm = document.getElementById("chatForm");
  const questionInput = document.getElementById("questionInput");
  const sendBtn = document.getElementById("sendBtn");
  const clearChatBtn = document.getElementById("clearChatBtn");
  const modelBadge = document.getElementById("modelBadge");

  const healthDot = document.getElementById("healthDot");
  const healthTitle = document.getElementById("healthTitle");
  const healthDetail = document.getElementById("healthDetail");

  const wfStatePill = document.getElementById("wfStatePill");
  const wfItems = Array.from(document.querySelectorAll("#workflowSteps li"));

  const uploadModal = document.getElementById("uploadModal");
  const openUploadModalBtn = document.getElementById("openUploadModalBtn");
  const closeUploadModalBtn = document.getElementById("closeUploadModalBtn");
  const cancelUploadBtn = document.getElementById("cancelUploadBtn");
  const ingestForm = document.getElementById("ingestForm");
  const ingestBtn = document.getElementById("ingestBtn");
  const ingestStatus = document.getElementById("ingestStatus");
  const docFileInput = document.getElementById("docFile");
  const dropzone = document.getElementById("dropzone");
  const dropzoneTitle = document.getElementById("dropzoneTitle");

  const SOURCE_BADGE_TEXT = {
    private_kb: "SOURCE: PRIVATE_KB",
    web_search: "SOURCE: WEB_SEARCH",
    direct: "SOURCE: DIRECT",
    insufficient_evidence: "SOURCE: INSUFFICIENT_EVIDENCE",
    error: "SOURCE: ERROR",
  };

  function escapeHtml(text) {
    return String(text || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function formatInline(escaped) {
    return escaped
      .replace(/`([^`]+)`/g, "<code>$1</code>")
      .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
  }

  function renderMarkdownLite(raw) {
    const escaped = escapeHtml(raw);
    const lines = escaped.split(/\r?\n/);
    const html = [];
    let inUl = false;
    let inOl = false;

    const closeLists = () => {
      if (inUl) { html.push("</ul>"); inUl = false; }
      if (inOl) { html.push("</ol>"); inOl = false; }
    };

    for (const line of lines) {
      const trimmed = line.trim();
      if (!trimmed) {
        closeLists();
        continue;
      }
      const ulMatch = trimmed.match(/^[-*]\s+(.+)/);
      const olMatch = trimmed.match(/^\d+\.\s+(.+)/);
      if (ulMatch) {
        if (inOl) { html.push("</ol>"); inOl = false; }
        if (!inUl) { html.push("<ul>"); inUl = true; }
        html.push(`<li>${formatInline(ulMatch[1])}</li>`);
      } else if (olMatch) {
        if (inUl) { html.push("</ul>"); inUl = false; }
        if (!inOl) { html.push("<ol>"); inOl = true; }
        html.push(`<li>${formatInline(olMatch[1])}</li>`);
      } else {
        closeLists();
        html.push(`<p>${formatInline(trimmed)}</p>`);
      }
    }
    closeLists();
    return html.join("");
  }

  function resetWorkflowHighlight() {
    wfStatePill.textContent = "Idle";
    wfStatePill.className = "wf-pill";
    wfItems.forEach((li) => (li.className = ""));
  }

  function setWorkflowRunning() {
    wfStatePill.textContent = "Running";
    wfStatePill.className = "wf-pill running";
    wfItems.forEach((li, idx) => {
      li.className = idx === 0 ? "pulse" : "";
    });
  }

  function highlightWorkflowFromTrace(trace) {
    const joined = (trace || []).join(" | ").toLowerCase();
    const hit = {
      route: joined.includes("router"),
      retrieve: joined.includes("private kb retrieval"),
      grade: joined.includes("evidence grade"),
      web: joined.includes("tavily") || joined.includes("web search"),
      rewrite: joined.includes("query rewrite"),
      answer: joined.includes("answer generation") || joined.includes("insufficient"),
    };
    wfStatePill.textContent = "Complete";
    wfStatePill.className = "wf-pill done";
    wfItems.forEach((li) => {
      const key = li.getAttribute("data-step");
      li.className = hit[key] ? "active" : "skipped";
    });
  }

  function hideWelcome() {
    const welcome = document.getElementById("welcomeState");
    if (welcome) welcome.remove();
  }

  function scrollToBottom() {
    chatFeed.scrollTop = chatFeed.scrollHeight;
  }

  function autoResizeTextarea() {
    questionInput.style.height = "auto";
    questionInput.style.height = Math.min(questionInput.scrollHeight, 140) + "px";
  }

  function appendUserMessage(text) {
    hideWelcome();
    const row = document.createElement("div");
    row.className = "msg-row user";
    row.innerHTML = `<div class="user-bubble">${escapeHtml(text)}</div>`;
    chatColumn.appendChild(row);
    scrollToBottom();
  }

  function appendLoadingMessage() {
    const row = document.createElement("div");
    row.className = "msg-row assistant";
    row.innerHTML = `
      <div class="ai-avatar">AI</div>
      <div class="ai-card">
        <div class="typing">
          <div class="dots"><span></span><span></span><span></span></div>
          <span>Routing, retrieving &amp; grading evidence…</span>
        </div>
      </div>`;
    chatColumn.appendChild(row);
    scrollToBottom();
    return row;
  }

  function populateAssistantMessage(row, data) {
    const source = data.source_used || "insufficient_evidence";
    const badgeLabel = SOURCE_BADGE_TEXT[source] || `SOURCE: ${source.toUpperCase()}`;
    const trace = Array.isArray(data.trace) ? data.trace : [];
    const citations = Array.isArray(data.citations) ? data.citations : [];

    let sourcesHtml = "";
    if (citations.length > 0) {
      const items = citations
        .map((c) => {
          const title = escapeHtml(c.title || "source");
          if (c.url && /^https?:\/\//i.test(c.url)) {
            const url = escapeHtml(c.url);
            return `<div class="source-item"><a href="${url}" target="_blank" rel="noopener noreferrer">${title}</a></div>`;
          }
          return `<div class="source-item">${title}</div>`;
        })
        .join("");
      sourcesHtml = `
        <div class="sources-section">
          <div class="sources-label">Sources</div>
          <div class="sources-list">${items}</div>
        </div>`;
    }

    let traceHtml = "";
    if (trace.length > 0) {
      const chips = trace.map((step) => `<li>${escapeHtml(step)}</li>`).join("");
      traceHtml = `
        <details class="trace-details">
          <summary>Decision trace (${trace.length} steps)</summary>
          <ul class="trace-chips">${chips}</ul>
        </details>`;
    }

    row.innerHTML = `
      <div class="ai-avatar">AI</div>
      <div class="ai-card">
        <div class="ai-content">${renderMarkdownLite(data.answer || "")}</div>
        <span class="source-tag ${escapeHtml(source)}">${escapeHtml(badgeLabel)}</span>
        ${sourcesHtml}
        ${traceHtml}
      </div>`;
    scrollToBottom();
  }

  let isSending = false;

  async function sendQuestion(question) {
    const trimmed = question.trim();
    if (!trimmed || isSending) return;
    isSending = true;

    if (sidebar.classList.contains("open")) {
      sidebar.classList.remove("open");
    }

    appendUserMessage(trimmed);
    questionInput.value = "";
    autoResizeTextarea();
    sendBtn.disabled = true;
    setWorkflowRunning();

    const loaderRow = appendLoadingMessage();
    try {
      const resp = await fetch("/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question: trimmed }),
      });
      const data = await resp.json();
      if (!resp.ok) {
        resetWorkflowHighlight();
        populateAssistantMessage(loaderRow, {
          source_used: "error",
          answer: data.detail || `Request failed with status ${resp.status}.`,
          trace: [`HTTP ${resp.status}`],
          citations: [],
        });
      } else {
        highlightWorkflowFromTrace(data.trace);
        populateAssistantMessage(loaderRow, data);
      }
    } catch (err) {
      resetWorkflowHighlight();
      populateAssistantMessage(loaderRow, {
        source_used: "error",
        answer: `Network error: ${err.message}`,
        trace: [],
        citations: [],
      });
    } finally {
      isSending = false;
      sendBtn.disabled = false;
      questionInput.focus();
    }
  }

  async function loadHealth() {
    try {
      const resp = await fetch("/api/health");
      const data = await resp.json();
      const vs = data.vectorstore || {};
      const keys = data.keys_configured || {};
      const allKeys = (keys.groq || keys.openai) && keys.tavily && keys.pinecone;

      if (data.model) {
        modelBadge.textContent = data.model;
      }

      if (data.status === "ok" && allKeys && vs.status === "ok") {
        healthDot.className = "health-dot ok";
        healthTitle.textContent = "System Ready";
        const count = vs.namespace_vector_count ?? 0;
        healthDetail.textContent = `${count} KB vectors · online`;
      } else if (data.status === "ok") {
        healthDot.className = "health-dot";
        healthTitle.textContent =
          vs.status === "index_not_created" ? "KB Not Indexed" : "Partial Setup";
        healthDetail.textContent = vs.status || "check .env";
      } else {
        healthDot.className = "health-dot err";
        healthTitle.textContent = "Degraded";
        healthDetail.textContent = vs.detail || "check server logs";
      }
    } catch {
      healthDot.className = "health-dot err";
      healthTitle.textContent = "Offline";
      healthDetail.textContent = "/api/health unreachable";
    }
  }

  function openModal() {
    ingestStatus.textContent = "";
    ingestStatus.className = "ingest-status";
    uploadModal.classList.remove("hidden");
  }

  function closeModal() {
    uploadModal.classList.add("hidden");
  }

  // Events
  chatForm.addEventListener("submit", (e) => {
    e.preventDefault();
    sendQuestion(questionInput.value);
  });

  questionInput.addEventListener("input", autoResizeTextarea);
  questionInput.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      sendQuestion(questionInput.value);
    }
  });

  document.querySelectorAll(".chip").forEach((chip) => {
    chip.addEventListener("click", () => {
      const prompt = chip.getAttribute("data-prompt");
      if (prompt) sendQuestion(prompt);
    });
  });

  clearChatBtn.addEventListener("click", () => {
    resetWorkflowHighlight();
    chatColumn.innerHTML = `
      <div class="welcome-state" id="welcomeState">
        <div class="welcome-icon">AI</div>
        <h2>How can IT Support help you today?</h2>
        <p>
          I search NovaRetail's private knowledge base first, evaluate evidence quality,
          and fall back to live web search only when internal docs aren't enough.
        </p>
      </div>`;
  });

  mobileMenuBtn.addEventListener("click", () => {
    sidebar.classList.toggle("open");
  });

  openUploadModalBtn.addEventListener("click", openModal);
  closeUploadModalBtn.addEventListener("click", closeModal);
  cancelUploadBtn.addEventListener("click", closeModal);
  uploadModal.addEventListener("click", (e) => {
    if (e.target === uploadModal) closeModal();
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && !uploadModal.classList.contains("hidden")) {
      closeModal();
    }
  });

  docFileInput.addEventListener("change", () => {
    const file = docFileInput.files && docFileInput.files[0];
    dropzoneTitle.textContent = file ? file.name : "Click to browse or drop a file here";
  });

  ["dragenter", "dragover"].forEach((evt) => {
    dropzone.addEventListener(evt, (e) => {
      e.preventDefault();
      dropzone.classList.add("dragover");
    });
  });
  ["dragleave", "drop"].forEach((evt) => {
    dropzone.addEventListener(evt, (e) => {
      e.preventDefault();
      dropzone.classList.remove("dragover");
    });
  });
  dropzone.addEventListener("drop", (e) => {
    if (e.dataTransfer && e.dataTransfer.files.length > 0) {
      docFileInput.files = e.dataTransfer.files;
      dropzoneTitle.textContent = e.dataTransfer.files[0].name;
    }
  });

  ingestForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    const adminKey = document.getElementById("adminKey").value.trim();
    const file = docFileInput.files && docFileInput.files[0];

    if (!adminKey || !file) {
      ingestStatus.className = "ingest-status err";
      ingestStatus.textContent = "Enter your Admin API Key and select a file.";
      return;
    }

    const formData = new FormData();
    formData.append("file", file);

    ingestBtn.disabled = true;
    ingestStatus.className = "ingest-status";
    ingestStatus.textContent = "Uploading, chunking & indexing into Pinecone…";

    try {
      const resp = await fetch("/api/ingest", {
        method: "POST",
        headers: { "X-Admin-Key": adminKey },
        body: formData,
      });
      const data = await resp.json();
      if (!resp.ok) {
        ingestStatus.className = "ingest-status err";
        ingestStatus.textContent = data.detail || "Upload failed.";
      } else {
        ingestStatus.className = "ingest-status ok";
        ingestStatus.textContent = `Indexed ${data.chunks_indexed} chunks from ${data.filename}.`;
        docFileInput.value = "";
        dropzoneTitle.textContent = "Click to browse or drop a file here";
        loadHealth();
      }
    } catch (err) {
      ingestStatus.className = "ingest-status err";
      ingestStatus.textContent = `Error: ${err.message}`;
    } finally {
      ingestBtn.disabled = false;
    }
  });

  loadHealth();
})();
