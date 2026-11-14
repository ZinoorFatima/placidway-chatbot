// Chat client. State lives in the browser (history, disclaimer flag), so the
// server stays stateless and works on serverless hosting.
(() => {
  const $ = (sel) => document.querySelector(sel);
  const chat = $("#chat");
  const form = $("#composer");
  const input = $("#input");
  const send = $("#send");
  const STORE_KEY = "pw-chat-v1";

  const state = loadState();
  let busy = false;

  function loadState() {
    try {
      const saved = JSON.parse(sessionStorage.getItem(STORE_KEY) || "null");
      if (saved && Array.isArray(saved.history)) return saved;
    } catch (_) { /* storage unavailable */ }
    return { history: [], rendered: [], disclaimerShown: false, sessionId: crypto.randomUUID().slice(0, 18) };
  }

  function saveState() {
    try { sessionStorage.setItem(STORE_KEY, JSON.stringify(state)); } catch (_) { /* ignore */ }
  }

  // --- minimal, safe markdown: escape first, then add a few constructs ---
  function escapeHtml(s) {
    return s.replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  }

  function renderMarkdown(text, sources) {
    const byNumber = {};
    for (const s of sources || []) for (const n of s.ns || [s.n]) byNumber[n] = s;
    const inline = (s) => escapeHtml(s)
      .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
      .replace(/\[(.+?)\]\((https?:\/\/[^\s)]+)\)/g, '<a href="$2" target="_blank" rel="noopener">$1</a>')
      .replace(/(^|[\s(])(https?:\/\/[^\s<)]+)/g, '$1<a href="$2" target="_blank" rel="noopener">$2</a>')
      .replace(/\[(\d{1,2})\]/g, (m, n) => {
        const src = byNumber[n];
        return src ? `<sup><a href="${escapeHtml(src.url)}" target="_blank" rel="noopener" title="${escapeHtml(src.title)}">[${n}]</a></sup>` : "";
      });
    const out = [];
    let list = null;
    for (const raw of text.split("\n")) {
      const line = raw.trim();
      const bullet = line.match(/^(?:[-*•]|\d+\.)\s+(.*)/);
      if (bullet) {
        if (!list) { list = []; }
        list.push(`<li>${inline(bullet[1])}</li>`);
        continue;
      }
      if (list) { out.push(`<ul>${list.join("")}</ul>`); list = null; }
      if (line) out.push(`<p>${inline(line)}</p>`);
    }
    if (list) out.push(`<ul>${list.join("")}</ul>`);
    return out.join("");
  }

  function scrollDown() { chat.scrollTop = chat.scrollHeight; }

  function addUser(text) {
    const el = document.createElement("div");
    el.className = "msg user";
    el.innerHTML = `<div class="bubble" dir="auto"></div>`;
    el.firstChild.textContent = text;
    chat.appendChild(el);
    scrollDown();
  }

  function addBot(data) {
    const el = document.createElement("div");
    el.className = "msg bot" + (data.status === "error" ? " error" : "");
    const bubble = document.createElement("div");
    bubble.className = "bubble";
    bubble.dir = data.language === "ar" ? "rtl" : "auto";
    bubble.innerHTML = renderMarkdown(data.answer || "", data.sources);

    // One chip per source page.
    if (data.sources && data.sources.length) {
      const cites = document.createElement("div");
      cites.className = "cites";
      for (const s of data.sources) {
        const a = document.createElement("a");
        a.className = "cite";
        a.href = s.url;
        a.target = "_blank";
        a.rel = "noopener";
        a.title = `${s.title} — ${s.section}`;
        a.innerHTML = `<b>Source</b><span></span>`;
        a.querySelector("span").textContent = s.title;
        cites.appendChild(a);
      }
      bubble.appendChild(cites);
    }
    if (data.disclaimer) {
      const note = document.createElement("div");
      note.className = "disclaimer";
      note.dir = "auto";
      note.textContent = data.disclaimer;
      bubble.appendChild(note);
    }
    if (data.offer_quote) {
      const btn = document.createElement("button");
      btn.className = "quote-btn";
      btn.type = "button";
      btn.textContent = "Get a free quote";
      btn.addEventListener("click", () => { btn.remove(); showLeadForm(bubble, data); });
      bubble.appendChild(btn);
    }
    el.appendChild(bubble);
    chat.appendChild(el);
    scrollDown();
  }

  function showLeadForm(container, data) {
    const formEl = $("#leadTemplate").content.firstElementChild.cloneNode(true);
    const status = formEl.querySelector(".lead-status");
    const lastQuestion = [...state.history].reverse().find((t) => t.role === "user");
    formEl.querySelector("textarea[name=message]").value = lastQuestion ? lastQuestion.content : "";
    formEl.querySelector(".cancel").addEventListener("click", () => formEl.remove());
    formEl.addEventListener("submit", async (ev) => {
      ev.preventDefault();
      const fd = new FormData(formEl);
      const payload = {
        name: fd.get("name"), email: fd.get("email"), message: fd.get("message") || "",
        consent: fd.get("consent") === "on", session_id: state.sessionId,
        question_context: lastQuestion ? lastQuestion.content.slice(0, 1000) : "",
      };
      status.textContent = "Sending…";
      try {
        const res = await fetch("/api/lead", {
          method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload),
        });
        const body = await res.json().catch(() => ({}));
        if (!res.ok) throw new Error(errorText(body) || "Could not send your request.");
        formEl.innerHTML = "";
        const done = document.createElement("p");
        done.className = "lead-title";
        done.innerHTML = `Thanks! Your request was saved. You can also contact PlacidWay directly: <a href="${escapeHtml(body.quote_url || data.quote_url)}" target="_blank" rel="noopener">free quote form</a>.`;
        formEl.appendChild(done);
      } catch (err) {
        status.textContent = err.message;
      }
    });
    container.appendChild(formEl);
    formEl.querySelector("input[name=name]").focus();
    scrollDown();
  }

  function errorText(body) {
    if (!body) return "";
    if (typeof body.detail === "string") return body.detail;
    if (Array.isArray(body.detail) && body.detail[0]) return String(body.detail[0].msg).replace(/^Value error, /, "");
    return "";
  }

  function showTyping() {
    const el = document.createElement("div");
    el.className = "msg bot typing";
    el.innerHTML = '<div class="bubble" aria-label="Assistant is typing"><i></i><i></i><i></i></div>';
    chat.appendChild(el);
    scrollDown();
    return el;
  }

  async function ask(text) {
    if (busy || !text.trim()) return;
    busy = true;
    send.disabled = true;
    $("#suggestions")?.remove();
    addUser(text);
    const typing = showTyping();
    let data;
    try {
      const res = await fetch("/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          message: text,
          history: state.history.slice(-12),
          disclaimer_shown: state.disclaimerShown,
          session_id: state.sessionId,
        }),
      });
      const body = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(errorText(body) || `Request failed (${res.status}).`);
      data = body;
      state.disclaimerShown = !!data.disclaimer_shown;
      state.history.push({ role: "user", content: text }, { role: "assistant", content: data.answer });
    } catch (err) {
      data = { status: "error", answer: err.message || "Something went wrong. Please try again." };
    } finally {
      typing.remove();
      busy = false;
      send.disabled = false;
    }
    addBot(data);
    state.rendered.push({ user: text, bot: data });
    saveState();
    input.focus();
  }

  form.addEventListener("submit", (ev) => {
    ev.preventDefault();
    const text = input.value.trim();
    input.value = "";
    autoGrow();
    ask(text);
  });
  input.addEventListener("keydown", (ev) => {
    if (ev.key === "Enter" && !ev.shiftKey) { ev.preventDefault(); form.requestSubmit(); }
  });
  function autoGrow() { input.style.height = "auto"; input.style.height = Math.min(input.scrollHeight, 140) + "px"; }
  input.addEventListener("input", autoGrow);

  document.querySelectorAll("#suggestions button").forEach((b) => b.addEventListener("click", () => ask(b.textContent)));

  $("#newChat").addEventListener("click", () => {
    try { sessionStorage.removeItem(STORE_KEY); } catch (_) { /* ignore */ }
    location.reload();
  });

  // Sources panel, filled from /api/health.
  const panel = $("#sourcesPanel");
  $("#sourcesBtn").addEventListener("click", async (ev) => {
    const open = panel.hidden;
    panel.hidden = !open;
    ev.currentTarget.setAttribute("aria-expanded", String(open));
    if (open && !panel.dataset.loaded) {
      try {
        const health = await (await fetch("/api/health")).json();
        const list = $("#sourcesList");
        list.innerHTML = "";
        for (const s of health.sources) {
          const li = document.createElement("li");
          const a = document.createElement("a");
          a.href = s.url; a.target = "_blank"; a.rel = "noopener"; a.textContent = s.title;
          li.appendChild(a);
          list.appendChild(li);
        }
        $("#kbVersion").textContent = `Content last updated: ${new Date(health.kb_version).toLocaleString()}`;
        panel.dataset.loaded = "1";
      } catch (_) {
        $("#sourcesList").innerHTML = '<li class="muted">Could not load the source list.</li>';
      }
    }
  });

  // Restore the conversation after a reload.
  for (const turn of state.rendered) { $("#suggestions")?.remove(); addUser(turn.user); addBot(turn.bot); }
})();
