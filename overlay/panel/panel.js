const company = document.getElementById("company");
const subhead = document.getElementById("subhead");
const status = document.getElementById("status");
const actions = document.getElementById("actions");
const main = document.getElementById("main");
const readBtn = document.getElementById("read");
const followBtn = document.getElementById("follow");
const hideBtn = document.getElementById("hide");
const drag = document.getElementById("drag");
const toast = document.getElementById("toast");
const collected = document.getElementById("collected");
const collectedCount = document.getElementById("collected-count");

const FIT = {
  high: "High fit",
  medium: "Medium fit",
  low: "Low fit",
  unclear: "Not enough on screen",
};

const PAGE = {
  job: "Job post",
  company: "Company page",
  person: "Person",
  other: "Other page",
};

let lastPaint = "";
let lastSaved = null;
let shortcut = "Cmd+Shift";
let platform = "mac";

const SITE = {
  reading: () => "Reading the company website…",
  read: (d) => `Read ${d.site_pages} page${d.site_pages === 1 ? "" : "s"} of ${d.site_host}.`,
  blocked: (d) => `${d.site_host} asks automated readers to stay out, so it was not read.`,
  failed: (d) => `The website could not be read${d.site_error ? `: ${d.site_error}` : "."}`,
};

function showSaved() {
  toast.classList.remove("show");
  void toast.offsetWidth;
  toast.classList.add("show");
}

function esc(value) {
  return String(value ?? "").replace(/[&<>"']/g, (ch) => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#39;",
  }[ch]));
}

function when(iso) {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "";
  return date.toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
}

function render(state) {
  if (!state) return;
  if (state.shortcut && state.shortcut !== shortcut) {
    shortcut = state.shortcut;
    document.querySelectorAll(".mod").forEach((el) => { el.textContent = shortcut; });
    lastPaint = "";
  }
  if (state.platform) platform = state.platform;
  const busy = Boolean(state.busy);
  const gathered = state.collected || { screens: 0, words: 0 };
  readBtn.disabled = busy;
  readBtn.textContent = busy ? "Reading…" : gathered.screens ? "Send" : "Read this page";
  collected.hidden = !gathered.screens || busy;
  collectedCount.textContent =
    `Collected ${gathered.screens} screen${gathered.screens === 1 ? "" : "s"} · ${gathered.words.toLocaleString()} words`;
  followBtn.classList.toggle("on", Boolean(state.follow));
  followBtn.textContent = state.follow ? "Following" : "Follow";
  status.textContent = state.status || "";
  status.classList.toggle("error", Boolean(state.error));
  actions.innerHTML = actionButtons(state.error);

  const dossier = state.dossier;
  company.textContent = dossier ? dossier.company : "Ready when you are";
  const bits = [];
  if (dossier && dossier.role) bits.push(dossier.role);
  if (dossier && PAGE[dossier.page_type]) bits.push(PAGE[dossier.page_type]);
  subhead.hidden = bits.length === 0;
  subhead.textContent = bits.join(" · ");

  const tick = state.saved_tick || 0;
  if (lastSaved === null) lastSaved = tick;
  else if (tick > lastSaved) {
    lastSaved = tick;
    showSaved();
  }

  const paintKey = JSON.stringify({
    dossier: state.dossier,
    viewing: state.viewing,
    history: state.history,
    error: state.error,
    missing: state.missing,
    saving: state.saving,
  });
  if (paintKey === lastPaint) return;
  lastPaint = paintKey;
  const earlier = !dossier && (state.history || []).length ? historyHtml(state) : "";
  main.innerHTML = (dossier ? dossierHtml(dossier, state) : emptyHtml(state.error)) + earlier;
}

function actionButtons(error) {
  if (!error) return "";
  if (error.code === "no_key" || error.code === "auth") {
    return `<button type="button" data-action="reveal-env">Show the key file</button>`;
  }
  if (error.code === "screen" && platform === "mac") {
    return `<button type="button" data-action="privacy-screen">Open Screen Recording settings</button>`;
  }
  return "";
}

function emptyHtml(error) {
  if (error && (error.code === "no_key" || error.code === "auth")) {
    return `<section class="empty"><p>The key file is <span class="meta">overlay/.env</span>. Put your key on the OPENAI_API_KEY line, save, and relaunch.</p></section>`;
  }
  return `
    <section class="empty">
      <p>Search for work that lives in documents: compliance, legal operations, credit admin, onboarding, claims, or Arabic operations. A post about retyping or reviewing paperwork is the signal.</p>
      <ol>
        <li>Open the job, then the company page, then the people, yourself. Keep that window on the main display.</li>
        <li>Turn on Follow. Each time you scroll or click and pause, the text on screen is collected on this computer. Nothing is sent yet.</li>
        <li>When you have covered the job, its description, and the About tab, press Send, or ${esc(shortcut)}+C. That is the one model call.</li>
      </ol>
    </section>`;
}

function list(items) {
  return items.map((item) => `<li>${esc(item)}</li>`).join("");
}

function people(items) {
  return items
    .map((person) => {
      const title = person.title ? `<div class="title">${esc(person.title)}</div>` : "";
      const why = person.why ? `<p class="why">${esc(person.why)}</p>` : "";
      return `<li><div class="person"><div><strong>${esc(person.name)}</strong>${title}${why}</div><button class="ghost" type="button" data-action="remove-person" data-name="${esc(person.name)}">Remove</button></div></li>`;
    })
    .join("");
}

function dossierHtml(dossier, state) {
  const fit = FIT[dossier.fit] ? dossier.fit : "unclear";
  const next = dossier.look_next
    ? `<section class="next"><p class="label">Next click</p><p>${esc(dossier.look_next)}</p></section>`
    : "";
  const about = `
      ${dossier.what_they_do ? `<h2>What they do</h2><p>${esc(dossier.what_they_do)}</p>` : ""}
      ${dossier.fit_reason ? `<p class="why">${esc(dossier.fit_reason)}</p>` : ""}`;
  const profile = profileHtml(dossier);
  const leverage = dossier.leverage
    ? `<section class="card"><h2>What you can offer them</h2><p>${esc(dossier.leverage)}</p></section>`
    : "";
  const signals = dossier.signals && dossier.signals.length
    ? `<section class="card"><h2>Why this might need the work</h2><ul class="ruled">${list(dossier.signals)}</ul></section>`
    : "";
  const names = dossier.people && dossier.people.length
    ? `<section class="card"><h2>People on the page</h2><ul class="ruled">${people(dossier.people)}</ul><p class="meta">Only names read off the screen. Remove a misread.</p></section>`
    : "";
  const facts = dossier.facts && dossier.facts.length
    ? `<section class="card"><h2>What you've learned</h2><ul class="ruled">${list(dossier.facts)}</ul></section>`
    : "";
  const note = dossier.outreach
    ? `<section class="card"><h2>${dossier.saved_at ? "Outreach message" : "Draft note"}</h2><p class="note">${esc(dossier.outreach)}</p></section>`
    : fit === "low"
      ? `<section class="card"><h2>Draft note</h2><p>No note. This page does not show a reason to write.</p></section>`
      : "";
  const history = (state.history || []).length > 1 ? historyHtml(state) : "";
  const reads = dossier.reads ? `${dossier.reads} read${dossier.reads === 1 ? "" : "s"}` : "";
  const time = when(dossier.updated);
  const meta = [reads, time].filter(Boolean).join(" · ");
  return `
    ${next}
    <section class="card">
      <p class="fit fit-${fit}">${esc(FIT[fit])}</p>
      ${about}
    </section>
    ${profile}
    ${leverage}
    ${signals}
    ${names}
    ${facts}
    ${note}
    ${saveHtml(dossier, state)}
    <div class="row">
      <button class="text-btn" type="button" data-action="copy-note">Copy note</button>
      <button class="text-btn" type="button" data-action="copy-briefing">Copy briefing</button>
      <button class="text-btn" type="button" data-action="delete">Remove company</button>
    </div>
    ${meta ? `<p class="meta">${esc(meta)}</p>` : ""}
    ${history}`;
}

function profileHtml(d) {
  const rows = [
    ["About", d.about],
    ["Main product", d.main_product],
    ["Website", d.website],
    ["Location", d.location],
    ["Employees", d.employees],
    ["Email", d.email],
    ["Phone", d.phone],
  ].filter(([, value]) => value);
  const site = SITE[d.site_status] ? `<p class="meta">${esc(SITE[d.site_status](d))}</p>` : "";
  if (!rows.length && !site) return "";
  const body = rows
    .map(([label, value]) => `<div class="field"><span class="label">${label}</span><p>${esc(value)}</p></div>`)
    .join("");
  return `<section class="card"><h2>Company profile</h2>${body}${site}</section>`;
}

function saveHtml(d, state) {
  let line;
  if (state.saving) line = "Saving to companies.csv…";
  else if (d.saved_at) line = `Saved to companies.csv at ${when(d.saved_at)}. New facts update the same row.`;
  else if (d.fit === "low") line = "Low fit, so it won't save on its own. Press Save to CSV to keep it anyway.";
  else if (state.missing && state.missing.length) line = `Saves on its own once it has ${state.missing.join(", ")}.`;
  else line = "Ready to save.";
  return `
    <section class="card save">
      <p>${esc(line)}</p>
      <div class="row">
        <button class="text-btn strong" type="button" data-action="save" ${state.saving ? "disabled" : ""}>Save to CSV</button>
        <button class="text-btn" type="button" data-action="reveal-csv">Show companies.csv</button>
      </div>
    </section>`;
}

function historyHtml(state) {
  const buttons = state.history
    .map((item) => {
      const current = item.id === state.viewing ? " current" : "";
      const fit = FIT[item.fit] || "";
      return `<button class="${current.trim()}" type="button" data-action="open" data-id="${esc(item.id)}"><span>${esc(item.company)}</span><span class="meta">${esc(fit)}</span></button>`;
    })
    .join("");
  return `<section class="card"><h2>Earlier companies</h2><div class="history">${buttons}</div></section>`;
}

async function call(name, ...args) {
  if (!window.pywebview || !window.pywebview.api) return;
  const result = await window.pywebview.api[name](...args);
  if (result) render(result);
}

main.addEventListener("click", (event) => {
  const button = event.target.closest("[data-action]");
  if (!button) return;
  const action = button.dataset.action;
  if (action === "open") call("open_dossier", button.dataset.id);
  if (action === "remove-person") call("remove_person", button.dataset.name);
  if (action === "delete") {
    if (confirm("Remove this company from the desk?")) call("delete_dossier");
  }
  if (action === "save") call("save_company");
  if (action === "reveal-csv") call("reveal_csv");
  if (action === "copy-note") call("copy_note");
  if (action === "copy-briefing") call("copy_briefing");
  if (action === "reveal-env") call("reveal_env");
  if (action === "privacy-screen") call("open_privacy", "screen");
});

actions.addEventListener("click", (event) => {
  const button = event.target.closest("[data-action]");
  if (!button) return;
  if (button.dataset.action === "reveal-env") call("reveal_env");
  if (button.dataset.action === "privacy-screen") call("open_privacy", "screen");
});

readBtn.addEventListener("click", () => call("read_page"));
followBtn.addEventListener("click", () => call("toggle_follow"));
hideBtn.addEventListener("click", () => call("hide_panel"));
document.getElementById("clear").addEventListener("click", () => call("clear_collected"));
document.getElementById("empty").addEventListener("click", () => call("empty_queue"));
document.getElementById("close").addEventListener("click", (event) => {
  event.currentTarget.disabled = true;
  call("quit");
});

drag.addEventListener("mousedown", (event) => {
  if (event.target.closest("button")) return;
  let lastX = event.screenX;
  let lastY = event.screenY;
  let dx = 0;
  let dy = 0;
  let frame = 0;

  function flush() {
    frame = 0;
    const x = dx;
    const y = dy;
    dx = 0;
    dy = 0;
    if (x || y) call("drag_by", x, y);
  }

  function move(ev) {
    dx += ev.screenX - lastX;
    dy += ev.screenY - lastY;
    lastX = ev.screenX;
    lastY = ev.screenY;
    if (!frame) frame = requestAnimationFrame(flush);
  }

  function up() {
    window.removeEventListener("mousemove", move);
    if (frame) cancelAnimationFrame(frame);
    flush();
    call("drag_end");
  }

  window.addEventListener("mousemove", move);
  window.addEventListener("mouseup", up, { once: true });
});

window.desk = { onEvent: render };

function start() {
  window.pywebview.api.bootstrap().then(render);
}

if (window.pywebview && window.pywebview.api) start();
else window.addEventListener("pywebviewready", start);
