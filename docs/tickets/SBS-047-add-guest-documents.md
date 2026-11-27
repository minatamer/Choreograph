# SBS-047 — Add guest documents alongside Juniper’s guides

Implemented and locally verified · Owner browser answer confirmed · 27 November 2026

## Scope

Keep Juniper’s six bundled documents available throughout each guest visit. Display a document name from its filename, without assigning a user upload to a preset topic. Replace the per-card replacement flow and revised-sample shortcut with one Upload document action in Business → Documents. Allow four ready private uploads for ten total ready documents. Keep the PDF, TXT and Markdown type, size, page, parser and verification limits. Track successful capacity separately from the bounded processing-attempt counter so a failed upload does not use a document slot.

Publish each added document atomically with its passages, profile-matched vectors and private source reference. The same scoped retrieval and citation flow includes the original and guest documents. Preserve the six originals after a failure, and keep existing guest replacements as private additions with their source IDs and citations intact. Reset and expiry retire those private originals. Apply the optional SQL migration before running this version in SQL mode.

## Acceptance

- Through the normal upload command, verify six unchanged originals plus four filename-titled uploads, capacity, failed parse feedback and unchanged ready data. Exercise exact authorized PDF bytes, cross-guest denial, idempotent replay, revision fencing and reset/expiry cleanup.
- Verify real answer support from a bundled guide and a new PDF in the same guest library, including the source ID, page and verbatim excerpt. Keep honest answers for missing or conflicting evidence. Keep guest Turnstile checks and the existing local Codex configuration.
- Check the user-facing picker, loading/status feedback, keyboard focus, ready previews and capacity at desktop and phone sizes in Codex’s in-app browser where Turnstile permits. Record any manual gate. Use the ordinary local address `http://localhost:45860` and API port `45861`.

## Validation evidence

- Real Codex inference through the normal app backend contracts, in an isolated workspace with a test verification provider, cited both Juniper’s Preparation Guide page 1 and the uploaded two-page Iowa household chore list page 2. Both answers contained verbatim source excerpts and resolved to the correct immutable version. All six original document IDs remained available in the seven-document workspace. The published 108,086-byte PDF was returned byte-for-byte to its owner, an idempotent replay added no duplicate, and a second guest received 404 for the source. Four Codex phases completed with usage receipts and zero API microcurrency in the subscription ledger.
- All 28 selected object-mode upload and regression cases passed across two runs. Coverage includes four successful uploads, fifth rejection, ready capacity after parse failure, filename handling, fresh action-bound document proofs, contention/replay, guest isolation, reset and expiry. Five focused storage cases passed, including legacy citation preservation, mixed fake profiles and a stale concurrent migration. An additional 19 assistant, admission and readiness regressions passed with SQL connections blocked. Optional PostgreSQL migration 0013 upgrade and downgrade SQL was generated offline.
- The source-verified Linux release passed six packaged HTTP checks and 15 object-mode scenarios, including private PDF upload and additive retrieval. Frontend type-checking, 12 focused Node tests and Ruff passed. Source SHA-256 `156ddc5fc6c467e8d9e165289520debecdd623b8a84e0a739af80742e5ecc410` covers 207 image inputs. [Local release receipt](../../infra/release-object-evidence.json).
- The owned API and runner were reloaded on the normal development stack. The frontend returned HTTP 200 on `http://localhost:45860`, the API on `127.0.0.1:45861` reported live mode, the new upload route required a guest session, and the obsolete public replacement route returned 404. The Desktop test guide now uses this same origin and gives the two citation questions.
- The owner’s browser screenshot showed all three toddler starter chores and a page 2 citation to the uploaded `real-iowa-household-chore-list`, marked Guest 1. This confirms the manual answer and citation through the browser. The agent’s desktop and phone picker, focus and preview checks remain unverified after the interactive Turnstile handoff. The optional PostgreSQL service and production were outside this run.
