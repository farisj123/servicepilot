/* IT Pilot service worker — free Web Push notifications.
   © 2026 Faris Ali Javed */
"use strict";
self.addEventListener("install", event => { self.skipWaiting(); });
self.addEventListener("activate", event => {
  event.waitUntil(self.clients.claim());
});
self.addEventListener("push", event => {
  let data = {};
  try { data = event.data ? event.data.json() : {}; } catch (e) {
    data = { title: "IT Pilot", body: event.data ? event.data.text() : "" };
  }
  const title = data.title || "IT Pilot update";
  event.waitUntil(self.registration.showNotification(title, {
    body: data.body || "",
    icon: "/static/demo-poster.svg",
    badge: "/static/demo-poster.svg",
    data: { url: data.url || "/dashboard" },
  }));
});
self.addEventListener("notificationclick", event => {
  event.notification.close();
  const url = (event.notification.data && event.notification.data.url) || "/dashboard";
  event.waitUntil(
    self.clients.matchAll({ type: "window", includeUncontrolled: true })
      .then(clients => {
        for (const client of clients) {
          if ("focus" in client) { client.navigate(url); return client.focus(); }
        }
        return self.clients.openWindow(url);
      }));
});
