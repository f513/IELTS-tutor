"use strict";
(function () {
  const DATA = JSON.parse(new TextDecoder().decode(
    Uint8Array.from(atob(document.getElementById("exam-data").textContent.trim()), c => c.charCodeAt(0))));
  const KEY = "ielts-exam:" + DATA.id;
  const app = document.getElementById("app");
  const SERVED = /^https?:$/.test(location.protocol) && ["127.0.0.1", "localhost"].includes(location.hostname);
  let state = load();
  let cur = null;        // открытый раздел: {sec, st, root, partIdx, current}
  let ticker = null;

  // ---------- хранение ----------
  function load() {
    try { return JSON.parse(localStorage.getItem(KEY)) || { sec: {} }; } catch (e) { return { sec: {} }; }
  }
  function save() {
    try { localStorage.setItem(KEY, JSON.stringify(state)); } catch (e) { /* приватное окно и т.п. */ }
  }
  function secState(id) {
    return state.sec[id] || (state.sec[id] = { answers: {}, texts: {}, extra: {}, flags: {}, audio: {}, pasted: {} });
  }

  // ---------- утилиты ----------
  const $ = (s, el) => (el || document).querySelector(s);
  const $$ = (s, el) => Array.from((el || document).querySelectorAll(s));
  function h(tag, attrs, html) {
    const el = document.createElement(tag);
    for (const k in attrs || {}) {
      if (k === "on") for (const ev in attrs.on) el.addEventListener(ev, attrs.on[ev]);
      else if (attrs[k] !== false && attrs[k] != null) el.setAttribute(k, attrs[k] === true ? "" : attrs[k]);
    }
    if (html != null) el.innerHTML = html;   // сюда попадает только HTML, экранированный сборщиком или esc()
    return el;
  }
  const esc = s => String(s).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const words = t => (String(t).match(/[A-Za-zА-Яа-яЁё0-9]+(?:['’\-.,][A-Za-zА-Яа-яЁё0-9]+)*/g) || []).length;
  const label = q => q.label || (q.count > 1 ? q.n + "–" + (q.n + q.count - 1) : String(q.n));
  const allQuestions = sec => sec.parts.flatMap(p => p.groups.flatMap(g => g.questions));
  const val = (st, n) => ((st.answers[n] && st.answers[n].value) || "").trim();

  function norm(s) {
    return String(s).toLowerCase().replace(/[’‘`]/g, "'").replace(/(\d)[ ,](?=\d{3}\b)/g, "$1")
      .replace(/[-–—]/g, " ").replace(/^[\s"'.,;:!?]+|[\s"'.,;:!?]+$/g, "").replace(/\s+/g, " ");
  }
  const letters = s => String(s).split(",").map(x => x.trim()).filter(Boolean);
  function mark(q, st) {               // -> баллы за вопрос или null, если ключа нет
    if (!q.answer) return null;
    const v = val(st, q.n);
    if (q.type === "multi") return Math.min(q.count, letters(v).filter(x => q.answer.includes(x)).length);
    return v && q.answer.some(a => norm(a) === norm(v)) ? 1 : 0;
  }

  function modal(html, buttons) {
    const wrap = h("div", { class: "modal", role: "dialog", "aria-modal": "true" });
    const box = h("div", { class: "dialog" }, html);
    const actions = h("div", { class: "actions" });
    buttons.forEach(b => actions.appendChild(h("button", {
      class: b.primary ? "primary" : "", type: "button",
      on: { click: () => { wrap.remove(); if (b.run) b.run(); } }
    }, esc(b.text))));
    box.appendChild(actions);
    wrap.appendChild(box);
    document.body.appendChild(wrap);
    const first = actions.querySelector("button.primary") || actions.querySelector("button");
    if (first) first.focus();
    return wrap;
  }

  // ---------- шапка ----------
  function topbar(sec) {
    const bar = h("header", { class: "topbar" });
    bar.appendChild(h("div", { class: "brand" }, "<b>IELTS</b>practice <span>тренажёр, не официальный тест</span>"));
    bar.appendChild(h("div", { class: "timer", id: "timer", role: "timer" }, ""));
    const tools = h("div", { class: "tools" });
    if (sec && sec.skill === "listening") {
      const vol = h("input", { type: "range", min: "0", max: "1", step: "0.05", value: String(state.volume ?? 1), "aria-label": "Volume" });
      vol.addEventListener("input", () => { state.volume = Number(vol.value); $$("audio").forEach(a => { a.volume = state.volume; }); save(); });
      tools.append(h("span", {}, "🔊"), vol);
    }
    tools.append(
      h("button", { type: "button", on: { click: settings } }, "Settings"),
      h("button", { type: "button", on: { click: help } }, "Help"));
    if (sec) tools.append(h("button", { type: "button", on: { click: home } }, "Меню"));
    bar.appendChild(tools);
    return bar;
  }
  function applySettings() {
    document.body.dataset.theme = state.theme || "std";
    document.body.dataset.size = state.size || "m";
  }
  function settings() {
    const box = modal("<h2>Settings</h2><p><label>Text size <select id='sSize'><option value='m'>Regular</option><option value='l'>Large</option><option value='xl'>Extra large</option></select></label></p>" +
      "<p><label>Colours <select id='sTheme'><option value='std'>Black on white</option><option value='wob'>White on black</option><option value='yob'>Yellow on black</option></select></label></p>",
      [{ text: "Close", primary: true }]);
    [["#sSize", "size", "m"], ["#sTheme", "theme", "std"]].forEach(([sel, key, def]) => {
      const el = $(sel, box);
      el.value = state[key] || def;
      el.addEventListener("change", () => { state[key] = el.value; save(); applySettings(); });
    });
  }
  function help() {
    modal("<h2>Как это работает</h2><ul><li>Таймер идёт с нажатия <b>Start test</b>; обновление страницы и выход в меню его не останавливают. Когда время вышло, ответы блокируются.</li>" +
      "<li>Номера внизу — переход к вопросу; подчёркнутые отвечены. Галочка <b>Review</b> помечает вопрос кружком.</li>" +
      "<li>Выделите текст мышью, чтобы подсветить его (<b>Highlight</b>); щелчок по подсветке убирает её.</li>" +
      "<li>Перегородку между панелями можно двигать мышью или стрелками.</li>" +
      "<li>Черновик сохраняется только в этом браузере. Ключи и разбор открываются после отправки раздела.</li>" +
      "<li>Это тренировка: band не ставится. Любая оценка тьютора — <b>AI estimate, not an official result</b>.</li></ul>", [{ text: "OK", primary: true }]);
  }

  // ---------- меню ----------
  function home() {
    stopAll();
    cur = null;
    app.innerHTML = "";
    app.appendChild(topbar(null));
    const main = h("main", { class: "home" });
    main.appendChild(h("h1", {}, DATA.title));
    if (DATA.intro) main.appendChild(h("div", {}, DATA.intro));
    if (!SERVED) main.appendChild(h("div", { class: "warn" },
      "Страница открыта как файл: после отправки ответы нужно будет перенести в хранилище вручную (кнопки «Копировать» и «Скачать»). " +
      "Чтобы они записывались в таблицы сами, откройте экзамен через <b>«Открыть экзамен.cmd»</b> в корне хранилища."));
    DATA.sections.forEach(sec => {
      const st = secState(sec.id);
      const qs = allQuestions(sec);
      const status = st.submitted ? "<span class='badge done'>отправлено</span>" : st.deadline ? "<span class='badge'>начато</span>" : "<span class='badge'>не начато</span>";
      const info = h("div", {}, "<h2>" + sec.title + status + "</h2><div class='muted'>" + esc(sec.skill[0].toUpperCase() + sec.skill.slice(1)) +
        " · " + sec.minutes + " min" + (qs.length ? " · " + qs.reduce((a, q) => a + q.count, 0) + " questions" : "") + "</div>");
      const card = h("div", { class: "card" });
      card.append(info, h("button", { class: "primary", type: "button", on: { click: () => openSection(sec) } },
        st.submitted ? "Разбор" : st.deadline ? "Продолжить" : "Открыть"));
      main.appendChild(card);
    });
    app.appendChild(main);
  }

  function openSection(sec) {
    const st = secState(sec.id);
    if (st.deadline) { runSection(sec); return; }
    stopAll();
    app.innerHTML = "";
    app.appendChild(topbar(sec));
    const main = h("main", { class: "home" });
    main.appendChild(h("h1", {}, sec.title));
    main.appendChild(h("p", {}, "<b>Time allowed: " + sec.minutes + " minutes</b>"));
    if (sec.intro) main.appendChild(h("div", {}, sec.intro));
    if (sec.skill === "listening") main.appendChild(h("div", { class: "warn" },
      "Как на экзамене, запись звучит <b>один раз</b>, без паузы и перемотки. Сначала прочитайте вопросы, потом нажмите «Play». " +
      "Тренировочный режим (пауза и повтор) включается на панели плеера и отмечается в результате."));
    main.appendChild(h("button", {
      class: "primary", type: "button",
      on: { click: () => { st.started = Date.now(); st.deadline = st.started + sec.minutes * 60000; save(); runSection(sec); } }
    }, "Start test"));
    app.appendChild(main);
  }

  // ---------- экзамен ----------
  function runSection(sec) {
    stopAll();
    const st = secState(sec.id);
    app.innerHTML = "";
    const root = h("div", { class: "test" });
    cur = { sec, st, root, partIdx: 0, current: null };
    root.appendChild(topbar(sec));
    const banner = h("div", { class: "banner", id: "banner" });
    const stage = h("div", { class: "stage", id: "stage" });
    sec.parts.forEach((p, i) => stage.appendChild(buildPart(sec, p, i)));
    root.append(banner, stage, bottomBar(sec));
    app.appendChild(root);
    const first = allQuestions(sec)[0];
    cur.current = first ? first.n : null;
    showPart(0);
    if (st.submitted) { showReview(); return; }
    tick();
    ticker = setInterval(tick, 500);
  }

  function buildPart(sec, p, i) {
    const st = cur.st;
    const el = h("section", { class: "part", "data-part": String(i) });
    if (p.audio) el.appendChild(audioBar(p));
    const panels = h("div", { class: "panels" });
    let left = leftPane(sec, p);
    const right = h("div", { class: "pane " + (left ? "right" : "single") });
    if (sec.skill === "writing") {       // задание слева, редактор справа, как в компьютерном IELTS
      if (!left) left = h("div", { class: "pane left hl-zone" }, "<div class='writing-prompt'>" + (p.prompt || "") + "</div>");
      right.className = "pane right";
      right.appendChild(editor(p));
    } else {
      p.groups.forEach(g => right.appendChild(buildGroup(g)));
      if (p.extra.length) right.appendChild(extras(p));
    }
    if (left) panels.append(left, divider(), right); else panels.appendChild(right);
    if (st.submitted) $$("input,select,textarea", right).forEach(x => { x.disabled = true; });
    el.appendChild(panels);
    return el;
  }

  function leftPane(sec, p) {
    const prompt = sec.skill === "writing" && p.prompt ? "<div class='writing-prompt'>" + p.prompt + "</div>" : "";
    if (p.pdf) {
      const pane = h("div", { class: "pane left flush" });
      pane.appendChild(h("div", { class: "pdfbar" }, "Задание в вашей книге: " + esc(p.pdf.label) +
        " · <a href='" + esc(p.pdf.href) + "' target='_blank' rel='noopener'>открыть отдельно</a>" + prompt));
      pane.appendChild(h("iframe", { class: "pdf", "data-src": p.pdf.href, title: p.pdf.label }));  // src — при первом показе части
      return pane;
    }
    if (p.passage) {
      return h("div", { class: "pane left passage hl-zone" }, "<h2>" + p.passage.title + "</h2>" +
        p.passage.paragraphs.map(x => "<p>" + (x.label ? "<span class='plabel'>" + x.label + "</span>" : "") + x.html + "</p>").join("") +
        (p.passage.source ? "<p class='muted'>" + p.passage.source + "</p>" : "") + prompt);
    }
    if (p.video) {
      return h("div", { class: "pane left" }, (p.video.title ? "<h3>" + p.video.title + "</h3>" : "") +
        (p.video.embed ? "<div class='videobox'><iframe src='" + esc(p.video.embed) + "' allow='autoplay; fullscreen; encrypted-media' allowfullscreen title='video'></iframe></div>" : "") +
        (p.video.url ? "<p class='muted'>Плеер не загрузился? <a href='" + esc(p.video.url) + "' target='_blank' rel='noopener noreferrer'>Открыть видео на сайте</a></p>" : "") +
        prompt);
    }
    if (p.source) return sourcePane(p, prompt);
    return null;
  }

  // Чужую статью не копируем в файл: открываем оригинал, по желанию ученик вставляет текст себе (только в браузер).
  function sourcePane(p, prompt) {
    const st = cur.st;
    const pane = h("div", { class: "pane left" }, "<h2>" + p.source.title + "</h2><p class='muted'>" + p.source.publisher + "</p>" +
      "<div class='warn'>Статья защищена авторским правом, поэтому её текста в файле экзамена нет. Откройте оригинал в окне слева, " +
      "а это окно прижмите вправо (Win + →), чтобы получить две панели. Или вставьте текст ниже.</div>" + prompt);
    const url = p.source.url;
    if (url) {
      const row = h("p", {});
      row.appendChild(h("button", {
        class: "primary", type: "button",
        on: {
          click: () => {
            const w = window.open(url, "ieltsSource", "popup=yes,left=0,top=0,width=" + Math.round(screen.availWidth / 2) + ",height=" + screen.availHeight);
            if (w) w.opener = null;
          }
        }
      }, "Открыть статью в окне слева"));
      pane.append(row, h("p", { class: "muted" }, "<a href='" + esc(url) + "' target='_blank' rel='noopener noreferrer'>или в новой вкладке</a>"));
    }
    const paste = h("details", { class: "paste" }, "<summary>Читать здесь: вставить скопированный текст</summary>");
    const ta = h("textarea", { "aria-label": "Текст статьи" });
    const view = h("div", { class: "pasted passage hl-zone" });
    view.textContent = st.pasted[p.id] || "";
    paste.append(ta, h("button", { type: "button", on: { click: () => { st.pasted[p.id] = ta.value; view.textContent = ta.value; ta.value = ""; save(); } } }, "Показать"));
    if (st.pasted[p.id]) paste.open = true;
    pane.append(paste, view);
    return pane;
  }

  function divider() {
    const d = h("div", { class: "divider", role: "separator", tabindex: "0", "aria-label": "Resize panels" }, "⋮");
    const set = pct => { d.previousElementSibling.style.flexBasis = Math.max(25, Math.min(75, pct)) + "%"; };
    d.addEventListener("pointerdown", e => {
      e.preventDefault();
      d.setPointerCapture(e.pointerId);
      const box = d.parentElement.getBoundingClientRect();
      $$("iframe").forEach(f => { f.style.pointerEvents = "none"; });
      const move = ev => set((ev.clientX - box.left) / box.width * 100);
      const up = () => { d.removeEventListener("pointermove", move); $$("iframe").forEach(f => { f.style.pointerEvents = ""; }); };
      d.addEventListener("pointermove", move);
      d.addEventListener("pointerup", up, { once: true });
    });
    d.addEventListener("keydown", e => {
      const now = parseFloat(d.previousElementSibling.style.flexBasis) || 50;
      if (e.key === "ArrowLeft") set(now - 3);
      if (e.key === "ArrowRight") set(now + 3);
    });
    return d;
  }

  // ---------- плеер ----------
  function audioBar(p) {
    const st = cur.st, a = p.audio;
    const rec = st.audio[p.id] || (st.audio[p.id] = { ended: false, pos: 0 });
    const bar = h("div", { class: "audiobar" });
    const free = () => !!(st.practice || st.submitted);
    if (a.tts.length) { ttsBar(bar, p, rec, free); return bar; }
    const audio = h("audio", { preload: "metadata" });
    audio.volume = state.volume ?? 1;
    if (a.url) audio.src = a.url;
    const play = h("button", { class: "primary", type: "button" }, "▶ Play");
    const status = h("span", {}, "");
    const prog = h("div", { class: "progress" }, "<i></i>");
    const file = h("input", { type: "file", accept: "audio/*", "aria-label": "Файл аудио" });
    const fmt = s => Math.floor(s / 60) + ":" + String(Math.floor(s % 60)).padStart(2, "0");
    function refresh() {
      audio.controls = free();
      play.hidden = prog.hidden = free();
      play.disabled = rec.ended || !audio.getAttribute("src") || (!audio.paused && !audio.ended);
      if (free()) { status.textContent = ""; return; }
      status.textContent = rec.ended ? "Запись прозвучала." : !audio.getAttribute("src") ? "Выберите файл аудио." :
        !audio.paused ? "Идёт запись " + fmt(audio.currentTime) : rec.pos > 1 ? "Прервано на " + fmt(rec.pos) : "Запись прозвучит один раз.";
    }
    play.addEventListener("click", () => { if (rec.pos > 1) audio.currentTime = rec.pos; audio.play().catch(fail); });
    function fail() {
      status.innerHTML = "Аудио не загрузилось. " + (a.page ? "<a href='" + esc(a.page) + "' target='_blank' rel='noopener noreferrer'>Страница эпизода</a> или выберите файл." : "Выберите файл.");
      if (!file.isConnected) bar.appendChild(file);
    }
    audio.addEventListener("error", () => { if (audio.getAttribute("src")) fail(); });
    audio.addEventListener("play", refresh);
    audio.addEventListener("pause", refresh);
    audio.addEventListener("timeupdate", () => {
      if (free()) return;
      rec.pos = audio.currentTime;
      prog.firstChild.style.width = (audio.duration ? audio.currentTime / audio.duration * 100 : 0) + "%";
      status.textContent = "Идёт запись " + fmt(audio.currentTime) + (audio.duration ? " / " + fmt(audio.duration) : "");
      save();
    });
    audio.addEventListener("ended", () => { if (!free()) rec.ended = true; save(); refresh(); });
    file.addEventListener("change", () => { if (file.files[0]) { audio.src = URL.createObjectURL(file.files[0]); refresh(); } });
    bar.append(audio, play, prog, status);
    if (a.file || !a.url) bar.appendChild(file);
    if (!a.url && a.page) bar.appendChild(h("a", { href: a.page, target: "_blank", rel: "noopener noreferrer" }, "Страница эпизода (расшифровку не открывайте до отправки)"));
    if (!st.submitted) bar.appendChild(practiceToggle(refresh));
    bar.refresh = refresh;
    refresh();
    return bar;
  }
  function practiceToggle(done) {
    const st = cur.st;
    const lab = h("label", { class: "muted" }, "<input type='checkbox'> тренировочный режим (пауза, повтор)");
    const box = lab.firstChild;
    box.checked = !!st.practice;
    box.disabled = !!st.practice;
    box.addEventListener("change", () => { st.practice = true; save(); $$(".audiobar input[type=checkbox]").forEach(x => { x.checked = true; x.disabled = true; }); $$(".audiobar").forEach(b => b.refresh && b.refresh()); done(); });
    return lab;
  }
  // Сценарий, написанный тьютором, читает синтетический голос браузера (это не настоящая запись).
  function ttsBar(bar, p, rec, free) {
    const synth = window.speechSynthesis;
    const chunks = p.audio.tts.flatMap(t => (t.text.match(/[^.!?]+(?:[.!?]+["')\]]*|$)\s*/g) || [t.text])
      .map(s => ({ speaker: t.speaker, text: s.trim() })).filter(x => x.text));
    const play = h("button", { class: "primary", type: "button" }, "▶ Play");
    const stop = h("button", { type: "button" }, "■ Stop");
    const prog = h("div", { class: "progress" }, "<i></i>");
    const status = h("span", {}, "Синтетический голос браузера, не настоящая запись.");
    let playing = false, token = 0;
    function refresh() {
      play.disabled = !synth || playing || (rec.ended && !free());
      stop.hidden = !free();
      if (rec.ended && !free()) status.textContent = "Запись прозвучала.";
    }
    function speakFrom(i, mine) {
      if (mine !== token) return;
      if (i >= chunks.length) { playing = false; if (!free()) rec.ended = true; rec.pos = 0; save(); refresh(); return; }
      const voices = synth.getVoices().filter(v => /^en([-_]|$)/i.test(v.lang))
        .sort((x, y) => Number(/GB/i.test(y.lang)) - Number(/GB/i.test(x.lang)));
      if (!voices.length) { playing = false; status.textContent = "В браузере нет английского голоса. Откройте страницу в Edge или Chrome."; refresh(); return; }
      const speakers = [...new Set(chunks.map(c => c.speaker))];
      const k = speakers.indexOf(chunks[i].speaker);
      const u = new SpeechSynthesisUtterance(chunks[i].text);
      u.voice = voices[k % voices.length];
      u.lang = u.voice.lang;
      u.rate = 0.95;
      u.pitch = voices.length > k ? 1 : (k % 2 ? 0.8 : 1.2);
      u.volume = state.volume ?? 1;
      u.onend = () => {
        if (mine !== token) return;
        if (!free()) rec.pos = i + 1;
        save();
        prog.firstChild.style.width = ((i + 1) / chunks.length * 100) + "%";
        speakFrom(i + 1, mine);
      };
      u.onerror = () => { if (mine !== token) return; playing = false; status.textContent = "Не удалось воспроизвести голос."; refresh(); };
      cur.utterance = u;   // удерживаем ссылку, иначе Chrome может не вызвать onend
      synth.speak(u);
    }
    play.addEventListener("click", () => {
      synth.cancel();
      playing = true;
      status.textContent = "Идёт запись (синтетический голос)…";
      refresh();
      speakFrom(free() ? 0 : Math.floor(rec.pos), ++token);
    });
    stop.addEventListener("click", () => { token++; synth.cancel(); playing = false; refresh(); });
    if (!synth) status.textContent = "Этот браузер не умеет озвучивать текст. Откройте страницу в Edge или Chrome.";
    bar.append(play, stop, prog, status);
    if (!cur.st.submitted) bar.appendChild(practiceToggle(refresh));
    bar.refresh = refresh;
    refresh();
  }

  // ---------- вопросы ----------
  function setAnswer(n, field, value) {
    const a = cur.st.answers[n] || (cur.st.answers[n] = { value: "" });
    a[field] = value;
    save();
    paintNav();
  }
  function buildGroup(g) {
    const el = h("div", { class: "group hl-zone" }, (g.title ? "<h3>" + g.title + "</h3>" : "") + g.instructions);
    if (g.options.length) el.appendChild(h("div", { class: "box" }, (g.options_title ? "<div class='boxtitle'>" + g.options_title + "</div>" : "") +
      g.options.map(o => "<div><span class='optkey'>" + esc(o.key) + "</span> " + o.html + "</div>").join("")));
    const holder = g.box_title ? el.appendChild(h("div", { class: "box" }, "<div class='boxtitle'>" + g.box_title + "</div>")) : el;
    g.questions.forEach(q => holder.appendChild(buildQuestion(q, g)));
    return el;
  }
  function textInput(q, cls) {
    const i = h("input", { type: "text", class: cls, autocomplete: "off", autocapitalize: "off", spellcheck: "false", "aria-label": "Question " + q.n });
    i.value = (cur.st.answers[q.n] || {}).value || "";
    i.addEventListener("input", () => setAnswer(q.n, "value", i.value));
    return i;
  }
  function buildQuestion(q, g) {
    const el = h("div", { class: "q", "data-q": String(q.n) });
    el.addEventListener("focusin", () => setCurrent(q.n, false));
    el.addEventListener("click", () => setCurrent(q.n, false));
    const num = "<span class='qnum'>" + label(q) + "</span>";
    const saved = (cur.st.answers[q.n] || {}).value || "";
    if (q.type === "gap" || q.type === "short") {
      el.innerHTML = num + "<span>" + q.html.replace(/_{3,}/, "<span data-slot></span>") + "</span>";
      const input = textInput(q, "blank");
      const slot = $("[data-slot]", el);
      if (slot) slot.replaceWith(input); else el.append(" ", input);
    } else if (q.type === "sheet") {
      el.classList.add("sheet");
      el.innerHTML = num;
      const a = cur.st.answers[q.n] || {};
      const conf = h("select", { "aria-label": "Уверенность " + q.n }, "<option value=''>уверенность</option><option>✓</option><option>?</option><option>г</option>");
      conf.value = a.confidence || "";
      conf.addEventListener("change", () => setAnswer(q.n, "confidence", conf.value));
      const note = h("input", { type: "text", class: "note", placeholder: "что помешало", "aria-label": "Заметка " + q.n });
      note.value = a.note || "";
      note.addEventListener("input", () => setAnswer(q.n, "note", note.value));
      el.append(textInput(q, "ans"), conf, note);
    } else if (q.type === "match") {
      el.innerHTML = num + "<span>" + q.html + "</span> ";
      const opts = g.options.length ? g.options : q.options;
      const sel = h("select", { "aria-label": "Question " + q.n }, "<option value=''></option>" + opts.map(o => "<option value='" + esc(o.key) + "'>" + esc(o.key) + "</option>").join(""));
      sel.value = saved;
      sel.addEventListener("change", () => setAnswer(q.n, "value", sel.value));
      el.appendChild(sel);
    } else {
      el.innerHTML = num + "<span>" + q.html + "</span>";
      const box = h("div", { class: "opts" });
      const multi = q.type === "multi";
      const chosen = multi ? letters(saved) : [saved];
      q.options.forEach(o => {
        const lab = h("label", {});
        const input = h("input", { type: multi ? "checkbox" : "radio", name: cur.sec.id + "-q" + q.n, value: o.key });
        input.checked = chosen.includes(o.key);
        input.addEventListener("change", () => {
          if (!multi) { setAnswer(q.n, "value", o.key); return; }
          const on = $$("input:checked", box);
          if (on.length > q.count) { input.checked = false; return; }
          setAnswer(q.n, "value", on.map(x => x.value).join(", "));
        });
        const keyShown = q.type === "mc" || multi ? "<span class='optkey'>" + esc(o.key) + "</span>" : "";
        lab.append(input);
        lab.insertAdjacentHTML("beforeend", keyShown + "<span>" + o.html + "</span>");
        box.appendChild(lab);
      });
      el.appendChild(box);
    }
    return el;
  }

  function extras(p) {
    const el = h("div", { class: "extra" });
    p.extra.forEach(x => {
      const lab = h("label", {}, x.label + "<br>");
      const i = h("input", { type: "text", placeholder: x.placeholder });
      i.value = cur.st.extra[x.id] || "";
      i.addEventListener("input", () => { cur.st.extra[x.id] = i.value; save(); });
      lab.appendChild(i);
      el.appendChild(lab);
    });
    return el;
  }

  function editor(p) {
    const el = h("div", { class: "editor" });
    const ta = h("textarea", { spellcheck: "false", autocomplete: "off", autocorrect: "off", autocapitalize: "off", "data-gramm": "false", "aria-label": "Your answer", placeholder: "Type your answer here" });
    ta.value = cur.st.texts[p.id] || "";
    const wc = h("div", { class: "wc" });
    const paint = () => {
      const n = words(ta.value);
      const off = (p.min_words && n < p.min_words) || (p.max_words && n > p.max_words);
      const goal = p.min_words && p.max_words ? p.min_words + "–" + p.max_words : p.min_words ? "at least " + p.min_words : p.max_words ? "up to " + p.max_words : "";
      wc.innerHTML = "<span>Word count: " + n + "</span>" + (goal ? "<span class='" + (off ? "off" : "") + "'>target: " + goal + " words</span>" : "");
    };
    ta.addEventListener("input", () => { cur.st.texts[p.id] = ta.value; save(); paint(); paintNav(); });
    paint();
    el.append(ta, wc);
    if (p.extra.length) el.appendChild(extras(p));
    return el;
  }

  // ---------- навигация ----------
  function bottomBar(sec) {
    const bar = h("footer", { class: "bottom" });
    const rev = h("label", { class: "reviewbox" }, "<input type='checkbox' id='flag'> Review");
    rev.firstChild.addEventListener("change", e => {
      if (cur.current == null) return;
      cur.st.flags[cur.current] = e.target.checked;
      save();
      paintNav();
    });
    const nav = h("nav", { class: "nav", id: "nav", "aria-label": "Questions" });
    const arrows = h("div", { class: "arrows" });
    arrows.append(h("button", { type: "button", "aria-label": "Previous", on: { click: () => step(-1) } }, "←"),
      h("button", { type: "button", "aria-label": "Next", on: { click: () => step(1) } }, "→"));
    if (!allQuestions(sec).length) rev.hidden = true;
    arrows.appendChild(cur.st.submitted
      ? h("button", { class: "primary", type: "button", on: { click: showReview } }, "Разбор")
      : h("button", { class: "primary", type: "button", id: "finish", on: { click: confirmSubmit } }, "✓ Submit"));
    bar.append(rev, nav, arrows);
    return bar;
  }
  function paintNav() {
    const nav = cur && $("#nav", cur.root);
    if (!nav) return;
    nav.innerHTML = "";
    cur.sec.parts.forEach((p, i) => {
      const box = h("div", { class: "navpart" + (i === cur.partIdx ? " on" : "") });
      const qs = p.groups.flatMap(g => g.questions);
      const done = qs.filter(q => val(cur.st, q.n)).length;
      const count = qs.length ? (i === cur.partIdx ? "" : " " + done + " of " + qs.length) : " · " + words(cur.st.texts[p.id] || "") + " words";
      box.appendChild(h("button", { type: "button", class: "pname", on: { click: () => { showPart(i); if (qs[0]) setCurrent(qs[0].n, true); } } }, esc(p.title + count)));
      if (i === cur.partIdx) qs.forEach(q => {
        let cls = "navq";
        if (val(cur.st, q.n)) cls += " answered";
        if (q.n === cur.current) cls += " current";
        if (cur.st.flags[q.n]) cls += " flag";
        const m = cur.st.submitted ? mark(q, cur.st) : null;
        if (m !== null) cls += m === q.count ? " ok" : " no";
        box.appendChild(h("button", { type: "button", class: cls, on: { click: () => setCurrent(q.n, true) } }, label(q)));
      });
      nav.appendChild(box);
    });
    const flag = $("#flag", cur.root);
    if (flag) flag.checked = !!cur.st.flags[cur.current];
  }
  function showPart(i) {
    cur.partIdx = i;
    const old = $(".analysis-wrap", cur.root);
    if (old) old.remove();
    $("#stage", cur.root).hidden = false;
    $$(".part", cur.root).forEach(x => x.classList.toggle("on", Number(x.dataset.part) === i));
    $$(".part.on iframe.pdf:not([src])", cur.root).forEach(f => { f.src = f.dataset.src; });
    const p = cur.sec.parts[i], qs = p.groups.flatMap(g => g.questions);
    const range = qs.length ? (qs[0].label || qs[0].n) + "–" + (qs[qs.length - 1].label || qs[qs.length - 1].n + qs[qs.length - 1].count - 1) : "";
    const verb = {
      listening: "Listen and answer questions " + range + ".", reading: "Read the text and answer questions " + range + ".",
      writing: "You should spend about " + cur.sec.minutes + " minutes on this " + (cur.sec.parts.length > 1 ? "section." : "task.")
    }[cur.sec.skill];
    const banner = $("#banner", cur.root);
    banner.hidden = false;
    banner.innerHTML = "<strong>" + esc(p.title) + "</strong>" + (p.banner || verb);
    paintNav();
  }
  function setCurrent(n, jump) {
    const idx = cur.sec.parts.findIndex(p => p.groups.some(g => g.questions.some(q => q.n === n)));
    if (idx < 0) return;
    if (jump && (idx !== cur.partIdx || $("#stage", cur.root).hidden)) showPart(idx);
    const changed = cur.current !== n;
    cur.current = n;
    $$(".q", cur.root).forEach(x => x.classList.toggle("current", Number(x.dataset.q) === n));
    if (jump) {
      const el = $(".part[data-part='" + idx + "'] .q[data-q='" + n + "']", cur.root);
      if (el) {
        el.scrollIntoView({ block: "center" });
        const input = $("input:not([type=radio]):not([type=checkbox]),select", el);
        if (input && !input.disabled) input.focus({ preventScroll: true });
      }
    }
    if (changed || jump) paintNav();
  }
  function step(d) {
    const list = allQuestions(cur.sec).map(q => q.n);
    if (!list.length) { showPart(Math.max(0, Math.min(cur.sec.parts.length - 1, cur.partIdx + d))); return; }
    const i = Math.max(0, Math.min(list.length - 1, list.indexOf(cur.current) + d));
    setCurrent(list[i], true);
  }

  // ---------- таймер и отправка ----------
  function tick() {
    if (!cur || cur.st.submitted) return;
    const el = $("#timer", cur.root);
    const left = Math.max(0, cur.st.deadline - Date.now());
    el.classList.toggle("low", left <= 5 * 60000);
    el.textContent = left > 5 * 60000 ? "🕑 " + Math.ceil(left / 60000) + " minutes left"
      : "🕑 " + Math.floor(left / 60000) + ":" + String(Math.floor(left / 1000) % 60).padStart(2, "0") + " left";
    if (!left) timeUp();
  }
  function timeUp() {
    if (!cur || cur.st.submitted) return;
    clearInterval(ticker);
    cur.st.timeUp = true;
    save();
    $$("#stage input:not([type=file]), #stage select, #stage textarea", cur.root).forEach(x => { x.disabled = true; });
    if (hasAnswers()) {
      modal("<h2>Time is up</h2><p>Время вышло, ответы заблокированы. Отправьте раздел.</p>", [{ text: "Submit", primary: true, run: submit }]);
    } else {
      modal("<h2>Time is up</h2><p>Время вышло, а ответов нет. Раздел не засчитывается.</p>", [{ text: "Начать заново", primary: true, run: reset }, { text: "В меню", run: home }]);
    }
  }
  function reset() {
    const sec = cur.sec;
    delete state.sec[sec.id];
    save();
    openSection(sec);
  }
  function hasAnswers() {
    return allQuestions(cur.sec).some(q => val(cur.st, q.n)) || Object.values(cur.st.texts).some(t => t.trim());
  }
  function confirmSubmit() {
    if (!hasAnswers()) { modal("<p>Нет ни одного ответа, отправлять нечего.</p>", [{ text: "OK", primary: true }]); return; }
    const empty = allQuestions(cur.sec).filter(q => !val(cur.st, q.n)).map(label);
    const short = cur.sec.skill !== "writing" ? [] : cur.sec.parts
      .filter(p => p.min_words && words(cur.st.texts[p.id] || "") < p.min_words)
      .map(p => p.title + ": " + words(cur.st.texts[p.id] || "") + " из " + p.min_words);
    modal("<h2>Submit this section?</h2><p>После отправки ответы изменить нельзя, откроются ключи и разбор.</p>" +
      (empty.length ? "<div class='warn'>Без ответа: " + empty.join(", ") + "</div>" : "") +
      (short.length ? "<div class='warn'>Меньше минимума слов: " + esc(short.join("; ")) + "</div>" : ""),
      [{ text: "Вернуться" }, { text: "Submit", primary: true, run: submit }]);
  }
  function buildResult() {
    const sec = cur.sec, st = cur.st, qs = allQuestions(sec);
    const spent = Math.max(1, Math.round((Math.min(Date.now(), st.deadline) - st.started) / 60000));
    const keyed = qs.length && qs.every(q => q.answer);
    const score = keyed ? { correct: qs.reduce((a, q) => a + mark(q, st), 0), total: qs.reduce((a, q) => a + q.count, 0) } : null;
    const texts = sec.skill === "writing" ? sec.parts.map(p => ({ part: p.id, title: p.title, text: st.texts[p.id] || "", words: words(st.texts[p.id] || "") })) : [];
    const answers = {};
    qs.forEach(q => { if (st.answers[q.n]) answers[q.n] = st.answers[q.n]; });
    const body = texts.length ? texts.map(t => t.text.replace(/\s+/g, " ").trim()).filter(Boolean).join(" // ")
      : qs.map(q => label(q) + " " + (val(st, q.n) || "—")).join("; ");
    const tail = [score ? "авто " + score.correct + "/" + score.total : "", texts.length ? texts.reduce((a, t) => a + t.words, 0) + " слов" : "",
      spent + " мин", st.timeUp ? "время вышло" : "", st.practice ? "тренировочный режим аудио" : ""].filter(Boolean).join(", ");
    return {
      exam_id: DATA.id, section_id: sec.id, item: sec.item, date: DATA.date, answers, texts, extra: st.extra, score,
      minutes_spent: spent, time_up: !!st.timeUp, practice_audio: !!st.practice,
      submitted_at: new Date().toISOString(), cell: (body + " [" + tail + "]").replace(/\|/g, "/").replace(/\s+/g, " ")
    };
  }
  function submit() {
    const st = cur.st;
    st.result = buildResult();
    st.submitted = st.result.submitted_at;
    st.save = null;
    save();
    runSection(cur.sec);
    send();
  }
  async function send() {
    if (!SERVED) return;
    const sec = cur.sec, st = cur.st;
    st.save = { pending: true };
    paintSave();
    try {
      const r = await fetch("/api/submit", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(st.result) });
      const j = await r.json();
      st.save = r.ok && j.ok ? j : { error: j.error || ("HTTP " + r.status) };
    } catch (e) {
      st.save = { error: "сервер не отвечает (запустите «Открыть экзамен.cmd»)" };
    }
    save();
    if (cur && cur.sec === sec) paintSave();
  }
  async function copy(text, area) {
    area.focus();
    area.select();
    try { await navigator.clipboard.writeText(text); return true; } catch (e) { /* запасной путь ниже */ }
    try { return document.execCommand("copy"); } catch (e) { return false; }
  }
  function download(res) {
    const url = URL.createObjectURL(new Blob([JSON.stringify(res, null, 1)], { type: "application/json" }));
    const a = h("a", { href: url, download: "ielts-result " + DATA.id + " " + res.section_id + ".json" });
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
  function paintSave() {
    const box = cur && $("#savebox", cur.root);
    if (!box) return;
    const st = cur.st, res = st.result;
    let s = st.save;
    if (s && s.pending && !SERVED) s = null;
    const table = res.item === "shadowing" ? "Обучение/Shadowing/Тезисы.md" : res.item ? "Обучение/Ответы.md" : "";
    let status;
    if (s && s.pending) status = "Сохраняю…";
    else if (s && s.ok) {
      status = "✅ Сохранено в <code>" + esc(s.file) + "</code>." +
        (s.table === "written" ? " Ответ записан в таблицу <code>" + esc(s.table_file) + "</code>." :
          s.table === "kept" ? " Ячейка таблицы уже была заполнена, поэтому её не изменил." :
            s.table === "no-row" || s.table === "no-table" ? " Строки за эту дату в таблице нет: перенесите ответ вручную." : "");
    } else if (s && s.error) status = "⚠️ Не сохранено: " + esc(s.error);
    else status = "Ответы пока есть <b>только в этом браузере</b>. " + (table
      ? "Скопируйте строку и вставьте в ячейку этого дня в <code>" + table + "</code>, или скачайте файл и положите его в папку <code>Результаты/inbox/</code> рядом с экзаменом."
      : "Скачайте файл и положите его в папку <code>Результаты/inbox/</code> рядом с экзаменом.");
    box.innerHTML = "<p>" + status + "</p>";
    const area = h("textarea", { readonly: true, "aria-label": "Строка ответа" });
    area.value = res.cell;
    const actions = h("div", { class: "actions" });
    const copyBtn = h("button", { type: "button" }, "Копировать строку");
    copyBtn.addEventListener("click", async () => { copyBtn.textContent = await copy(res.cell, area) ? "Скопировано" : "Выделено, нажмите Ctrl+C"; });
    actions.append(copyBtn, h("button", { type: "button", on: { click: () => download(res) } }, "Скачать файл результата"));
    if (SERVED && !(s && (s.ok || s.pending))) actions.appendChild(h("button", { type: "button", class: "primary", on: { click: send } }, "Сохранить в хранилище"));
    box.append(area, actions);
  }

  // ---------- разбор ----------
  function paintVerdicts() {
    allQuestions(cur.sec).forEach(q => {
      const el = $(".q[data-q='" + q.n + "']", cur.root);
      const m = mark(q, cur.st);
      if (!el || m === null || $(".verdict", el)) return;
      const ok = m === q.count;
      el.classList.add(ok ? "right-answer" : "wrong-answer");
      const key = q.type === "multi" ? q.answer.join(", ") : q.answer.join(" / ");
      el.appendChild(h("div", { class: "verdict " + (ok ? "ok" : "no") },
        (ok ? "✓ Correct" : "✗ Correct answer: <b>" + esc(key) + "</b>") + (q.explain ? " · " + q.explain : "")));
    });
  }
  function showReview() {
    paintVerdicts();
    paintNav();
    $("#timer", cur.root).textContent = "Раздел отправлен";
    const old = $(".analysis-wrap", cur.root);
    if (old) old.remove();
    const res = cur.st.result, sec = cur.sec;
    $("#stage", cur.root).hidden = true;
    $("#banner", cur.root).hidden = true;
    // общий разбор может раскрывать ответы других разделов — показываем его, только когда отправлены все
    const allDone = DATA.sections.every(s => state.sec[s.id] && state.sec[s.id].submitted);
    const wrap = h("div", { class: "stage analysis-wrap pane" });
    const inner = h("div", { class: "analysis" }, "<h1>Разбор: " + sec.title + "</h1>" +
      (res.score ? "<p><b>Верно: " + res.score.correct + " из " + res.score.total + "</b> <span class='muted'>(автопроверка по ключу, тренировка; band не ставится. Спорный ответ, например синоним, проверит тьютор.)</span></p>"
        : "<p class='muted'>Автопроверки нет: работу проверяет тьютор по просьбе. Любая оценка — AI estimate, not an official result.</p>") +
      "<div class='savebox' id='savebox'></div>" +
      (sec.checklist.length ? "<h2>Чек-лист</h2><ul>" + sec.checklist.map(c => "<li>" + c + "</li>").join("") + "</ul>" : "") +
      sec.review + (DATA.review ? (allDone ? DATA.review : "<p class='muted'>Общий разбор дня откроется после отправки всех разделов.</p>") : ""));
    const row = h("p", {});
    row.append(
      h("button", { type: "button", on: { click: () => showPart(0) } }, "Посмотреть свои ответы"), " ",
      h("button", { type: "button", on: { click: () => modal("<p>Стереть черновик этого раздела в браузере и пройти заново? Уже записанное в таблицу не изменится.</p>", [{ text: "Отмена", primary: true }, { text: "Стереть", run: reset }]) } }, "Пройти заново"));
    inner.appendChild(row);
    wrap.appendChild(inner);
    cur.root.insertBefore(wrap, $(".bottom", cur.root));
    $$(".audiobar", cur.root).forEach(b => b.refresh && b.refresh());
    paintSave();
  }

  function stopAll() {
    clearInterval(ticker);
    $$("audio").forEach(a => a.pause());
    if (cur) cur.utterance = null;
    if (window.speechSynthesis) window.speechSynthesis.cancel();
    $$(".hlmenu, .modal").forEach(x => x.remove());
  }

  // ---------- подсветка ----------
  document.addEventListener("mouseup", e => {
    if (e.target.closest(".hlmenu")) return;
    $$(".hlmenu").forEach(x => x.remove());
    if (e.target.closest("input,textarea,select,button")) return;
    const place = btn => { btn.style.left = Math.min(e.clientX, innerWidth - 150) + "px"; btn.style.top = Math.max(4, e.clientY - 44) + "px"; document.body.appendChild(btn); };
    const sel = window.getSelection();
    if (!sel || sel.isCollapsed) {
      const m = e.target.closest("mark");
      if (m) place(h("button", { class: "hlmenu", type: "button", on: { click: ev => { m.replaceWith(...m.childNodes); ev.currentTarget.remove(); } } }, "Clear highlight"));
      return;
    }
    const range = sel.getRangeAt(0);
    const node = range.commonAncestorContainer;
    const zone = (node.nodeType === 1 ? node : node.parentElement).closest(".hl-zone");
    if (!zone) return;
    place(h("button", {
      class: "hlmenu", type: "button",
      on: { click: ev => { highlight(zone, range); sel.removeAllRanges(); ev.currentTarget.remove(); } }
    }, "Highlight"));
  });
  function highlight(zone, range) {
    const walker = document.createTreeWalker(zone, NodeFilter.SHOW_TEXT);
    const nodes = [];
    while (walker.nextNode()) if (range.intersectsNode(walker.currentNode)) nodes.push(walker.currentNode);
    const bounds = { sc: range.startContainer, so: range.startOffset, ec: range.endContainer, eo: range.endOffset };
    nodes.forEach(n => {
      const from = n === bounds.sc ? bounds.so : 0;
      const to = n === bounds.ec ? bounds.eo : n.length;
      if (to <= from || !n.data.slice(from, to).trim() || n.parentElement.closest("mark,button,select")) return;
      const r = document.createRange();
      r.setStart(n, from);
      r.setEnd(n, to);
      r.surroundContents(document.createElement("mark"));
    });
  }

  applySettings();
  home();
})();
