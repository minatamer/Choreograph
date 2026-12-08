# MCP-005 — Restore the production MCP handshake

**Status** Fixed and verified on production on 8 December 2026.

## Reported failure

The production Customer connector appears in Codex with OAuth configured. The public endpoint returns its normal unauthenticated challenge. With the saved grant, Codex receives `HTTP 503` with `MCP_API_UNAVAILABLE` on `initialize` and discovers no tools. Neither previous attempt reached availability or sent a booking command.

## Scope and checks

1. Identify which stage of the hosted request fails. Use request status, timing and fixed diagnostic codes. Keep OAuth credentials, private storage contents and visitor data out of the incident record.
2. Reproduce the failing server behavior locally with an isolated workspace and fake providers. Verify the repair preserves authorization, grant expiry and revocation, workspace scope, and the concurrency and duplicate-booking safeguards.
3. If a code repair is required, build the exact Linux artifact and update the affected existing Cloud Run service by immutable image digest. Preserve Cloud Run configuration, permissions, secret versions, storage, Scheduler and domain. Record the serving and rollback images.
4. Verify discovery and a real authenticated tool call through the owner’s production Codex connection. If availability and consent allow it, confirm one sample regular two-bedroom booking, read it back, and report the result. Keep any required user approval visible and use the same offer to reconcile an uncertain booking response.

[Hosted topology and prior successful acceptance](MCP-004-hosted-launch.md)

## Diagnosis and repair

- The 503 is from the mounted API’s OAuth verifier, before Codex can discover or invoke tools. A credential that is missing, expired or revoked follows the 401 path. Ordinary guest discovery still returned its expected 401, and the anonymous MCP challenge was healthy.
- The `verify_grant` operation used the same workspace write lease as a booking. On the hosted object store that means checking the lease, writing it, reloading state and releasing it. If the workspace lease is unavailable, `WRITE_RETRY` escapes the verifier and the transport presents it as `MCP_API_UNAVAILABLE` with HTTP 503. A short local fixture reproduced this exact verifier failure. Cloud Logging returned no matching records, so the precise storage response behind either original production request is unconfirmed. [Cloud Storage limits](https://docs.cloud.google.com/storage/quotas)
- The verifier now checks the durable grant without acquiring the write lease. It still checks the resource, approved role, expiration and workspace generation. Every tool continues to reauthorize inside its existing transaction and take the existing write lease. The regression test proves that a busy lease cannot stop initialization, a booking still cannot proceed while that lease is unavailable, and a revoked grant fails verification.

## Local evidence

- The new regression failed against the prior code with `WRITE_RETRY` in the mounted verifier. After the fix, 61 focused authority, OAuth, transport, ingress and Business tests passed, and Ruff passed.
- The non-root Linux API image passed a mounted HTTP `initialize` while the fixture denied workspace lease acquisition. The same image completed OAuth, found availability, booked a fictional two-bedroom cleaning, read the same reservation in both views, and returned 401 after revocation. The packaged object-mode smoke also passed with zero SQL connections and zero real provider calls.

## Production acceptance and rollback

- Deployed only the private API image to `choreograph-api-00007-zn4` in `europe-west1`. The image came from `adfddcf` plus the MCP-005 authority change. Immutable image digest `sha256:8893d5aa41002abf60f56510c0439a0f9f552aba8ac7c6358e9cfccde06190f6`.
- For rollback use the prior API image `sha256:10306f1a24d4b0cd8d9c1c0c137c9059a13e6ba3658e266ff0cd07b2c222604b` from `choreograph-api-00006-jqp`. Reapplying that image preserves the existing latest-revision traffic policy. `choreograph-frontend-00009-q2z` and `choreograph-worker-00004-87l` stayed in place. The configuration, traffic policy, IAM, domain, storage and Scheduler matched the baseline.
- Verified the homepage and demo returned 200, anonymous access to both MCP resources returned 401, their OAuth discovery returned 200, and the API and worker still rejected anonymous health requests with 403.
- The owner’s existing production Codex connection initialized without an error and discovered all eight Customer tools. It found and confirmed one regular two-bedroom sample cleaning without an oven for 8 December, 14:00–16:00 UTC+02:00, quoted at $80. `list_my_bookings` returned exactly that confirmed booking when queried by its receipt ID. The production browser views were not opened for this booking. Their shared record was verified in the packaged acceptance run.
