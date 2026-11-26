/* VidSense front-end. No build step: plain JavaScript talking to the FastAPI backend. */
(() => {
  "use strict";

  const $ = (s, root = document) => root.querySelector(s);
  const $$ = (s, root = document) => [...root.querySelectorAll(s)];
  const state = { cfg: null, lang: "en", job: null, result: null, player: null, duration: 0, pollTimer: null, tickTimer: null };

  // ---------- storage (may be unavailable) ----------
  const store = {
    get(k) { try { return localStorage.getItem(k); } catch { return null; } },
    set(k, v) { try { localStorage.setItem(k, v); } catch { /* ignore */ } },
  };

  // ---------- i18n ----------
  function t(key, vars) {
    const dict = I18N[state.lang] || I18N.en;
    let s = key.split(".").reduce((o, k) => (o ? o[k] : undefined), dict);
    if (s === undefined) s = key.split(".").reduce((o, k) => (o ? o[k] : undefined), I18N.en) ?? key;
    if (vars) for (const [k, v] of Object.entries(vars)) s = s.replace(`{${k}}`, v);
    return s;
  }
  function applyLang(lang) {
    state.lang = I18N[lang] ? lang : "en";
    store.set("vs-lang", state.lang);
    document.documentElement.lang = state.lang;
    document.documentElement.dir = state.lang === "ar" ? "rtl" : "ltr";
    $$("[data-i18n]").forEach((el) => { el.textContent = t(el.dataset.i18n); });
    $$("[data-i18n-ph]").forEach((el) => { el.placeholder = t(el.dataset.i18nPh); });
    $$("[data-i18n-aria]").forEach((el) => { el.setAttribute("aria-label", t(el.dataset.i18nAria)); });
    $$(".lang button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.lang === state.lang)));
    if (state.cfg) fillEngines();
    if (state.result) renderResult(); // re-render labels
  }

  // ---------- helpers ----------
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  function toSec(v) {
    const parts = String(v ?? "").trim().split(":").map(Number);
    if (parts.some((n) => Number.isNaN(n))) return 0;
    return parts.reduce((a, n) => a * 60 + n, 0);
  }
  function fmt(sec) {
    sec = Math.max(0, Math.round(sec));
    const h = Math.floor(sec / 3600), m = Math.floor((sec % 3600) / 60), s = sec % 60;
    const mm = String(m).padStart(2, "0"), ss = String(s).padStart(2, "0");
    return h ? `${h}:${mm}:${ss}` : `${mm}:${ss}`;
  }
  const tsBtn = (time) => `<button type="button" class="ts" data-t="${toSec(time)}">${esc(time)}</button>`;
  // turn [12:34] or 12:34 in already-escaped text into clickable timestamps
  const linkTimes = (html) => html.replace(/\[?\b(\d{1,2}:\d{2}(?::\d{2})?)\b\]?/g, (_, tm) => tsBtn(tm));
  const inline = (s) => linkTimes(esc(s)
    .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
    .replace(/(^|[^*])\*(?!\s)(.+?)\*(?!\*)/g, "$1<em>$2</em>")
    .replace(/`([^`]+)`/g, "<code>$1</code>"));

  // Small, safe Markdown renderer (headings, lists, paragraphs, bold, italics, code).
  function markdown(md) {
    const out = []; let list = null; let para = [];
    const flushPara = () => { if (para.length) { out.push(`<p>${inline(para.join(" "))}</p>`); para = []; } };
    const closeList = () => { if (list) { out.push(`</${list}>`); list = null; } };
    for (const raw of String(md || "").split(/\r?\n/)) {
      const line = raw.trimEnd();
      let m;
      if (!line.trim()) { flushPara(); closeList(); continue; }
      if ((m = line.match(/^(#{1,4})\s+(.*)$/))) {
        flushPara(); closeList();
        const lvl = Math.min(Math.max(m[1].length, 2), 3);
        out.push(`<h${lvl}>${inline(m[2])}</h${lvl}>`); continue;
      }
      if ((m = line.match(/^\s*[-*•]\s+(.*)$/)) || (m = line.match(/^\s*\d+[.)]\s+(.*)$/))) {
        flushPara();
        const kind = /^\s*\d/.test(line) ? "ol" : "ul";
        if (list !== kind) { closeList(); out.push(`<${kind}>`); list = kind; }
        out.push(`<li>${inline(m[1])}</li>`); continue;
      }
      closeList(); para.push(line.trim());
    }
    flushPara(); closeList();
    return out.join("");
  }

  async function api(path, opts = {}) {
    let res;
    try {
      res = await fetch(path, { headers: opts.body && !(opts.body instanceof FormData) ? { "Content-Type": "application/json" } : {}, ...opts });
    } catch { throw new Error(t("errNetwork")); }
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.detail || `Error ${res.status}`);
    return data;
  }

  function show(view) {
    $$(".view").forEach((v) => { v.hidden = v.id !== `view-${view}`; });
    window.scrollTo(0, 0);
  }
  function stopTimers() {
    clearTimeout(state.pollTimer); clearInterval(state.tickTimer);
    state.pollTimer = state.tickTimer = null;
  }

  // ---------- home ----------
  function fillEngines() {
    const sel = $("#engine"); const cur = sel.value || store.get("vs-engine") || "auto";
    const e = state.cfg.engines;
    const opt = (v, label, ok) => `<option value="${v}" ${ok ? "" : "disabled"}>${esc(label)}${ok ? "" : ` (${esc(t("e_notReady"))})`}</option>`;
    sel.innerHTML = opt("auto", t("e_auto"), true) + ["gemini", "claude", "mock"].map((k) => opt(k, t(`e_${k}`), e[k]?.ready)).join("");
    sel.value = [...sel.options].some((o) => o.value === cur && !o.disabled) ? cur : "auto";
  }
  function options() {
    return {
      field: $('input[name="field"]:checked').value,
      language: $("#out-lang").value,
      engine: $("#engine").value,
    };
  }
  function formError(msg) { const el = $("#form-error"); el.textContent = msg || ""; el.hidden = !msg; }

  async function loadRecent() {
    let jobs = [];
    try { jobs = await api("/api/jobs"); } catch { /* server down: keep empty */ }
    const box = $(".recent"); box.hidden = !jobs.length;
    $("#recent-list").innerHTML = jobs.map((j) => {
      const st = j.status === "done" ? "done" : j.status === "error" ? "error" : "running";
      const title = j.title || (j.source_kind === "file" ? j.source : t("noTitle"));
      const when = new Date(j.created * 1000).toLocaleString(state.lang === "ar" ? "ar-DZ" : state.lang);
      return `<li><a href="#/job/${j.id}">
        <span class="rc-title">${esc(title)}</span>
        <span class="rc-sub">${esc(t(`fieldName.${j.field}`))}, ${esc(t(`engineUsed.${j.engine}`))}, ${esc(when)}</span>
        <span class="rc-status ${st}">${esc(t(`st_${st}`))}</span></a></li>`;
    }).join("");
  }

  async function submitYoutube(ev) {
    ev.preventDefault(); formError("");
    const url = $("#yt-url").value.trim();
    if (!/^(https?:\/\/)?(www\.|m\.|music\.)?(youtube\.com|youtu\.be)\//i.test(url)) { formError(t("errNotYoutube")); return; }
    const btn = $("#form-youtube .btn"); btn.disabled = true;
    try {
      const job = await api("/api/analyze/youtube", { method: "POST", body: JSON.stringify({ url: /^https?:/i.test(url) ? url : `https://${url}`, ...options() }) });
      store.set("vs-engine", options().engine);
      location.hash = `#/job/${job.id}`;
    } catch (e) { formError(e.message); } finally { btn.disabled = false; }
  }

  function uploadFile(file) {
    formError("");
    const max = state.cfg?.max_upload_mb || 700;
    if (file.size > max * 1024 * 1024) { formError(t("errTooBig", { n: max })); return; }
    const fd = new FormData(); const o = options();
    fd.append("file", file); fd.append("field", o.field); fd.append("language", o.language); fd.append("engine", o.engine);
    const label = $(".file-btn span"); const original = label.textContent;
    const xhr = new XMLHttpRequest();
    xhr.open("POST", "/api/analyze/file");
    xhr.upload.onprogress = (e) => { if (e.lengthComputable) label.textContent = t("uploading", { p: Math.round((e.loaded / e.total) * 100) }); };
    xhr.onload = () => {
      label.textContent = original; $("#file-input").value = "";
      let data = {}; try { data = JSON.parse(xhr.responseText); } catch { /* ignore */ }
      if (xhr.status >= 200 && xhr.status < 300) location.hash = `#/job/${data.id}`;
      else formError(data.detail || `Error ${xhr.status}`);
    };
    xhr.onerror = () => { label.textContent = original; formError(t("errNetwork")); };
    xhr.send(fd);
  }

  // ---------- progress ----------
  async function openJob(id) {
    stopTimers();
    let job;
    try { job = await api(`/api/jobs/${id}`); } catch (e) { show("home"); formError(e.message); return; }
    state.job = job;
    if (job.status === "done") { state.result = job.result; show("result"); renderResult(true); return; }
    state.result = null;
    show("progress");
    renderProgress(job);
    if (job.status !== "error") state.pollTimer = setTimeout(() => openJob(id), 1500);
  }
  function renderProgress(job) {
    $("#progress-source").textContent = job.source;
    $("#progress-fill").style.width = `${Math.max(2, job.progress * 100)}%`;
    const order = ["fetching", "listening", "looking", "writing"];
    const at = order.indexOf(job.status);
    $$("#steps li").forEach((li, i) => {
      li.classList.toggle("done", at > i || job.status === "done");
      li.classList.toggle("active", at === i);
    });
    const note = $("#progress-notice");
    note.textContent = job.notice || ""; note.hidden = !job.notice || job.status === "error";
    const failed = job.status === "error";
    $("#progress-error").hidden = !failed;
    $("#progress-error-text").textContent = job.error || "";
  }

  // ---------- player ----------
  let ytApi = null;
  function loadYouTubeApi() {
    if (ytApi) return ytApi;
    ytApi = new Promise((resolve, reject) => {
      if (window.YT?.Player) return resolve(window.YT);
      const prev = window.onYouTubeIframeAPIReady;
      window.onYouTubeIframeAPIReady = () => { prev?.(); resolve(window.YT); };
      const s = document.createElement("script");
      s.src = "https://www.youtube.com/iframe_api"; s.onerror = reject;
      document.head.appendChild(s);
      setTimeout(() => reject(new Error("timeout")), 8000);
    });
    return ytApi;
  }
  function mountPlayer(job) {
    const box = $("#player"); box.innerHTML = "";
    if (job.source_kind === "youtube") {
      const holder = document.createElement("div"); holder.id = "yt-holder"; box.appendChild(holder);
      const fallback = (start = 0) => {
        box.innerHTML = `<iframe src="https://www.youtube-nocookie.com/embed/${job.youtube_id}?start=${Math.floor(start)}&autoplay=${start ? 1 : 0}&rel=0" allow="autoplay; encrypted-media; picture-in-picture" allowfullscreen title="YouTube"></iframe>`;
      };
      state.player = { seek: (s) => fallback(s), time: () => null };
      loadYouTubeApi().then((YT) => {
        const p = new YT.Player("yt-holder", {
          videoId: job.youtube_id, host: "https://www.youtube-nocookie.com",
          playerVars: { rel: 0, modestbranding: 1, playsinline: 1 },
          events: { onReady: () => { const d = p.getDuration?.(); if (d) { state.duration = d; drawTimeline(); } } },
        });
        state.player = { seek: (s) => { p.seekTo(s, true); p.playVideo(); }, time: () => (p.getCurrentTime ? p.getCurrentTime() : null) };
      }).catch(() => fallback(0));
    } else {
      const v = document.createElement("video");
      v.controls = true; v.preload = "metadata"; v.playsInline = true; v.src = `/api/jobs/${job.id}/video`;
      v.addEventListener("loadedmetadata", () => { if (v.duration && Number.isFinite(v.duration)) { state.duration = v.duration; drawTimeline(); } });
      box.appendChild(v);
      state.player = { seek: (s) => { v.currentTime = s; v.play().catch(() => {}); }, time: () => v.currentTime };
    }
    state.tickTimer = setInterval(tick, 500);
  }
  function seek(sec) {
    state.player?.seek(sec);
    if (window.matchMedia("(max-width: 960px)").matches) $("#player").scrollIntoView({ behavior: "smooth", block: "start" });
  }

  // ---------- timeline strip ----------
  function guessDuration(r) {
    const times = [toSec(r.duration)]
      .concat(r.chapters.map((c) => toSec(c.start)), r.timeline.map((x) => toSec(x.time)), r.visual_moments.map((v) => toSec(v.time)), (state.job.frames || []).map((f) => f.t));
    const max = Math.max(...times, 1);
    return toSec(r.duration) || max * 1.05;
  }
  function drawTimeline() {
    const r = state.result; if (!r) return;
    const d = state.duration || guessDuration(r);
    const starts = r.chapters.map((c) => toSec(c.start));
    $("#tl-chapters").innerHTML = r.chapters.map((c, i) => {
      const end = i + 1 < starts.length ? starts[i + 1] : d;
      const w = Math.max(0.5, ((end - starts[i]) / d) * 100);
      return `<span style="flex:${w} 1 0" title="${esc(c.start)} ${esc(c.title)}"></span>`;
    }).join("");
    const marks = (state.job.frames?.length ? state.job.frames.map((f) => f.t) : r.visual_moments.map((v) => toSec(v.time)));
    $("#tl-marks").innerHTML = marks.filter((x) => x <= d).map((x) => `<b style="inset-inline-start:${(x / d) * 100}%"></b>`).join("");
  }
  function tick() {
    const r = state.result; const now = state.player?.time?.();
    if (!r || now == null) return;
    const d = state.duration || guessDuration(r);
    $("#tl-head").style.insetInlineStart = `${Math.min(100, (now / d) * 100)}%`;
    $("#timeline").setAttribute("aria-valuenow", String(Math.round((now / d) * 100)));
    const starts = r.chapters.map((c) => toSec(c.start));
    let cur = -1; starts.forEach((s, i) => { if (now >= s) cur = i; });
    $$("#tl-chapters span").forEach((el, i) => el.classList.toggle("current", i === cur));
    $$("#chapters li").forEach((el, i) => el.classList.toggle("current", i === cur));
  }
  function timelineSeek(clientX) {
    const box = $("#timeline").getBoundingClientRect();
    let frac = (clientX - box.left) / box.width;
    if (document.documentElement.dir === "rtl") frac = 1 - frac;
    const d = state.duration || guessDuration(state.result);
    seek(Math.max(0, Math.min(1, frac)) * d);
  }

  // ---------- result ----------
  let activeTab = "summary";
  function renderResult(fresh = false) {
    const r = state.result, job = state.job;
    if (!r || !job) return;
    if (fresh) { activeTab = "summary"; state.duration = 0; mountPlayer(job); }
    document.title = `${r.title} | VidSense`;
    $("#r-title").textContent = r.title;
    $("#r-meta").textContent = [t(`fieldName.${job.field}`), t(`engineUsed.${job.engine}`) + (r.model ? ` (${r.model})` : ""), r.duration].filter(Boolean).join(", ");
    $("#r-export").href = `/api/jobs/${job.id}/export.md`;
    $("#r-medical").hidden = job.field !== "medical";
    $("#tab-field").textContent = r.field_section?.title || t("keyPoints");

    $("#chapters").innerHTML = r.chapters.map((c) => `<li><button type="button" data-t="${toSec(c.start)}">
      <span class="ts" aria-hidden="true">${esc(c.start)}</span>
      <span><span class="ch-title">${esc(c.title)}</span><br><span class="ch-sum">${esc(c.summary)}</span></span></button></li>`).join("");
    drawTimeline();

    // summary
    $("#tab-summary").innerHTML = `<p class="summary-text">${inline(r.summary)}</p>
      ${r.key_points.length ? `<h3>${esc(t("keyPoints"))}</h3><ul class="points">${r.key_points.map((p) => `<li>${inline(p)}</li>`).join("")}</ul>` : ""}
      ${r.limitations.length ? `<div class="limits"><h3>${esc(t("limitations"))}</h3><ul>${r.limitations.map((x) => `<li>${inline(x)}</li>`).join("")}</ul></div>` : ""}`;

    $("#tab-notes").innerHTML = markdown(r.notes_markdown);

    const items = r.field_section?.items || [];
    $("#tab-field-body").innerHTML = `<dl class="items">${items.map((i) => `<div><dt>${inline(i.label)}</dt><dd>${inline(i.content)}</dd></div>`).join("")}</dl>`;

    // on screen
    const frames = job.frames || [];
    if (r.visual_moments.length && frames.length && job.source_kind === "file") {
      const nearest = (sec) => frames.reduce((a, f) => (Math.abs(f.t - sec) < Math.abs(a.t - sec) ? f : a), frames[0]);
      $("#tab-shown").innerHTML = `<div class="shown">${r.visual_moments.map((v) => {
        const sec = toSec(v.time); const f = nearest(sec);
        return `<figure class="shot"><button type="button" data-t="${sec}" aria-label="${esc(v.time)}"><img loading="lazy" alt="" src="/api/jobs/${job.id}/frames/${encodeURIComponent(f.file)}"></button>
          <figcaption>${tsBtn(v.time)} ${inline(v.description)}${v.on_screen_text ? `<q>${esc(v.on_screen_text)}</q>` : ""}</figcaption></figure>`;
      }).join("")}</div>`;
    } else if (r.visual_moments.length) {
      $("#tab-shown").innerHTML = `<ul class="shown-list">${r.visual_moments.map((v) => `<li>${tsBtn(v.time)} ${inline(v.description)}${v.on_screen_text ? `<q class="q-why"> ${esc(v.on_screen_text)}</q>` : ""}</li>`).join("")}</ul>`;
    } else {
      $("#tab-shown").innerHTML = `<p class="empty">${esc(t("noShown"))}</p>`;
    }

    $("#tab-cards").innerHTML = `<p class="cards-hint">${esc(t("cardsHint"))}</p><div class="cards">${r.flashcards.map((c) => `
      <button type="button" class="card" aria-pressed="false"><span class="card-inner">
        <span class="card-face card-front">${esc(c.front)}</span><span class="card-face card-back">${esc(c.back)}</span></span></button>`).join("")}</div>`;

    renderQuiz();
    renderThread();
    $("#suggest").innerHTML = ["sugg1", "sugg2", "sugg3"].map((k) => `<button type="button">${esc(t(k))}</button>`).join("");
    selectTab(activeTab);
  }

  function renderQuiz() {
    const r = state.result;
    const answered = r._answers || (r._answers = {});
    const n = Object.entries(answered).filter(([i, a]) => r.quiz[i].answer_index === a).length;
    $("#tab-quiz").innerHTML = `<div class="quiz-score"><span>${esc(t("score", { n, t: r.quiz.length }))}</span>
      <button type="button" class="btn ghost" id="quiz-reset">${esc(t("restart"))}</button></div>` +
      r.quiz.map((q, qi) => {
        const a = answered[qi];
        const opts = q.options.map((o, oi) => {
          let cls = "";
          if (a !== undefined) { if (oi === q.answer_index) cls = "right"; else if (oi === a) cls = "wrong"; }
          return `<button type="button" class="${cls}" data-q="${qi}" data-o="${oi}" ${a !== undefined ? "disabled" : ""}>${esc(o)}</button>`;
        }).join("");
        const why = a !== undefined ? `<p class="q-why">${inline(q.explanation)} ${q.time ? `${esc(t("answerAt"))} ${tsBtn(q.time)}` : ""}</p>` : "";
        return `<div class="q"><p class="q-text">${qi + 1}. ${esc(q.question)}</p><div class="q-opts">${opts}</div>${why}</div>`;
      }).join("");
  }

  function renderThread() {
    const chat = state.job.chat || [];
    $("#thread").innerHTML = chat.map((m) => `<div class="msg ${m.role}">${m.role === "assistant" ? markdown(m.content) : esc(m.content)}</div>`).join("");
    $("#suggest").hidden = chat.length > 0;
  }

  async function ask(question) {
    question = question.trim(); if (!question) return;
    const input = $("#ask-input"); input.value = "";
    const thread = $("#thread");
    thread.insertAdjacentHTML("beforeend", `<div class="msg user">${esc(question)}</div><div class="msg assistant pending">${esc(t("thinking"))}</div>`);
    $("#suggest").hidden = true;
    const btn = $("#ask-form .btn"); btn.disabled = true;
    try {
      const data = await api(`/api/jobs/${state.job.id}/chat`, { method: "POST", body: JSON.stringify({ question }) });
      state.job.chat = data.chat; renderThread();
    } catch (e) {
      const p = $(".msg.pending", thread); p.classList.remove("pending"); p.classList.add("err"); p.textContent = e.message;
    } finally { btn.disabled = false; input.focus(); }
  }

  function selectTab(name) {
    activeTab = name;
    const map = { summary: "tab-summary", notes: "tab-notes", field: "tab-field-body", shown: "tab-shown", cards: "tab-cards", quiz: "tab-quiz", ask: "tab-ask" };
    $$("#tabs button").forEach((b) => b.setAttribute("aria-selected", String(b.dataset.tab === name)));
    Object.entries(map).forEach(([k, id]) => { $(`#${id}`).hidden = k !== name; });
  }

  // ---------- routing ----------
  function route() {
    const m = location.hash.match(/^#\/job\/([a-f0-9]{6,32})$/);
    if (m) { openJob(m[1]); return; }
    stopTimers(); state.job = state.result = null; state.player = null;
    $("#player").innerHTML = ""; document.title = "VidSense | AlgerixLabs";
    show("home"); loadRecent();
  }

  // ---------- events ----------
  function bind() {
    $("#form-youtube").addEventListener("submit", submitYoutube);
    $("#file-input").addEventListener("change", (e) => { const f = e.target.files[0]; if (f) uploadFile(f); });
    $("#engine").addEventListener("change", (e) => store.set("vs-engine", e.target.value));
    $("#tabs").addEventListener("click", (e) => { const b = e.target.closest("button[data-tab]"); if (b) selectTab(b.dataset.tab); });
    $("#tabs").addEventListener("keydown", (e) => {
      if (!["ArrowRight", "ArrowLeft"].includes(e.key)) return;
      const tabs = $$("#tabs button"); const i = tabs.findIndex((b) => b.dataset.tab === activeTab);
      const dir = (e.key === "ArrowRight") !== (document.documentElement.dir === "rtl") ? 1 : -1;
      const next = tabs[(i + dir + tabs.length) % tabs.length]; selectTab(next.dataset.tab); next.focus();
    });
    document.addEventListener("click", (e) => {
      const tsEl = e.target.closest("[data-t]");
      if (tsEl && !tsEl.matches("[data-q]")) { seek(Number(tsEl.dataset.t)); return; }
      const card = e.target.closest(".card");
      if (card) { card.classList.toggle("flipped"); card.setAttribute("aria-pressed", String(card.classList.contains("flipped"))); return; }
      const opt = e.target.closest(".q-opts button");
      if (opt && !opt.disabled) { state.result._answers[opt.dataset.q] = Number(opt.dataset.o); renderQuiz(); return; }
      if (e.target.closest("#quiz-reset")) { state.result._answers = {}; renderQuiz(); return; }
      const sg = e.target.closest("#suggest button"); if (sg) ask(sg.textContent);
    });
    $("#ask-form").addEventListener("submit", (e) => { e.preventDefault(); ask($("#ask-input").value); });
    $("#retry-btn").addEventListener("click", async () => {
      const btn = $("#retry-btn"); btn.disabled = true;
      try { await api(`/api/jobs/${state.job.id}/retry`, { method: "POST" }); openJob(state.job.id); }
      catch (e) { $("#progress-error-text").textContent = e.message; }
      finally { btn.disabled = false; }
    });
    $("#r-delete").addEventListener("click", async () => {
      if (!confirm(t("confirmDelete"))) return;
      try { await api(`/api/jobs/${state.job.id}`, { method: "DELETE" }); location.hash = "#/"; } catch (e) { alert(e.message); }
    });
    const tl = $("#timeline");
    tl.addEventListener("pointerdown", (e) => timelineSeek(e.clientX));
    tl.addEventListener("keydown", (e) => {
      const now = state.player?.time?.() ?? 0;
      const fwd = (e.key === "ArrowRight") !== (document.documentElement.dir === "rtl");
      if (e.key === "ArrowRight" || e.key === "ArrowLeft") { e.preventDefault(); seek(Math.max(0, now + (fwd ? 10 : -10))); }
    });
    window.addEventListener("hashchange", route);
  }

  async function init() {
    bind();
    applyLang("en");
    try { state.cfg = await api("/api/config"); fillEngines(); } catch (e) { formError(e.message); }
    route();
  }
  init();
})();
