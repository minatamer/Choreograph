'use client';

import {useId, useRef, useState} from 'react';
import Image from 'next/image';
import type {SessionState} from '@/lib/api';
import {configuredMcpResource, type McpRole} from '@/lib/mcp-oauth';
import {ExpandingDialog} from './expanding-dialog';
import {McpEndpoint} from './mcp-copy';
import {Button} from './ui';
import styles from './mcp-connection.module.css';

export const MCP_CONNECTION_LAYOUT = 'mcp-connection';

type Notice = {kind: 'checked'} | {kind: 'success' | 'error'; message: string};
type ConnectionPhase = 'waiting' | 'checking' | 'connected' | 'verified' | 'error' | 'disconnecting' | 'disconnected';
type Props = {
  connection: Pick<NonNullable<SessionState['mcp']>, 'endpoint' | 'grants'>;
  role?: McpRole;
  opener: HTMLElement | null;
  fallbackFocus?: HTMLElement | null;
  onClose: () => void;
  onCheck: () => Promise<boolean>;
  checking: boolean;
  syncError?: string;
  onDisconnect: (grantId: string) => Promise<boolean>;
};

function ConnectionSignal({phase}: {phase: ConnectionPhase}) {
  return <span className={styles.connectionSignal} data-phase={phase} aria-hidden="true">
    <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8"
      strokeLinecap="round" strokeLinejoin="round">
      {(phase === 'checking' || phase === 'disconnecting') && <path d="M20 12a8 8 0 1 1-8-8"/>}
      {(phase === 'connected' || phase === 'verified') && <path d="m5 12 4 4 10-10" pathLength="1"/>}
      {phase === 'waiting' && <circle cx="12" cy="12" r="3" fill="currentColor" stroke="none"/>}
      {phase === 'error' && <path d="M12 6v7m0 4h.01"/>}
      {phase === 'disconnected' && <path d="M6 12h12"/>}
    </svg>
  </span>;
}

export function McpConnectionDialog({
  connection, role = 'customer', opener, fallbackFocus, onClose, onCheck, checking, syncError, onDisconnect,
}: Props) {
  const titleId = useId();
  const checkButton = useRef<HTMLButtonElement>(null);
  const action = useRef(false);
  const [disconnecting, setDisconnecting] = useState<string | null>(null);
  const [notice, setNotice] = useState<Notice | null>(null);
  const endpoint = configuredMcpResource(connection.endpoint, undefined, role);
  const business = role === 'business';
  const connected = connection.grants.length > 0;
  const checked = notice?.kind === 'checked';
  const failure = syncError || (notice?.kind === 'error' ? notice.message : '');
  const phase: ConnectionPhase = checking ? 'checking' : disconnecting ? 'disconnecting' : failure ? 'error' :
    connected ? (checked ? 'verified' : 'connected') : notice?.kind === 'success' ? 'disconnected' : 'waiting';
  const status = {
    waiting: checked ? 'Still waiting for a connection' : 'Waiting for connection',
    checking: 'Checking connection…',
    connected: 'Connected',
    verified: 'Connection verified',
    error: 'Connection check unavailable',
    disconnecting: 'Disconnecting…',
    disconnected: 'Agent disconnected',
  }[phase];

  async function check() {
    if (action.current || checking || disconnecting) return;
    action.current = true;
    setNotice(null);
    try {
      if (await onCheck()) setNotice({kind: 'checked'});
      else setNotice({kind: 'error', message: 'Could not verify the connection. Try again.'});
    } catch {
      setNotice({kind: 'error', message: 'Could not verify the connection. Try again.'});
    } finally {
      action.current = false;
    }
  }

  async function disconnect(grantId: string) {
    if (action.current || checking || disconnecting) return;
    action.current = true;
    setDisconnecting(grantId);
    setNotice(null);
    let accepted = false;
    try {
      accepted = await onDisconnect(grantId);
    } catch {
      // A fresh status check resolves an uncertain disconnection.
    } finally {
      setNotice(accepted ? {kind: 'success', message: 'Agent disconnected.'} : {
        kind: 'error', message: 'Could not verify disconnection. Check the connection to see whether it is still active.',
      });
      action.current = false;
      setDisconnecting(null);
      requestAnimationFrame(() => checkButton.current?.focus({preventScroll: true}));
    }
  }

  function close() {
    if (!disconnecting) onClose();
  }

  return <ExpandingDialog
    layoutId={business ? `${MCP_CONNECTION_LAYOUT}-business` : MCP_CONNECTION_LAYOUT}
    className={styles.dialog}
    titleId={titleId}
    opener={opener}
    fallbackFocus={fallbackFocus}
    onClose={close}>
    <header className={styles.dialogHeader}>
      <h2 id={titleId}>{business ? 'Connect your Business agent' : 'Connect your agent'}</h2>
      <Button type="button" kind="quiet" disabled={!!disconnecting} onClick={close}>Close</Button>
    </header>
    <div className={`${styles.dialogBody} glass-scrollbar`}>
      {endpoint ? <div className={styles.setup}>
        <McpEndpoint endpoint={endpoint}/>
        <div className={styles.guides}>
          <section className={styles.guide} aria-labelledby={`${titleId}-codex`}>
            <h3 className={styles.guideHeading} id={`${titleId}-codex`}>
              <span className={styles.guideMark}><Image src="/brand/codex-color.svg" alt="" width={26} height={26} unoptimized/></span>
              Codex
            </h3>
            <ol>
              <li>Open <strong>Settings → MCP servers → Add server</strong>.</li>
              <li>Choose <strong>Streamable HTTP</strong> and paste the URL. Leave token and header fields blank.</li>
              <li>Save, restart, then select <strong>Authenticate</strong>.</li>
            </ol>
          </section>
          <section className={styles.guide} aria-labelledby={`${titleId}-claude`}>
            <h3 className={styles.guideHeading} id={`${titleId}-claude`}>
              <span className={styles.guideMark}><Image src="/brand/claude-color.svg" alt="" width={24} height={24} unoptimized/></span>
              Claude
            </h3>
            <ol>
              <li>Open <strong>Customize → Connectors → Add custom connector</strong>.</li>
              <li>Paste the URL and connect with <strong>OAuth</strong>.</li>
              <li>Enable Choreograph in your chat.</li>
            </ol>
          </section>
        </div>
        <p className={styles.dialogNote}>Approve access in the browser with this demo open. {business
          ? 'Use a distinct connector name. You’ll confirm requests and booking changes here in Business view.'
          : <>Choose <strong>Allow booking directly from chat</strong> during authorization to let your agent book when you ask.</>}</p>
      </div> : <p className={styles.error} role="alert">The MCP server URL is unavailable. Refresh the demo to try again.</p>}
      <section className={styles.connection} aria-labelledby={`${titleId}-connection`}>
        <div className={styles.connectionHeading}>
          <div className={styles.connectionSummary}>
            <ConnectionSignal key={phase} phase={phase}/>
            <div>
              <h3 id={`${titleId}-connection`}>Connection status</h3>
              <p className={styles.connectionState} role="status" data-state={phase}><span key={status}>{status}</span></p>
            </div>
          </div>
          <button ref={checkButton} className={`button secondary ${styles.checkButton}`} type="button" aria-busy={checking || undefined}
            disabled={checking || !!disconnecting} onClick={() => void check()}>
            {checking ? 'Checking…' : 'Check connection'}
          </button>
        </div>
        {connected && <ul className={styles.grants} role="list" aria-label={business?'Business agents':'Agents'}>
          {connection.grants.map(grant => <li key={grant.id}>
            <span>{grant.client}{!business && <small className={styles.grantPermission}>
              {grant.allow_direct_booking ? 'Can book from chat' : 'Confirm in Choreograph'}
            </small>}</span>
            <Button type="button" kind="secondary" aria-label={`Disconnect ${grant.client}`}
              aria-busy={disconnecting === grant.id || undefined} disabled={checking || !!disconnecting}
              onClick={() => void disconnect(grant.id)}>
              {disconnecting === grant.id ? 'Disconnecting…' : 'Disconnect'}
            </Button>
          </li>)}
        </ul>}
        {!checking && !failure && checked && !connected && <p className={styles.dialogNote}>
          Approve access in the same browser profile as this demo, then check again.
        </p>}
        {failure ? <p className={styles.error} role="alert">{failure}</p> : null}
        {!failure && connected && notice?.kind === 'success' && <p className={styles.dialogNote} role="status">{notice.message}</p>}
      </section>
    </div>
  </ExpandingDialog>;
}
