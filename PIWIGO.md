# Piwigo import

Administrators can open **Albums → Import from Piwigo**, or the equivalent entry
under the account button/mobile menu. Members and viewers cannot use the API or
import screen.

1. Enter the Piwigo **base gallery URL**, such as `https://photos.example.com/piwigo/`.
   A URL ending in `ws.php` is accepted. Do not paste a category/picture URL with
   query parameters.
   Open MeMenTos itself over HTTPS (or localhost on the same PC) before sending
   private Piwigo credentials; the connection to this app must be secure too.
2. Optionally enter a Piwigo account that can read the categories and originals.
   Leave credentials empty for a public gallery. Choose **Connect and load categories**.
3. Select one or more categories. **Include subcategories** is enabled by default;
   overlapping selections are imported only once.
4. Choose an existing destination MeMenTos album and check its access permissions.
5. Choose whether to send one upload notification to album users at completion,
   then choose **Start import**.

The importer uses only Piwigo's login and read APIs. It does not edit/delete source
media, categories, tags or users. It copies originals locally, rather than linking
to Piwigo thumbnails. The Piwigo account must be allowed to retrieve those files.

## What is preserved

- Category names, descriptions, ordering and selected parent/child structure.
  Selected categories whose parents are not included become top-level categories
  in the destination album.
- Photo/video titles, plain-text descriptions, tags and capture dates when exposed
  by Piwigo; available camera/GPS EXIF is extracted from original still images.
- Supported video formats use the same validation, transcoding, thumbnail creation
  and limits as ordinary video uploads. Unsupported media are reported as errors.

MeMenTos has one category per media item. If a Piwigo image belongs to two selected
categories, it is copied once into each category. These associations are tracked
separately. Live Photo plugin-specific pairings are not reconstructed automatically;
an image and a video exposed separately by Piwigo remain separate items.

Photographer credit uses Piwigo's photo `author` first. If it is empty, the importer
tries to resolve the original `added_by` uploader using the read-only user API,
requesting only their username. This may require Piwigo administrator access;
unavailable names do not prevent importing. The source name is displayed instead
of the importing administrator, whose account remains recorded internally. No
MeMenTos accounts are created or matched from these names.

Piwigo user accounts, permissions, ratings, comments, favorites and private-category
rules are **not** migrated. **Imported items follow the destination MeMenTos album's
access permissions**, including any users already assigned to that album.

Explicit person labels from a source/plugin `people` list can be preserved as
photo metadata. Imports never run face detection or identity matching. See
[face detection and manual labels](FACES.md).

## Progress, cancellation and retries

Jobs run on the server; you may leave the page and return through **Import history**.
Keep the API/PC running. A maximum of 10,000 category/media associations is allowed
per job, with up to 500 directly selected category IDs (descendants can be included).
Run larger galleries in batches. Each administrator has one active import; the
server queues up to five jobs and processes one at a time.

Cancellation takes effect between network/conversion operations. Successfully
imported items and created categories remain; an unfinished item is cleaned up.
Errors are counted and the first 100 details are displayed. Failed file downloads
do not discard successful items. Fatal API/session failures stop the job.

Reconnect and start the selection again to retry. Persistent source-ID mappings
skip already imported associations in the same destination album. Local edits,
renames and moves are not overwritten. This is an importer, not an ongoing sync;
subsequent source edits to completed items are not reapplied. Retrying can fill in
missing photographer/uploader credit without downloading the media again or
overwriting existing credit. Unrelated local
categories with the same name are not merged; a Piwigo suffix is added instead.

Connections and Piwigo cookies stay only in server memory and expire for reuse
after 30 idle minutes. Passwords are not written to the database, import history,
browser storage or logs. A server restart ends these source sessions. Interrupted
jobs are marked failed; reconnect and retry to skip their completed items.

## LAN sources and separate file hosts

Public Piwigo hosts work without extra configuration. Private/loopback hosts require
explicit trust in `backend/.env`, then an API restart:

```dotenv
PIWIGO_ALLOWED_HOSTS=photos.home.example,192.168.178.20
```

Use exact hostnames or IPs, without schemes, paths, wildcards or ports. Specify the
port in the gallery URL if needed. Link-local, multicast and metadata addresses
remain blocked. DNS results are checked on every request and connections are pinned
to the validated IP, including normal TLS certificate/SNI verification for HTTPS.
The importer combines system/custom CA trust with the bundled Mozilla CA set
(`certifi`), so stale Windows root entries do not unnecessarily block valid sites.
The importer does not use environment HTTP proxies or disable TLS verification.

If Piwigo exposes originals on another host/CDN, allow that host explicitly:

```dotenv
PIWIGO_MEDIA_HOSTS=images.example.com
```

Piwigo login cookies are never sent to another origin. File redirects are bounded
and every target is revalidated. API/login redirects are not followed: use the
final base URL (usually HTTPS). Logging in over public HTTP is blocked unless the
source host is explicitly trusted. Configure a valid/trusted TLS certificate;
there is no “ignore certificate errors” option.
