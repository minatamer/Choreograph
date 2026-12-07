# SBS-016 — Explain Juniper and make the workspace conversational

> **Deployment supersession,26 October2026:** the selected deployment is **no database** (`DATABASE_ENABLED=false`), using private GCS objects, Cloud Tasks and authenticated minute Scheduler maintenance. SQL/pgvector/migration/WorkerPool requirements in this dated packet are historical or optional true-mode evidence. They do not authorize or require database provisioning. See [the current setup inventory](../../infra/README.md#verified-cloud-inventory-and-remaining-setup-26-october2026).

Status: **Complete local; owner runnable review and external acceptance remain**

**25 October2026 actual skip failure and in-card recovery:** the owner reported repeated “Please try again in a moment” on Continue without HubSpot. Current ownership/listener checks show one frontend/API/runner stack, not duplicate app instances. Safe route-only logs and unauthenticated diagnostics reproduce the actual browser boundary: writes from127.0.0.1 return403 `ORIGIN_REQUIRED` without a message, while the configured localhost host passes that boundary and returns the expected401 without a guest. Earlier injected skip/handler checks did not cover this address mismatch after OAuth activation.

Added a narrowly scoped built-in Next host redirect in `next.config.ts`: only when the configured origin is exactly `http://localhost:45860`, old127.0.0.1 `/demo`/descendant page requests redirect to that same localhost port/path/query. Protected `/api` writes retain the strict origin/CSRF/session checks; cookies are not copied across hosts. The origin error now tells an old page to reload. A temporary proxy approach was removed after real HTTP checks exposed NextURL's loopback normalization and conversion to a same-address relative redirect; no URL-normalization/security override remains. Final actual HTTP confirms absolute307 to `http://localhost:45860/demo` and preserved workspace query, followed by canonical200 without a loop. Actual in-app browser navigation, both direct old `/demo` and the old landing's Try demo link, reaches localhost. Only the owned frontend was reloaded; API/runner/PostgreSQL, keys/modes and data were preserved.

Entry failures now appear in their chosen card above its CTA, using an animated transparent outlined notice with an icon, clear heading, readable message and alert semantics. OAuth return information belongs in the HubSpot card. The existing session-start card uses the same feedback treatment; no raw error remains above the choice cards. The actual compiled entry-handler/view harness verifies success/failure/pending behavior and selected-card error placement/alert roles without HTTP. All80 Node regressions and frontend typecheck pass; five new actual-configuration/bridge regressions cover the host rule, no canonical loop, API-route exclusion, configured-local-only behavior, a useful403 before transport and correctly forwarded canonical skip. The experimental Next configuration test helper drops destination ports, so configured port retention is asserted separately and the complete Location header is verified against actual HTTP. Six backend skip/denial/injected-native checks from the preceding pass remain applicable; no backend domain code changed. No agent-created live session/CAPTCHA, paid AI or HubSpot record operation, hosted build, Figma or Git action occurred. Owner manual completion on the canonical host remains separate from this boundary/isolated evidence.

**25 October2026 owner account-choice polish:** the choice page now uses **Juniper Cleaning** as its main title, removes the duplicate eyebrow and timezone footer, and shares the welcome page's28px top padding, zero title top margin and unrestricted introduction width through `.entry-shell` rules. Both descriptions use available width and normal wrapping. The disconnected HubSpot heading uses the original provider wordmark inline after “Continue with”; the separate logo row is removed for that state. Its entry-card heading/body sizes now match the adjacent card (32/18px desktop,28/16px phone), with matching badge/title spacing. Connection/disconnect notes precede the primary CTA; both entry-card CTAs sit at their cards' bottoms. Removed “admins are notified” from the quiet exit note; the actual explicit-uninstall confirmation still explains HubSpot's admin email. Shared wordmark alignment lives in materials.css so a directly opened Business Connections page also receives it. Existing OAuth, pending, destination, schema/export consent and skip commands are unchanged.

Validation: frontend typecheck and scoped whitespace pass. An isolated execution of the actual compiled EntrySetup click handler confirms successful `crm/skip` then workspace navigation, no navigation after failed saving, and no operation while pending (`.runtime/check-entry-skip.mjs`); it sends no HTTP. Six existing backend skip/denial/native-transport-injection regressions pass against isolated PostgreSQL, with zero real HubSpot calls. Actual running welcome/shared-layout checks at1366×679,390×844 and1440×900 confirm28px top padding, zero heading top margin, unrestricted intro width, one line on laptop/desktop, three lines on phone and no horizontal overflow; temporary viewport override was reset. The actual account-choice cards were source-reviewed rather than reached through a new live session/CAPTCHA/OAuth action. Owner manual visual/account acceptance remains separate. No running mode/key/configuration change, service restart, new preview listener, real provider call, Figma or Git action occurred.

**25 October2026 owner entry polish:** `/demo` now introduces its title with a short fade/lift, then staggers the existing glass document/front-desk cards and three preview steps. Enabled the initial entrance through the existing Motion/AnimatePresence owner; navbar stays steady, controls have no navigation delay, and no blur/filter loop or motion suppression was added. Removed “Your front desk”, reduced welcome top padding64→28px and removed the heading's top margin. Scope is `components/entry-client.tsx` and `app/demo/welcome.css`; no Figma, provider, session or CRM behavior changed. Typecheck and all75 Node checks pass (the Windows lifecycle check required the ordinary unsandboxed rerun after sandbox process-identity access failed). Actual existing-port browser checks at1440×900,1280×720 and390×844 show no horizontal overflow, readable cards, an enabled Continue control and the two/three-document carousel. Sample preview opens/closes and restores focus. Read-only frame sampling of actual landing→demo navigation confirms intermediate title/card opacity and translate/scale progression; screenshots and sampled values are under `.runtime/sbs016-entry-{desktop,phone}.jpg` and `.runtime/sbs016-entry-motion.json`. Reviewed the final scoped diff with no actionable issue. Existing services/mode/keys are preserved; no paid call, restart, new preview listener, Git write or fresh Linux acceptance occurred. Earlier SBS-025/028 unstaged work is separate.

Owner request: **23 October 2026**

**25 October2026 responsive intro follow-up:** removed the welcome description's inherited800px maximum width on this page only. It now uses the available content width with normal wrapping and the same18px type. Actual1366px browser inspection confirms one line;390px confirms three readable lines with no horizontal overflow. Screenshot `.runtime/sbs016-entry-intro-width.jpg`; no JavaScript, provider, session or other introduction styling changed.

**25 October2026 entry scroll correction:** the owner observed the welcome title beneath the sticky header on arrival. Reproduced default Next navigation scrolling the entry by19px at1280×720; a retained68px offset reproduced the short-laptop refresh issue. The root entry now has a normal `flow-root` shell around its sticky header/content so Next's page-scroll selection begins at the route top, with a single mount-time instant scroll reset for restored refresh offsets. No global scroll restoration changes, delayed callbacks or animation suppression. Actual landing navigation finishes at `scrollY=0` on laptop/phone; refresh clears68px on1366×679 and247px on390×844. The heading remains below the header with no horizontal overflow. Entry motion,28px spacing, manual scrolling and existing provider/session code remain. Final typecheck/patch whitespace pass; evidence `.runtime/sbs016-entry-scroll-fixed.jpg`. No new paid call, service restart, preview instance or Git write occurred.

Depends on: **SBS-005/005A/008/013 and current Continue-loading correction**

## Outcome and authority

The owner requested a thorough documented plan, implementation and validation. Explain that fictional Juniper Cleaning already has business guides available to its assistant and that both optional HubSpot paths use that same business. Make Customer view a centered chat without the standing Cleaning request form or hidden Questions to try menu. Make Business view visually richer, keeping its full staff calendar. Adapt established sibling document, reply and tour animations to Choreograph. This packet owns the cohesive correction; the direct request authorizes execution without another design-approval pause.

Keep the pinned Next/React/Motion dependencies, existing hot-reloaded45860 frontend,45861 API and45862 PostgreSQL. No additional preview/listener, Figma, paid/provider operation, account creation, deployment, sibling write or Git staging/commit/push. AI stays fake; ordinary CRM stays disabled until real credentials exist. Existing domain commands, session security, document authorization, exact quotes, availability, explicit approval and durable CRM rules stay authoritative.

## Inspected inspiration

- Retrosum `apps/frontend/src/features/demo/demo.module.css`:600ms paper arrival from26px/-4deg, restrained preview lift/rotation and sliding preview affordance. `upload-thumbnail.tsx` renders actual source bytes. Adapt actual canonical page previews; never show an old sample screenshot as a replacement's current contents.
- Retrosum `features/retro/reply-text.tsx` and `reply-typing.ts`: finite grapheme-aware reveal, complete accessible text and invisible full-message measurement. Adapt for new replies only, with direct DOM text updates rather than React updates on every character.
- Retailor `features/assistants/tour.tsx`/`tour.module.css` and Roomedy `features/assistant/tour.tsx`/`tour-layout.ts`: centered welcome, actual-target spotlight,220ms entrance/180ms exit, measured/clamped cards, Back/Next/Skip and focus containment/restoration. Reuse geometry principles with Choreograph blue, Google Sans Flex and neutral glass.
- Choreograph already has six ready canonical sources, an authorized PDF/page reader, a real sample calendar, ordinary chat/quote/approval commands and real/disabled HubSpot states. Presentation must expose these capabilities rather than fabricate sources, trends, reservations or sync receipts.

## A. Demo orientation and optional HubSpot

1. Extend the centered introduction with a compact animated set of real guide-page previews. Ordinary copy explains that service, preparation and policy guides are already here, and that visitors can inspect the page behind an answer. Label sample business/documents fictional. Retain one primary Continue and its continuous spinner.
2. Produce small preview assets from the existing PDFs/FAQ with canonical manifest provenance. Show all six source titles. Pre-session previews are original public samples; current/replacement sources still open through the guest-authorized manifest and ready version.
3. Explain above the CRM choice that both routes use the same Juniper guides and appointments. Connecting lets visitors see reviewed fictional booking changes in their own HubSpot after verified sync; avoid an instant/unverified-success promise.
4. Briefly distinguish disconnecting this workspace from uninstalling the account integration. Link the explanation to existing Finish demo controls and HubSpot Connected Apps; retain shared-install restrictions, record-cleanup consent and HubSpot admin-notification disclosure. Keep OAuth, capacity/unavailable fallback, destination/record consent and the skipped path's zero CRM work.

## B. Chat-first customer workspace

1. Remove the default RequestPlanner companion and dashboard-like customer heading. Use a centered readable conversation, friendly welcome, three job starters, Juniper-guides affordance and centered clear-glass composer. Only an opened citation needs the existing right-hand desktop source pane; narrow screens retain the accessible reader.
2. Replace the hidden question menu with persistent task categories and visible one-tap question chips. Keep all24 questions browsable, contextual follow-ups and three starters. Clicking is explicit Send through the normal chat command; preserve an unrelated typed draft, block in-flight duplicates and preserve retry/error/Enter/Shift+Enter/IME behavior. No canned-answer path.
3. Animate user messages as blue bubbles. Assistant replies remain unboxed and reveal the actual completed response over a finite duration. Full text remains accessible, full layout space is reserved, and existing history does not retype after refresh or perspective changes. Show a working indicator only during the real pending command.
4. Keep interactive service/size choices, source links, exact quote, seven-day availability and booking status in chat. Replace the sidebar's review responsibility with a compact inline card only after a valid quote/preferred slot. Acceptance and Send request remain explicit; edits invalidate acceptance. Never reserve or export from question/slot selection.
5. Customer sees relevant service availability/occupied indicators, never the full staff schedule. Full staff lanes remain exclusively in Business view. Preserve actual citations, original PDF pages and supported-passage highlighting.

## C. Business visuals and documents

1. Add compact blue-accent metrics from the existing session summary, with finite count transitions and clear-glass controls. Booked value remains labelled booked value, never revenue/profit.
2. Add a blue line/area chart of daily scheduled staff hours in the displayed week, derived from actual noncancelled calendar intervals in the workspace timezone. Include existing fictional jobs and label them honestly; split cross-day intervals correctly. Provide all seven numeric values accessibly. No invented trend, growth or business-performance data.
3. Share selected week between chart and staff calendar. Preserve assignment, review, approve/reschedule/cancel/complete actions and old reservations until reschedule approval. Give the empty request queue an intentional useful state.
4. Animate real card/calendar changes with finite opacity/transform transitions. Use optical rims and transparent/uncoloured glass on controls; paper/dense reading surfaces may remain light. Avoid nested large blur passes and per-frame React updates.
5. Rework Documents into paper previews with staggered arrival and restrained hover/focus lift. Keep actual title/version/private metadata, authorized reader, bounded replacement, atomic failure preservation and the revised-pet-instruction exercise. Current replacements get an honest distinct preview treatment, never an obsolete canonical page.

## D. Guided tour

1. Offer a first-visit centered welcome and a reachable Quick tour replay. Store only a versioned UI completion preference; no guest/session/CRM data. Denied storage still permits skip/replay.
2. Guide actual customer assistant, shortcuts and composer, then Business overview/review, staff calendar, documents and optional CRM. Perspective changes are presentation only: no provider, booking or CRM mutation. Finish/skip restores the starting perspective and useful focus.
3. Match sibling fade rhythm and spotlight cards with Choreograph typography/blue/glass. Measure real targets/cards, clamp to the visual viewport, smoothly scroll to offscreen targets, track resize/scroll and use a centered fallback if a target disappears. Keep actions reachable on short screens.
4. Back/Next/Skip/Finish and Escape work by keyboard. Underlying workspace is inert while modal; trap focus and restore it to the opener or a safe composer/replay fallback. Cancel animation frames, observers, scrolls and timers on close/unmount/reset. Do not auto-start over an actively typed draft or open source reader.

## Execution sequence and owning files

1. **Authority:** this ticket, queue, narrow blueprint/AGENTS corrections before app edits.
2. **Documents/orientation:** canonical preview generator/manifest/public assets; reusable paper component; entry/intro/CRM copy and scoped styles.
3. **Conversation:** curated questions, reply presentation, ChatWorkspace, inline review, WorkspaceClient and scoped workspace CSS. Remove the old planner once unused.
4. **Business/library:** pure record-derived weekly metric helper and edge-case tests; chart/count components; shared week in BusinessReview/StaffCalendar; Documents paper layout and transitions.
5. **Tour:** pure placement helpers and boundary tests; owned portal/CSS; real workspace targets, replay and safe first-visit preference.
6. **Integration/validation:** focused types/tests, actual fake API/PostgreSQL walkthrough and responsive/keyboard/source/tour checks. Then read-only validate against this whole packet, independently fix confirmed findings and revalidate. Record actual status/evidence only.

## Acceptance and check matrix

- [x] Intro visually explains all six original preloaded guides, source-backed answers and fictional Juniper; both paths use it; HubSpot's optional value and disconnect/uninstall are clear and honest.
- [x] Preview pages match canonical documents. Current version/citation pages open through authorized readers; replacement/error paths preserve the ready source and never mislabel an old preview.
- [x] Centered customer chat has no standing cleaning form/full staff calendar, visible direct-send shortcuts/all24 questions and safe typed-draft/pending/error/retry semantics. Native Enter/Shift+Enter tested; IME guards code-reviewed, not driven with a real IME.
- [x] User bubbles/new reply reveal work without history replay; source/quote/availability/explicit review controls work in chat with no automatic reservation/export.
- [x] Actual busy-first-choice/pets/carpet → quote → alternative slot → explicit request → Business approval → same calendar booking. Also verified regular/open-week, correction and source/replacement paths.
- [x] Chart matches records/timezone, empty/cancelled/blocked/cross-midnight cases and calendar week. Blue/glass hierarchy, count/chart/card animations and lifecycle controls remain functional.
- [x] Tour welcome/replay/all targets/role changes/scroll/Back/Next/Skip/Finish/Escape/resize/focus work without business mutations. Storage denial covered by focused tests.
- [x] Inspected1440×900,1280×720,768×1024,390×844,320×740 and844×390. No horizontal overflow; composer, source close and tour actions reachable. Loaded-asset scroll/motion measured; temporary probes removed.
- [x] Types, relevant bridge/callback checks, focused chart/tour behavior tests, fresh browser warnings/errors and whitespace pass. Existing app listeners were reused; no restart/dependency/live operation.
- [x] Final read-only validation covers each requirement; actual evidence and external/live/physical-device limitations recorded below.

## Evidence and validation disposition

### Implemented,23 October2026

- `guide-papers.tsx`, scoped guide CSS, `scripts/guide-previews.py`, `sample-guides.json` and public WebP assets expose actual original document pages. The generator verifies canonical source hashes; `--check` verifies all six sources plus rendered hashes/dimensions and original FAQ text. Public samples are distinct from the existing guest-authorized current-version reader. Replacements show an honest updated-guide paper, never an obsolete sample thumbnail.
- Entry and CRM copy explain the same Juniper guides/assistant/schedule on both paths, reviewed fictional changes in the visitor's own HubSpot, and disconnect versus uninstall/cleanup/admin notifications. Real OAuth/disabled/capacity/consent controls and continuous Continue loading remain. CRM is disabled locally; no real connection is claimed.
- `chat-workspace.tsx`, curated questions, `reply-text.tsx` and `chat-review.tsx` provide centered chat, three starters,24 direct-send questions across six visible topics, finite typed replies, actual source excerpts/citations, inline quotes/availability and revision-bound explicit request review. Removed the unused RequestPlanner component. Full staff lanes remain Business-only.
- `business-overview.tsx` and pure `calendar-metrics.ts` show actual summary counts/booked value and timezone-correct scheduled/blocked staff hours. Chart/day labels share measured positions; chart/calendar share the selected week, retained across perspective/tour changes. No revenue/growth trend is invented. Documents use staggered in-view paper arrival and hover/focus lift.
- `workspace-tour.tsx`, pure layout/preference helpers and scoped tour CSS provide a first-visit welcome, replay, eight actual-target steps, smooth scrolling, sibling fade rhythm, blue spotlight and neutral clear glass. Modal focus/inert restoration and animation/listener/observer cleanup are implemented. The stored value is only a versioned `seen` UI preference.
- `workspace.css` owns responsive conversation/business composition, blue accents, transparent controls and readable data/paper surfaces. No global motion suppression or second app preview was added. Temporary frame/reply/failure probes were removed after measurement.

### Actual fake-local walkthrough

The same hot-reloaded frontend45860/API45861/runner/PostgreSQL45862 stack was used. No paid/live provider call, sibling action or service restart occurred.

1. The busy/pets starter sent once, found occupied **24 October2026 at09:00**, cited Service Guide page2 for carpet exclusions and the Preparation Guide pet rule, and prepared the exact **$185 /4h30m** move-out/two-bedroom/oven quote. The original PDF page and supported passage opened in the existing reader.
2. Selected **Monday26 October13:30–18:00**, explicitly accepted the quote/time, sent the request, switched to Business, assigned **Noah** and approved. The same staff calendar contained the resulting booking; the chart included its4.5h. Booked value was185, labelled as booking value before payment.
3. Requested **Wednesday28 October13:30–18:00** instead. The original Monday reservation remained until explicit reschedule approval; afterwards Monday was free and Wednesday held Noah's4.5h. Chart and calendar agreed.
4. Opened the original Preparation Guide, used the revised-guide exercise through real local fake ingestion/pgvector, saw **Guest1 / Your replacement** with no old thumbnail, opened its current page and re-asked about pets. The answer cited the changed instruction about a trusted person outside the home and the actual Guest1 source.
5. Regular-clean/open-week returned seven days of service availability and zero StaffCalendar elements in Customer view. Browsed all six shortcut topics and24 unique questions. A rapid double-click on **Remove the oven.** sent one user message and produced the exact **$60 /1h30m** one-bedroom regular quote. An unrelated typed draft was preserved.
6. A bounded temporary local503 produced an honest error, released the spinner and placed the failed question in the empty composer. Try again replayed the same command successfully: two attempts, one injected failure. Recorded34 intermediate grapheme-reveal samples. History did not retype after changing perspectives. Native Shift+Enter added a newline; Enter sent one trimmed question and cleared it after success.
7. Accepted an inline quote/time, observed Send request enabled, then selected another available slot. Acceptance immediately reset and Send request disabled after the command settled while the composer was enabled. Slot selection did not reserve a new appointment.

### Responsive, tour and motion evidence

- Intro, Customer and Business were inspected at **1440×900,1280×720,768×1024,390×844,320×740 and844×390**. All six final sizes have no horizontal overflow and reachable composer/source/tour controls. Intro Continue fits the first four sizes initially;320px/short landscape naturally scroll to it.
- All eight tour steps passed desktop1280×720 and phone390×844. Welcome/replay, Back/Next/Skip/Finish, Escape including during transition, native focus wrapping, inert removal and replay focus restoration were checked. Starting Business perspective and selected week26 October were restored.320px and landscape tour cards/actions fit. Storage denial is covered by pure preference tests.
- Confirmed and repaired during validation: empty-chat composer overlap;320px header overflow; phone service-calendar overflow from inherited row styling; desktop chart/day-label misalignment; old FAQ preview dropping body text; quote acceptance surviving draft edits; Escape during tour transition; and tour-card/composer text contrast. Current tour/composer faces remain uncoloured/transparent; optical filtering and the existing backing layer provide contrast.
- The final chart/day-label horizontal error is **at most0.011px** across all six sizes. The final normal app tab had **zero warning/error entries** and no temporary probe. Temporary tabs were closed and the viewport override reset; user tabs and app processes were preserved.
- Final loaded-asset12-wheel samples: desktop1440×900 **304 frame intervals, p9516.8ms, maximum50.1ms, zero Long Animation Frame entries**; phone390×844 **320 intervals, p9516.8ms, maximum33.4ms, zero Long Animation Frame entries**. These are bounded local Chromium observations, not physical-device or universal performance guarantees.
- Ignored local receipts: `.runtime/sbs016-responsive-final.json` (retains first-pass failures separately), `sbs016-performance-{desktop,phone}-final.json`, `sbs016-retry-and-reply-check.json`. Actual screenshots include `sbs016-intro-{desktop,phone}.png`, `sbs016-customer-final.png`, `sbs016-business-{desktop,laptop,tablet,phone,small-phone,landscape}.png`, `sbs016-business-guides.png`, `sbs016-current-source-answer.png`, `sbs016-source-phone.png` and final `sbs016-tour-small-phone.png`.

### Executed checks and final read-only review

- Frontend TypeScript check passed: `node "C:/Program Files/nodejs/node_modules/npm/bin/npm-cli.js" run typecheck --workspace @choreograph/frontend`.
- **24 unique Node checks passed** across `local.test.mjs`, bridge/private-API/source/callback checks and the new calendar-metrics/tour-layout/tour-preference tests. New tests cover cancelled/blocked/empty intervals, timezone midnight and25-hour DST, viewport placement/scrims and denied preference storage. The initial sandbox run passed23 and could not inspect Windows CIM ownership for one lifecycle case; the focused existing lifecycle suite passed all5 outside the sandbox, including hidden helper survival/ownership and cleanup. This is the union of focused passes, not a claim that the initial sandbox run was green. Existing benign Node typeless-package warnings remain.
- **9 backend booking/knowledge tests passed in22.23s** with actual isolated PostgreSQL/pgvector and forced fake providers: `.venv/Scripts/python.exe -B -X utf8 -m pytest apps/backend/tests/test_booking.py apps/backend/tests/test_knowledge.py -q --tb=short`. The first sandbox attempt could not access45862; the bounded outside-sandbox rerun passed and its isolated database fixture cleaned up. Existing lifecycle tests briefly create owned test helpers; they do not launch another app instance.
- Canonical guide-preview integrity check passed: `.venv/Scripts/python.exe -B -X utf8 scripts/guide-previews.py --check`. Recreate with the documented script's `--renderer` argument pointing to the bundled official Poppler executable; no new PDF source/dependency was authored.
- Whitespace check passed with `git -c core.whitespace=trailing-space,space-before-tab,cr-at-eol diff --check`. The index remains empty; no staging/commit/push occurred during this UI packet.
- Final read-only review compared the settled affected components/helpers/styles/assets/tests and relevant CI command with every requirement above. It checked safety/approval boundaries, current-source rendering, retry/draft handling, timezone metrics, role/week preservation, animation cleanup, focus and mobile controls. Earlier landing/environment/provider/lifecycle edits are outside this packet's change claim. **Verdict: Meets ticket — no actionable findings.**

This is fake-local implementation/agent validation. Real HubSpot OAuth/export/uninstall, live OpenAI quality, hosted cloud/IAM, a fresh production/Linux build, physical devices/Safari, real screen-reader and real IME operation were not executed in this packet. Existing focused backend tests retain failed-replacement preservation evidence; no provider failure was converted into fake success. Human runnable visual acceptance remains the owner's next step on the same running app. This receipt does not establish deployment readiness.

### Owner copy correction,23 October2026

The owner rejected repeated demo/trial/fictional notices. This supersedes earlier recurring fictional/sample labels in this packet; introduce fictional Juniper once rather than repeating that fact throughout the workspace.

- Removed the header Demo badge, Sample mode/Live assistance badge, fictional composer hint/footer, chart disclaimer and completion-confirmation adjective. Timezone, actual connection status, reset/finish actions and booking approvals remain.
- Simplified guide-preview/library/reader metadata to Juniper guide and version. Original source document bytes and replacement provenance are unchanged. Tour copy introduces tasks without repeating that the business/jobs are fictional.
- Entry keeps one short fictional-company introduction. The CRM choice explains the shared Juniper workspace; setup/record previews use ordinary labels. Sharing consent retains the relevant sample-contact/reviewed-booking disclosure. Cleanup scope, disconnect/uninstall and HubSpot admin notifications remain explicit at their relevant controls.
- Frontend TypeScript and whitespace checks passed. The same hot-reloaded45860 app's Customer, Business, introduction and HubSpot choice screens were inspected; repeated status notices are absent, Business has no horizontal overflow, and the fresh browser log has no warnings/errors. No business/backend contract changed and no broad suite was rerun for this copy-only correction. Screenshots: `.runtime/sbs016-copy-customer.png` and `sbs016-copy-business.png`. Final read-only copy review: no actionable findings.

### Owner shared-entry layout correction,23 October2026

The owner requested that the Juniper introduction use the same layout as the following HubSpot choice screen. This supersedes the initial centered standalone introduction card in section A and its earlier screenshots.

- `EntryClient` now owns one persistent AppHeader across both steps. The introduction and CRM choice use the same `entry-page` width, padding, heading alignment/type scale and responsive `entry-choices` card grid. Removed the special full-screen centered shell, duplicate wordmark and its obsolete style rules.
- The introduction places actual guide previews/links in the first card and the three illustrated steps/Continue in the second. The original page reader, finite motion, one brief fictional-business explanation, timezone fallback, error handling and continuous button spinner remain. `EntrySetup` renders content under the shared header; OAuth/skip commands are unchanged.
- Checked1440×900,1280×720,390×844 and320×740: one header, shared main class, no horizontal overflow. Desktop/laptop Continue is visible initially; the stacked phone cards scroll naturally to Continue. At320px, introduction and CRM choice have identical header bounds and heading origin/size after the transition. No Opening your demo page or warning/error log entries appeared.
- Frontend TypeScript and whitespace checks passed. No new listener, service restart, dependency, backend/API change or broad suite was needed. Local screenshots `.runtime/sbs016-shared-intro-{1440,1280,390,320}.png`, `sbs016-shared-intro-phone-continue.png` and `sbs016-shared-choice-laptop.png`; measured receipt `sbs016-shared-entry-checks.json`. Read-only review: meets the owner correction; no actionable findings.

### Concise HubSpot notes,23 October2026

Owner requested less copy under the connect button. Removed the repeated sync explanation, shortened the unavailable/account-selection notes and reduced the exit explanation to “Disconnect anytime. Uninstall in HubSpot’s Connected Apps; admins are notified.” The existing sharing consent, finish/cleanup controls and their permission boundaries are unchanged. TypeScript/whitespace passed; the actual choice screen shows the short notes with no browser warnings/errors. Screenshot: `.runtime/sbs016-concise-hubspot.png`. No service restart or business command change.

### Hide geographic timezone labels,23 October2026

Owner requested no visible location. Removed the Customer/Business timezone header and its empty context wrappers/styles. Calendar, review and booking cards say Local time instead of exposing the IANA region/city; fallback input placeholders no longer include a geographic example. Detection, server validation, stored workspace zone, clock formatting and scheduling commands are unchanged. TypeScript/whitespace passed; both actual workspace perspectives have no Africa/Cairo label or context wrapper, retain Local time on scheduling cards and have no overflow/browser warnings. Screenshot: `.runtime/sbs016-no-location-business.png`. No restart or broad backend retest was needed for this presentation-only change.

### Integrated Send control,23 October2026

Owner rejected the heavy textarea focus rectangle and requested Retailor's integrated send arrangement. Read sibling `apps/frontend/src/features/assistants/conversation-panel.tsx` and `tailor.module.css` without modifying the sibling. Adapted its full-width borderless textarea, reserved control row and lower-right44px arrow button to Choreograph's clear glass/blue controls. The composer is one surface; textarea focus adds no inner rectangle. A soft outer shadow marks field focus; keyboard focus for the send control and other controls remains. The textarea retains its label, keyboard hint, vertical resizing, pending spinner, duplicate guard and existing send/IME behavior.

TypeScript/whitespace passed. Focused composer checks at1440×900,1280×720,390×844 and320×740 show a44×44 Send button fully inside the input surface, no text/button overlap, two short text lines fitting, no textarea border/outline and no horizontal overflow. Corrected initial four-pixel row overlap and multiline scrollbar during the checks. The previous test workspace expired during the first send attempt and correctly required a new demo; in a fresh local fake workspace, Shift+Enter preserved a newline and the arrow sent one message/one actual cited reply. Native Enter sent exactly one additional message/reply; both submissions cleared/re-enabled the input without errors. Browser warning/error log is empty. No provider/account activation, restart, second app instance or broad backend suite was needed. Screenshots: `.runtime/sbs016-integrated-composer-final.png` and `sbs016-integrated-composer-{1440,1280,390,320}.png`; receipt `sbs016-integrated-composer-checks.json`. Read-only review: no actionable findings.

### Bounded chat-window revision,23 October2026 — complete locally

The owner requested a recognizable chat window filling the available device screen, no outer page scrolling in Customer view, a smaller/less crowded conversation and composer, automatic latest-content following and one contextual shortcut row. This supersedes the earlier page-scrolling customer composition, persistent starters and always-visible topic/question rows. Business view keeps its ordinary full calendar/page layout.

Plan before source changes:

1. Give Customer view a viewport-bound shell with the existing app header/footer and a visibly framed, compact chat panel. Only conversation history scrolls vertically; guides and initial job starters live in that scroll area. Preserve independent authorized source-page scrolling and mobile source overlay. Handle dynamic/visual viewport changes without changing app listeners, browser zoom, backend timezone or business state.
2. Keep one horizontally browsable suggestion row above a compact, auto-sized input with the inset44px send arrow. Prefer actual next service/size replies and validated assistant suggestions; deduplicate/cap them. The full24-question bank stays reachable in an optional accessible dialog, not a permanent second/third row. Show three job starters only before the conversation begins.
3. Scroll the conversation element to its latest activity/card on send/reply/revision/size changes, including asynchronously loaded availability. Smooth motion owns the inner pane only, cancels cleanly and permits manual history reading between updates. Do not auto-open a citation reader over a new phone reply; citations remain explicit/reachable.
4. Inspect Retailor's conversation/input/layout and Retrosum's scroll/follow-up patterns read-only. Preserve ordinary chat commands, user draft/retry, actual source excerpts, seven-day availability, explicit request/Business approval, history reveal rules and tour focus/targets. Adjust customer tour scrolling to its actual pane as needed.
5. Validate initial/history/loading/error/source/availability states on desktop, short laptop, tablet, phone,320px and short landscape. Assert no outer horizontal/vertical overflow, reachable composer/send, one shortcut row and latest scroll position. Check direct shortcuts, optional question bank, native Enter/Shift+Enter, reader and tour; run types plus meaningful contextual-choice/scroll helper checks, then record actual evidence and a read-only verdict. Physical keyboard/Safari/live-provider acceptance remains distinct.

Implementation and actual validation:

- `customer-chat.css` owns a distinct framed reading surface with a compact chat header, smaller message/card spacing, one suggestion row and a compact auto-sized composer. `WorkspaceClient` bounds Customer view to the dynamic visual viewport, isolates outer scrolling and restores the prior document overflow when changing to Business/unmounting. The shared app header/footer remain reachable. Business keeps its ordinary page/calendar scrolling. No browser zoom, listener, service lifecycle, dependency or backend/provider configuration changed.
- `use-chat-scroll.ts` follows the actual history pane on new activity and asynchronously sized content. New content scrolls smoothly; viewport/composer-size changes immediately retain the latest position. Native manual history reading remains possible between updates; motion/RAF/ResizeObserver/listeners cancel on unmount. Source pages open explicitly, preserving the chat after replies. Guides use an optional header-launched dialog to keep the chat header small, superseding the plan's inline guide shelf.
- `conversationShortcuts` prioritizes current service/home-size choices, real quote/request stage and validated assistant suggestions, deduplicates recent questions and caps the single row. Three job starters appear only before messages. The optional question dialog retains all24 questions/six topics, direct sending, Escape/focus wrapping/restoration; six actual guides and authorized PDF readers remain reachable. Tour copy now describes the contextual row/plus control.
- Actual fake-local sequence: manually moved history to the top with native Home; chose **Regular clean →1 bedroom →Find a time**; the row advanced at each stage, an unrelated typed afternoon draft survived, and each settled update ended at the bottom. Quote was **$60 /1h30m**. The seven-day card and loaded date/time alternatives stayed inside history. Selected **Monday26 October13:30–15:00**, explicitly reviewed/sent, switched to Business, assigned **Noah** and approved. Customer view showed the same confirmed booking; Business document overflow was restored normally, then Customer's outer containers returned to zero scroll. No CRM records were sent.
- Checked all24 library questions, six topics, keyboard wrapping/ Escape/replay focus, direct pet-question sending, no automatic reader opening, explicit original Preparation Guide page1 with a real rendered canvas, desktop side pane and390px phone reader. Eight phone tour steps fit and correctly switched Customer/Business scroll modes, then restored Customer view. The owned test workspace reset completed; its empty state had three job starters and one shortcut row. The busy starter then found occupied **24 October09:00**, prepared **$185 /4h30m** and showed its availability inside history. Native Shift+Enter grew the compact input to64px for two lines; Enter sent one subsequent pet question and cleared it.
- Final initial/history geometry checks at **1440×900,1280×720,768×1024,390×844,320×740,844×390 and390×360** passed: no outer horizontal/vertical overflow, all outer scroll offsets zero, chat entirely in the viewport, Send visible, one unwrapped shortcut row, and history at its latest position with **zero-pixel bottom gap**.390×360 is a synthetic short/keyboard-sized viewport, not physical-keyboard evidence. Initial three starters disappear after a message. Fixed an inherited auto-height/margin stretch problem during validation; resized viewports now retain the end immediately instead of showing an intermediate animation gap. Wheel input over the outer header did not move the page.
- Frontend TypeScript, whitespace and **9 focused Node tests** passed (four new contextual-choice cases plus existing tour geometry/preference cases). CI includes the new choice tests. Existing benign Node typeless-package warnings remain; the browser warning/error log is empty. Error-banner bounds/retry wiring were reviewed in source; no new injected HTTP failure was run in this layout pass. Earlier503/retry evidence remains historical. No broad backend suite, production/Linux build, live account/provider or physical Safari/screen-reader acceptance is claimed.
- Read-only settled review covered viewport/focus cleanup, inner scrolling, duplicate/draft guards, contextual choices, source authorization, card/approval bindings, accessible optional libraries and Customer/Business/tour transitions. **Verdict: meets the owner revision; no actionable findings.** The earlier guide, approval, timezone/privacy and copy corrections remain.

Local evidence: `.runtime/sbs016-bounded-chat-checks.json` retains initial transition samples separately from final zero-gap checks; `sbs016-chat-window-{1440x900,1280x720,768x1024,390x844,320x740,844x390,390x360}.png`, `sbs016-chat-empty-*`, `sbs016-chat-window-laptop.png` and `sbs016-chat-frame-source-phone.png` show the actual app. Temporary browser tabs/viewport overrides are cleaned up at handoff. The same hot-reloaded45860 frontend remains; no Git staging/commit/push or Figma work occurred.

Owner navbar follow-up: removed the Juniper Cleaning label from the shared intro/HubSpot header and Customer/Business header. Juniper remains in the page content. Frontend TypeScript and whitespace checks passed; the actual hot-reloaded workspace navbar was inspected and captured in `.runtime/sbs016-navbar-without-company.png`.

### Timezone on scheduling cards,23 October2026

Owner correction supersedes the earlier Local time-only card wording: keep the standalone geographic/timezone header removed, but label the actual saved scheduling timezone on availability, request review, Business review, staff calendar and booking outcome cards beside their times. Use the same server-validated workspace zone as clock formatting; leave timezone detection, persistence and scheduling unchanged. Validate types and actual card layout on laptop/phone using the existing hot-reloaded app.

Implemented all five labels as `Timezone: {saved zone}` beside the corresponding formatted times. Actual availability and inline request review were inspected at1440×900,1280×720 and390×844; card/document widths have no horizontal overflow. The phone Business staff calendar shows the same zone, while both workspace headings/navigation have no standalone timezone. Selected a draft slot to inspect review; did not submit a request or reserve a booking. Frontend TypeScript and whitespace checks passed, browser warnings/errors were empty. Source review confirmed Business request/outcome labels use the same zone as their clock formatters; those lifecycle states were not newly created for this copy change. Evidence: `.runtime/sbs016-timezone-cards-{1440,1280,390}.png` and `sbs016-timezone-staff-phone.png`. Temporary tab/viewport override cleaned up; existing hot reload reused. Read-only review: no actionable findings. No backend, provider, lifecycle or Git write changes.

### Business calendar before chart,23 October2026

Owner requested the staff calendar above the line chart. Keep the summary metrics first, then staff calendar, then scheduled-hours chart, then request review. Move the existing calendar into the overview composition with its same shared week callback; preserve timezone/records/navigation and keep the overview tour spotlight focused on summary metrics. Check actual desktop/laptop/phone order and week synchronization, plus types/whitespace, on the existing app.

Implemented that DOM/visual order in BusinessOverview/BusinessReview, with consistent section spacing. The overview tour now highlights the metrics and describes their counts/value. Actual1440×900,1280×720 and390×844 checks show metrics → staff calendar → chart → requests with no horizontal overflow. Next/previous staff-week controls update both calendar and chart to the same week; returned to the original week. TypeScript/whitespace passed and browser warning/error logs were empty. Screenshot `.runtime/sbs016-calendar-before-chart.png` and measured order receipt `sbs016-calendar-order-checks.json`. No booking mutation, restart or new listener; temporary browser/viewport cleaned up. Read-only review found no actionable issues; no broad backend or full tour replay is claimed for this layout-only correction.

### Interactive calendar entries,23 October2026 — complete locally

Owner requested clickable staff calendar slots with an expanded information dialog using the landing's chat-to-calendar flight. Scope: existing occupied calendar entries, including blocked seed records and confirmed/completed guest bookings; opening details is read-only and does not prepare/reserve/change a booking.

1. `staff-calendar.tsx`: turn each actual event into a keyboard-operable button with a shared Motion layout identity, preserve staff/date/time/status colours, and keep the same week/records. Namespace shared identities per calendar. Use the landing's spring stiffness250/damping29/mass0.9; animate the selected card into a centered portal and back into its original slot. Keep a slot placeholder so the calendar does not reflow.
2. `calendar-event-dialog.tsx` and scoped `calendar-details.css`: show actual title, date, start/end, saved timezone, cleaner, duration and status. For an exactly matching guest request/booking, include real service items and quote; do not invent those details for blocked seed records. Keep the information compact and readable on phones/short screens with internal scrolling.
3. Reuse dialog focus handling; make the underlying workspace inert and freeze background scrolling through the closing animation. Close by button, Escape or backdrop, trap keyboard focus, restore the originating event without a page jump, clean up on perspective/workspace/week changes and dismiss an event removed/cancelled by refreshed state. Preserve source/CRM/approval boundaries.
4. Validate actual blocked entries, multiple staff/slots, close/return animation, keyboard wrapping/restoration, backdrop, scrolled-page origin, repeated open/close and viewport resizing on desktop/short laptop/phone. Inspect confirmed booking details if locally reachable without external services. Run frontend types, focused existing checks where relevant, whitespace and a settled read-only review. Reuse hot reload with no new listener/provider calls; record exact evidence and untested states.

Implementation and actual evidence:

- Actual staff events are Motion buttons with an open affordance, keyboard Enter support, per-calendar shared identities and accessible date/time/cleaner labels. Existing slot geometry stays in place. The portal uses the landing's spring and matching card surface, with a finite content reveal and fading backdrop. Event arrival/hover remains animated through Motion rather than a competing CSS transform animation. Empty/closed lanes are not advertised as bookable availability.
- The dialog reads only the selected workspace record and exactly matched request/booking. It shows actual status, local date/time, stored timezone, cleaner and elapsed duration. Seed blocks have no invented client/service/price. A guest booking adds actual quote items and total. No new endpoint, provider request, reservation or lifecycle action runs when inspecting a slot.
- Opened Ada's Friday09:00–12:00 seed record and Noah's14:00–16:00 record; verified3h/2h and the corresponding cleaner. Captured actual shared-layout intermediate widths of about176→510px when opening and480→154px while closing before unmount. Escape, backdrop, Close and Back to calendar work; Shift+Tab/Tab wrap between the two close actions. Final focus returns to the originating card, background overflow/padding are restored and no dialog remains. At the same viewport, opening/closing retained the scrolled-page position363px. Wheel input outside the short-screen dialog left page/dialog scroll positions unchanged.
- For the linked-booking branch, explicitly reviewed/sent the existing local draft and approved it for Noah on **Monday26 October09:00–13:30**. Its calendar dialog shows **Confirmed**,4h30m, move-out/two bedrooms **$160**, inside oven **$25**, total **$185**. The same actual calendar/chart records include the booking; CRM is not connected and no CRM work was sent. This one local booking remains available for owner inspection.
- Checked **1440×900,1280×720,390×844,320×740 and844×390**. Every settled dialog is within the viewport with no horizontal content overflow. Longer booking details scroll internally on the short laptop/landscape; native keyboard wrapping brought Back to calendar into view while the outer page stayed fixed. Live resizing, multiple entries and repeated open/close passed. Current source reviewed for week/workspace/removal cancellation and unmount cleanup; external concurrent cancellation, completed-state rendering, physical devices/Safari and screen-reader operation were not newly driven.
- Final frontend TypeScript and whitespace checks passed, scoped CSS parses, six existing calendar-metric/tour-geometry tests passed, and browser warning/error logs were empty. Existing benign Node typeless-package warnings remain. No broad backend suite, production/Linux build, live provider/account or hosted acceptance is claimed. The same hot-reloaded app was reused; temporary tab/viewport cleaned up, no staging/commit/push.
- Settled read-only review covered current record/request matching, formatting, selected-state retirement, modal focus/inert/scroll restoration, portal/layout identity, responsive bounds, tour target preservation and read-only action boundaries. **Verdict: meets the owner request; no actionable findings.** Evidence: `.runtime/sbs016-calendar-dialog-checks.json`, `sbs016-calendar-dialog-{laptop,phone,320}.png` and `sbs016-calendar-dialog-confirmed-{desktop,phone}.png`.

### Guide-to-reader expansion,23 October2026 — complete locally

Owner requested the same card-to-dialog animation for guide previews, with centered dialogs for both guides and calendar entries. Apply it consistently to Business guide previews/Read guide actions and the Customer guide shelf, plus the existing introductory sample previews. Keep RAG citation passages/current-source authorization and the established citation companion intact.

1. Extract the proven calendar portal/spring/focus/scroll-lock behavior into a shared expanding-dialog primitive. Keep the calendar's actual content/animation. Reuse the dialog focus hook with an inert-layer guard so an underlying guide library cannot handle an inner reader's Escape/Tab.
2. Wrap each guide collection in its own Motion layout group; a clicked paper expands into a centered reader and returns to that paper on close. Retain source geometry, source-button focus, explicit Close/Escape/backdrop, inactive background and internal reader scrolling through exit. Customer's guide shelf stays behind the reader so the reverse animation has its source.
3. Add an embedded mode to the existing authorized SourceReader, hosted by the new guide dialog. Preserve actual document fetch/version/page/excerpt/zoom/error handling and PDF cancellation. Only the dialog host owns modal focus. Preserve replacement validation/atomic behavior; never show a canonical page as a replacement. Intro samples keep their actual static source previews.
4. Validate Business and Customer PDF/text guide opening, page/zoom controls, actual canvas, source highlighting, close/return motion and keyboard restoration/nested Escape; inspect phone/short laptop/desktop and resize. Recheck calendar opening after the shared-shell extraction. Run focused types/whitespace/CSS checks and relevant existing reader checks. Reuse hot reload, no new routes/listeners/provider spending or Figma changes. Record actual coverage and limitations.

Implementation and actual validation:

- `ExpandingDialog` now owns the shared centered portal, landing-matched spring, background isolation/scroll lock, backdrop dismissal and focus return. Calendar details reuse it. Guide collections have distinct layout groups: Business papers and Read guide controls, the Customer guide shelf and the introduction's sample papers/links expand into centered readers and return to the original source. Source papers remain in layout while reading. The extracted focus hook ignores inert/handled layers, and an inner reader owns Escape without dismissing its shelf or a cited answer pane. Nested shelf blur is suppressed while the reader's backdrop is active.
- `GuideReaderDialog` embeds the existing authorized SourceReader. Its actual detail/source fetches, PDF worker/render cancellation, versions, page controls, zoom, supported passage and error behavior are retained. Original samples remain static actual page previews; guest replacements still use current authorized source bytes and their distinct thumbnail. Existing RAG citation companions remain available, independently of the guide collection's centered reader.
- Actual Business paper opening and Read guide action both passed. Service Guide rendered actual canvas **page2**, zoom **125% →Fit**, and the carpet-exclusion passage. Customer shelf opened actual PDF page1 and the text Service Questions guide. Escape returned to the still-open shelf with focus on the originating guide; closing the shelf preserved an existing Preparation Guide citation reader, actual canvas page1 and pet-instruction highlight. Closing a Business reader returned focus to its Read guide control. Backdrop and repeated open/close worked; overflow/padding and background interactivity were restored.
- Introduction Service Guide expanded from the paper fan, advanced to its actual page2 and returned to the Preview button. Calendar details were rechecked after extraction and after the resize repair: the same centered **520px** dialog shows Ada's09:00–12:00/3h record, closes normally and restores its slot. No booking/source replacement mutation was made in this follow-up.
- Settled guide bounds passed **1440×900,1280×720,390×844,320×740 and844×390** with no outer horizontal overflow and internal reading scroll. Actual guide widths grew about721→877px on opening and returned849→249px in sampled closing frames before unmount. Found and repaired a stale Motion exit measurement after resizing: an observer invalidates layout only when the panel's actual client dimensions change, never per transform frame. The repaired phone return shrank about340→146px toward the newly sized paper. Reader/tablet rotation may put that source below the viewport after the underlying Business page reflows; focus restoration intentionally does not jump the page.
- Final frontend TypeScript/whitespace and scoped CSS parse checks passed; **six existing source-bridge/tour-geometry tests** passed. Existing benign Node typeless-package warnings remain; actual browser warning/error logs were empty. The source-bridge tests retain PDF/text isolation/header boundaries. Failed-provider injection, a fresh replacement, complete tour replay, physical Safari/screen-reader operation, production/Linux and live/hosted acceptance were not newly run for this presentation change.
- Settled read-only review checked current-source/version matching, no replacement fallback to old thumbnails, nested focus/Escape/scroll restoration, resize observer cleanup, PDF cancellation, source-pane preservation, shared identity namespaces and original calendar semantics. **Verdict: meets the owner request; no actionable findings.** Evidence `.runtime/sbs016-guide-dialog-checks.json` preserves the initial resize sample separately from corrected steady/resized returns; `sbs016-guide-dialog-business-{desktop,laptop,phone}.png` and `sbs016-guide-dialog-customer-phone.png` show the real app. Existing hot reload reused, temporary tab/viewport cleaned up, no new listener/dependency/provider/Git action.

Owner composer-hint follow-up: removed “Enter to send · Shift+Enter for a new line”, its obsolete aria-describedby reference and unused hint styles. Enter/Shift+Enter handlers are unchanged. Actual hot-reloaded Customer view has no hint/reference, keeps the composer visible and fits720px without outer overflow. TypeScript, affected CSS parsing and whitespace passed. Screenshot `.runtime/sbs016-chat-without-keyboard-hint.png`; temporary tab closed, no restart or Git action.

Owner footer/navigation follow-up: removed the entire workspace footer and its unused styles. Reset demo is now a clear secondary action beside Quick tour in the shared navbar; phones retain an accessible labelled reset icon. The same confirmation and guest.reset callback are preserved by source review; no fresh reset was performed on the current workspace. Customer history uses the reclaimed space. Actual Customer1440×900,1280×720,390×844,320×740 and390×360 plus Business1280×720,390×844 and320×740 checks show no footer, one navbar reset, no horizontal overflow and reachable view controls. Customer retains no outer scrolling/composer clipping. Adjusted compact-header padding so the view switch fits entirely inside the short-screen bar. TypeScript, affected CSS parsing/whitespace passed, browser warnings/errors empty. Evidence `.runtime/sbs016-reset-navbar-final.png` and `sbs016-reset-navbar-checks.json` (initial short-screen sample retained separately from the corrected bounds). Temporary tab/viewport cleaned up; no service restart, booking mutation or Git action.

### Tour replay through chat,23 October2026 — complete locally

Owner requested removing navbar Quick tour and allowing replay only through chat. Preserve first-visit onboarding. Recognize explicit tour requests (`/tour`, show/restart the tour) before the ordinary chat command; open the existing tour without an AI/provider/domain mutation. Add one tour action inside the optional More questions dialog, keeping the single contextual row and all24 business questions. Preserve an unrelated draft, restore focus after exit, replace obsolete navbar-tour focus fallbacks with a surviving control, and remove unused navbar-tour styles. Validate command positives/ordinary-question negatives, typed and shortcut replay, Exit/Escape/focus, draft/history preservation and navbar layout on laptop/phone; run focused tests/types/CSS/whitespace using the existing app.

Implemented narrow explicit tour-command recognition in ChatWorkspace, an optional More questions →Take a quick tour action and the existing WorkspaceTour callback. Removed the navbar action/unused styles; focus fallbacks now use the composer or surviving Reset demo control. First-visit preference/onboarding logic is unchanged. No new shortcut row, question removal, backend command, provider call or booking change.

Actual typed **show me the tour** and **/tour** opened the welcome; Show me around reached step1 of8. Escape, Skip and Close returned to chat; the typed command cleared and focus returned to the composer. The More questions action also opened the tour while preserving an unrelated **I prefer an afternoon clean.** draft. History remained six messages through all three replays. Cleared only that test draft afterwards. Customer1440×900,1280×720,390×844 and320×740 plus Business1280×720/390×844 have no navbar Quick tour or horizontal overflow; Customer retains the screen-fitting composer. TypeScript/CSS/whitespace and **11 focused Node checks** passed, including explicit command positives and all24 ordinary-business-question negatives. Browser warning/error logs empty; existing benign Node typeless-package warnings remain. First-visit automation is source/preference-tested, not newly simulated; full eight-step/physical-device/live-provider acceptance was not rerun for the replay-entry change. Read-only review: no actionable findings. Evidence `.runtime/sbs016-navbar-tour-in-chat.png`, `sbs016-chat-tour-menu.png`, `sbs016-chat-tour-phone.png` and `sbs016-chat-tour-checks.json`. Temporary tab/viewport cleaned up; hot reload reused, no Git/provider/lifecycle action.

### Chat bubble motion,23 October2026 — complete locally

Review actual message entrance and history following under the existing hot-reloaded app. Measure the optimistic-to-confirmed handoff, scroll movement and frame gaps; preserve one bubble identity, use a finite transform/opacity entrance, and keep one noncompeting scroll driver. Validate short/long sends, consecutive sends, sourced answers, reload history, interrupted follow and phone/short-laptop/desktop bounds. Preserve reply typing, Send/error recovery, sources and booking commands; run focused logic/types/CSS checks and remove temporary instrumentation.

Confirmed the visible restart in a bounded real local send: the optimistic user article was removed and replaced by an accepted article, starting bubble-arrive twice (about40ms and273ms). Presentation now reconciles both through one keyed sibling list, preserves the local key after acceptance, and distinguishes repeated identical messages. Failures still remove the optimistic row and retain the retryable draft. The finite280ms entrance animates only the bubble body with a small6px/2% movement and no overshooting curve or whole-row scaling. History-following ignores repeated notifications for the same target; wheel/touch cancels both its queued frame and running scroll.

Actual repeated short/larger multi-line sends now have one bubble entrance and the same article/body through confirmation. Refreshed history has no entrance or typing replay. Captured desktop/phone frame p95 is about16.8–16.9ms; final repeated multi-source phone capture maximum gap33.3ms and zero final scroll gap. An earlier phone response capture had a99.9ms gap; it did not recur in the attributed repeat. That repeat also recorded a50.7ms development submit frame (39.7ms React development event handler, blockingDuration0), so this is bounded local Chromium evidence, not a promise of universal frame rate. Original assistant typing/accessibility remains unchanged.

Final1440×900,1280×720,390×844 and320×740 checks: no outer vertical/horizontal overflow, composer visible, latest history gap0. Manual history scrolling stays put with document scroll0. Actual Preparation Guide PDF canvas and highlighted cited passage rendered; closing returns to chat. Fifteen focused message/question/tour tests passed during this slice; final types, ten message/question tests, CSS parsing and whitespace passed after instrumentation removal. Browser warnings/errors empty. Pure tests cover accepted handoff, unrelated updates, failed-send removal/retry and identical consecutive sends; no network-failure injection or new empty-guest reset was performed. Preserved current booking; added only local fake-provider question exchanges. No new listener/restart, live-provider spending, Git action or production-build claim. Evidence `.runtime/sbs016-chat-bubble-checks.json`, `sbs016-bubble-before.json`, `sbs016-bubble-after-desktop.json`, `sbs016-bubble-multisource-phone.json` and `sbs016-chat-bubble-fixed.png`. Temporary probe removed, temporary tab closed and viewport restored.

### Stable availability and UTC labels,23 October2026 — complete locally

Owner reports ambiguous unavailable labels/red markers, geographic timezone display and chat movement on week/day/slot/request actions. Preserve server-owned IANA scheduling and reservation rules. Centralize date-aware UTC-offset labels across Customer/Business calendars, review, outcomes and dialogs; remove geographic examples from fallback copy. Clarify elapsed dates versus no fitting appointment, remove unhelpful occupied markers. Retain loaded calendar while refreshing, keep day/slot areas a stable size with local slot overflow and finite fades. Follow new chat activity, preserve the history footprint/scroll position during embedded-card interactions, and keep explicit manual scrolling usable. Verify real date navigation, differing slot counts, selecting/refetching and Send request before/after bounds at desktop/short laptop/phone; check DST/partial offsets, semantic labels, message identity/types/CSS and source/booking boundaries. Use the existing hot-reloaded app only.

Implemented one numeric UTC-offset formatter for availability, staff calendar, Customer/Business review, booking outcomes and event dialogs. Appointment offsets use their actual start date; a displayed week lists both offsets if it crosses DST. Internal IANA storage, local-time interpretation and UTC instants are unchanged. Removed geographic/IANA examples from fallback prompts; manual server validation remains. Added the display rule to AGENTS and blueprint7.1.

Availability now distinguishes **Past date**, **Too late today**, **No times**, **Closed** and **Not open yet**, with a specific explanation for the selected day. No fitting full-duration slot does not claim both cleaners are completely booked. Removed occupied red-line indicators and their unused styles. Cached rendered data remains present through a refresh (not an availability cache across server revisions); old times are disabled until the latest result arrives. Fixed day/option dimensions, contained slot-list scrolling, reserved UTC metadata space and finite opacity transitions prevent week/day content from collapsing and expanding. Errors retain a reachable Retry action; failure injection was not performed.

History following now responds to new messages/local chat sends, not every revision/pending flag. Embedded controls stop following and retain the current content footprint until new chat activity or a viewport change; populated history aligns from the top so shrinking request content does not push earlier messages down. Pointer, keyboard and accessible click activation are handled. The **Juniper is working** row is now limited to actual chat sends: it previously appeared during draft/request mutations and moved the calendar53px. Captured that intermediate failure, then removed its cause. No domain/API/provider or reservation rule changes.

Real local checks: final phone slot change, quote review and Send request have **0px history-scroll/calendar-position/height movement** through their complete captured transitions. Available/closed days switch10→0→10 times without resizing. Desktop day transitions and phone/narrow week changes (including the DST boundary) likewise remain in place; phone card height584px throughout those week changes. One actual skipped-CRM request for Saturday31October13:30 was submitted for review; the original Monday26October confirmed booking remains intact. No approval, reservation or CRM-sharing action was performed; the submitted request remains awaiting review. Business shows one confirmed/one awaiting request, with UTC+03:00 and UTC+02:00 respectively; an actual existing-event dialog shows UTC+03:00. Two later fake-provider question turns confirm that new messages resume following after a calendar interaction and newly fetched availability still follows; normal reload ends at gap0. Viewport checks preserve an anchored reading position after manual interaction rather than forcing the newest message on each resize.

Final1440×900,1280×720,390×844 and320×740: no outer overflow, composer reachable, no geographic timezone label/occupied marker/probe. TypeScript,16 focused timezone/availability/message/question tests, CSS parsing and whitespace passed. Offset tests include UTC zero, negatives, half/quarter-hour offsets, appointment DST and week DST changes. Browser warnings/errors empty; existing benign Node module-type warnings remain. Local Chromium/fake-provider evidence only; no physical-device, paid/live-provider, production build or new database-invariant claim. Temporary app-owned probe removed, temporary tab closed and viewport reset; existing hot reload reused with no new listener/restart or Git action. Evidence `.runtime/sbs016-availability-checks.json`, `sbs016-availability-captures.json` (includes the superseded53px intermediate capture) and `sbs016-stable-availability-final.png`.

### Business summary navigation,23 October2026 — complete locally

Make all four summary cards native buttons targeting the existing requests/review section through the shared smooth ScrollButton. Preserve values, count-up motion, materials and responsive grid. Add hover/focus affordances, an explicit section target/focus anchor and spacing. Ensure Enter activation is not cancelled by the shared scroll interruption listener. Validate all cards, keyboard activation/focus, intermediate smooth-scroll positions and desktop/phone fit without mutating requests.

All four metric cards now use native ScrollButton controls, preserving their count-up values, materials and entry motion. They target one labelled/focusable booking-requests section with scroll spacing. Added hover/cursor and keyboard-focus affordances. Reused the existing900ms scroll animation; Enter no longer cancels its own activation through the window interruption listener. Wheel/touch/focus-navigation interruptions remain supported.

Actual Requests, To review, Confirmed via Enter, Booked value and narrow-phone To review via Space checks record intermediate document positions followed by the review section at44px from the viewport top and focus on booking-requests. No URL/route change or request mutation. Four-card layouts at1440×900,1280×720,390×844 and320×740 have no horizontal overflow or clipped card content; expected two-column phone grid retained. TypeScript, CSS parsing and whitespace passed; browser warnings/errors empty. No new mirror tests for this reversible navigation change. Read-only review found no actionable issue. Evidence `.runtime/sbs016-summary-scroll-checks.json`, `sbs016-clickable-business-summary.png` and `sbs016-summary-scroll-phone.png`. Existing hot reload reused; temporary tab/viewport cleanup completed, no service/Git/provider action.

### Appointment status styling,23 October2026 — complete locally

Owner requests one status vocabulary/style for seeded and visitor appointments and delegates the cancellation choice. Use blue Scheduled, green Completed and muted-red Cancelled with visible labels and a compact legend. Keep cancelled history visible/clickable while existing backend availability and chart exclusions continue to release its time. Normalize only the known legacy Existing appointment seed blocker to the same Scheduled presentation; retain neutral Unavailable for actual staff blocks. Do not infer completion from elapsed time or invent customer/price details. Apply the same tones to event dialogs, Customer outcome and Business request review. Preserve persisted reservations, existing scheduling, UTC labels and shared expansion motion. Validate status mapping and cancellation/hour invariants, actual seeded/confirmed UI and dialog states across desktop/phone, types/CSS/whitespace. No seed reset, synthetic persisted bookings, new listener or API restart is needed for this presentation change.

Implemented a shared appointment presentation/status mapping. The known unlinked Existing appointment seed blockers now use exactly the same Scheduled blue presentation as confirmed visitor bookings, with the ordinary Cleaning appointment title; genuine staff blocks retain neutral Unavailable. Calendar events, expansion dialogs, Customer booking outcomes and Business review badges agree on blue Scheduled/confirmed, green Completed and muted-red Cancelled. Added explicit status text/symbols and a compact legend (W3C use-of-color guidance: https://www.w3.org/WAI/WCAG22/Understanding/use-of-color). No date-based auto-completion or invented customer/price information.

Cancelled records are retained by the Business day selector and stay clickable in the same centered expanding dialog. Cancellation details explain that the appointment no longer reserves time; this does not claim the interval has no other bookings. Existing domain availability and weekly chart exclusions remain intact. Added a meaningful local-day/cancelled-history selector test alongside status classification/consistency tests. No calendar reset, synthetic persisted appointments, reservation/booking mutations, backend/source/schema changes or provider action.

TypeScript,12 focused status/calendar/UTC tests and CSS/whitespace passed. The existing isolated PostgreSQL cancellation/reschedule/completion test passed (1): failed reschedule preserves the old booking, cancellation releases the eligible staff/time and completion is distinct. Initial sandbox network denial was resolved by approved isolated-test execution outside the sandbox; development data was untouched. Actual same-week seeded and visitor appointments show identical class/background/text color and labels; seeded and real-quote dialogs remain centered, including390×844. Four1440×900,1280×720,390×844 and320×740 checks show no horizontal/legend overflow or Existing appointment wording. UTC labels and shared expansion motion preserved.

A transient Fast Refresh import/call-site mismatch occurred during editing, was fixed, and caused one development reload; final fresh load has no warning/error and five correct same-style events. Both the intermediate log and clean fresh-load evidence are retained in `.runtime/sbs016-appointment-status-checks.json`. Completed/cancelled mapping, history visibility, hours exclusion and cancellation release were logic/database-tested; the current guest has no completed/cancelled events, so those live visual states were not newly fabricated. An optional static local-file preview was blocked by browser protocol policy and was not served or otherwise bypassed. Evidence `.runtime/sbs016-unified-appointment-status.png`, `sbs016-appointment-status-phone-dialog.png` and checks JSON. Temporary app/blank-preview tabs closed and viewport reset; no new listener, service restart, Git action or live-provider claim.

### Persistent calendar examples and controls,23 October2026 — complete locally

The owner now authorizes actual completed/cancelled sample records, clearing cancelled calendar cards and status visibility controls. Add these to the same persisted Juniper calendar for existing and new guests, without resetting their workspace or moving existing records.

1. Add a versioned, once-per-workspace history seed using the existing Activity ledger under the existing workspace lock. Add two completed appointments on prior working days with no overlap, and two cancelled appointments in the current displayed week. Completed examples must end before now; cancelled examples never reserve time. Preserve existing seed/guest IDs, instants, requests, scenario and CRM work. Expose the prior staff week when necessary to reach historical examples. Do not manufacture request/quote/customer/CRM receipts for these calendar examples.
2. Add a narrow authenticated, CSRF/generation/revision/idempotency-protected calendar-clear command. Permit only a workspace-owned cancelled reservation. Persist a calendar-cleared Activity marker; omit that entry from the calendar but retain the reservation and any linked request/CRM history. Clearing is a calendar visibility action, not deletion/cancellation or a CRM export. Repeated/replayed clears are safe. Generate browser contracts and admit only the precise bridge path.
3. Replace the static legend with three labelled toggle controls: Upcoming, Completed, Cancelled, all initially visible. Filter by the shared status presentation so legacy sample appointments follow Upcoming, while genuine unavailable staff blocks remain visible. Keep all-hidden/week navigation empty states clear. Add Remove from calendar to the cancelled expanding dialog with continuous pending feedback, a local retryable error and a brief history-preservation note. Preserve centered shared expansion, keyboard/focus/scroll behavior and UTC-only labels.
4. Validate once-only/additive seeding, historical completion, released cancellation capacity, clear persistence/replay/authorization/revision/non-cancelled rejection and retained linked booking history against isolated PostgreSQL. Check bridge, types, existing calendar/status/UTC tests and whitespace/CSS. Reuse frontend hot reload; reload only the verified owned API through the installed restart lifecycle skills after tests. Inspect actual new statuses, all toggles, clear/reload, dialogs and responsive fit on desktop, short laptop and phone. Record results/limits here; no new listener, paid provider, cloud/Figma or Git action.

Implementation and actual validation:

- Added versioned calendar-history materialization under the existing workspace lock. Both new and already seeded guests receive two non-overlapping past completed appointments and two cancelled appointments in their current week. Existing reservations/scenario/requests remain unchanged; the Activity marker prevents duplicate examples or reappearance after clearing. The first reachable staff week is separate from the default current week, covering Monday history and visitor-local dates. Completed/cancelled examples have no fabricated enquiry, quote, contact or CRM receipt.
- Added the authenticated calendar-clear command through the existing bridge with generation, CSRF, revision and idempotency protections. Only a workspace-owned cancelled record can be cleared. Its Activity marker hides the calendar card while the reservation, linked request/booking details and CRM history remain. No new reservation transition, hard delete, outbox work or CRM export occurs. Browser contracts were regenerated from Pydantic/OpenAPI.
- Replaced the legend with Upcoming/Completed/Cancelled visibility checkboxes, initially all on. The shared classification includes legacy appointments under Upcoming; actual staff blocks stay visible. All-hidden and filtered lanes explain their empty state. The controls retain selection across week changes and fit one row at390px and320px. Cancelled shared-expansion details now include Remove from calendar, pending feedback, a retryable error and a short history note; success closes the dialog and announces removal. Existing UTC-only labels and centered dialog infrastructure remain.
- **22 isolated PostgreSQL tests passed:**19 calendar-history/request/booking/database checks plus3 guest-admission checks. Added coverage for additive legacy upgrade with an actual confirmed booking, once-only IDs, unchanged availability/summary/history, past completion, Monday/zone boundaries, cross-workspace/CSRF/generation/stale-revision/non-cancelled guards, idempotent replay/repeated clear, persisted omission and retained linked reservation/request. Skipped CRM still has no outbox work. One initial test incorrectly assumed Monday in every tested zone; it was still Sunday in the western zone, and the assertion was corrected. An attempted test command named a nonexistent sessions file and collected nothing; the corrected settled suites above passed.
- Frontend TypeScript,15 status/filter/calendar/UTC/bridge tests, CSS parsing and CRLF-aware whitespace checks passed. Actual1440×900,1280×720,390×844 and320×740 layouts have no outer horizontal overflow, clipped event content or clipped filters. All status combinations and keyboard Space worked; hours stayed27 through visibility changes. Filters survived next/previous week navigation. Actual centered cancelled dialogs fit520×568px on1280×720 and358×607px on390×844, with both actions reachable. Actual completed details show green saved status and no removal action. Browser warning/error logs were empty.
- Live browser initially showed two completed/two cancelled examples alongside scheduled appointments. QA removed one cancelled sample, confirmed its notice, and reloaded: it stayed absent, the other cancelled example and both completed examples remained, and no duplicate seed appeared. The current browser guest had no visitor requests; no approval, cancellation of a booking, reset, CRM or document mutation was made during browser QA. Linked request preservation was verified against isolated PostgreSQL. Evidence `.runtime/sbs016-calendar-controls-checks.json`, `sbs016-calendar-controls-final.png`, `sbs016-cancelled-removal-dialog.png` and `sbs016-calendar-controls-phone.png`.
- Used the installed restart/kill/run lifecycle only for the owned API. Verified old supervisor34288/descendants26568,4464,5140 absent and45861 free before replacement. New hidden supervisor9092 reports owned/healthy on45861, `/health` returns fake/ok; log `C:\Users\minat\Work\Choreograph\.runtime\api-902ffedd-8768-4538-91c4-228dd3b7eb69.log`. Existing frontend listener36824 on45860 and database45862 were preserved; runner remained running. Frontend hot reload reused; no new listener/dependency/schema migration/provider spending/cloud/Figma/Git action.
- Final read-only validation scoped to this calendar addition against the plan, including relevant tracked/untracked files and generated bridge contracts; the index is empty and unrelated existing landing/environment/reader/chat work was excluded. **Verdict: meets the owner request; no actionable findings.** Failure injection in the browser, physical devices/screen readers, production/Linux builds and live/hosted acceptance were not newly run. Temporary browser tab closed and viewport restored after evidence capture.

## Owner-authorized file-level checkpoint commits,23 October2026
Owner requested many meaningful ticket-prefixed commits, explicitly authorized staging/committing after the plan, and then required local GitHub Actions checks/fixes first. This permission covers the current checkpoint only; no push is authorized. The settled local checks passed before this plan was finalized.
Base: `d792fb1123eb179c5c8cc13e67570ca0e98c5c65`. **22 commits**, **124 distinct paths**. Each complete file belongs to one group; this ticket appears in01 (plan) and22 (actual execution record). No speculative chronological reconstruction, partial-file staging or unrelated edits. Components/dependencies precede their consumers. Interdependent workspace interfaces and layout wiring stay atomic in20.
Local pre-commit CI:236 backend tests,47 Node tests, dependency integrity, Ruff, TypeScript, exact workflow Cloud Run/WorkerPool template assertions and unchanged regenerated contracts passed. Both pinned Linux images and the production frontend build passed. The refreshed Linux release smoke passed45 HTTP requests/297 assertions, all migration/knowledge/readiness/worker/maintenance/nonroot/cleanup checks, and no host ports or paid providers. Fixed the preview generator strict zip, missing public asset packaging, obsolete all-blocked seed smoke assertion, and incomplete Node CI file list. The smoke now verifies all17 new public image assets and calendar clear/isolation/persistence. Actual hosted Actions remains unrun until a later push.
### 01. `SBS-016: Document the file-level checkpoint commit plan`
Record the owner-authorized sequence before staging; introduce its owning ticket and queue entry.
- `docs/tickets/SBS-016-guided-workspace.md`
- `docs/tickets/README.md`

### 02. `SBS-000: Separate backend and frontend local configuration`
Move templates, preserve setup values, isolate provider settings and align launch/test/acceptance paths.
- `.env.example`
- `apps/backend/.env.example`
- `apps/frontend/.env.example`
- `apps/backend/choreograph/acceptance.py`
- `apps/backend/choreograph/readiness.py`
- `apps/backend/choreograph/settings.py`
- `apps/backend/tests/conftest.py`
- `apps/backend/tests/test_settings.py`
- `apps/backend/tests/test_local_setup.py`
- `scripts/local.mjs`
- `scripts/local.test.mjs`
- `scripts/measure-performance.py`
- `scripts/setup.py`
- `README.md`
- `docs/tickets/SBS-000-baseline.md`

### 03. `SBS-008: Add motion dependency and shared glass materials`
Land the pinned dependency/lock together and establish shared visual rules used by later components.
- `apps/frontend/package.json`
- `package-lock.json`
- `apps/frontend/app/materials.css`
- `apps/frontend/app/globals.css`

### 04. `SBS-008: Unify the brand mark and browser icons`
Keep shared button/spinner primitives, vector mark, generated raster icons and metadata assets together.
- `apps/frontend/components/ui.tsx`
- `apps/frontend/lib/brand-mark.json`
- `scripts/brand-assets.mjs`
- `apps/frontend/app/manifest.webmanifest`
- `apps/frontend/public/apple-touch-icon.png`
- `apps/frontend/public/favicon.ico`
- `apps/frontend/public/icon.png`
- `apps/frontend/public/icon.svg`
- `apps/frontend/public/brand/mark.svg`
- `apps/frontend/public/brand/icon-192.png`
- `apps/frontend/public/brand/icon-512.png`
- `apps/frontend/public/brand/hubspot-logo.svg`

### 05. `SBS-008: Add smooth scroll controls and accessible page metadata`
Connect the shared cancellable scroll control, device cue, skip link and new brand metadata.
- `apps/frontend/components/scroll-button.tsx`
- `apps/frontend/components/hero-scroll-cue.tsx`
- `apps/frontend/app/layout.tsx`

### 06. `SBS-008: Build the full-screen scrolling hero collage`
Keep the hero motion, responsive collage presentation and its three image inputs together.
- `apps/frontend/components/hero-collage.tsx`
- `apps/frontend/components/landing-motion.tsx`
- `apps/frontend/app/landing-hero.css`
- `apps/frontend/public/illustrations/collage/meeting.jpg`
- `apps/frontend/public/illustrations/collage/planner.jpg`
- `apps/frontend/public/illustrations/collage/team.jpg`

### 07. `SBS-008: Animate the unified scheduling and workflow stories`
Introduce the unified chat/calendar scenarios and illustrated workflow as reusable landing components.
- `apps/frontend/components/hero-schedule.tsx`
- `apps/frontend/components/workflow-steps.tsx`

### 08. `SBS-008: Assemble the landing page and compact research visuals`
Wire the preceding landing primitives, animated statistics, section styling and their actual review receipts.
- `apps/frontend/app/page.tsx`
- `apps/frontend/components/business-statistics.tsx`
- `apps/frontend/app/landing-sections.css`
- `docs/tickets/SBS-008-responsive-flow.md`

### 09. `SBS-016: Add verified previews of the six Juniper guides`
Version the source-to-preview manifest, generator and rendered pages; include the CI strict-zip repair.
- `apps/frontend/lib/sample-guides.json`
- `scripts/guide-previews.py`
- `apps/frontend/public/guide-previews/access-1.webp`
- `apps/frontend/public/guide-previews/changes-1.webp`
- `apps/frontend/public/guide-previews/preparation-1.webp`
- `apps/frontend/public/guide-previews/safety-1.webp`
- `apps/frontend/public/guide-previews/service-1.webp`
- `apps/frontend/public/guide-previews/service-2.webp`

### 10. `SBS-016: Add the shared expanding dialog and focus lifecycle`
Land the centered portal, shared spring, focus/scroll isolation and its own styles before consumers.
- `apps/frontend/components/expanding-dialog.tsx`
- `apps/frontend/components/use-dialog-focus.ts`
- `apps/frontend/app/demo/expanding-dialog.css`

### 11. `SBS-016: Expand guide papers into authorized document readers`
Connect paper previews and Business documents to the existing actual-source reader; preserve replacements.
- `apps/frontend/components/source-reader.tsx`
- `apps/frontend/components/guide-papers.tsx`
- `apps/frontend/components/guide-reader-dialog.tsx`
- `apps/frontend/components/documents.tsx`
- `apps/frontend/app/demo/guides.css`

### 12. `SBS-016: Clarify availability labels and numeric UTC offsets`
Keep time-zone display/DST and availability-reason helpers with their behavior tests.
- `apps/frontend/lib/timezone.ts`
- `scripts/timezone.test.mjs`
- `apps/frontend/lib/availability-copy.ts`
- `scripts/availability-copy.test.mjs`

### 13. `SBS-016: Derive calendar metrics and unify appointment statuses`
Provide shared record-derived hours, local-day selection, status tones and visibility filtering with tests.
- `apps/frontend/lib/calendar-metrics.ts`
- `scripts/calendar-metrics.test.mjs`
- `apps/frontend/lib/appointment-status.ts`
- `scripts/appointment-status.test.mjs`

### 14. `SBS-016: Stabilize inline availability and booking review cards`
Preserve calendar footprint during navigation and add compact explicit quote/request review.
- `apps/frontend/components/week-calendar.tsx`
- `apps/frontend/components/booking-outcome.tsx`
- `apps/frontend/components/chat-review.tsx`
- `apps/frontend/app/demo/availability.css`

### 15. `SBS-016: Add contextual question shortcuts and the guide library`
Keep curated prompts, contextual follow-ups, chat tour commands and the optional library together.
- `apps/frontend/lib/chat-questions.ts`
- `scripts/chat-questions.test.mjs`
- `apps/frontend/components/conversation-library.tsx`

### 16. `SBS-016: Preserve chat bubble identity and smooth history following`
Keep optimistic/accepted message identity, finite reply reveal and controlled history scrolling together.
- `apps/frontend/lib/chat-messages.ts`
- `scripts/chat-messages.test.mjs`
- `apps/frontend/components/use-chat-scroll.ts`
- `apps/frontend/components/reply-text.tsx`

### 17. `SBS-016: Add the responsive guided tour and perspective switch`
Land tour geometry, bounded preference, measured spotlight, view control and focused tests before wiring.
- `apps/frontend/lib/tour-layout.ts`
- `apps/frontend/lib/tour-preference.ts`
- `scripts/tour-layout.test.mjs`
- `scripts/tour-preference.test.mjs`
- `apps/frontend/components/workspace-tour.tsx`
- `apps/frontend/components/view-switch.tsx`
- `apps/frontend/app/demo/tour.css`

### 18. `SBS-016: Persist calendar history and safely clear cancelled cards`
Keep seed upgrade, protected clear command, bridge admission, generated contract and database tests atomic.
- `apps/backend/choreograph/api.py`
- `apps/backend/choreograph/contracts.py`
- `apps/backend/choreograph/service.py`
- `apps/backend/tests/test_calendar_history.py`
- `apps/frontend/lib/bridge.ts`
- `scripts/bridge.test.mjs`
- `apps/frontend/lib/generated/api.d.ts`
- `apps/frontend/lib/generated/openapi.json`

### 19. `SBS-013: Explain real HubSpot connection choices and free test setup`
Preserve real OAuth/skip semantics and loading feedback, official logo and concise connection/disconnect guidance.
- `apps/frontend/components/crm-controls.tsx`
- `docs/tickets/SBS-013-live-crm.md`
- `infra/README.md`

### 20. `SBS-016: Assemble the screen-fitting conversational workspace`
Wire the prepared components and interdependent props in one coherent integration; remove the obsolete planner.
- `apps/frontend/app/demo/page.tsx`
- `apps/frontend/app/demo/layout.tsx`
- `apps/frontend/app/demo/customer-chat.css`
- `apps/frontend/app/demo/welcome.css`
- `apps/frontend/app/demo/workspace.css`
- `apps/frontend/app/demo/calendar-details.css`
- `apps/frontend/components/business-overview.tsx`
- `apps/frontend/components/business-review.tsx`
- `apps/frontend/components/calendar-event-dialog.tsx`
- `apps/frontend/components/chat-workspace.tsx`
- `apps/frontend/components/demo-guest.tsx`
- `apps/frontend/components/entry-client.tsx`
- `apps/frontend/components/request-planner.tsx`
- `apps/frontend/components/staff-calendar.tsx`
- `apps/frontend/components/use-guest.ts`
- `apps/frontend/components/workspace-client.tsx`

### 21. `SBS-010: Package public assets and refresh complete Linux CI acceptance`
Run every Node test, package the new assets and validate mixed calendar/clear/static assets in the release smoke.
- `.github/workflows/ci.yml`
- `infra/Dockerfile.frontend`
- `scripts/release-http-smoke.mjs`
- `infra/release-evidence.json`
- `docs/tickets/SBS-010-release.md`

### 22. `SBS-016: Reconcile product guidance and record the committed checkpoint`
Finish with cross-ticket product authority and the execution ledger; preserve historical validation limits.
- `AGENTS.md`
- `docs/CHOREOGRAPH.md`
- `docs/tickets/SBS-016-guided-workspace.md`

Execution: stage only each listed set via literal NUL-delimited pathspecs, verify the staged names and CRLF-aware whitespace, and commit in order. Exclude ignored runtime/provider environment files, generated vendor/sample caches, development data and sibling files. Verify the final tree is clean, contracts regenerate without a diff, release fingerprint still matches and commit subjects/file allocations match this plan. Record actual hashes/checks after execution; do not push.

### Local checkpoint execution
The first21 planned commits were created in order after the settled CI checks. Each staged set and resulting commit was checked against its exact allocation; no unexpected files were included. The first staged whitespace check caught two Markdown hard-break spaces in this new ticket; they were replaced with paragraph breaks before commit01. No implementation or test gate was weakened.
| Step | Commit | Subject |
| --- | --- | --- |
| 01 | `78f8563b10` | SBS-016: Document the file-level checkpoint commit plan |
| 02 | `4d4e2890b9` | SBS-000: Separate backend and frontend local configuration |
| 03 | `7cadedcce6` | SBS-008: Add motion dependency and shared glass materials |
| 04 | `bd0d7e964f` | SBS-008: Unify the brand mark and browser icons |
| 05 | `27ed2d04c6` | SBS-008: Add smooth scroll controls and accessible page metadata |
| 06 | `ae776dce0d` | SBS-008: Build the full-screen scrolling hero collage |
| 07 | `bb1abf4de4` | SBS-008: Animate the unified scheduling and workflow stories |
| 08 | `8c49d780cc` | SBS-008: Assemble the landing page and compact research visuals |
| 09 | `9aae6dc5b6` | SBS-016: Add verified previews of the six Juniper guides |
| 10 | `997371680d` | SBS-016: Add the shared expanding dialog and focus lifecycle |
| 11 | `cc237e184f` | SBS-016: Expand guide papers into authorized document readers |
| 12 | `2924c943e9` | SBS-016: Clarify availability labels and numeric UTC offsets |
| 13 | `b492c358e3` | SBS-016: Derive calendar metrics and unify appointment statuses |
| 14 | `330a961db2` | SBS-016: Stabilize inline availability and booking review cards |
| 15 | `312ec133ef` | SBS-016: Add contextual question shortcuts and the guide library |
| 16 | `bf1932b48b` | SBS-016: Preserve chat bubble identity and smooth history following |
| 17 | `3454656632` | SBS-016: Add the responsive guided tour and perspective switch |
| 18 | `f5893deb8e` | SBS-016: Persist calendar history and safely clear cancelled cards |
| 19 | `b9b398d2bc` | SBS-013: Explain real HubSpot connection choices and free test setup |
| 20 | `288473b13d` | SBS-016: Assemble the screen-fitting conversational workspace |
| 21 | `7208cf8baf` | SBS-010: Package public assets and refresh complete Linux CI acceptance |
| 22 | This documentation commit | SBS-016: Reconcile product guidance and record the committed checkpoint |

Before the final authority commit, only AGENTS.md and this blueprint remained from the planned124-path source set. Contract outputs matched their generated source, and the release fingerprint still verified840299fdfc344b8e459357d42c1f1a765e4b8ade3d11553e347539ee0caa3673 against166 inputs. The final commit adds this execution record to the initial plan; its own hash is discoverable through Git history. Subsequent handoff checks verify22 subjects/allocations, a clean index/worktree, fresh contract generation and the same release fingerprint. GitHub-hosted execution remains unrun until a separately authorized push. No push, deployment, provider operation, database reset, sibling change or new host listener occurred.

## Workspace startup design, 7 December 2026

- The workspace previously mounted the Customer footer or Business sidebar while it waited for the guest session. The shared startup view now fills the workspace area with Choreograph’s glass surface, animated three-stripe mark and visible loading label. The selected workspace and its controls mount as soon as session data arrives. Timezone entry, expired sessions, cancelled verification and retryable errors use the same surface with their own recovery controls. An MCP review link still uses restore-only retry. Loaded workspace errors stay close to their existing controls.
- The Codex in-app browser observed the actual Customer route progress from startup with zero workspace controls to the front desk and footer. The loaded Customer viewport lock and Business Overview/sidebar also passed. The actual phone route at 390×844 showed the same startup-to-loaded transition with zero horizontal overflow. A controlled local fixture exercised network error to retry at 1280, 768, 390 and 320 CSS pixels, with keyboard and pointer activation, focus returned to the main region and no overflow. The fixture also showed the entry form, invalid timezone feedback, expiry restart and cancelled verification. All three brand strokes animated when the browser reported reduced motion. The fixture route was removed after the check.
- TypeScript and 41 focused Node checks passed, including manual recovery from a server-rejected timezone and a visible saving message. The session stores, local ports and server launch mode were reused. [Startup component](../../apps/frontend/components/workspace-startup.tsx) · [Workspace regression checks](../../scripts/confirmation-reset.test.mjs)
