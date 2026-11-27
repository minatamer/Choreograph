# SBS-044 — Patch the PDF parser and frontend runtime

Implemented and locally validated · Security · 27 November 2026

## Finding and exposure

OSV returned seven Next advisory matches across 112 npm coordinates and twelve matches across three packages in 93 pinned Python coordinates. The materially exposed parser is `pypdf@6.21.2`. Choreograph accepts replacement PDFs and opens them via `PdfReader(..., strict=True)`. Advisories include High severity memory and CPU exhaustion in strict-mode and core page/cross-reference parsing. Guest admission, the 2 MiB input cap and the 5-second/256 MiB subprocess envelope limit individual requests. Parser failures can still make document replacement unavailable or consume shared processing capacity. Evidence from `apps/backend/choreograph/knowledge.py` lines 191–203, `parse_document.py` lines 8–17 and 43–65, and `knowledge_api.py` / `interactions.py` for guest replacement and admission. [Strict-mode advisory](https://github.com/advisories/GHSA-4vqv-7265-gm2w) · [Page tree advisory](https://github.com/advisories/GHSA-cggf-277g-3q54) · [Cross-reference advisory](https://github.com/advisories/GHSA-x3rh-gjgm-fmqc)

The baseline pinned Next 16.4.2 and Node 24.22.1. The document/API bridge forwards the upstream body and a narrow allowlist of response headers. The Next cross-client advisory's applicability depends on the deployed HTTP proxy and framing. Node 24.22.3 includes the November runtime fixes. `pyasn1@0.6.4` and `opentelemetry-api@1.45.1` also matched public advisories. Reachability of the affected ASN.1 and tracing paths from visitor input remains unconfirmed. The backend Dockerfile already pins Python 3.11.18. [Next.js security release](https://github.com/vercel/next.js/releases/tag/v16.4.5) · [Forwarded responses](https://github.com/advisories/GHSA-pc58-hwjq-p385) · [Node security release](https://nodejs.org/en/blog/vulnerability/november-2026-security-releases/) · [pyasn1](https://github.com/advisories/GHSA-2qm8-x737-gmw5) · [OpenTelemetry](https://github.com/advisories/GHSA-mf5v-w3w3-f6cg)

## Patch scope

Refresh pypdf to 7.2.0 or a later compatible security release. The original 6.21.4 baseline fixes the October page-tree issue, and the November cross-reference advisory requires at least 7.0.0. Resolve pyasn1 0.6.5+ and OpenTelemetry API 1.45.2+ in the Python lock. Update Next to a maintained 16.4 patch at or above 16.4.5 and pin a verified Node 24 LTS image at or above 24.22.3. Preserve the parser subprocess limits, the proxy response-header policy and the private API/worker split. Compare the frozen locks and actual package versions in the rebuilt images against the selected advisories. [November pypdf advisory](https://github.com/py-pdf/pypdf/security/advisories/GHSA-59jv-x5x2-gg4c) · [pypdf 7.2.0](https://github.com/py-pdf/pypdf/releases/tag/7.2.0)

## Affected features and retests

| Feature | Verify after the fix |
| --- | --- |
| Knowledge documents and Juniper citations | Exercise seeded and authorized replacement PDFs, page labels/preview/download and cited responses. Invalid or over-budget PDFs should fail within limits, preserve the ready source and publish no partial replacement. |
| Website, booking and session bridge | Check landing, guest entry/restore and Turnstile, quotes, booking/reschedule/cancel, session cookie independence and safe PDF response headers. Verify JSON and document streaming on the packaged frontend. |
| Encrypted storage and Scheduler | Exercise object-store read/conditional write, private API and worker identity, and authenticated scheduled dispatch with injected clients. Existing smoke coverage may use fake CRM records to exercise the worker. HubSpot feature work and native account acceptance are outside the ticket scope. |

Use the existing object-only Linux release smoke, Python and Node checks, and isolated fake providers. Keep optional SQL covered by its existing compatibility checks if transitive dependencies affect it.

## Implementation

- The Python input and lock pin `pypdf 7.2.0`. The lock also pins `pyasn1 0.6.5` and `opentelemetry-api 1.45.2` within the existing parent requirements. The parser still runs in its bounded subprocess and publishes a replacement only after successful preparation.
- The frontend manifest and lock pin `next 16.4.6` and its matching platform packages. The Dockerfile and CI select `Node 24.22.3`. The official Bookworm-slim image index is `sha256:873f586f3794f52281bd039bf02c048a0be08fde619338f9941bad1eb6b34530`. [Next.js 16.4.6](https://github.com/vercel/next.js/releases/tag/v16.4.6) · [Node.js 24.22.3 LTS](https://nodejs.org/en/blog/release/v24.22.3)

## Dependency advisory evidence

Public OSV ecosystem snapshots were compared locally against both frozen locks at baseline `84036d7` and after the update. The comparison covers explicit package versions and release ranges, including locked transitive and development packages.

| Ecosystem | Snapshot on 27 November 2026 (UTC) | Scope | Affected release matches |
| --- | --- | --- | --- |
| npm | 10:33:29 · SHA-256 `c1440900933557f50b6adb3b1fe23b5c5210e52e69fa116f6ee968f10b2c7993` | 233,186 records and 112 locked coordinates | 7 → 0 |
| PyPI | 11:18:39 · SHA-256 `c2bea1831d13541ae178e89c70ec29a6c10c25f74f38b263cc938654cf497b56` | 27,093 records and 93 locked coordinates | 12 → 0 |

The Python comparison leaves two unchanged Git-only Pillow entries (`OSV-2022-1074`, `OSV-2022-715`) outside release-range matching. Both list older versions, as recorded in SBS-038. The lock comparisons cover application packages. Debian packages, vendored libraries and deployed HTTP/TLS reachability are outside this comparison. [OSV public data](https://google.github.io/osv.dev/data/) · [SBS-038](SBS-038-final-security.md)

## Local validation evidence

- The guarded portable Python suite passed **395 tests** with **162 PostgreSQL cases deselected**. The focused PDF, verification, GCS and Scheduler selection also passed **29 tests**. The harness denied SQL and non-loopback connections. The isolated install matched all 93 Python lock versions, and `pip check` and configured Ruff passed. The Windows harness required a short temporary path and local loopback for `asyncio`.
- A clean `npm ci --engine-strict` on verified Node 24.22.3 installed Next 16.4.6. The production build, standalone Next version readback, TypeScript check and **167 Node tests** passed. The Windows launcher fixture needed a targeted rerun with local process inspection available.
- Codex in-app browser at 1280 × 720 used the rebuilt frontend and a disposable backend made from the previously verified Python 3.11.18 image with the three patched wheels. Business → Documents replaced the Preparation Guide using the packaged fixture. The reader rendered **Guest 1, page 1 of 1**. Customer chat cited the revised pet passage, and opening the citation showed that passage highlighted on the actual PDF. The temporary tab, test containers and network were removed.
- `node scripts/release-smoke.mjs --objects-only` rebuilt the Linux frontend and the shared API/worker image. All **6 frontend HTTP checks and 13 encrypted-object scenarios** passed, including isolated worker identity, scheduled dispatch and expiry cleanup. The first run exposed a fixture that looked for Monday, 30 November in a week ending Sunday, 29 November. Both the previous and patched images reproduced it. The smoke now requests the rolling window from the scenario's alternative date and checks the returned date before booking. [Smoke script](../../scripts/object-linux-smoke.py)
- A separate **25-request** check against the exact receipt images verified the bridge requirement on the private API, two independent guest cookies, matching gzip and identity JSON, seeded and replacement PDF delivery, byte-for-byte replacement download with the expected security headers, citation provenance, and preservation of the ready document after unreadable and oversized uploads. The quote, booking and reschedule passed, and the cancellation persisted after session restore. Inside those images, Node reported 24.22.3 with Next 16.4.6, and Python 3.11.18 matched all **93** Python lock versions.
- `node scripts/release-fingerprint.mjs --check --objects-only` verified all **201** image inputs against source `e8636af8476b064b6833382afca251f0607fe9eac04fe974b8f023fe2507a617`. Image IDs, non-root users and cleanup results are recorded in the release receipt. [Linux release receipt](../../infra/release-object-evidence.json)

Read-only validation against the unstaged changes based on `84036d7` meets the ticket with no actionable findings. Local tests used fake or injected providers and left SQL cases deselected. Hosted IAM, live provider behavior and production rollout are outside this local evidence.
