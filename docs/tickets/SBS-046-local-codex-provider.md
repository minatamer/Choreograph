# SBS-046 — Use local Codex for real-mode testing

Implemented and verified through the local backend · Browser Turnstile handoff pending · 27 November 2026

## Scope

Add `AI_PROVIDER=codex` to the backend `.env.local` as an explicit local real-mode option alongside `openai`. Use the installed CLI and its existing ChatGPT sign-in for real intent interpretation and evidence selection. Keep the shared structured output, evidence checks, session and Turnstile gates, and server-owned booking commands. Codex mode has its own durable subscription accounting and never falls back to the OpenAI API or the fake provider.

The current local object store supports a separate API-free retrieval profile. Prepare the six fictional sources locally and use the same profile for guest text/PDF replacements, query vectors, retrieval and citations. This profile uses lightweight local term matching and has its own retrieval quality checks. Hosted OpenAI embeddings and existing saved versions keep their identities. Optional SQL, hosted containers and public deployments are outside the Codex lane.

## References

- ClipBuilder `CL-135`, `CL-147`, `CL-153` and `CL-335` document local structured CLI use, launch hazards, real inference and installed-CLI tool isolation. Its local audio processing is a separate capability.
- Voyagenda `VOY-026`, `VOY-027`, `VOY-037` and `docs/operations/LOCAL_CODEX_AI.md` provide the Python process, ChatGPT login and explicit operator switch reference. Neither sibling uses Codex for embeddings.
- [Codex non-interactive mode](https://learn.chatgpt.com/docs/non-interactive-mode) and [authentication](https://learn.chatgpt.com/docs/auth) document the CLI and ChatGPT sign-in.

## Acceptance

- Cover checked configuration, no API clients in Codex mode, authentication failure, CLI result validation, timeouts and safe subprocess cleanup. Keep existing fake and OpenAI configuration compatible.
- Verify isolated corpus preparation, grounded queries, source scope and private document replacement offline. Verify bounded real subscription inference and the actual guest flow when the existing local Turnstile challenge can be completed.
- Switch the owned local backend config to Codex and restart the normal frontend, API and runner using the existing ports and configured Turnstile host. Verify shutdown, readiness, and durable accounting without inspecting secret values. Keep changes unstaged.

## Evidence

- The signed installed Windows CLI confirmed ChatGPT authentication without inference. Focused transport checks covered API-key authentication rejection, owned process cleanup, timeout and bounded pipes, tool event rejection, strict schema output, and reported token counts. The first two real probes exposed a nonfatal CLI notice before the turn started. A focused regression covers that event order. After the fix, all four real provider phases completed with usage receipts.
- In an isolated in-process app using a synthetic verification response, real Codex interpretation and evidence selection returned the exact USD 80 two-bedroom quote and a canonical guide citation in 12.34 seconds. Replaying the same command used no additional calls. The fictional revised PDF uploaded and fetched byte-for-byte. A second real answer cited the replacement's instructions in 14.53 seconds. The four durable attempts were completed under `local_codex_subscription`, with zero API microcurrency and no CRM outbox rows. The separately tested local index found the expected source, page and excerpt for all 18 authored questions across six guides and rejected another guest's private PDF access.
- The focused portable scope passed 59 tests with eight optional PostgreSQL cases deselected. The final transport regression suite passed nine tests. Ruff, the local launcher selector test, and the packaged Linux fake-mode suite passed. The packaged receipt covers six HTTP checks and 13 object-storage checks against source `b4f829aae46a5350cbc72b891a5fc806700dba7398d11d54b750ec754cbe569f`. [Release receipt](../../infra/release-object-evidence.json).
- Verified that the documented frontend/API ports were free and prior owned instances were absent before startup. Local project dependencies were synced to the existing locks. The configured `http://localhost:45860` frontend and loopback `127.0.0.1:45861` API started with the owned runner. The launcher prepared six guides on first startup and found them already prepared after the parser fix. The owner-selected Codex switch remains in the ignored backend `.env.local`. Readiness reports all six slots and the subscription accounting policy.
- The Codex browser opened the normal demo and displayed the configured Cloudflare challenge on `localhost`. The interactive checkbox was handed to the owner. Browser entry and real assistant results through that browser remain pending. The real backend results above use an isolated verification test seam.

The current runtime supervisors are frontend `24256`, API `26404` and runner `19580`. Their logs are `C:/Users/minat/Work/Choreograph/.runtime/frontend-50c78526-01df-4057-af06-cab89ee4bfa1.log`, `C:/Users/minat/Work/Choreograph/.runtime/api-c6232ebd-3a61-428c-9211-9d6d0cb7e46a.log` and `C:/Users/minat/Work/Choreograph/.runtime/runner-fe9be0d0-68e3-4775-ade8-668accf94e45.log`.
