# SBS-045 — Store 5 MiB guest PDF originals privately

Complete locally · Owner request · 27 November 2026

## Scope

Raise the inclusive guest PDF limit from 2 MiB to 5 MiB. Keep the existing ten-page, text extraction, parsing time and memory limits, and the 2 MiB TXT/Markdown limit. Align the browser picker, bridge, API, validation and authorized source reader. Enlarge the JSON envelope only for replacement requests.

Store new guest PDF originals as individual encrypted private objects in the existing no-database storage. Keep the active version, index and lifecycle records in authoritative state. Local files and the same private GCS adapter serve the selected mode. Preserve readability of existing embedded documents, the immutable canonical pack, and optional SQL document-row compatibility.

## Lifecycle and compatibility

Publication records a durable cleanup entry before staging an encrypted source. Once that file is stored, one state update publishes the ready version, its manifest and its file reference. The maintenance worker fences deletion before removing a superseded, reset, expired or abandoned file. It retries uncertain cleanup and uses generation preconditions for private GCS objects.

Existing embedded documents and stopped-writer SQL imports remain readable. Optional SQL migration `0012` raises the guest PDF row limit. The object-store release needs matching API and worker code before it writes the new lifecycle records. An older revision cannot read those records after upload activity, so rollback requires a compatible build or a reviewed state conversion.

## Acceptance

- Open the real guest upload control in Codex's browser. Upload source-authored PDFs below and above 2 MiB, render the replaced version and verify citations against its stored passages.
- Confirm the inclusive 5 MiB boundary and that a rejected upload preserves the ready guide. Keep distinct size, processing and failure feedback.
- Check exact authorized source bytes and guest isolation, and verify replacement, reset and expiry release obsolete originals. Check failure, idempotent retry and interruption around publication without losing a ready file or leaving an untracked upload.
- Verify the patched frontend and backend in isolated fake mode. Retain the test PDFs with manual instructions in a folder on the owner's Desktop.

## Validation evidence

- The in-app browser exercised the 1280 × 720 desktop and 390 × 844 phone layouts against the packaged build. The published 2.55 MiB PHAC infographic rendered, and a question about preparing for dusting opened the published Iowa checklist at its highlighted passage on page 2. On the phone, the 5 MiB PDF showed a processing state, rendered and reopened after refresh. The one-byte-over file and image-only scan were rejected while the ready guide stayed available. Two initial attempts returned the parser's existing generic rejection during other validation work. The same files succeeded on retry.
- A 24-request check through the packaged frontend and API verified the two published PDFs, exact returned bytes, chat citations, refresh, idempotent replay, cross-workspace denial, 5 MiB acceptance, 5 MiB plus one byte rejection, image-only rejection, and the 2 MiB text limit. Two ready PDFs had zero inline source bytes in the 50,437-byte state shard. The originals were separate encrypted files. Subsequent maintenance removed retired files after replacement and reset, then removed the last original after expiry.
- All 404 portable backend tests passed across two runs with network access and SQL connections blocked. The optional SQL suite had 162 exclusions. The focused lifecycle checks covered interrupted publication, uncertain write and delete acknowledgments, stale uploaders, and legacy inline sources. The full 170-test Node suite, frontend types, and Ruff passed. The optional SQL migration was checked through offline upgrade and downgrade DDL generation.
- The source-verified Linux release passed six packaged HTTP and 13 object-storage/Scheduler checks. Its 204-input SHA-256 is `7cc9dbd000a2454f21e30e49ab0a755a9f4d61d4b97f9ee154203bd347e47bba`. [Local release receipt](../../infra/release-object-evidence.json).
- The owner's `Desktop/Choreograph PDF Upload Tests` folder contains the untouched published PDFs, two precisely sized fictional PDFs, an image-only PDF, and a manual test guide. The isolated fake preview is running at `http://sbs045.localhost:45945/demo` with a fresh demo entry. Production deployment, live GCS and providers, and execution of the optional SQL migration are outside the local evidence. [PHAC infographic](https://health-infobase.canada.ca/infection-prevention-control/guidelines.html#cpe) · [Iowa checklist](https://hhs.iowa.gov/media/18276/download?inline=).

## Documents visual follow-up

The Business documents use one portrait frame for both Markdown and PDF thumbnails. PDFs keep their proportions inside the frame. At 1280 px the six previews measured the same height, including Service Questions, which had been about 16 px shorter. Replace grew from 42 px to 73 px wide on desktop and measured 58 px on phones. Read and Replace share a font size, verified at 11 px on a 1280 px desktop and 10 px on a 320 px phone. Both controls stayed on the same row. The file input retained a visible keyboard focus ring, and closing the Service Questions reader returned focus to its preview.

The isolated preview now serves the updated frontend. Six packaged HTTP checks and 13 object-storage checks passed for source SHA-256 `e23c8ff6c65dd4b87c39043569f5f3e28723adb1d693a91e9fe09c17808aca2f`. [Updated local release receipt](../../infra/release-object-evidence.json).
