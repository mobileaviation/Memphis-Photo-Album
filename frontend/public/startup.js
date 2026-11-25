/* Deliberately classic ES5: the recovery screen must work even if app JS fails. */
(function () {
  var ready = false;
  var panel = document.getElementById('app-recovery');
  var detail = document.getElementById('app-recovery-detail');
  var status = document.getElementById('app-recovery-status');
  var base = '/';
  try {
    var script = document.currentScript;
    if (!script) {
      var scripts = document.getElementsByTagName('script');
      for (var i = 0; i < scripts.length; i++) {
        if (scripts[i].src && /\/startup\.js(?:[?#]|$)/.test(scripts[i].src)) {
          script = scripts[i];
          break;
        }
      }
    }
    if (script && script.src) {
      base = new URL('.', script.src).pathname;
    }
  } catch (error) { /* Keep the root path. */ }
  var dutch = false;
  var translations = {
    'Let’s get your album open': 'Laten we je album openen',
    'The app could not finish loading. This can happen after an update or when cached files are out of date.': 'De app kon niet volledig laden. Dit kan gebeuren na een update of als opgeslagen app-bestanden verouderd zijn.',
    'Reload app': 'App opnieuw laden',
    'Refresh app files': 'App-bestanden vernieuwen',
    'Refreshing app files does not delete your photos, albums, or account.': 'Het vernieuwen van app-bestanden verwijdert je foto’s, albums en account niet.',
    'Please check your connection and try reloading.': 'Controleer je verbinding en probeer opnieuw te laden.',
    'An app file could not be loaded.': 'Een app-bestand kon niet worden geladen.',
    'An app update changed a required file. Refresh app files to continue.': 'Door een update is een benodigd bestand gewijzigd. Vernieuw de app-bestanden om verder te gaan.',
    'The app is taking longer than expected to start.': 'Het opstarten van de app duurt langer dan verwacht.',
    'Checking the connection…': 'Verbinding controleren…',
    'The server cannot be reached.': 'De server is niet bereikbaar.',
    'Refreshing app files…': 'App-bestanden vernieuwen…',
    'Reconnect to the server and try again.': 'Maak opnieuw verbinding met de server en probeer het nog eens.'
  };
  function translate(text) { return dutch && translations[text] || text; }
  function updateLanguage() {
    var choice;
    try { choice = window.localStorage.getItem('memphis.language'); } catch (error) { /* Private browser. */ }
    if (choice !== 'nl' && choice !== 'en') {
      var languages = navigator.languages || [navigator.language || 'en'];
      choice = 'en';
      for (var i = 0; i < languages.length; i++) {
        var base = String(languages[i]).toLowerCase().split('-')[0];
        if (base === 'nl' || base === 'en') { choice = base; break; }
      }
    }
    dutch = choice === 'nl';
    if (!panel) return;
    panel.querySelector('h1').textContent = translate('Let’s get your album open');
    panel.querySelector('p').textContent = translate('The app could not finish loading. This can happen after an update or when cached files are out of date.');
    document.getElementById('app-reload').textContent = translate('Reload app');
    document.getElementById('app-repair').textContent = translate('Refresh app files');
    status.textContent = translate('Refreshing app files does not delete your photos, albums, or account.');
  }
  updateLanguage();
  window.addEventListener('memphis-languagechange', updateLanguage);

  function show(message) {
    if (!panel) return;
    panel.hidden = false;
    detail.textContent = String(translate(message || 'Please check your connection and try reloading.')).slice(0, 500);
  }

  window.memphisRecovery = {
    show: show,
    ready: function () { ready = true; panel.hidden = true; }
  };
  window.addEventListener('error', function (event) {
    if (!ready) show(event.message || 'An app file could not be loaded.');
  }, true);
  window.addEventListener('unhandledrejection', function (event) {
    if (!ready) show(event.reason && event.reason.message);
  });
  window.addEventListener('vite:preloadError', function (event) {
    event.preventDefault();
    show('An app update changed a required file. Refresh app files to continue.');
  });
  window.setTimeout(function () {
    if (!ready) show('The app is taking longer than expected to start.');
  }, 20000);

  document.getElementById('app-reload').onclick = function () { window.location.reload(); };
  document.getElementById('app-repair').onclick = function () {
    var button = this;
    button.disabled = true;
    status.textContent = translate('Checking the connection…');
    // Do not discard working offline files if the server cannot be reached.
    fetch(base + 'api/health', { cache: 'no-store' }).then(function (response) {
      if (!response.ok) throw new Error('The server cannot be reached.');
      status.textContent = translate('Refreshing app files…');
      var unregister = Promise.resolve();
      if ('serviceWorker' in navigator) {
        unregister = navigator.serviceWorker.getRegistrations().then(function (registrations) {
          return Promise.all(registrations.map(function (registration) {
            var worker = registration.active || registration.waiting || registration.installing;
            if (worker && new URL(worker.scriptURL).pathname === base + 'sw.js') return registration.unregister();
          }));
        });
      }
      return unregister.then(function () {
        if (!('caches' in window)) return;
        return caches.keys().then(function (keys) {
          return Promise.all(keys.filter(function (key) {
            return key.indexOf('memphis-photo-album') !== -1;
          }).map(function (key) { return caches.delete(key); }));
        });
      });
    }).then(function () {
      window.location.reload();
    }).catch(function (error) {
      status.textContent = translate(error.message || 'Reconnect to the server and try again.');
      button.disabled = false;
    });
  };
}());
