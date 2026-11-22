/* Loaded by the generated service worker. Never cache private notification data. */
self.addEventListener('push', function (event) {
  var payload = {};
  try { payload = event.data ? event.data.json() : {}; } catch (error) { /* Generic alert below. */ }
  var url = '/';
  if (typeof payload.url === 'string' && /^\/album\/\d+(?:\?|$)/.test(payload.url)) url = payload.url;
  event.waitUntil(self.registration.showNotification(payload.title || 'New photos', {
    body: payload.body || 'New photos were added to an album you can access.',
    icon: '/icons/icon-192.png',
    badge: '/icons/icon-192.png',
    tag: payload.tag || 'photoalbum-upload',
    data: { url: url },
  }));
});

self.addEventListener('notificationclick', function (event) {
  event.notification.close();
  var target = new URL(event.notification.data && event.notification.data.url || '/', self.location.origin);
  if (target.origin !== self.location.origin) target = new URL('/', self.location.origin);
  event.waitUntil(self.clients.matchAll({ type: 'window', includeUncontrolled: true }).then(function (windows) {
    for (var i = 0; i < windows.length; i++) {
      if (new URL(windows[i].url).origin === self.location.origin) {
        return windows[i].navigate(target.href).then(function (client) { return client && client.focus(); });
      }
    }
    return self.clients.openWindow(target.href);
  }));
});
