# Face detection, local matching and people labels

MeMenTos detects **face regions** and matches **who** an unnamed region belongs
to. Strong, unambiguous matches are labelled automatically; weaker matches are
shown as suggestions. Detection and matching run on the server; no image leaves
the installation and no external recognition service is called.

## Uploads and review

Ordinary still-image and Live Photo uploads queue local detection automatically.
Upload requests do not wait for detection. After the upload dialog closes, a
review dialog shows background progress and detected face crops. For each crop
you can:

- confirm the suggested person,
- choose a known person from the album,
- enter a new name, or
- dismiss a false positive.

A match at or above the automatic threshold (70% by default) with a clear lead
over the next person is saved immediately and no longer appears in the unnamed
review list. Weaker suggestions only become a people label after you press
**Confirm** (or save a manually chosen name). **Not this person** hides a weaker
suggestion for the current review session without changing the photo.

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
names. Suggestions are visible only to editors/admins in the review dialog.

## How matching works

- **Detection** uses OpenCV's YuNet ONNX model when installed. Without it, the
  bundled Haar cascade still finds frontal-face regions.
- **Matching** aligns each detected region with SFace and computes a 128-value
  embedding. Embeddings are unit-normalized `float32` values stored as a 512-byte
  column on the face region. The original image is never copied or modified.
- **Gallery**: only named, non-dismissed face regions in the **same album** form
  the gallery. Renaming or deleting a person immediately changes future
  suggestions. Nothing crosses album boundaries.
- **Suggestion**: the closest named person is shown with a cosine similarity
  score. The default suggestion threshold is `0.363` (the official SFace
  threshold); a near-tie between two people is suppressed instead of guessing.
  The threshold can be changed with `FACE_MATCH_THRESHOLD`.
- **Automatic confirmation**: during scanning, and whenever a face is named
  manually, an unnamed region is labelled when its best match is at least
  `FACE_AUTO_CONFIRM_THRESHOLD` (default `0.70`) and leads the runner-up by the
  ambiguity margin. The auto-confirm threshold can never be lower than the
  suggestion threshold.
- **Manual confirmation**: weaker or ambiguous matches remain suggestions until
  an explicit `PATCH /api/faces/{id}` with a person/name assigns a label.
- **Corrections stick**: naming, clearing or dismissing a region locks it, so a
  later scan or restart never auto-confirms that same region again. A startup
  sweep applies the new behaviour once to existing unnamed regions that have
  never been edited.

Embeddings are biometric data: they stay in the local database and are never
included in media downloads, Piwigo exports or public responses. Deleting a face
region or photo deletes its embedding. Removing a person keeps the photos and
returns their regions to the unnamed review list.

## Installation and operation

Install `backend/requirements.txt`, then download the optional ONNX models once:

```powershell
python backend/scripts/download_face_models.py
```

The script verifies SHA-256 and stores `face_detection_yunet_2023mar.onnx` and
`face_recognition_sface_2021dec.onnx` in `backend/models` (gitignored; override
with `FACE_MODEL_DIR`). It uses only the Python standard library, resolves the
Git LFS files through GitHub, retries transient failures and falls back to
`curl`/`wget`. Restart the API afterwards so legacy regions are queued for an
embedding backfill.

If the host cannot reach GitHub (firewall, proxy, TLS inspection or broken
IPv6), set `FACE_MODEL_BASE_URL` in `backend/.env` to a mirror with the same
layout, or copy both `.onnx` files into the model directory manually and run
`download_face_models.py --check`. The deploy script warns and continues in
detection-only mode when the download fails. If the models are absent,
detection still works via the Haar fallback, the review dialog reports that
matching is unavailable, and no suggestions are shown.

Face crops are generated on demand from protected display images and are served
only after the normal album-access check, with `private, no-store`. Detection and
matching are approximate: profiles, small/occluded faces and look-alike people
can produce misses or wrong labels. Automatic confirmation is therefore limited
to high-confidence, unambiguous matches; weaker suggestions still require review.

On startup, the additive tables and `photo_faces.embedding` /
`embedding_version` / `label_locked` columns are created automatically. A single
background worker processes the durable database queue; interrupted work is
requeued on restart.
Run one API worker, as with the existing Piwigo background importer. Failed scans
show a review warning and may be retried with **Detect faces**. Missing OpenCV
does not prevent uploading, but scans fail until requirements are installed.

## Administrator reference gallery

Open **Face labels and references** in the administrator account menu (or mobile
navigation). Choose an album and person to rename/delete a label, select or remove
up to **five reference crops**, and edit crop coordinates. The five-image limit is
enforced server-side under an album lock, including concurrent requests. The
reference gallery is a curated view; all named faces in the album contribute to
matching. Removing a person keeps the photos and returns their regions to the
unnamed review list. Deleting a photo removes its regions, embeddings, reference
selections and queued scan.

## Piwigo

Piwigo imports **never queue detection or perform identity matching**. If a source
or plugin explicitly exposes a `people` list in `pwg.images.getInfo`, string names
or entries shaped like `{ "name": "Jane" }` are preserved as photo metadata.
Ordinary tags, authors, account names and comments are not treated as people in
the photo. Standard Piwigo installations may not expose person labels; no names
are inferred when the list is absent. Existing import retry/deduplication behavior
is unchanged. Imported photos can be scanned manually after import if desired.
