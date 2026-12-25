"use strict";
/* AI IT Helpdesk UI. All user text rendered with textContent (XSS-safe).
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
  if (!res.ok) throw new Error(data.detail || "Something went wrong. Please try again.");
  return data;
}
const el = (tag, text, cls) => { const n = document.createElement(tag); if (text) n.textContent = text; if (cls) n.className = cls; return n; };
const badge = (text, cls) => el("span", text, "badge " + cls);

/* --- auth --- */
function showAuth(signup) {
  $("loginForm").classList.toggle("hidden", signup);
  $("signupForm").classList.toggle("hidden", !signup);
  $("tabLogin").classList.toggle("active", !signup);
  $("tabSignup").classList.toggle("active", signup);
  $("tabLogin").setAttribute("aria-selected", String(!signup));
  $("tabSignup").setAttribute("aria-selected", String(signup));
}
$("tabLogin").onclick = () => showAuth(false);
$("tabSignup").onclick = () => showAuth(true);
if (location.pathname === "/signup") showAuth(true);

async function ensureCsrf() { if (!csrf()) await api("/api/auth/csrf"); }
async function authSubmit(formId, path) {
  $("authError").textContent = "";
  await ensureCsrf();
  const body = Object.fromEntries(new FormData($(formId)).entries());
  try { const { user } = await api(path, { method: "POST", body: JSON.stringify(body) }); enterApp(user); }
  catch (e) { $("authError").textContent = e.message; }
}
$("loginForm").onsubmit = e => { e.preventDefault(); authSubmit("loginForm", "/api/auth/login"); };
$("signupForm").onsubmit = e => { e.preventDefault(); authSubmit("signupForm", "/api/auth/signup"); };
$("logout").onclick = async () => { await api("/api/auth/logout", { method: "POST", body: "{}" }); location.href = "/login"; };

function enterApp(user) {
  $("authView").classList.add("hidden"); $("appView").classList.remove("hidden");
  $("logout").classList.remove("hidden");
  $("who").textContent = `${user.name} · ${user.role}`;
  refreshAll();
}

/* --- dashboard --- */
async function refreshAll() { await Promise.all([loadStats(), loadTickets(), loadNotifications()]); }
async function loadStats() {
  const s = await api("/api/stats"); const box = $("stats"); box.replaceChildren();
  [["Total tickets", s.total], ["Open", s.open], ["Solved", s.solved], ["Routed to human", s.route_to_human]]
    .forEach(([label, value]) => { const d = el("div", "", "stat"); d.append(el("span", label), el("strong", String(value))); box.append(d); });
}
function ticketCard(t) {
  const card = el("article", "", "ticket");
  const head = el("div"); head.append(badge(t.status, t.status), badge(t.priority, t.priority), badge(t.category, "cat"));
  card.append(head, el("h3", `Ticket #${t.id}`), el("p", t.text),
    el("p", "Suggested solution: " + t.suggested_resolution),
    el("p", `Confidence ${Math.round(t.confidence * 100)}% · ${new Date(t.created_at).toLocaleString("en-GB")}`));
  const btn = el("button", t.status === "open" ? "Mark solved" : "Reopen", "btn");
  btn.type = "button";
  btn.onclick = async () => {
    await api(`/api/tickets/${t.id}`, { method: "PATCH",
      body: JSON.stringify({ status: t.status === "open" ? "solved" : "open" }) });
    refreshAll();
  };
  card.append(btn); return card;
}
async function loadTickets() {
  const q = encodeURIComponent($("search").value.trim());
  const status = encodeURIComponent($("statusFilter").value);
  const { tickets } = await api(`/api/tickets?q=${q}&status=${status}`);
  const box = $("tickets"); box.replaceChildren();
  if (!tickets.length) box.append(el("p", "No tickets yet. Submit your first ticket.", "hint"));
  tickets.forEach(t => box.append(ticketCard(t)));
}
async function loadNotifications() {
  const { notifications } = await api("/api/notifications");
  const box = $("notifications"); box.replaceChildren();
  if (!notifications.length) box.append(el("p", "No notifications yet.", "hint"));
  notifications.slice(0, 10).forEach(n =>
    box.append(el("div", `${n.channel.toUpperCase()} → ${n.destination} · ${n.status} · ${n.subject}`)));
}
$("refresh").onclick = refreshAll;
$("search").oninput = loadTickets; $("statusFilter").onchange = loadTickets;
$("sample").onchange = e => { $("ticket").value = e.target.value; };

$("submitTicket").onclick = async () => {
  $("ticketError").textContent = "";
  const text = $("ticket").value.trim();
  if (text.length < 3) { $("ticketError").textContent = "Please describe the issue first."; return; }
  try {
    const { ticket } = await api("/api/tickets", { method: "POST", body: JSON.stringify({ text }) });
    const r = $("result"); r.replaceChildren(); r.classList.remove("hidden");
    const head = el("div"); head.append(badge(ticket.status, ticket.status), badge(ticket.priority, ticket.priority), badge(ticket.category, "cat"));
    r.append(head, el("h3", `Ticket #${ticket.id} created`),
      el("p", "Suggested solution: " + ticket.suggested_resolution),
      el("p", "Why: " + ([...ticket.matched_keywords, ...ticket.priority_reasons].join(" · ") || "low confidence — routed to a human")),
      el("p", ticket.route_to_human ? "Routed to a human analyst." : "You can mark it solved in your history if this fixes it."));
    $("ticket").value = ""; refreshAll();
  } catch (e) { $("ticketError").textContent = e.message; }
};

/* --- AI assistant chat --- */
function chatMsg(text, who) { const m = el("div", text, "msg " + who); $("chatLog").append(m); m.scrollIntoView({ block: "nearest" }); }
async function askAssistant(createTicket) {
  const message = $("chatInput").value.trim(); if (!message) return;
  chatMsg(message, "user"); $("chatInput").value = "";
  try {
    const d = await api("/api/assistant/chat", { method: "POST",
      body: JSON.stringify({ message, create_ticket: createTicket }) });
    chatMsg(d.reply + (d.ticket ? ` Ticket #${d.ticket.id} created.` : ""), "bot");
    if (d.ticket) refreshAll();
  } catch (e) { chatMsg(e.message, "bot"); }
}
$("chatSend").onclick = () => askAssistant(false);
$("chatTicket").onclick = () => askAssistant(true);
$("chatInput").addEventListener("keydown", e => { if (e.key === "Enter") askAssistant(false); });

/* --- boot --- */
(async () => {
  await ensureCsrf();
  try { const { user } = await api("/api/auth/me"); enterApp(user); }
  catch { /* stay on login */ chatMsg("Hello! Log in, then ask me an IT question.", "bot"); }
})();
