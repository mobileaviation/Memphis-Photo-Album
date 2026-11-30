# Face detection and manual people labels

MeMenTos detects **face regions**, not identities. It does not create face
embeddings, compare people, suggest names, or recognize someone from reference
images. Names are supplied by users or explicit source metadata.

## Uploads and review

Ordinary still-image and Live Photo uploads queue local detection automatically.
Upload requests do not wait for detection. After the upload dialog closes, a
review dialog shows background progress and detected face crops. Select a known
person or enter a new name for each crop. Dismiss false positives. Video frames
are not scanned.

Use **Review faces** to return later. **Detect faces** in the photo viewer queues
a single photo; the category toolbar queues the current category and its
descendants. At the album root it queues uncategorized photos. Category requests
are limited to 10,000 items. Repeated requests do not duplicate pending work;
re-scanning preserves existing labels, dismissed regions and reference selections.
Only spatial overlap is used to avoid duplicate boxes on the same image.

Names are stored as application photo metadata (`people` in the photo API), shown
in cards and details, and included in photo search. Original image bytes and EXIF
are not changed. People lists are separate from login accounts and scoped to an
album. Viewers may read photo names; album editors/admins may assign or clear
names. Reference galleries never make private photos public.

## Administrator reference gallery

Open **Face labels and references** in the administrator account menu (or mobile
navigation). Choose an album and person
to rename/delete a label, select or remove up to **five reference crops**, and edit
crop coordinates. The five-image limit is enforced server-side under an album
lock, including concurrent requests. Reference images are a manual gallery only,
never biometric recognition inputs. Removing a person keeps the photos and
returns their regions to the unnamed review list. Deleting a photo removes its
regions, reference selections and queued scan.

## Installation and operation

Install `backend/requirements.txt` and restart the backend. Detection uses
`opencv-python-headless` and its bundled frontal-face Haar cascade. No model
download or external recognition service is used. Detection is approximate and
can miss profiles, small/occluded faces or produce false positives.

On startup, the additive tables are created automatically. A single background
worker processes the durable database queue; interrupted work is requeued on
restart. Run one API worker, as with the existing Piwigo background importer.
Failed scans show a review warning and may be retried with **Detect faces**.
Missing OpenCV does not prevent uploading, but scans fail until requirements are
installed. Face crops are generated on demand from protected display images and
are served only after the normal album-access check, with `private, no-store`.

## Piwigo

Piwigo imports **never queue detection or perform identity matching**. If a source
or plugin explicitly exposes a `people` list in `pwg.images.getInfo`, string names
or entries shaped like `{ "name": "Jane" }` are preserved as photo metadata.
Ordinary tags, authors, account names and comments are not treated as people in
the photo. Standard Piwigo installations may not expose person labels; no names
are inferred when the list is absent. Existing import retry/deduplication behavior
is unchanged. Imported photos can be scanned manually after import if desired.
