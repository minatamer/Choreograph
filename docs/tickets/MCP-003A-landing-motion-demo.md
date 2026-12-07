# MCP-003A — Animate the MCP setup-to-booking example

**Status** — Complete locally on 7 December 2026. Follows [MCP-003](MCP-003-discovery-and-onboarding.md) and precedes [MCP-004](MCP-004-hosted-launch.md). See the visibility test limitation below.

## Design

Replace the two landing cards with one short, fast animation. In one persistent glass frame, a visitor copies Juniper’s MCP URL from Choreograph, connects their agent, and requests an appointment in chat. A brief Choreograph review shows the customer confirm it. The agent acknowledges the confirmed booking, then its window minimizes into the same Customer view with the saved appointment. The 16.6-second storyboard currently plays at 0.75× speed, for a loop of about 22.1 seconds without audio.

Place the **Tools** label, headline and two-sentence explanation together in the left column. Use a single glass frame for the illustration on the right, with the frame below the copy on phones. The illustration begins in the Customer setup dialog, where visitors can also use the real **Copy MCP URL** action. Reuse Choreograph’s blue, glass, typography and booking card hierarchy. Use a generic agent’s settings and chat for both the local and public URL, with the same illustrated connection flow. The in-demo setup dialog supplies client-specific instructions. Keep the small **Example** label and a Connect, Chat, Book trail. Hold the booked receipt briefly before returning to setup.

Show success in place with a quiet blue check beside **Copied** and **Connected**. Use an ordinary glass chat reply to say the clean is booked. Give the Customer receipt one **Appointment confirmed** heading and a quiet **Saved in this demo** footer so the appointment details remain prominent.

## Storyboard

| Storyboard time at 1× | What appears | Cursor, typing, and feedback |
| --- | --- | --- |
| 0–5.4 s | The visitor copies the MCP link in Choreograph, then opens **Agent settings**. The configured URL is pasted into the field. | Show **Copied**, reveal the URL in the agent, and show save, authentication, and **Connect this demo** before **Connected** appears beside Juniper Cleaning in settings. |
| 5.4–11.1 s | The visitor switches to **Agent chat** and types **Hey, can you book a regular two-bedroom clean with the oven for Friday afternoon?** The reply offers a slot and opens a compact first-party review. | The illustrated cursor focuses the composer, presses **Send**, then clicks **Review in Choreograph** and **Book this clean**. Keep the time, quote and duration readable in the review. |
| 11.1–16.6 s | The agent says the clean is booked. **Open Customer view** brings up the same appointment saved in the customer’s current demo. | Show success after website confirmation. The illustrated agent chat shrinks away to reveal the full Choreograph Customer view, then hold the saved receipt before looping. |

Use one example appointment with matching details in the assistant reply, review and receipt. Choose a concrete Friday and numeric UTC offset for the fixture, and label the sequence as an example. The price and duration come from the verified Juniper quote fixture. Showing the Customer confirmation click preserves the actual booking rules. [Quote fixture](MCP-001-customer-tools.md) · [Browser review contract](MCP-002-session-link-and-booking.md)

## Build plan

1. Make one small landing animation component with three scene layouts and a single timeline for typing, cursor targets, clicks, reactions and scene changes. Use the existing Motion dependency and native CSS. Follow the pace and illustrated approach already used in [HeroSchedule](../../apps/frontend/components/hero-schedule.tsx). Reserve the final text’s space when revealing characters so the preview stays steady. Use transform and opacity for panel changes and the illustrated pointer. Give each click a visible response and let the important review and receipt content read at full opacity.
2. Anchor the illustrated cursor to the visible controls in each scene so click targets track responsive layout. Use real button hierarchy in the illustration, with the illustrated cursor isolated from page events. At small widths, use one scene at a time with compact chrome, the full legible input text, and equivalent click cues. Use the landing’s existing type and spacing tokens. Keep the only page-level actions outside the illustration easy to find by keyboard and touch.
3. Pass the same validated URL to the illustrated input and the actual copy action. Maintain the local endpoint `http://localhost:45863/mcp` and the configured launch address from [MCP-004](MCP-004-hosted-launch.md). Drive all scenes from a local fixture. The actual copy and demo entry controls keep their existing behavior. [Landing URL configuration](MCP-003-discovery-and-onboarding.md) · [Published endpoint](MCP-004-hosted-launch.md)
4. Loop automatically while the stage is visible. Hold when it leaves the viewport or the document is hidden, then continue from the same point. Keep the frame steady. Visitors enter the demo from the navbar, hero or inline **Juniper Cleaning** link. Retain the concise scene description for assistive technology.
5. Use the shorter frame and balance settings, approval and review within it. Keep the address in place when it connects. Start the illustrated chat with Juniper’s availability and quote offer, dock its composer at the bottom, and carry the appointment price and duration into the suggested slot, review, and final receipt. Use short copy to show what the current scene lets visitors do. Share the illustrated request with the connection dialog’s **Copy example prompt** action.

## Local acceptance

- [x] In the Codex in-app browser, see the URL and chat message type from first letter to full text. Observe the illustrated cursor reaching each intended target, each click’s reaction, and the receipt appearing only after **Book this clean**. Check the pace on desktop and at 390 and 320 pixels.
- [x] Observe the booked receipt wrap back to setup by itself. Scroll away during typing and return to the same frame. Verify the absence of playback controls, scene composition at desktop and phone widths, and retention of the exact booking details.
- [x] Verify the real URL copy, clear copy feedback, keyboard focus, touch targets, and demo entry. Check the landing at both configured endpoint lengths and verify that the actual clipboard contents match the displayed configuration. Confirm the scene only renders fixture data.
- [x] Record the local preview, type check and focused landing regression results. The worktree and local evidence are the inputs to [MCP-004](MCP-004-hosted-launch.md) for the final release candidate.

## Initial playback validation evidence

| Check | Observed result |
| --- | --- |
| Root landing, 1440×900 and 1280×720 | The in-app browser traversed all eight states in order, from settings through the booked receipt, in about 12.1 seconds. Each of the seven illustrated clicks landed inside its intended target and showed that target’s pressed state. The $105 receipt showed Friday, Dec 11 at 2:00 pm (UTC+02:00), with the inside-oven add-on and 2 hr 30 min, only after the click on **Book this clean**. The 1280×720 retest ran on the final root page after the temporary fixture was removed. |
| 390×844 and 320×740 | Both URL and prompt revealed from partial to complete. All seven clicks landed inside their targets at both widths. The frame measured 297×349 and 227×349, respectively, throughout playback. The cursor stayed inside the frame and the text and receipt fit. |
| Playback | Keyboard Pause held `http:/` in the active URL field. Resume continued from it. Scrolling away held the frame and scrolling back resumed. Replay restarted at the setup scene from the settled receipt. Switching tabs in the hidden in-app browser kept the document reported as visible. A temporary local fixture delivered actual hidden and visible events to the component. Playback held `https://` for the hidden interval and advanced to `https://m` on return. Native hidden-state delivery from an ordinary tab switch remains unverified in the in-app environment. |
| URL, accessibility and entry | Clipboard readback matched `http://localhost:45863/mcp` on the normal landing and `https://mcp.trychoreograph.com/mcp` in the temporary local fixture. The published-length URL fully typed and fit at 320 pixels. The fixture was removed and its control was absent on the final root check. Keyboard copy kept focus and showed **MCP URL copied**. The landing actions measured 50, 44 and 44 pixels high for demo, copy and playback. The illustration had zero focusable controls. The real demo link reached the Juniper welcome screen. |
| Focused checks and scope | `npm run typecheck`, nine Node checks across landing timeline, MCP OAuth and native-prompt guards, and `git -c core.whitespace=cr-at-eol diff --check` passed. The preview runs on local fixture text and the client clock. Source inspection confirmed the scenes contain no service call or submission. The normal landing continues to pass the same validated endpoint to the animation and clipboard. |

[Landing integration](../../apps/frontend/app/page.tsx) · [Preview and playback](../../apps/frontend/components/mcp-landing-demo.tsx) · [Timeline](../../apps/frontend/lib/mcp-landing-timeline.ts) · [Timeline regression tests](../../scripts/mcp-landing-timeline.test.mjs)

## Looping and scene layout follow-up

The 1440×900 run held a 556×304 preview, showed the full URL in connected settings, played all seven cursor clicks, confirmed the appointment, and started typing the URL again on its next loop. The assistant opener and bottom-docked composer were visible together. The slot offer showed the same $105 and 2 hr 30 min as the receipt. The illustration contained zero buttons. The actual demo and URL copy actions stayed in the tab order.

Scrolling away mid-message held the visible text at `Hey, ` and held the cursor in place. Returning continued to `Hey, a` in the same chat scene. The 390×844 and 320×740 runs each showed the complete prompt and all seven clicks, with stable 297×310 and 227×310 frames. The first 320-pixel pass clipped the composer. A shorter greeting and wider message field at that width kept Send inside the frame on recheck, with a minimum 9-pixel bottom inset during the compose scene. TypeScript, ten focused Node checks and the whitespace check passed. Native hidden-state delivery retains the in-app test limitation recorded above.

## Actual connection and booking story follow-up

The in-app browser traced all 13 states and 10 illustrated clicks on the normal landing at 1440×900 and 320×740. The URL was copied before it appeared in Codex settings, consent preceded the connected state, and the assistant said **Booked!** after the first-party **Book this clean** click. **Open Customer view** shrank the desktop chat from 512 to 83 pixels before it disappeared. The final Customer card showed the same booking saved in the demo. The 556×304 and 227×310 outer frames held their dimensions without clipping.

A temporary fixture using the then-planned subdomain at 390×844 rendered Codex on the first loop and Claude on the second, with the same full HTTPS URL in Claude’s connector field and all 10 clicks observed in the Claude loop. A keyboard paste confirmed the real copy action placed `https://mcp.trychoreograph.com/mcp` on the clipboard. After removing the fixture the normal route again rendered the localhost URL and Codex settings. This checked the illustrated flow, with actual hosted connector verification owned by MCP-004. TypeScript, 12 focused Node checks and the whitespace check passed.

This wording pass used **Try Juniper with your AI agent**, **Agent settings** and **Agent chat**. The in-app browser observed both illustrated labels and the single **Open demo to connect** action in the 390×844 landing. Four focused timeline checks passed on the vendor-neutral storyboard.
