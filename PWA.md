# Mobile installation

Build the frontend with `npm ci` and `npm run build` from `frontend/`.
Run `python run.py` from `backend/`; it serves the built app and PWA files.

## HTTPS is required on phones

Expose the app through a trusted HTTPS reverse proxy or HTTPS hosting service.
Forward `/`, `/api/`, `/sw.js`, `/manifest.webmanifest`, `/assets/` and `/icons/`
to the backend, preserving their paths. Do not cache `/api/` responses at the proxy.
No separate mobile app store package is needed.

For a sub-path deployment such as `/photos/`, build the frontend with
`MEMENTOS_BASE_PATH=/photos/`, redirect `/photos` to `/photos/`, and forward
`/photos/` to the backend after stripping that prefix. The service worker scope,
manifest and asset URLs then stay under `/photos/`. A build targets one base
path; serve it at either the root or the configured sub-path, not both.

On Linux, `deploy/deploy-linux.sh` configures nginx and can obtain a Let's Encrypt
certificate in the same run; see [DEPLOY.md](DEPLOY.md).

`http://localhost:8000` is allowed for development on the same device.
`http://192.168.x.x:8000` (or another plain HTTP LAN address) is **not** a secure
context on a phone and will not enable service workers/PWA installation.
This change does not provision HTTPS certificates or a public domain.

## Install

- **Android / Chrome:** Visit the HTTPS site. Use **Install app** when offered,
  or the browser menu's **Install app / Add to Home screen** option.
- **iPhone / iPad:** Open the HTTPS site in Safari. Choose **Share → Add to Home
  Screen → Add**. Leave **Open as Web App** enabled if that option is shown.
- Launch **MeMenTos** from the Home Screen. It opens in standalone mode and uses
  the same server, role permissions and login as the website.

The in-app offer is hidden in standalone mode. Browser install eligibility and
prompt timing vary; a dismissed prompt may not be immediately offered again.

## Offline and updates

Only public build files and icons are precached. Authenticated API responses,
photos, GPS data and external map tiles are **not** cached by the service worker.
Offline, the app shell opens with a connection notice; browsing/uploading photos
requires a connection. Authentication and album access still require the server.

After deployment, a new service worker waits rather than interrupting the user.
**Update now** activates it and reloads the app; finish uploads/edits first.
Serve `sw.js`, `manifest.webmanifest` and HTML with revalidation, not immutable
cache headers. Hashed `/assets/` files may use long-lived caching.

PWA generation is enabled for production builds, not Vite's development server.
Icons can be regenerated with `python frontend/scripts/generate_icons.py`.

## New-photo notifications

The bell in the app opens the notification inbox. Every successful upload batch
creates one notification for each active user who can access that album,
including administrators and the uploader. Failed uploads create no alerts.
Tapping a new notification opens the first successfully uploaded photo in that
batch. Notifications created before photo links were introduced, or whose first
photo has been deleted, open the album instead.
The unread badge refreshes while the app is visible (up to 30 seconds), or when
the inbox is opened/refreshed. Historical uploads are not backfilled.

Choose **Enable on this device** in the inbox and allow notifications to receive
phone alerts while the app is closed. Each device must opt in separately.
iPhone/iPad requires iOS 16.4+ and installation on the Home Screen. HTTPS is
required. Notification text may reveal album names on the device's lock screen.
Users without push permission still receive in-app notifications.

The backend persists upload notifications and retries failed push delivery up to
three times, rechecking current album access before sending. Delivery is
best-effort and depends on the phone/browser's push service and settings. The
backend must remain running; a sleeping PC or stopped tunnel interrupts access.
The worker checks pending messages every 15 seconds. Expired subscriptions are
removed automatically. Signing out unsubscribes that device when possible.

The VAPID signing key is generated once in `backend/.vapid-private.pem`. Keep it
private and back it up; do not regenerate it on each deployment. Set
`VAPID_PRIVATE_KEY_FILE` to override its location and `VAPID_SUBJECT` to a contact
such as `mailto:you@example.com`. Install the updated backend requirements too.
If the temporary HTTPS tunnel URL changes, open the new URL and enable phone
notifications again: browser subscriptions are tied to the site's origin.

## Language

The app supports Dutch and English. On first visit it uses the first supported
language in the browser's preferred-language list; other languages fall back to
English. Switch using the language selector on the sign-in page, in the footer,
or in the mobile menu. Your explicit choice is saved on that device. Choose
**Browser language / Browsertaal** to follow the browser again.

Interface text, dates, numbers and notifications follow the selected language.
User-entered album/category names, captions and descriptions are never translated.
Push subscriptions remember the device's language and are updated when you switch.
