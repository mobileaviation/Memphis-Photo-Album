/* Loaded by the generated service worker. Never cache private notification data. */
(function () {
  var scopeUrl = (self.registration && self.registration.scope) || (self.location.origin + '/');
  if (scopeUrl.charAt(scopeUrl.length - 1) !== '/') scopeUrl += '/';
  var scopePath = '/';
  try {
    scopePath = new URL(scopeUrl, self.location.origin).pathname;
  } catch (error) { /* Keep the root path. */ }
  if (scopePath.charAt(scopePath.length - 1) !== '/') scopePath += '/';

  function appPath(path) {
    return scopePath + String(path || '').replace(/^\//, '');
  }

  self.addEventListener('push', function (event) {
    var payload = {};
    try { payload = event.data ? event.data.json() : {}; } catch (error) { /* Generic alert below. */ }
    var url = scopePath;
    if (typeof payload.url === 'string' && /^\/album\/\d+(?:[?#]|$)/.test(payload.url)) url = appPath(payload.url);
    event.waitUntil(self.registration.showNotification(payload.title || 'New photos', {
      body: payload.body || 'New photos were added to an album you can access.',
      icon: new URL('icons/icon-192.png', scopeUrl).href,
      badge: new URL('icons/icon-192.png', scopeUrl).href,
      tag: payload.tag || 'photoalbum-upload',
      data: { url: url },
    }));
  });

  self.addEventListener('notificationclick', function (event) {
    event.notification.close();
    var target;
    try {
      target = new URL(event.notification.data && event.notification.data.url || scopePath, self.location.origin);
    } catch (error) {
      target = new URL(scopePath, self.location.origin);
    }
    if (target.origin !== self.location.origin) target = new URL(scopePath, self.location.origin);
    event.waitUntil(self.clients.matchAll({ type: 'window', includeUncontrolled: true }).then(function (windows) {
      for (var i = 0; i < windows.length; i++) {
        var windowUrl = new URL(windows[i].url);
        if (windowUrl.origin === self.location.origin && windowUrl.pathname.indexOf(scopePath) === 0) {
          return windows[i].navigate(target.href).then(function (client) { return client && client.focus(); });
        }
      }
      return self.clients.openWindow(target.href);
    }));
  });
}());
