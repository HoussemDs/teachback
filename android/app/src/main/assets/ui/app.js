// TeachBack phone screen. Talks to Kotlin through window.Android; Kotlin answers through window.TB.
"use strict";

const A = window.Android || devBridge();
const $ = (s, el = document) => el.querySelector(s);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

const S = {
  lang: A.get("lang") || "",
  size: +(A.get("size") || 0),
  result: parse(A.get("result")),
  done: new Set(parse(A.get("done")) || []),
  useModel: A.get("useModel") !== "0",  // the AI is on by default once it is on the phone
  page: "start",
  pending: new Set(),  // section keys the Helper is still rewriting
  quiz: null,
  speaking: null,
  modelState: A.modelState(),  // none | downloading | ready
  dl: null,
  typing: false,
};

function parse(x) { try { return x ? JSON.parse(x) : null; } catch (e) { return null; } }
function t(k, vars) {
  let s = (I18N[S.lang] || I18N.en)[k] ?? I18N.en[k] ?? k;
  for (const [a, b] of Object.entries(vars || {})) s = s.replace("{" + a + "}", b);
  return s;
}
function save() {
  A.put("done", JSON.stringify([...S.done]));
}
function toast(msg, ms = 8000) {
  const el = $("#toast"); el.textContent = msg; el.hidden = false;
  clearTimeout(toast.t); toast.t = setTimeout(() => (el.hidden = true), ms);
}
// The plan text is in the patient's language only when the Helper wrote it.
function planLang() {
  const r = S.result;
  return r && r.lang !== "en" && r.engine && !/rules only/.test(r.engine) ? r.lang : "en";
}

// ------------------------------------------------------------------ speech
function speak(text, btn, lang) {
  if (S.speaking === btn && btn) { stopSpeaking(); return; }
  stopSpeaking();
  S.speaking = btn || true;
  if (btn) { btn.setAttribute("aria-pressed", "true"); btn.querySelector(".lbl") && (btn.querySelector(".lbl").textContent = t("stop")); }
  const tag = I18N[lang || S.lang]?.tts || "en-US";
  A.speak(speechText(text, tag), tag);
}
function stopSpeaking() {
  A.stopSpeaking();
  document.querySelectorAll('[aria-pressed="true"].speak').forEach((b) => {
    b.setAttribute("aria-pressed", "false"); const l = b.querySelector(".lbl"); if (l) l.textContent = t("listen");
  });
  S.speaking = null;
}
function speakBtn(id) {
  return `<button class="speak" data-speak="${id}" aria-pressed="false"><span aria-hidden="true">&#128266;</span><span class="lbl">${t("listen")}</span></button>`;
}
const SPEECH = {};  // id -> [text, lang]

// ------------------------------------------------------------------ navigation
function go(page, push = true) {
  stopSpeaking();
  S.page = page;
  if (push) history.pushState({ page }, "", "#" + page);
  render();
  window.scrollTo(0, 0);
  $("#main").focus({ preventScroll: true });
}
window.addEventListener("popstate", (e) => {
  if (!$("#sheet").hidden) { closeSheet(); return; }
  S.page = (e.state && e.state.page) || (S.result ? "plan" : "start");
  render();
});
// Kotlin calls this on the phone's Back button. Returns true if handled.
function back() {
  if (!$("#sheet").hidden) { closeSheet(); return true; }
  if (S.typing) { S.typing = false; render(); return true; }
  if (S.page !== "plan" && S.page !== "start" && S.result) { go("plan"); return true; }
  return false;
}

function render() {
  document.documentElement.lang = S.lang || "en";
  document.body.className = ["", "big", "bigger"][S.size] || "";
  document.querySelectorAll("[data-i]").forEach((el) => (el.textContent = t(el.dataset.i)));
  const nav = $("#nav");
  nav.hidden = false;
  nav.querySelectorAll("button").forEach((b) => b.setAttribute("aria-current", b.dataset.go === S.page ? "page" : "false"));
  for (const k in SPEECH) delete SPEECH[k];
  // Plan, Today and Check need a letter first; without one they show the start screen.
  const needsLetter = ["plan", "today", "quiz"].includes(S.page) && !S.result;
  const view = needsLetter ? viewStart : ({ start: viewStart, plan: viewPlan, today: viewToday, quiz: viewQuiz, more: viewMore }[S.page] || viewStart);
  $("#main").innerHTML = view();
  if (!S.lang) openLang();
}

// ------------------------------------------------------------------ start
function viewStart() {
  if (S.busy) {
    return `<div class="card center"><div class="spin" style="margin:20px auto;width:56px;height:56px;border-width:7px"></div>
      <h1>${esc(S.busy)}</h1></div>`;
  }
  if (S.typing) {
    return `<h1>${t("letter_box")}</h1>
      <textarea id="letter" aria-label="${t("letter_box")}">${esc(S.draft || "")}</textarea>
      ${S.photoNote ? `<p class="note">${esc(S.photoNote)}</p>` : ""}
      <button class="btn primary huge" id="makePlan">${t("make_plan")}</button>`;
  }
  return `${aiCard()}<h1>${t("start_title")}</h1>
    <p>${t("start_sub")}</p>
    <button class="btn primary huge" id="takePhoto"><span class="ico" aria-hidden="true">&#128247;</span>${t("take_photo")}</button>
    <button class="btn" id="pickPhoto"><span class="ico" aria-hidden="true">&#128444;</span>${t("pick_photo")}</button>
    <button class="btn" id="typeIt"><span class="ico" aria-hidden="true">&#9000;</span>${t("type_instead")}</button>
    <button class="btn" id="example"><span class="ico" aria-hidden="true">&#128196;</span>${t("try_example")}</button>
    <p class="muted small">${t("demo")}</p>
    <p class="muted small">${t("disclaimer")}</p>`;
}

function makePlan(text) {
  text = (text || "").trim();
  if (!text) return;
  S.draft = text; S.typing = false;
  S.busy = t("working"); go("start");
  S.wantModel = S.useModel && S.modelState === "ready";
  A.analyze(text, false, S.lang || "en");
}

// ------------------------------------------------------------------ plan
function viewPlan() {
  const r = S.result;
  if (!r) return viewStart();
  let h = "";
  const madeByAI = r.engine && !/rules only/.test(r.engine);
  if (S.pending.size) {
    h += `<p class="note"><span class="spin" aria-hidden="true" style="display:inline-block;vertical-align:middle"></span> ${t("ai_working", { n: S.pending.size })}</p>`;
  } else if (madeByAI && r.metrics) {
    const m = r.metrics;
    const ok = m.model_sentences_accepted || 0;
    if (ok > 0) {
      h += `<p class="note" style="background:var(--green-bg);border-color:var(--green)">&#129302; ${t("ai_done", { n: ok, s: Math.round(m.model_seconds || 0), b: m.phone_backend || "" })}</p>`;
    } else {
      const why = (m.model_errors && m.model_errors[0]) || (m.model_unreadable_answers ? t("ai_unreadable") : t("ai_rejected"));
      h += `<section class="card red"><h2>${t("ai_failed")}</h2><p>${esc(why)}</p>
        ${m.model_last_answer ? `<span class="src" style="display:block">${esc(m.model_last_answer)}</span>` : ""}
        <button class="btn" data-go="more">&#129514; ${t("ai_test")}</button></section>`;
    }
  }
  if (!madeByAI && !S.pending.size) {
    if (S.modelState === "ready") h += `<button class="btn primary" id="aiRerun">&#129302; ${t("ai_rerun")}</button>`;
    else h += `<p class="note">${S.lang !== "en" ? t("english_only") : t("ai_offer")}</p><button class="btn" data-go="more">&#129302; ${t("helper_get")}</button>`;
  }

  // 1. Emergency first.
  const em = r.warnings.filter((w) => w.level === "emergency");
  const doc = r.warnings.filter((w) => w.level !== "emergency");
  if (em.length) {
    SPEECH.em = [t("call911_if") + " " + em.map((w) => w.text).join(". ") + ".", planLang()];
    h += `<section class="card red"><div class="card-head"><h2>${t("call911_if")}</h2>${speakBtn("em")}</div>
      <ul>${em.map((w) => `<li>${esc(w.text)}</li>`).join("")}</ul>
      <button class="btn danger" data-dial="911">&#128222; ${t("call911")}</button></section>`;
  }
  if (doc.length) {
    SPEECH.doc = [t("calldoc_if") + " " + doc.map((w) => w.text).join(". ") + ".", planLang()];
    h += `<section class="card amber"><div class="card-head"><h2>${t("calldoc_if")}</h2>${speakBtn("doc")}</div>
      <ul>${doc.map((w) => `<li>${esc(w.text)}</li>`).join("")}</ul></section>`;
  }

  // 2. Medicines, then the other plain-language sections. Warning signs are shown above, so the
  // "help" section is not repeated.
  h += medsCard();
  for (const s of r.sections) if (s.key !== "help" && s.key !== "meds") h += sectionCard(s);
  h += `<p class="muted small">${t("disclaimer")}</p>`;
  return h;
}

const ST_ORDER = { stopped: 0, new: 1, changed: 2, continue: 3 };
const ST_ICON = { new: "&#10010;", changed: "&#8635;", stopped: "&#10006;", continue: "&#10004;" };

function srcHtml(nos) {
  const r = S.result;
  return nos.map((n) => r.letter[n - 1]).filter(Boolean)
    .map((l) => `<span class="src">${t("line")} ${l.no}: ${esc(l.text)}</span>`).join("");
}
function sentHtml(x) { return `<div class="sent"><p>${esc(x.text)}</p>${srcHtml(x.lines)}</div>`; }
function srcToggle(key) {
  return `<button class="link" data-srcs="${key}" aria-expanded="false">${t("show_line")}</button>`;
}

// Each medicine with a word label for its change (not only a colour), and under it the plain
// sentences that cite its lines. Sentences that belong to no single medicine come last.
function medsCard() {
  const r = S.result;
  if (!r.meds.length) return "";
  const sec = r.sections.find((x) => x.key === "meds") || { sentences: [] };
  const used = new Set();
  const meds = [...r.meds].sort((a, b) => (ST_ORDER[a.status] ?? 4) - (ST_ORDER[b.status] ?? 4));
  const say = [];
  const body = meds.map((m) => {
    const st = m.status in ST_ORDER ? m.status : "continue";
    const mine = sec.sentences.filter((x, i) => !used.has(i) && x.lines.some((n) => m.lines.includes(n)) && used.add(i));
    const how = [m.dose, m.route, m.frequency, m.duration].filter(Boolean).join(", ");
    say.push(`${t("st_" + st)}: ${m.name}. ` + (mine.length ? mine.map((x) => x.text).join(" ") : how));
    return `<div class="med ${st}"><span class="badge ${st}"><span aria-hidden="true">${ST_ICON[st]}</span>${t("st_" + st)}</span>
      <div class="name">${esc(m.name)}</div>
      ${mine.length ? mine.map(sentHtml).join("") : `<p class="how">${esc(how)}</p>${srcHtml(m.lines)}`}
      ${m.old_dose && !mine.length ? `<p class="how">${t("was")} ${esc(m.old_dose)}</p>` : ""}</div>`;
  }).join("");
  const rest = sec.sentences.filter((x, i) => !used.has(i));
  if (rest.length) say.push(rest.map((x) => x.text).join(" "));
  SPEECH.meds = [say.join(" "), planLang()];
  return `<section class="card" id="sec-meds"><div class="card-head"><h2>${t("meds")}</h2>${speakBtn("meds")}</div>
    ${S.pending.has("meds") ? `<p class="pending"><span class="spin" aria-hidden="true"></span>${t("simpler")}</p>` : ""}
    ${body}${rest.length ? `<div class="med">${rest.map(sentHtml).join("")}</div>` : ""}
    ${srcToggle("meds")}</section>`;
}

function sectionCard(s) {
  if (s.key === "meds") return medsCard();
  if (s.key === "help") return "";
  const title = t("sec_" + s.key) || s.title;
  SPEECH["s_" + s.key] = [title + ". " + s.sentences.map((x) => x.text).join(" "), planLang()];
  return `<section class="card" id="sec-${s.key}">
    <div class="card-head"><h2>${esc(title)}</h2>${speakBtn("s_" + s.key)}</div>
    ${S.pending.has(s.key) ? `<p class="pending"><span class="spin" aria-hidden="true"></span>${t("simpler")}</p>` : ""}
    ${s.sentences.map(sentHtml).join("")}
    ${srcToggle(s.key)}
  </section>`;
}

// ------------------------------------------------------------------ today
function viewToday() {
  const r = S.result;
  const p = r.progress;
  const d = new Date();
  const dateStr = d.toLocaleDateString(I18N[S.lang]?.tts || "en-US", { weekday: "long", month: "long", day: "numeric" });
  SPEECH.day = [r.spoken_today, S.lang || "en"];
  let h = `<section class="card"><div class="card-head"><h1>${esc(dateStr)}</h1>${speakBtn("day")}</div>
    <p><b>${t("day_of", { a: p.passed, b: p.total })}</b> &middot; ${t("days_left", { c: p.left })}</p>
    <div class="progress" role="progressbar" aria-valuenow="${p.percent}" aria-valuemin="0" aria-valuemax="100"><div style="width:${p.percent}%"></div></div>
  </section>`;
  if (r.today.length) {
    h += `<h2>${t("tick")}</h2>`;
    h += r.today.map((it) => {
      const on = S.done.has(it.key);
      const [when, ...rest0] = it.label.split("  ");
      const rest = rest0.map((x) => x.replace(/^Take /, t("take") + " ").replace("(by mouth)", "(" + t("by_mouth") + ")"));
      const isTime = /^\d\d:\d\d$/.test(when);
      return `<button class="tick" data-tick="${esc(it.key)}" aria-pressed="${on}">
        <span class="box" aria-hidden="true">${on ? "&#10003;" : ""}</span>
        <span class="what">${isTime ? `<span class="time">${esc(clock(when))}</span>${esc(rest.join(" "))}` : esc(it.label)}
        <span class="state">${on ? t("done") : t("not_done")}</span></span></button>`;
    }).join("");
  } else {
    h += `<p class="card">${t("nothing_today")}</p>`;
  }
  h += `<button class="btn primary" data-speak-big="day">&#128266; ${t("read_day")}</button>
    <button class="btn" id="remind">&#9200; ${t("remind_on")}</button>
    <button class="btn" id="calendar">&#128197; ${t("add_calendar")}</button>`;
  if (r.tips.length) {
    h += `<h2 style="margin-top:20px">${t("tips_title")}</h2>`;
    h += r.tips.map((m) => `<section class="card"><h2>${esc(m.label)}</h2>
      ${m.do.length ? `<p><b>&#10004; ${t("do")}</b></p><ul>${m.do.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>` : ""}
      ${m.dont.length ? `<p><b>&#10006; ${t("dont")}</b></p><ul>${m.dont.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>` : ""}
    </section>`).join("");
  }
  return h;
}
function clock(hhmm) {
  const [h, m] = hhmm.split(":").map(Number);
  return new Date(2000, 0, 1, h, m).toLocaleTimeString(I18N[S.lang]?.tts || "en-US", { hour: "numeric", minute: "2-digit" });
}

// ------------------------------------------------------------------ quiz
function viewQuiz() {
  const r = S.result;
  const Q = S.quiz;
  if (!Q) {
    return `${S.lang !== "en" ? `<p class="note">${t("quiz_english")}</p>` : ""}<section class="card"><h1>${t("quiz_title")}</h1><p>${t("quiz_sub")}</p>
      <button class="btn primary huge" id="quizStart">${t("quiz_start")}</button></section>`;
  }
  if (Q.i < r.quiz.length) {
    const q = r.quiz[Q.i];
    const given = Q.answers[Q.i];
    SPEECH.q = [q.prompt + " " + q.options.map((o, i) => `${i + 1}. ${o}.`).join(" "), "en"];
    let h = `<p class="muted"><b>${t("q_of", { a: Q.i + 1, b: r.quiz.length })}</b></p>
      <section class="card"><div class="card-head"><h1>${esc(q.prompt)}</h1>${speakBtn("q")}</div></section>`;
    h += q.options.map((o, i) => {
      let cls = "", mark = "";
      if (given != null) {
        if (o === q.answer) { cls = "right"; mark = "&#10004;"; }
        else if (o === given) { cls = "wrong"; mark = "&#10006;"; }
      }
      return `<button class="opt ${cls}" data-opt="${i}" ${given != null ? "disabled" : ""}><span class="mark" aria-hidden="true">${mark}</span>${esc(o)}</button>`;
    }).join("");
    if (given != null) {
      const ok = given === q.answer;
      const src = q.lines.map((n) => r.letter[n - 1]).filter(Boolean).map((l) => `<span class="src">${t("line")} ${l.no}: ${esc(l.text)}</span>`).join("");
      h += `<section class="card ${ok ? "" : "amber"}"><p class="verdict ${ok ? "ok" : "no"}">${ok ? "&#10004; " + t("right") : "&#10006; " + t("wrong")}</p>
        <p>${esc(q.explain)}</p>${src}</section>
        <button class="btn primary huge" id="qNext">${t("next")}</button>`;
    }
    return h;
  }
  if (!Q.wordsDone && r.quiz.length) {
    const q = r.quiz[0];
    SPEECH.w = [q.prompt, "en"];
    return `<h1>${t("say_it")}</h1>
      <section class="card"><div class="card-head"><h2>${esc(q.prompt)}</h2>${speakBtn("w")}</div></section>
      <button class="mic ${Q.listening ? "on" : ""}" id="mic" aria-label="${t("speak")}">&#127908;</button>
      <p class="center"><b>${t("speak")}</b></p>
      <p class="center muted">${t("mic_note")}</p>
      ${Q.words ? `<p>${t("heard")} <b>${esc(Q.words)}</b></p>` : ""}
      <label for="words" class="muted">${t("or_type")}</label>
      <input type="text" id="words" value="${esc(Q.words || "")}">
      <button class="btn primary" id="checkWords">${t("check")}</button>
      ${Q.wordsGrade ? `<section class="card ${Q.wordsGrade.correct ? "" : "amber"}"><p class="verdict ${Q.wordsGrade.correct ? "ok" : "no"}">
        ${Q.wordsGrade.correct ? "&#10004; " + t("right") : "&#10006; " + t("wrong")}</p><p>${esc(Q.wordsGrade.feedback)}</p></section>
        <button class="btn primary huge" id="wordsNext">${t("next")}</button>` : ""}`;
  }
  const wrong = r.quiz.filter((q, i) => Q.answers[i] !== q.answer);
  if (Q.wordsGrade && !Q.wordsGrade.correct && !wrong.includes(r.quiz[0])) wrong.unshift(r.quiz[0]);
  const right = r.quiz.length - r.quiz.filter((q, i) => Q.answers[i] !== q.answer).length;
  return `<section class="card center"><h1>${t("quiz_done")}</h1><p class="verdict">${t("score", { a: right, b: r.quiz.length })}</p></section>
    ${wrong.length ? `<section class="card amber"><h2>${t("go_over")}</h2><ul>${wrong.map((q) => `<li><b>${esc(q.answer)}</b><br>${esc(q.explain)}</li>`).join("")}</ul></section>`
      : `<section class="card"><p class="verdict ok">&#10004; ${t("all_good")}</p></section>`}
    <button class="btn" id="quizAgain">${t("again")}</button>`;
}

// ------------------------------------------------------------------ the on-phone AI
function aiCard() {
  let h = `<section class="card blue" id="aiCard"><h2>&#129302; ${t("helper_title")}</h2>`;
  if (S.modelState === "ready") {
    h += `<p>${t("helper_ready")}</p>
      <button class="tick" id="useModel" aria-pressed="${S.useModel}"><span class="box" aria-hidden="true">${S.useModel ? "&#10003;" : ""}</span>
      <span class="what"><b>${t("helper_use")}</b></span></button>
      <button class="btn" id="aiTest" ${S.aiTesting ? "disabled" : ""}>${S.aiTesting ? `<span class="spin"></span> ${t("ai_testing")}` : "&#129514; " + t("ai_test")}</button>
      ${S.aiTestOut ? `<div class="card ${S.aiTestOut.ok ? "" : "red"}"><p><b>${S.aiTestOut.ok ? "&#10004; " + t("ai_works") : "&#10006; " + t("ai_broken")}</b>
        (${S.aiTestOut.backend}, ${S.aiTestOut.seconds} s)</p><span class="src" style="display:block">${esc(S.aiTestOut.text)}</span></div>` : ""}`;
  } else if (S.modelState === "downloading") {
    const d = S.dl || { a: 0, b: 1600 };
    h += `<p><b>${t("helper_dl", { a: d.a, b: d.b })}</b></p><div class="dl"><div style="width:${Math.round((100 * d.a) / (d.b || 1))}%"></div></div>
      <p class="small">${t("helper_keep")}</p>
      <button class="btn" id="dlPause">${t("helper_pause")}</button>`;
  } else {
    const lowMem = A.enoughMemory && !A.enoughMemory();
    h += `<p>${t("helper_sub")}</p>${lowMem ? `<p class="note">${t("low_mem")}</p>` : ""}${S.dlWarn ? `<p class="note">${esc(S.dlWarn)}</p>` : ""}
      <button class="btn primary huge" id="dlStart">&#11015; ${S.dlWarn === t("helper_wifi") ? t("helper_anyway") : t("helper_get")}</button>`;
  }
  return h + `</section>`;
}

// ------------------------------------------------------------------ more
function viewMore() {
  const r = S.result;
  let h = `<h1>${t("more_title")}</h1>
    <section class="card"><h2>${t("choose_lang")}</h2>
      <button class="btn" id="langBtn">&#127760; ${I18N[S.lang || "en"].lang_name}</button></section>
    <section class="card"><h2>${t("text_size")}</h2>
      <div style="display:flex;gap:10px"><button class="btn" id="smaller" ${S.size <= 0 ? "disabled" : ""}>A&minus; ${t("smaller")}</button>
      <button class="btn" id="bigger" ${S.size >= 2 ? "disabled" : ""}>A+ ${t("bigger")}</button></div></section>
`;
  h += aiCard();
  if (r) {
    h += `<button class="btn" id="newLetter">&#128196; ${t("new_letter")}</button>
      <details class="card"><summary style="min-height:56px;display:flex;align-items:center;font-weight:700">${t("care_team")}</summary>
      <table>${Object.entries(r.metrics).map(([k, v]) => `<tr><td>${esc(k)}</td><td>${esc(Array.isArray(v) ? v.join("; ") : v)}</td></tr>`).join("")}</table>
      <button class="btn" id="shareFhir">FHIR R4 (medications)</button></details>`;
  }
  h += `<p class="muted small">${t("disclaimer")}</p>`;
  return h;
}

// ------------------------------------------------------------------ sheets
function openSheet(html) {
  const sh = $("#sheet");
  sh.innerHTML = `<div class="panel">${html}<button class="btn" id="closeSheet">${t("close")}</button></div>`;
  sh.hidden = false;
  history.pushState({ page: S.page, sheet: 1 }, "");
  $(".panel button", sh).focus();
}
function closeSheet() { $("#sheet").hidden = true; }
function openHelp() {
  openSheet(`<h1>${t("help_title")}</h1>
    <button class="call red" data-dial="911"><b>&#128222; ${t("help_911")}</b>${t("help_911_sub")}</button>
    <button class="call" data-dial="811"><b>&#128222; ${t("help_811")}</b>${t("help_811_sub")}</button>
    <button class="call" data-dial="18002221222"><b>&#128222; ${t("help_poison_us")}</b>1-800-222-1222</button>
    <button class="call" data-dial="18447647669"><b>&#128222; ${t("help_poison_ca")}</b>1-844-764-7669</button>
    <p>${t("help_pharm")}</p>`);
}
function openLang() {
  const sh = $("#sheet");
  sh.innerHTML = `<div class="panel langs"><h1>Language &middot; Langue &middot; Idioma</h1>
    ${Object.entries(I18N).map(([k, v]) => `<button class="btn ${k === S.lang ? "primary" : ""}" data-lang="${k}">${v.lang_name}</button>`).join("")}</div>`;
  sh.hidden = false;
}

// ------------------------------------------------------------------ taps
document.addEventListener("click", (e) => {
  const el = e.target.closest("button");
  if (!el) return;
  const d = el.dataset;
  if (el.id === "helpBtn") return openHelp();
  if (el.id === "closeSheet") return history.back();
  if (d.lang) { S.lang = d.lang; A.put("lang", d.lang); closeSheet(); A.setLang(d.lang); refreshToday(); return render(); }
  if (d.go) return go(d.go);
  if (d.dial) return A.dial(d.dial);
  if (d.speak) { const [txt, lang] = SPEECH[d.speak] || []; return txt && speak(txt, el, lang); }
  if (d.speakBig) { const [txt, lang] = SPEECH[d.speakBig] || []; return txt && speak(txt, null, lang); }
  if (d.srcs) {
    const card = $("#sec-" + d.srcs); const on = card.classList.toggle("show-src");
    el.setAttribute("aria-expanded", String(on)); el.textContent = on ? t("hide_line") : t("show_line");
    return;
  }
  if (d.tick) {
    S.done.has(d.tick) ? S.done.delete(d.tick) : S.done.add(d.tick);
    save(); const y = window.scrollY; render(); window.scrollTo(0, y); return;
  }
  if (d.opt != null) {
    const q = S.result.quiz[S.quiz.i];
    S.quiz.answers[S.quiz.i] = q.options[+d.opt];
    render();
    const ok = q.options[+d.opt] === q.answer;
    speak((ok ? t("right") : t("wrong")) + " " + q.explain, null, ok || planLang() === S.lang ? S.lang : "en");
    $("#qNext")?.scrollIntoView({ behavior: "smooth", block: "center" });
    return;
  }
  switch (el.id) {
    case "takePhoto": return A.takePhoto();
    case "pickPhoto": return A.pickPhoto();
    case "typeIt": S.typing = true; S.photoNote = ""; return render();
    case "example": return makePlan(A.sample());
    case "makePlan": return makePlan($("#letter").value);
    case "quizStart": S.quiz = { i: 0, answers: [] }; return render();
    case "qNext": S.quiz.i++; stopSpeaking(); render(); return window.scrollTo(0, 0);
    case "quizAgain": S.quiz = { i: 0, answers: [] }; return render();
    case "mic": S.quiz.listening = true; render(); return A.listen(I18N[S.lang]?.tts || "en-US");
    case "checkWords": {
      S.quiz.words = $("#words").value;
      return A.gradeWords(JSON.stringify(S.result.quiz[0]), S.quiz.words, S.useModel && S.modelState === "ready");
    }
    case "wordsNext": S.quiz.wordsDone = true; render(); return window.scrollTo(0, 0);
    case "remind": {
      const n = A.setReminders(JSON.stringify(S.result.tracker), S.result.start);
      return toast(n > 0 ? t("reminders_set", { n }) : t("reminders_none"));
    }
    case "calendar": return A.shareIcs(JSON.stringify(S.result.tracker), S.result.start);
    case "langBtn": return openLang();
    case "smaller": S.size = Math.max(0, S.size - 1); A.put("size", S.size); return render();
    case "bigger": S.size = Math.min(2, S.size + 1); A.put("size", S.size); return render();
    case "useModel": S.useModel = !S.useModel; A.put("useModel", S.useModel ? "1" : "0"); return render();
    case "dlStart": {
      const why = A.canDownload(S.dlWarn === t("helper_wifi"));
      if (why === "space") { S.dlWarn = t("helper_space"); return render(); }
      if (why === "wifi") { S.dlWarn = t("helper_wifi"); return render(); }
      S.dlWarn = ""; S.modelState = "downloading"; A.downloadModel(); return render();
    }
    case "aiTest": S.aiTesting = true; S.aiTestOut = null; A.aiTest(); return render();
    case "aiRerun": {
      const text = S.draft || S.result.letter.map((l) => l.text).join("\n");
      S.draft = text;
      S.result.sections.forEach((x) => S.pending.add(x.key));
      A.analyze(text, true, S.lang || "en");
      return render();
    }
    case "dlPause": A.pauseDownload(); S.modelState = "none"; return render();
    case "newLetter": S.result = null; S.quiz = null; S.draft = ""; A.put("result", ""); return go("start");
    case "shareFhir": return A.shareText(JSON.stringify(S.result.fhir, null, 2), "medications_fhir.json");
  }
});

// ------------------------------------------------------------------ answers from Kotlin
window.TB = {
  back,
  reloadDone() {
    S.done = new Set(parse(A.get("done")) || []);
    if (S.page === "today") { const y = window.scrollY; render(); window.scrollTo(0, y); }
  },
  onResult(json, fromModel) {
    const r = parse(json);
    if (!r) return TB.onError("bad result");
    S.result = r; S.busy = "";
    if (!fromModel) S.quiz = null;
    A.put("result", json);
    if (fromModel) { S.pending.clear(); render(); return; }
    if (S.wantModel) {
      S.wantModel = false;
      r.sections.forEach((s) => S.pending.add(s.key));
      A.analyze(S.draft, true, S.lang || "en");
    }
    go("plan");
  },
  onSection(json) {
    const s = parse(json);
    if (!s || !S.result) return;
    const i = S.result.sections.findIndex((x) => x.key === s.key);
    if (i >= 0) S.result.sections[i] = s; else S.result.sections.push(s);
    S.result.lang = S.lang; S.result.engine = "helper";
    S.pending.delete(s.key);
    if (S.page === "plan") {
      const el = $("#sec-" + s.key);
      if (el) el.outerHTML = sectionCard(s);
    }
  },
  onError(msg) {
    S.busy = ""; S.pending.clear();
    toast(msg, 7000);
    render();
  },
  onPhotoText(text) {
    if (!text || !text.trim()) { S.busy = ""; S.typing = false; render(); return toast(t("photo_fail"), 7000); }
    S.busy = ""; S.draft = text; S.typing = true; S.photoNote = t("photo_check"); go("start");
  },
  onPhotoStart() { S.busy = t("reading_photo"); go("start"); },
  onPhotoCancel() { S.busy = ""; render(); },
  onHeard(text) {
    if (!S.quiz) return;
    S.quiz.listening = false;
    if (text) S.quiz.words = text;
    render();
    if (text) A.gradeWords(JSON.stringify(S.result.quiz[0]), text, S.useModel && S.modelState === "ready");
  },
  onGraded(json) {
    const g = parse(json); if (!g || !S.quiz) return;
    S.quiz.wordsGrade = g; render();
    speak((g.correct ? t("right") : t("wrong")) + " " + g.feedback, null, g.correct || planLang() === S.lang ? S.lang : "en");
  },
  onSpeakDone() { stopSpeaking(); },
  onAiTest(json) {
    S.aiTesting = false; S.aiTestOut = parse(json);
    const el = $("#aiCard"); if (el) el.outerHTML = aiCard();
  },
  onVoiceMissing() { toast(t("voice_missing"), 9000); },
  onDownload(a, b) {
    S.modelState = "downloading"; S.dl = { a, b };
    const el = $("#aiCard");
    if (el) el.outerHTML = aiCard();
  },
  onModelState(state, msg) {
    const was = S.modelState;
    S.modelState = state;
    if (state === "ready" && was !== "ready") { S.useModel = true; A.put("useModel", "1"); toast(t("ai_ready_toast"), 6000); }
    if (msg) toast(msg, 7000);
    if (S.page !== "quiz") { const y = window.scrollY; render(); window.scrollTo(0, y); }
  },
};

function refreshToday() {
  if (!S.result) return;
  const x = parse(A.today(JSON.stringify(S.result.tracker), S.result.start, S.lang || "en"));
  if (x) Object.assign(S.result, x);
}

// ------------------------------------------------------------------ start up
refreshToday();
S.page = S.result ? "plan" : "start";
history.replaceState({ page: S.page }, "", "#" + S.page);
render();

// In a desktop browser (no phone), a stand-in bridge so the screens can be checked.
function devBridge() {
  const store = JSON.parse(localStorage.getItem("tb") || "{}");
  const call = (fn, args) => {
    const x = new XMLHttpRequest(); x.open("POST", "/api/" + fn, false);
    x.send(JSON.stringify(args)); return x.responseText;
  };
  return {
    get: (k) => store[k] ?? "", put: (k, v) => { store[k] = String(v); localStorage.setItem("tb", JSON.stringify(store)); },
    modelState: () => "none", setLang: () => {},
    speak: (text, lang) => { const u = new SpeechSynthesisUtterance(text); u.lang = lang; u.rate = .85; u.onend = () => TB.onSpeakDone(); speechSynthesis.cancel(); speechSynthesis.speak(u); },
    stopSpeaking: () => window.speechSynthesis && speechSynthesis.cancel(),
    dial: (n) => console.log("dial", n), takePhoto: () => alert("camera"), pickPhoto: () => alert("gallery"),
    sample: () => call("sample", []),
    analyze: (text, m, lang) => setTimeout(() => TB.onResult(call("analyze", [text, false, lang]), m), 50),
    today: (tr, s, l) => call("today", [tr, s, l]),
    setReminders: (tr, s) => JSON.parse(call("reminders", [tr, s])).length,
    shareIcs: () => alert("calendar"), shareText: () => alert("share"),
    listen: () => setTimeout(() => TB.onHeard("I would call 911"), 800),
    gradeWords: (q, a, m) => setTimeout(() => TB.onGraded(call("grade_words", [q, a, false])), 50),
    canDownload: () => "ok", downloadModel: () => {}, pauseDownload: () => {},
  };
}
