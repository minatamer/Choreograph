'use client';

import {useCallback, useEffect, useRef, useState, type MouseEvent} from 'react';
import Link from 'next/link';
import {ActionArrow, AppHeader, Button} from '@/components/ui';
import {useVerification} from '@/components/verification-provider';
import {api, ApiError, type SessionState} from '@/lib/api';
import type {components} from '@/lib/generated/api';
import {isMcpLoopbackUrl, mcpScopes, type McpAuthorizationRequest, type McpRole, verifiedMcpRedirect} from '@/lib/mcp-oauth';
import styles from './mcp-consent.module.css';

type Guest = Pick<SessionState, 'csrf' | 'generation' | 'expires_at'>;
type Preview = {assistant: string; cancel_url: string; scope: typeof mcpScopes[McpRole]};
type Attempt = {assistant: string; grantId: string; callback: string};
type Handoff =
  | {status: 'continue' | 'confirming' | 'unconfirmed'; attempt: Attempt}
  | {status: 'connected'; assistant: string};
type Check =
  | {status: 'checking'}
  | {status: 'error'; message: string}
  | {status: 'review'; preview: Preview; guest: Guest | null};

function expired(error: unknown) {
  return error instanceof ApiError && ['SESSION_REQUIRED', 'SESSION_EXPIRED', 'STALE_GENERATION'].includes(error.code);
}

async function currentGuest(signal: AbortSignal): Promise<Guest | null> {
  try {
    const {csrf, generation, expires_at} = await api<SessionState>('session', {signal});
    return {csrf, generation, expires_at};
  } catch (error) {
    if (expired(error)) return null;
    throw error;
  }
}

function remainingTime(expiresAt: string) {
  const minutes = Math.max(0, Math.ceil((Date.parse(expiresAt) - Date.now()) / 60_000));
  return minutes > 0 ? `About ${minutes} minute${minutes === 1 ? '' : 's'} left in this demo.` : 'Access lasts until this demo ends.';
}

function notifyDemo() {
  if (typeof BroadcastChannel !== 'function') return;
  try {
    const channel = new BroadcastChannel('choreograph-mcp');
    try { channel.postMessage('check'); } finally { channel.close(); }
  } catch {
    // The open demo can recheck on focus if cross-tab signals are unavailable.
  }
}

async function waitForGrant(grantId: string, signal: AbortSignal) {
  const deadline = AbortSignal.any([signal, AbortSignal.timeout(10_000)]);
  while (!deadline.aborted) {
    const receipt = await api<components['schemas']['McpAuthorizationReceipt']>(
      `mcp/authorization/${grantId}`, {signal: deadline},
    );
    if (receipt.connected === true) return true;
    await new Promise<void>(resolve => setTimeout(resolve, 750));
  }
  return false;
}

export function McpConsent({authorization,role}: {authorization: McpAuthorizationRequest | null; role: McpRole}) {
  const business = role === 'business';
  const demoHref = business ? '/demo/workspace?view=business' : '/demo/workspace';
  const verify = useVerification();
  const active = useRef<AbortController | null>(null);
  const callbackWindow = useRef<Window | null>(null);
  const heading = useRef<HTMLHeadingElement>(null);
  const [check, setCheck] = useState<Check>({status: 'checking'});
  const [approval, setApproval] = useState<'waiting' | 'returning' | null>(null);
  const [handoff, setHandoff] = useState<Handoff | null>(null);
  const [problem, setProblem] = useState('');
  const [allowDirectBooking, setAllowDirectBooking] = useState(false);
  const bookingFromChat = !business && allowDirectBooking;

  const checkAccess = useCallback(async () => {
    if (!authorization) return;
    active.current?.abort();
    const controller = new AbortController();
    active.current = controller;
    setCheck({status: 'checking'});
    setProblem('');
    const signal = AbortSignal.any([controller.signal, AbortSignal.timeout(12_000)]);
    try {
      const preview = await api<Preview>('mcp/consent', {method: 'POST', body: {request: authorization}, signal});
      if (preview.scope !== mcpScopes[role]) throw new Error('MCP_SCOPE_MISMATCH');
      const guest = await currentGuest(signal);
      if (!controller.signal.aborted) setCheck({status: 'review', preview, guest});
    } catch (error) {
      if (!controller.signal.aborted) {
        setCheck({
          status: 'error',
          message: error instanceof ApiError ? error.message : 'The connection could not be checked. Please try again.',
        });
      }
    } finally {
      if (active.current === controller) active.current = null;
    }
  }, [authorization,role]);

  useEffect(() => {
    heading.current?.focus({preventScroll: true});
    void checkAccess();
    return () => {
      active.current?.abort();
      callbackWindow.current?.close();
    };
  }, [checkAccess]);

  useEffect(() => {
    if (handoff?.status) heading.current?.focus({preventScroll: true});
  }, [handoff?.status]);

  async function confirmHandoff(attempt: Attempt, controller: AbortController) {
    setHandoff({status: 'confirming', attempt});
    try {
      const connected = await waitForGrant(attempt.grantId, controller.signal);
      if (controller.signal.aborted) return;
      if (connected) {
        callbackWindow.current?.close();
        callbackWindow.current = null;
        notifyDemo();
        setHandoff({status: 'connected', assistant: attempt.assistant});
      } else {
        setHandoff({status: 'unconfirmed', attempt});
      }
    } catch (error) {
      if (controller.signal.aborted) return;
      if (expired(error)) {
        callbackWindow.current?.close();
        callbackWindow.current = null;
        setHandoff(null);
        setApproval(null);
        setCheck({status: 'error', message: 'This demo has ended. Open the demo and start a new connection.'});
      } else {
        setHandoff({status: 'unconfirmed', attempt});
      }
    }
  }

  async function continueInAssistant(event: MouseEvent<HTMLAnchorElement>, attempt: Attempt) {
    if (active.current) {
      event.preventDefault();
      return;
    }
    // Keep this page open. A regular new-tab link handles blocked popups.
    const modified = event.ctrlKey || event.metaKey || event.shiftKey || event.altKey;
    if (!modified) {
      const popup = window.open('about:blank', '_blank', 'popup,width=500,height=340');
      if (popup) {
        try {
          popup.opener = null;
          popup.location.replace(attempt.callback);
          event.preventDefault();
          callbackWindow.current?.close();
          callbackWindow.current = popup;
        } catch {
          popup.close();
        }
      }
    }
    const controller = new AbortController();
    active.current = controller;
    try { await confirmHandoff(attempt, controller); }
    finally { if (active.current === controller) active.current = null; }
  }

  async function connect() {
    if (!authorization || check.status !== 'review' || !check.guest || active.current || approval) return;
    const controller = new AbortController();
    active.current = controller;
    setApproval('waiting');
    setProblem('');
    try {
      if (!verify) throw new Error('VERIFICATION_UNAVAILABLE');
      const key = crypto.randomUUID();
      const proof = await verify('mcp', key, controller.signal);
      const signal = AbortSignal.any([controller.signal, AbortSignal.timeout(12_000)]);
      const result = await api<components['schemas']['McpApprovalResult']>('mcp/authorize', {
        method: 'POST', body: {
          generation: check.guest.generation, request: authorization,
          ...(bookingFromChat ? {allow_direct_booking: true} : {}),
        },
        csrf: check.guest.csrf, key, proof, signal,
      });
      const callback = verifiedMcpRedirect(authorization, window.location.origin, result.redirect_url, 'code');
      if (!callback) throw new Error('MCP_CALLBACK_INVALID');
      if (controller.signal.aborted) return;
      if (isMcpLoopbackUrl(callback) && typeof result.grant_id === 'string' && /^[0-9a-f]{32}$/.test(result.grant_id)) {
        const attempt = {assistant: check.preview.assistant, grantId: result.grant_id, callback};
        if (!isMcpLoopbackUrl(window.location.origin)) {
          setHandoff({status: 'continue', attempt});
          return;
        }
        // The simple GET reaches the verified listener without reading its
        // cross-origin response or following a redirect. The grant is the receipt.
        void fetch(callback, {
          mode: 'cors', credentials: 'omit', redirect: 'error', cache: 'no-store',
          referrerPolicy: 'no-referrer', signal: AbortSignal.any([controller.signal, AbortSignal.timeout(5000)]),
        }).catch(() => {});
        await confirmHandoff(attempt, controller);
        return;
      }
      setApproval('returning');
      notifyDemo();
      window.location.replace(callback);
    } catch (error) {
      if (!controller.signal.aborted) {
        setApproval(null);
        if (expired(error)) {
          setCheck({...check, guest: null});
        } else if (error instanceof ApiError && error.code === 'VERIFICATION_CANCELLED') {
          setProblem('The human check was cancelled. You can retry this connection.');
        } else {
          setProblem(error instanceof ApiError ? error.message : 'Return to your assistant and restart the connection.');
        }
      }
    } finally {
      if (active.current === controller) active.current = null;
    }
  }

  function cancel() {
    if (!authorization || check.status !== 'review' || approval || active.current) return;
    const callback = verifiedMcpRedirect(
      authorization, window.location.origin, check.preview.cancel_url, 'access_denied',
    );
    if (callback) {
      setApproval('returning');
      window.location.replace(callback);
    } else {
      setProblem('Return to your assistant to cancel this connection.');
    }
  }

  return <>
    <AppHeader/>
    <main id="main" className={`entry-page ${styles.page}`} aria-labelledby="mcp-consent-title">
      <section className={`glass ${styles.card} ${handoff ? styles.handoff : ''}`}>
        {handoff?.status === 'connected' && <span className={styles.successMark} aria-hidden="true">
          <svg width="31" height="31" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
            <path d="m5 12 4 4 10-10" pathLength="1"/>
          </svg>
        </span>}
        <h1 id="mcp-consent-title" ref={heading} tabIndex={-1}>{handoff ? (
          handoff.status === 'connected' ? 'Agent connected' : 'Finish connecting your agent'
        ) : business ? 'Connect a Business agent' : 'Connect your assistant'}</h1>
        {handoff ? handoff.status === 'connected' ? <>
          <p><strong>{handoff.assistant}</strong> can now {bookingFromChat ? 'book in this Juniper Cleaning demo when you ask.' : 'use this Juniper Cleaning demo.'}</p>
          <Link className="button primary" href={demoHref}>Back to demo<ActionArrow/></Link>
        </> : <>
          <p role="status">{handoff.status === 'confirming' ? `Waiting for ${handoff.attempt.assistant} to confirm this connection…` :
            handoff.status === 'continue' ? 'Return to your assistant to finish connecting. Choreograph will confirm the connection here.' :
            'Choreograph hasn’t confirmed this connection yet. Continue in your assistant to finish.'}</p>
          {handoff.status === 'confirming' ? <div className={styles.handoffProgress} aria-hidden="true"/> :
            <a className="button primary" href={handoff.attempt.callback} target="_blank" rel="noopener noreferrer"
              onClick={event => void continueInAssistant(event, handoff.attempt)}>Continue in {handoff.attempt.assistant}<ActionArrow/></a>}
          <Link className="button quiet" href={demoHref}>Back to demo</Link>
        </> : !authorization ? <>
          <p role="alert" className={styles.feedback}>This connection request is incomplete. Start it again in your assistant.</p>
          <Link className="button secondary" href={demoHref}>Return to demo</Link>
        </> : check.status === 'checking' ? (
          <div className={styles.placeholder} role="status" aria-live="polite">
            <p>Checking the connection and this browser’s Juniper demo…</p>
            <div className={styles.preview} aria-hidden="true"><span/><span/><span/></div>
          </div>
        ) : check.status === 'error' ? <>
          <p role="alert" className={styles.feedback}>{check.message}</p>
          <div className={styles.actions}>
            <Button type="button" kind="secondary" onClick={() => void checkAccess()}>Check again</Button>
            <Link className="button quiet" href={demoHref}>Return to demo</Link>
          </div>
        </> : <>
          {check.guest ? <>
            <p>Allow <strong>{check.preview.assistant}</strong> to use your current Juniper Cleaning demo {business?'as the fictional business owner.':'as a customer.'}</p>
            <ul className={styles.permissions}>{business?<>
              <li>Read the schedule, requests, dashboard counts, and booked value.</li>
              <li>Prepare booking changes for you to review and confirm.</li>
            </>:<>
              <li>Read the bundled Juniper guides and service options.</li>
              <li>Check availability, get a quote and prepare a booking review.</li>
            </>}</ul>
            {!business && <label className={styles.bookingPermission}>
              <input type="checkbox" checked={allowDirectBooking} disabled={approval !== null}
                aria-labelledby="mcp-booking-permission" aria-describedby="mcp-booking-permission-details"
                onChange={event => setAllowDirectBooking(event.currentTarget.checked)}/>
              <span>
                <strong id="mcp-booking-permission">Allow booking directly from chat</strong>
                <small id="mcp-booking-permission-details">When you explicitly ask to book, your assistant can confirm a fictional Juniper appointment in this demo. Your CRM sharing settings still apply.</small>
              </span>
            </label>}
            <p className={styles.note}>Your assistant receives its tool requests and results. {business ? 'You confirm each change in Business view.' : !bookingFromChat && 'You confirm the booking in Choreograph.'}</p>
            <p className={styles.note}>{remainingTime(check.guest.expires_at)}</p>
          </> : <>
            <p role="status">There’s no active Juniper demo in this browser profile.</p>
            <p className={styles.note}>To connect an open demo, return to that browser profile and restart approval. To begin a new visit, start the demo in a new tab, then come back and check again.</p>
          </>}
          {problem && <p role="alert" className={styles.feedback}>{problem}</p>}
          <div className={styles.actions}>
            {check.guest ? (
              <Button type="button" busy={approval !== null} onClick={() => void connect()}>
                {approval === 'returning' ? 'Returning to assistant' : approval === 'waiting' ? 'Connecting demo…' : 'Connect this demo'}
                {!approval && <ActionArrow/>}
              </Button>
            ) : <>
              <a className="button primary" href="/demo" target="_blank" rel="noopener noreferrer">Start demo in new tab<ActionArrow/></a>
              <Button type="button" kind="secondary" onClick={() => void checkAccess()}>Check again</Button>
            </>}
            <Button type="button" kind="quiet" disabled={approval !== null} onClick={cancel}>Cancel</Button>
          </div>
        </>}
      </section>
    </main>
  </>;
}
