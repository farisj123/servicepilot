"use strict";
/* IT Pilot — IT Helpdesk UI. All user text rendered with textContent (XSS-safe).
   © 2026 Faris Ali Javed */
const $ = id => document.getElementById(id);
const csrf = () => (document.cookie.match(/(?:^|; )helpdesk_csrf=([^;]*)/) || [])[1] || "";
async function api(path, options = {}) {
  const res = await fetch(path, {
    credentials: "same-origin",
    headers: { "Content-Type": "application/json", "X-CSRF-Token": decodeURIComponent(csrf()) },
    ...options,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const err = new Error(typeof data.detail === "string" ? data.detail
      : (data.detail && data.detail.message) || "Something went wrong. Please try again.");
    err.status = res.status; err.detail = data.detail; throw err;
  }
  return data;
}
const el = (tag, text, cls) => { const n = document.createElement(tag); if (text) n.textContent = text; if (cls) n.className = cls; return n; };
/* Backend priorities Low/Medium/High/Critical are shown as Basic/Medium/Urgent/Critical. */
const PRIORITY = { Low: "Basic", Medium: "Medium", High: "Urgent", Critical: "Critical" };
const prio = p => PRIORITY[p] || p || "Medium";
const badge = (text, cls) => el("span", text, "badge " + cls);
const fmtDate = iso => { try { return new Date(iso).toLocaleString("en-GB"); } catch { return iso || ""; } };

let currentUser = null, allTickets = [], graphMode = "days";

/* ---------- live clock ---------- */
function tickClock() {
  $("clock").textContent = new Date().toLocaleString("en-GB",
    { weekday: "short", day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit", second: "2-digit" });
}
tickClock(); setInterval(tickClock, 1000);

/* ---------- page navigation ---------- */
function showPage(scope, name) {
  document.querySelectorAll(`#${scope} .page`).forEach(p =>
    p.classList.toggle("hidden", p.dataset.page !== name));
  document.querySelectorAll("[data-page-btn]").forEach(b =>
    b.classList.toggle("active", b.dataset.pageBtn === name));
  window.scrollTo({ top: 0, behavior: "smooth" });
}
document.querySelectorAll("[data-nav]").forEach(b => b.addEventListener("click", e => {
  e.preventDefault();
  if (currentUser && b.dataset.nav === "home") { showPage("appView", "overview"); return; }
  if (currentUser && b.dataset.nav === "contact") { showPage("appView", "contact-app"); return; }
  showPage("publicView", b.dataset.nav);
}));
document.querySelectorAll("[data-page-btn]").forEach(b =>
  b.addEventListener("click", () => showPage("appView", b.dataset.pageBtn)));

/* ---------- weather (Open-Meteo, no key) ---------- */
const WEATHER_CODES = {0:"Clear sky",1:"Mainly clear",2:"Partly cloudy",3:"Overcast",45:"Fog",48:"Fog",
  51:"Light drizzle",53:"Drizzle",55:"Drizzle",61:"Light rain",63:"Rain",65:"Heavy rain",
  71:"Light snow",73:"Snow",75:"Heavy snow",80:"Rain showers",81:"Rain showers",82:"Violent showers",
  95:"Thunderstorm",96:"Thunderstorm",99:"Thunderstorm"};
async function loadWeather(city) {
  const boxes = document.querySelectorAll("[data-weather]");
  boxes.forEach(b => { b.textContent = "Loading weather…"; });
  try {
    const geo = await (await fetch("https://geocoding-api.open-meteo.com/v1/search?count=1&language=en&format=json&name=" +
      encodeURIComponent(city))).json();
    const place = geo.results && geo.results[0];
    if (!place) throw new Error("not found");
    const wx = await (await fetch("https://api.open-meteo.com/v1/forecast?current=temperature_2m,weather_code,wind_speed_10m&timezone=auto&latitude=" +
      place.latitude + "&longitude=" + place.longitude)).json();
    const c = wx.current, label = WEATHER_CODES[c.weather_code] || "Weather";
    boxes.forEach(b => {
      b.replaceChildren();
      b.append(el("strong", Math.round(c.temperature_2m) + "°C"),
        el("div", `${label} in ${place.name}${place.country ? ", " + place.country : ""}`),
        el("div", `Wind ${Math.round(c.wind_speed_10m)} km/h · updated ${new Date().toLocaleTimeString("en-GB", {hour:"2-digit",minute:"2-digit"})}`, "hint"));
    });
    try { localStorage.setItem("itpilot-city", place.name); } catch {}
  } catch {
    boxes.forEach(b => { b.textContent = "Weather is unavailable right now. Try another town or city."; });
  }
}
document.querySelectorAll(".weather-form").forEach(f => f.addEventListener("submit", e => {
  e.preventDefault();
  const input = f.querySelector("input");
  if (input.value.trim()) loadWeather(input.value.trim());
}));
loadWeather((() => { try { return localStorage.getItem("itpilot-city") || "Nottingham"; } catch { return "Nottingham"; } })());

/* ---------- auth ---------- */
async function ensureCsrf() { if (!csrf()) await api("/api/auth/csrf"); }
async function authSubmit(formId, path, errorId) {
  $(errorId).textContent = "";
  await ensureCsrf();
  const body = Object.fromEntries(new FormData($(formId)).entries());
  try { const d = await api(path, { method: "POST", body: JSON.stringify(body) });
    enterApp(d.user);
    if (d.already_signed_in && d.message) {
      const banner = $("signedInBanner");
      if (banner) banner.textContent = "✅ " + d.message;
    } }
  catch (e) {
    $(errorId).textContent = e.message + (path.includes("login")
      ? " If you registered before, you are already registered — sign in with the same email, or use forgot password. Do not register again." : "");
    if (/already registered/i.test(e.message)) {
      const out = $("checkEmailResult");
      if (out) { out.replaceChildren();
        out.append(el("strong", "Already registered. "),
          el("span", "Please sign in with this email, or use forgot password. "));
        const btn = el("button", "Sign in", "linklike"); btn.type = "button";
        btn.onclick = () => { const le = document.querySelector("#loginForm input[name=email]");
          if (le) le.value = body.email || ""; showPage("publicView", "signin"); };
        out.append(btn); }
    }
    if (/already signed in/i.test(e.message)) {
      try { const { user } = await api("/api/auth/me"); enterApp(user); } catch {}
    }
  }
}
$("loginForm").onsubmit = e => { e.preventDefault(); authSubmit("loginForm", "/api/auth/login", "loginError"); };
$("signupForm").onsubmit = e => { e.preventDefault(); authSubmit("signupForm", "/api/auth/signup", "signupError"); };
/* ---------- forgot / reset password (code page stays visible) ---------- */
function showResetStep(email, statusText) {
  $("resetStep").classList.remove("hidden");
  if (email) $("forgotEmail").value = email;
  if (statusText) $("forgotStatus").textContent = statusText;
  try { sessionStorage.setItem("itpilot-reset-email", $("forgotEmail").value.trim()); } catch {}
  showPage("publicView", "forgot");
}
async function requestResetCode() {
  $("forgotError").textContent = "";
  await ensureCsrf();
  const email = $("forgotEmail").value.trim();
  if (!email) { $("forgotError").textContent = "Enter your registered email first."; return; }
  $("forgotSend").disabled = true;
  $("forgotStatus").textContent = "Sending recovery code…";
  try {
    const d = await api("/api/auth/forgot-password",
      { method: "POST", body: JSON.stringify({ email }) });
    const delivery = {
      sent: "Code sent to your registered email. Check inbox and spam.",
      logged: "Code created, but email delivery is not configured on this server yet (logged in the app outbox). Please contact the admin if it does not arrive.",
      failed: "Code created, but email delivery failed. Please try again or contact the admin.",
      queued: "If this email is registered on this live site, a code is on its way — check inbox and spam. If you never created an account here, please create account first, then use forgot password.",
    }[d.delivery] || d.message;
    showResetStep(email, delivery);
    $("resetCode").focus();
  } catch (e) {
    $("forgotStatus").textContent = "";
    $("forgotError").textContent = e.message;
    showResetStep(email, "");
  } finally { $("forgotSend").disabled = false; }
}
$("forgotForm").onsubmit = e => { e.preventDefault(); requestResetCode(); };
$("forgotResend").onclick = () => requestResetCode();
$("resetForm").onsubmit = async e => {
  e.preventDefault();
  $("forgotError").textContent = "";
  await ensureCsrf();
  const email = $("forgotEmail").value.trim();
  try {
    const d = await api("/api/auth/reset-password", { method: "POST", body: JSON.stringify({
      email, code: $("resetCode").value.trim(),
      new_password: $("resetPassword").value }) });
    try { sessionStorage.removeItem("itpilot-reset-email"); } catch {}
    $("resetStep").classList.add("hidden");
    $("forgotStatus").textContent = d.message;
    const loginEmail = document.querySelector("#loginForm input[name=email]");
    if (loginEmail) loginEmail.value = email;
    showPage("publicView", "signin");
    $("loginError").textContent = d.message;
  } catch (err) {
    $("forgotError").textContent = err.message;
    showResetStep(email, $("forgotStatus").textContent);
  }
};

$("logout").onclick = async () => {
  try { await api("/api/auth/logout", { method: "POST", body: "{}" }); } catch {}
  currentUser = null;
  $("appView").classList.add("hidden"); $("publicView").classList.remove("hidden");
  $("logout").classList.add("hidden"); $("who").textContent = "";
  showPage("publicView", "home");
};

function enterApp(user) {
  currentUser = user;
  $("publicView").classList.add("hidden"); $("appView").classList.remove("hidden");
  $("logout").classList.remove("hidden");
  $("who").textContent = `Already signed in: ${user.name} · ${user.role}`;
  const banner = $("signedInBanner");
  if (banner) banner.textContent =
    `✅ Already signed in as ${user.name} (${user.email}) · ${user.role}. ` +
    "Your account is stored — you will stay registered.";
  renderProfile();
  showPage("appView", "overview");
  refreshAll();
  if (!$("chatLog").children.length)
    chatMsg(`Hello ${user.name.split(" ")[0]}! I am the IT Pilot assistant. Ask me an IT question, or describe an issue and I will raise a ticket.`, "bot");
}

/* ---------- data ---------- */
async function refreshAll() {
  await Promise.allSettled([loadStatsAndTickets(), loadNotifications(), loadUsers(), loadReviews()]);
}
async function loadStatsAndTickets() {
  const [s, t] = await Promise.all([api("/api/stats"), api("/api/tickets")]);
  allTickets = t.tickets || [];
  const box = $("stats"); box.replaceChildren();
  const solvedRate = s.total ? Math.round(100 * s.solved / s.total) : 0;
  [["Total tickets", s.total], ["Open", s.open], ["Solved", s.solved],
   ["Solved rate", solvedRate + "%"], ["Routed to human", s.route_to_human]]
    .forEach(([label, value]) => {
      const d = el("div", "", "stat"); d.append(el("span", label), el("strong", String(value))); box.append(d);
    });
  $("mockTotal").textContent = s.total; $("mockOpen").textContent = s.open; $("mockSolved").textContent = s.solved;
  renderPriorityBox(); drawGraph(); renderTickets();
}
function renderPriorityBox() {
  const counts = { Basic: 0, Medium: 0, Urgent: 0, Critical: 0 };
  allTickets.forEach(t => { counts[prio(t.priority)] = (counts[prio(t.priority)] || 0) + 1; });
  const box = $("priorityBox"); box.replaceChildren();
  Object.entries(counts).forEach(([name, n]) => {
    const row = el("div", "", "prio-row"); row.append(badge(name, name), el("strong", String(n))); box.append(row);
  });
}

/* ---------- statistics graph (canvas, real data) ---------- */
document.querySelectorAll("[data-graph]").forEach(b => b.addEventListener("click", () => {
  graphMode = b.dataset.graph;
  document.querySelectorAll("[data-graph]").forEach(x => x.classList.toggle("ghost", x !== b));
  drawGraph();
}));
function drawGraph() {
  const canvas = $("graph"); if (!canvas) return;
  const ctx = canvas.getContext("2d"), W = canvas.width, H = canvas.height;
  ctx.clearRect(0, 0, W, H);
  ctx.fillStyle = "#a9c0de"; ctx.font = "15px system-ui";
  let series = [], note = "";
  if (graphMode === "days") {
    const days = [], created = [], solved = [];
    for (let i = 13; i >= 0; i--) {
      const d = new Date(); d.setDate(d.getDate() - i);
      days.push(d.toLocaleDateString("en-GB", { day: "numeric", month: "short" }));
      const key = d.toDateString();
      created.push(allTickets.filter(t => new Date(t.created_at).toDateString() === key).length);
      solved.push(allTickets.filter(t => t.solved_at && new Date(t.solved_at).toDateString() === key).length);
    }
    series = [{ label: "Created", color: "#38bdf8", values: created },
              { label: "Solved", color: "#14b8a6", values: solved }];
    note = "Tickets created vs solved, last 14 days.";
    drawBars(ctx, W, H, days, series);
  } else {
    const counts = {};
    allTickets.forEach(t => {
      const k = graphMode === "priority" ? prio(t.priority) : t.category;
      counts[k] = (counts[k] || 0) + 1;
    });
    const labels = graphMode === "priority"
      ? ["Basic", "Medium", "Urgent", "Critical"] : Object.keys(counts);
    const colors = { Basic: "#22d3ee", Medium: "#38bdf8", Urgent: "#fb923c", Critical: "#f87171" };
    series = [{ label: graphMode === "priority" ? "Tickets by priority" : "Tickets by category",
                color: "#38bdf8", values: labels.map(l => counts[l] || 0),
                colors: labels.map(l => colors[l] || "#14b8a6") }];
    note = series[0].label + " (real ticket data).";
    drawBars(ctx, W, H, labels, series);
  }
  $("graphNote").textContent = allTickets.length ? note : note + " No tickets yet — raise your first ticket to see live data.";
}
function drawBars(ctx, W, H, labels, series) {
  const padL = 44, padB = 46, padT = 34, chartW = W - padL - 16, chartH = H - padB - padT;
  const max = Math.max(1, ...series.flatMap(s => s.values));
  ctx.strokeStyle = "#1e3a68"; ctx.fillStyle = "#a9c0de"; ctx.font = "13px system-ui";
  for (let i = 0; i <= max; i++) {
    const y = padT + chartH - (chartH * i / max);
    ctx.beginPath(); ctx.moveTo(padL, y); ctx.lineTo(W - 16, y); ctx.stroke();
    ctx.fillText(String(i), 16, y + 4);
  }
  const groupW = chartW / Math.max(1, labels.length);
  const barW = Math.min(34, groupW / (series.length + 0.6));
  labels.forEach((label, i) => {
    series.forEach((s, j) => {
      const v = s.values[i] || 0, h = chartH * v / max;
      const x = padL + i * groupW + groupW / 2 - (series.length * barW) / 2 + j * barW;
      ctx.fillStyle = (s.colors && s.colors[i]) || s.color;
      ctx.beginPath(); ctx.roundRect(x, padT + chartH - h, barW - 3, Math.max(h, v ? 3 : 0), 4); ctx.fill();
      if (v) { ctx.fillStyle = "#eaf2ff"; ctx.fillText(String(v), x + barW / 2 - 4, padT + chartH - h - 6); }
    });
    ctx.fillStyle = "#a9c0de";
    const text = label.length > 12 ? label.slice(0, 11) + "…" : label;
    ctx.fillText(text, padL + i * groupW + groupW / 2 - ctx.measureText(text).width / 2, H - 22);
  });
  let lx = padL;
  series.forEach(s => {
    ctx.fillStyle = s.color; ctx.fillRect(lx, 10, 14, 14);
    ctx.fillStyle = "#eaf2ff"; ctx.fillText(s.label, lx + 20, 22);
    lx += 34 + ctx.measureText(s.label).width + 26;
  });
}

/* ---------- tickets ---------- */
function ticketCard(t) {
  const card = el("article", "", "ticket");
  const head = el("div");
  head.append(badge(t.status, t.status), badge(prio(t.priority), prio(t.priority)), badge(t.category, "cat"));
  if (t.route_to_human) head.append(badge("Human analyst", "cat"));
  card.append(head, el("h3", `Ticket #${t.id}`), el("p", t.text),
    el("p", "Suggested solution: " + t.suggested_resolution),
    el("p", `Confidence ${Math.round(t.confidence * 100)}% · ${fmtDate(t.created_at)}` +
      ((t.matched_keywords || []).length ? " · Evidence: " + t.matched_keywords.join(", ") : "")));
  const staff = currentUser && (currentUser.role === "admin" || currentUser.role === "agent");
  if (staff || t.status !== "open") {
    const btn = el("button", t.status === "open" ? "✅ Solve ticket (admin/agent)" : "Reopen", "btn small");
    btn.type = "button";
    btn.onclick = async () => {
      btn.disabled = true;
      try {
        await api(`/api/tickets/${t.id}`, { method: "PATCH",
          body: JSON.stringify({ status: t.status === "open" ? "solved" : "open" }) });
        refreshAll(); if (staff) loadAdmin();
      } catch (e) { btn.disabled = false; alert(e.message); }
    };
    card.append(btn);
  } else {
    card.append(el("p", "🛠 An admin/agent will solve this ticket after fixing it. You will get an update.", "hint"));
  }
  const attBox = el("div", "", "attachments");
  const file = document.createElement("input");
  file.type = "file"; file.accept = "image/png,image/jpeg,image/gif,image/webp,application/pdf,video/mp4,text/plain";
  file.setAttribute("aria-label", `Attach media to ticket ${t.id}`);
  const attBtn = el("button", "📎 Attach media", "btn small ghost"); attBtn.type = "button";
  attBtn.onclick = async () => {
    const f = file.files && file.files[0];
    if (!f) { alert("Choose a screenshot, photo, video or PDF first (max 2 MB)."); return; }
    if (f.size > 2_000_000) { alert("File is over 2 MB."); return; }
    attBtn.disabled = true;
    try {
      await uploadAttachment(t.id, f);
      loadAttachments(t.id, attBox);
    } catch (e) { alert(e.message); }
    finally { attBtn.disabled = false; }
  };
  const attRow = el("div", "", "row"); attRow.append(file, attBtn);
  card.append(attRow, attBox);
  loadAttachments(t.id, attBox);
  return card;
}
async function loadAttachments(ticketId, box) {
  try {
    const { attachments } = await api(`/api/tickets/${ticketId}/attachments`);
    box.replaceChildren();
    if (attachments.length) box.append(el("strong", "📎 Attachments (admin/agent can download):"));
    attachments.forEach(a => {
      const link = el("a", `⬇ Download ${a.filename} (${Math.max(1, Math.round(a.size / 1024))} KB)`);
      link.href = `/api/attachments/${a.id}`; link.setAttribute("download", a.filename);
      const row = el("div"); row.append(link); box.append(row);
    });
  } catch { /* attachments are optional */ }
}
function renderTickets() {
  const q = $("search").value.trim().toLowerCase();
  const status = $("statusFilter").value, priority = $("priorityFilter").value;
  const list = allTickets.filter(t =>
    (!status || t.status === status) &&
    (!priority || prio(t.priority) === priority) &&
    (!q || (t.text + " " + t.category).toLowerCase().includes(q)));
  const box = $("tickets"); box.replaceChildren();
  if (!list.length) box.append(el("p", "No tickets match. Raise a new ticket to get started.", "hint"));
  list.forEach(t => box.append(ticketCard(t)));
}
$("search").oninput = renderTickets;
$("statusFilter").onchange = renderTickets;
$("priorityFilter").onchange = renderTickets;
$("refresh").onclick = refreshAll;
$("refreshSide").onclick = refreshAll;
$("sample").onchange = e => { $("ticket").value = e.target.value; };

async function uploadAttachment(ticketId, f) {
  const buf = new Uint8Array(await f.arrayBuffer());
  let bin = ""; buf.forEach(b => { bin += String.fromCharCode(b); });
  return api(`/api/tickets/${ticketId}/attachments`, { method: "POST", body: JSON.stringify({
    filename: f.name, content_type: f.type || "text/plain", data_base64: btoa(bin) }) });
}
$("ticketFiles").onchange = () => {
  const files = [...($("ticketFiles").files || [])];
  $("ticketFilesInfo").textContent = files.length
    ? "Selected: " + files.map(f => `${f.name} (${Math.max(1, Math.round(f.size / 1024))} KB)`).join(", ")
    : "";
};
$("submitTicket").onclick = async () => {
  $("ticketError").textContent = "";
  const text = $("ticket").value.trim();
  if (text.length < 3) { $("ticketError").textContent = "Please describe the issue first."; return; }
  const files = [...($("ticketFiles").files || [])];
  if (files.length > 4) { $("ticketError").textContent = "Please attach maximum 4 files."; return; }
  const tooBig = files.find(f => f.size > 2_000_000);
  if (tooBig) { $("ticketError").textContent = `"${tooBig.name}" is over 2 MB.`; return; }
  $("submitTicket").disabled = true;
  try {
    const { ticket } = await api("/api/tickets", { method: "POST",
      body: JSON.stringify({ text, confirm_duplicate: $("submitTicket").dataset.confirmDuplicate === "1" }) });
    delete $("submitTicket").dataset.confirmDuplicate;
    let attached = 0; const failed = [];
    for (const f of files) {
      try { await uploadAttachment(ticket.id, f); attached++; }
      catch { failed.push(f.name); }
    }
    const r = $("result"); r.replaceChildren(); r.classList.remove("hidden");
    const head = el("div");
    head.append(badge(ticket.status, ticket.status), badge(prio(ticket.priority), prio(ticket.priority)), badge(ticket.category, "cat"));
    r.append(head, el("h3", `Ticket #${ticket.id} created`),
      el("p", "Suggested solution: " + ticket.suggested_resolution),
      el("p", "Why: " + ([...(ticket.matched_keywords || []), ...(ticket.priority_reasons || [])].join(" · ") ||
        "low confidence — routed to a human")),
      el("p", ticket.route_to_human ? "Routed to a human analyst. You will be updated by email and phone."
                                    : "An admin/agent will solve it in Tickets after fixing it."));
    if (attached) r.append(el("p", `📎 ${attached} attachment(s) uploaded — admin/agent can see and download them.`));
    if (failed.length) r.append(el("p", "Could not attach: " + failed.join(", ") +
      " (images, PDF, MP4 or text, max 2 MB each). You can attach again from Tickets.", "error"));
    $("ticket").value = ""; $("ticketFiles").value = ""; $("ticketFilesInfo").textContent = "";
    refreshAll();
  } catch (e) {
    if (e.status === 409 && e.detail && e.detail.duplicate_tickets) {
      const r = $("result"); r.replaceChildren(); r.classList.remove("hidden");
      r.append(el("h3", "⚠️ Similar open ticket already exists"),
        el("p", e.message));
      e.detail.duplicate_tickets.forEach(t => r.append(
        el("p", `Existing Ticket #${t.id} (${t.status}, ${t.category}): ${t.text}`)));
      const btn = el("button", "This is a different issue — submit anyway", "btn primary");
      btn.type = "button";
      btn.onclick = () => { $("submitTicket").dataset.confirmDuplicate = "1"; $("submitTicket").click(); };
      const view = el("button", "View my tickets", "btn"); view.type = "button";
      view.onclick = () => showPage("appView", "tickets");
      const row = el("div", "", "row"); row.append(btn, view); r.append(row);
    } else { $("ticketError").textContent = e.message; }
  }
  finally { $("submitTicket").disabled = false; }
};

/* ---------- notifications / updates ---------- */
async function loadNotifications() {
  const { notifications } = await api("/api/notifications");
  const box = $("notifications"); box.replaceChildren();
  if (!notifications.length) box.append(el("p", "No updates yet. Ticket updates will appear here.", "hint"));
  notifications.slice(0, 30).forEach(n => {
    const d = el("div");
    d.append(el("strong", `${n.channel.toUpperCase()} · ${n.status} · `),
      el("span", `${n.subject} → ${n.destination} · ${fmtDate(n.created_at)}`));
    box.append(d);
  });
  const latest = $("latestUpdates"); latest.replaceChildren(); latest.className = "mini-list";
  if (!notifications.length) latest.append(el("div", "No updates yet."));
  notifications.slice(0, 4).forEach(n => latest.append(el("div", `${n.subject} (${n.status})`)));
}

/* ---------- registered users ---------- */
async function loadUsers() {
  try {
    const data = await api("/api/users");
    $("totalUsers").textContent = data.total;
    const box = $("usersList"); box.replaceChildren();
    (data.users || []).forEach(u => {
      const row = el("div", "", "user-row");
      row.append(el("strong", u.name), el("span", u.email), badge(u.role, "cat"));
      box.append(row);
    });
    $("usersNote").textContent = (data.users && data.users.length)
      ? "User list visible to agents and admin only."
      : "For privacy, the full user list is visible to agents and admin only. The total above is live.";
  } catch { $("totalUsers").textContent = "–"; }
}

/* ---------- reviews ---------- */
async function loadReviews() {
  try {
    const { reviews } = await api("/api/reviews");
    const box = $("reviewsList"); box.replaceChildren();
    if (!reviews.length) box.append(el("p", "No user reviews yet. Be the first to leave one.", "hint"));
    reviews.forEach(r => {
      const card = el("article", "", "ticket");
      card.append(el("p", "★".repeat(r.rating) + "☆".repeat(5 - r.rating)),
        el("p", r.text), el("p", `${r.author} · ${fmtDate(r.created_at)}`, "hint"));
      box.append(card);
    });
  } catch { /* reviews optional */ }
}
$("reviewForm").onsubmit = async e => {
  e.preventDefault();
  $("reviewError").textContent = "";
  try {
    await api("/api/reviews", { method: "POST", body: JSON.stringify({
      rating: Number($("reviewRating").value), text: $("reviewText").value.trim() }) });
    $("reviewText").value = ""; loadReviews();
  } catch (err) { $("reviewError").textContent = err.message; }
};

/* ---------- profile ---------- */
function renderProfile() {
  if (!currentUser) return;
  const grid = el("div", "", "profile-grid");
  [["Name", currentUser.name], ["Email", currentUser.email],
   ["Phone", currentUser.phone || "Not added"],
   ["Telegram", currentUser.telegram_chat_id || "Not linked"],
   ["Role", currentUser.role]]
    .forEach(([label, value]) => {
      const d = el("div"); d.append(el("span", label), el("strong", value || "—")); grid.append(d);
    });
  $("profileBox").replaceChildren(grid);
}

/* ---------- assistant ---------- */
function chatMsg(text, who) {
  const m = el("div", text, "msg " + who);
  $("chatLog").append(m); m.scrollIntoView({ block: "nearest" });
}
async function askAssistant(createTicket) {
  const message = $("chatInput").value.trim(); if (!message) return;
  chatMsg(message, "user"); $("chatInput").value = "";
  try {
    const d = await api("/api/assistant/chat", { method: "POST",
      body: JSON.stringify({ message, create_ticket: createTicket }) });
    chatMsg(d.reply + (d.ticket ? ` Ticket #${d.ticket.id} created (${prio(d.ticket.priority)} priority).` : ""), "bot");
    if (d.ticket) refreshAll();
  } catch (e) { chatMsg(e.message, "bot"); }
}
$("chatSend").onclick = () => askAssistant(false);
$("chatTicket").onclick = () => askAssistant(true);
$("chatInput").addEventListener("keydown", e => { if (e.key === "Enter") askAssistant(false); });

/* ---------- boot ---------- */
(async () => {
  await ensureCsrf();
  if (location.pathname === "/signup") showPage("publicView", "signup");
  else if (location.pathname === "/login") showPage("publicView", "signin");
  else if (location.pathname === "/forgot-password") showPage("publicView", "forgot");
  else {
    try {
      const pending = sessionStorage.getItem("itpilot-reset-email");
      if (pending) showResetStep(pending,
        "Welcome back — your code page was kept for you. Enter the code from your email, or send a new code.");
    } catch {}
  }
  try { const { user } = await api("/api/auth/me"); enterApp(user); }
  catch { /* stay on public pages */ }
  setInterval(() => { if (currentUser) refreshAll(); }, 30000);
})();

/* ---------- live queue, email check, public assistant, admin, retry ---------- */
async function loadQueue() {
  try {
    const q = await api("/api/queue");
    const box = $("queueStats"); if (!box) return; box.replaceChildren();
    [["Open tickets", q.open], ["Solved", q.solved], ["Urgent open", q.urgent],
     ["Registered users", q.total_users],
     ["Updates sent", q.notifications.sent], ["Updates failed", q.notifications.failed]]
      .forEach(([label, value]) => { const d = el("div", "", "stat");
        d.append(el("span", label), el("strong", String(value))); box.append(d); });
    const recent = $("queueRecent"); recent.replaceChildren();
    if (!q.recent_tickets.length) recent.append(el("div", "No tickets yet."));
    q.recent_tickets.forEach(t => { const row = el("div");
      row.append(badge(t.status, t.status), badge(prio(t.priority), prio(t.priority)),
        el("span", " " + t.category)); recent.append(row); });
    $("queueUpdated").textContent = "Updated " + new Date().toLocaleTimeString("en-GB");
    const mock = { mockTotal: q.total_tickets, mockOpen: q.open, mockSolved: q.solved };
    Object.entries(mock).forEach(([id, v]) => { if ($(id)) $(id).textContent = v; });
  } catch { /* queue is best-effort */ }
}
loadQueue(); setInterval(loadQueue, 5000);

const checkEmailBtn = $("checkEmail");
if (checkEmailBtn) checkEmailBtn.onclick = async () => {
  const email = $("signupEmail").value.trim();
  const out = $("checkEmailResult");
  if (!email) { out.textContent = "Enter your email first."; return; }
  await ensureCsrf();
  try { const d = await api("/api/auth/check-email", { method: "POST", body: JSON.stringify({ email }) });
    if (d.already_signed_in) {
      out.textContent = "✅ " + (d.message || "Already signed in.");
    } else if (d.registered) {
      out.replaceChildren();
      out.append(el("strong", "Already registered. "),
        el("span", "This email already has an account. Please sign in, or use forgot password. "));
      const btn = el("button", "Sign in", "linklike"); btn.type = "button";
      btn.onclick = () => { const le = document.querySelector("#loginForm input[name=email]");
        if (le) le.value = email; showPage("publicView", "signin"); };
      out.append(btn);
    } else {
      out.textContent = "Good news — this email is not registered yet. You can create your account.";
    }
  } catch (e) { out.textContent = e.message; }
};

async function askPublicAssistant() {
  const input = $("pubChatInput"), message = input.value.trim(); if (!message) return;
  const log = $("pubChatLog");
  log.append(el("div", message, "msg user")); input.value = "";
  await ensureCsrf();
  try { const d = await api("/api/assistant/public-chat", { method: "POST", body: JSON.stringify({ message }) });
    log.append(el("div", d.reply, "msg bot"));
  } catch (e) { log.append(el("div", e.message, "msg bot")); }
}
if ($("pubChatSend")) { $("pubChatSend").onclick = askPublicAssistant;
  $("pubChatInput").addEventListener("keydown", e => { if (e.key === "Enter") askPublicAssistant(); }); }

/* chat history reload + admin + updates retry/test, hooked into refresh */
const _enterApp = enterApp;
enterApp = function(user) {
  _enterApp(user);
  $("adminNav").classList.toggle("hidden", !(user.role === "admin" || user.role === "agent"));
  api("/api/assistant/history").then(({ messages }) => {
    if (messages.length) { $("chatLog").replaceChildren();
      messages.forEach(m => chatMsg(m.text, m.role === "user" ? "user" : "bot")); }
  }).catch(() => {});
  if (user.role === "admin" || user.role === "agent") loadAdmin();
};
async function loadAdmin() {
  try {
    const [{ tickets }, usersData] = await Promise.all([api("/api/tickets"), api("/api/users")]);
    const box = $("adminTickets"); box.replaceChildren();
    if (!tickets.length) box.append(el("p", "No tickets yet.", "hint"));
    tickets.forEach(t => box.append(ticketCard(t)));
    const ub = $("adminUsers"); ub.replaceChildren();
    (usersData.users || []).forEach(u => {
      const row = el("div", "", "user-row");
      row.append(el("strong", u.name), el("span", u.email), badge(u.role, "cat"));
      if (currentUser && currentUser.role === "admin") {
        const sel = document.createElement("select");
        ["user", "agent", "admin"].forEach(r => { const o = el("option", r); o.value = r;
          if (r === u.role) o.selected = true; sel.append(o); });
        sel.setAttribute("aria-label", `Role for ${u.email}`);
        sel.onchange = async () => { try {
          await api(`/api/admin/users/${u.id}/role`, { method: "PATCH", body: JSON.stringify({ role: sel.value }) });
          loadAdmin(); } catch (e) { alert(e.message); } };
        row.append(sel);
      }
      ub.append(row);
    });
    if (currentUser && currentUser.role === "admin") {
      const { audit } = await api("/api/admin/audit");
      const ab = $("auditLog"); ab.replaceChildren();
      audit.slice(0, 30).forEach(a => ab.append(el("div",
        `${fmtDate(a.created_at)} · ${a.action} · ${a.detail || ""}`)));
    } else { $("auditLog").textContent = "Audit log is admin only."; }
  } catch (e) { $("adminTickets").textContent = e.message; }
}
document.querySelectorAll("[data-page-btn]").forEach(b =>
  b.addEventListener("click", () => { if (b.dataset.pageBtn === "admin") loadAdmin(); }));

const _loadNotifications = loadNotifications;
loadNotifications = async function() {
  await _loadNotifications();
  try {
    const { notifications } = await api("/api/notifications");
    const counts = { queued: 0, sent: 0, failed: 0, logged: 0 };
    notifications.forEach(n => { counts[n.status] = (counts[n.status] || 0) + 1; });
    const box = $("updateCounts"); box.replaceChildren();
    [["Queued", counts.queued], ["Sent", counts.sent], ["Failed", counts.failed], ["Logged", counts.logged]]
      .forEach(([label, value]) => { const d = el("div", "", "stat");
        d.append(el("span", label), el("strong", String(value))); box.append(d); });
    const list = $("notifications");
    [...list.children].forEach((row, i) => {
      const n = notifications[i]; if (!n) return;
      if (n.detail) row.append(el("div", n.detail, "hint"));
      if (n.status === "failed" || n.status === "logged") {
        const btn = el("button", "Retry", "btn small ghost"); btn.type = "button";
        btn.onclick = async () => { btn.disabled = true;
          try { await api(`/api/notifications/${n.id}/retry`, { method: "POST", body: "{}" });
            loadNotifications(); } catch (e) { alert(e.message); btn.disabled = false; } };
        row.append(btn);
      }
    });
  } catch { /* counts optional */ }
};
if ($("testDelivery")) $("testDelivery").onclick = async () => {
  $("testDeliveryResult").textContent = "Sending test…";
  try { const d = await api("/api/notifications/test", { method: "POST", body: "{}" });
    $("testDeliveryResult").textContent = d.notifications.map(n =>
      `${n.channel}: ${n.status}${n.detail ? " (" + n.detail + ")" : ""}`).join(" · ");
    loadNotifications();
  } catch (e) { $("testDeliveryResult").textContent = e.message; }
};

if ($("loadDemo")) $("loadDemo").onclick = () => {
  const btn = $("loadDemo"), video = $("demoVideo");
  // Direct play inside the tap (iPhone Safari requires the user gesture);
  // the MP4 is served from /demo-video.mp4 with Range support.
  const p = video.play();
  if (p) p.then(() => { btn.textContent = "▶ Playing demo video"; })
    .catch(() => { btn.textContent = "▶ Tap the video to play"; video.focus(); });
};

// Meta APIs status (honest, env-based) on Contact page
(async () => {
  const box = document.getElementById("metaStatus");
  if (!box) return;
  try {
    const r = await fetch("/api/meta-status");
    const d = await r.json();
    const names = {whatsapp_business_cloud_api:"WhatsApp Business Cloud API",
      meta_graph_api:"Meta Graph API", facebook_page:"Facebook Page",
      instagram:"Instagram", sms_works:"The SMS Works (SMS fallback)"};
    box.textContent = Object.entries(d.meta_apis || {}).map(([k,v]) =>
      `${names[k] || k}: ${v.configured ? "✅ configured" : "⚪ not configured"}`).join(" · ");
  } catch { box.textContent = "Meta APIs status unavailable."; }
})();


/* ---------- free unlimited updates: Web Push + Telegram ---------- */
function urlB64ToUint8Array(base64String) {
  const padding = "=".repeat((4 - base64String.length % 4) % 4);
  const base64 = (base64String + padding).replace(/-/g, "+").replace(/_/g, "/");
  const raw = atob(base64);
  return Uint8Array.from([...raw].map(c => c.charCodeAt(0)));
}
async function swRegistration() {
  if (!("serviceWorker" in navigator)) return null;
  return navigator.serviceWorker.register("/sw.js", { scope: "/" });
}
async function refreshPushStatus() {
  const box = $("pushStatus"); if (!box || !currentUser) return;
  try {
    const d = await api("/api/push/status");
    const tg = $("telegramChatId");
    if (tg && document.activeElement !== tg) tg.value = d.telegram.chat_id || "";
    const tgs = $("telegramStatus");
    if (tgs) tgs.textContent = d.telegram.configured
      ? (d.telegram.linked ? "Telegram linked ✅" : "Telegram bot ready — link your chat ID.")
      : "Telegram bot not configured on server yet (chat ID can still be saved).";
    if (!("serviceWorker" in navigator) || !("PushManager" in window)) {
      box.textContent = "This browser does not support Web Push. On iPhone, add IT Pilot to the Home Screen first, then enable notifications.";
      return;
    }
    const reg = await swRegistration();
    const sub = reg ? await reg.pushManager.getSubscription() : null;
    $("disablePush").classList.toggle("hidden", !sub);
    box.textContent = sub
      ? `✅ Notifications enabled on this device (${d.web_push.subscribed_devices} device(s) subscribed). Free and unlimited.`
      : (Notification.permission === "denied"
          ? "Notifications are blocked in this browser's settings. Allow notifications for this site, then tap Enable."
          : "Notifications not enabled on this device yet. Tap Enable notifications — free and unlimited.");
  } catch (e) { box.textContent = "Notification status unavailable: " + e.message; }
}
if ($("enablePush")) $("enablePush").onclick = async () => {
  const box = $("pushStatus");
  try {
    if (!("serviceWorker" in navigator) || !("PushManager" in window)) {
      box.textContent = "This browser does not support Web Push. On iPhone, add IT Pilot to the Home Screen first.";
      return;
    }
    box.textContent = "Enabling notifications…";
    const permission = await Notification.requestPermission();
    if (permission !== "granted") {
      box.textContent = "Notification permission was not granted. Allow notifications for this site, then try again.";
      return;
    }
    const d = await api("/api/push/status");
    if (!d.web_push.configured || !d.web_push.public_key) {
      box.textContent = "Web Push is not configured on the server yet.";
      return;
    }
    const reg = await swRegistration();
    await navigator.serviceWorker.ready;
    let sub = await reg.pushManager.getSubscription();
    if (!sub) sub = await reg.pushManager.subscribe({
      userVisibleOnly: true,
      applicationServerKey: urlB64ToUint8Array(d.web_push.public_key) });
    const saved = await api("/api/push/subscribe", { method: "POST",
      body: JSON.stringify(sub.toJSON()) });
    box.textContent = "✅ " + saved.message + " Sending a test…";
    const t = await api("/api/push/test", { method: "POST", body: "{}" });
    box.textContent = `✅ Notifications enabled (${saved.subscribed_devices} device(s)). Test: ${t.notification.status}.`;
    refreshPushStatus();
  } catch (e) { box.textContent = "Could not enable notifications: " + e.message; }
};
if ($("testPush")) $("testPush").onclick = async () => {
  const box = $("pushStatus");
  try {
    const t = await api("/api/push/test", { method: "POST", body: "{}" });
    box.textContent = `Test notification: ${t.notification.status} — ${t.notification.detail}`;
  } catch (e) { box.textContent = e.message; }
};
if ($("disablePush")) $("disablePush").onclick = async () => {
  const box = $("pushStatus");
  try {
    const reg = await swRegistration();
    const sub = reg ? await reg.pushManager.getSubscription() : null;
    if (sub) {
      await api("/api/push/unsubscribe", { method: "POST",
        body: JSON.stringify({ endpoint: sub.endpoint }) });
      await sub.unsubscribe();
    }
    box.textContent = "Notifications disabled on this device.";
    refreshPushStatus();
  } catch (e) { box.textContent = e.message; }
};
if ($("telegramForm")) $("telegramForm").onsubmit = async e => {
  e.preventDefault();
  const out = $("telegramStatus");
  try {
    const d = await api("/api/profile/telegram", { method: "PUT",
      body: JSON.stringify({ chat_id: $("telegramChatId").value.trim() }) });
    if (currentUser) currentUser.telegram_chat_id = d.user.telegram_chat_id;
    renderProfile();
    out.textContent = d.detail;
  } catch (err) { out.textContent = err.message; }
};
const _enterAppPush = enterApp;
enterApp = function(user) { _enterAppPush(user); refreshPushStatus(); };
swRegistration().catch(() => {});

// Free channels status (honest, env/DB-based) on Contact page
(async () => {
  const box = document.getElementById("freeStatus");
  if (!box) return;
  try {
    const r = await fetch("/api/meta-status");
    const d = await r.json();
    const names = {web_push: "Web Push notifications", telegram: "Telegram Bot API"};
    box.textContent = Object.entries(d.free_channels || {}).map(([k, v]) =>
      `${names[k] || k}: ${v.configured ? "✅ configured (free, unlimited)" : "⚪ not configured"}`).join(" · ");
  } catch { box.textContent = "Free channels status unavailable."; }
})();
