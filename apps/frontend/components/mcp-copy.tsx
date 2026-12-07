'use client';

import {useEffect, useId, useRef, useState} from 'react';
import {Button} from './ui';
import styles from './mcp-connection.module.css';

export function McpEndpoint({endpoint}: {endpoint: string}) {
  const titleId = useId();
  const lock = useRef(false);
  const [outcome, setOutcome] = useState<'copying' | 'copied' | 'manual' | null>(null);

  useEffect(() => {
    if (outcome !== 'copied') return;
    const reset = setTimeout(() => setOutcome(null), 2400);
    return () => clearTimeout(reset);
  }, [outcome]);

  async function copy() {
    if (lock.current) return;
    lock.current = true;
    setOutcome('copying');
    try {
      await navigator.clipboard.writeText(endpoint);
      setOutcome('copied');
    } catch {
      setOutcome('manual');
    } finally {
      lock.current = false;
    }
  }

  const copied = outcome === 'copied';
  const label = copied ? 'Copied' : outcome === 'copying' ? 'Copying…' : outcome === 'manual' ? 'Try copy again' : 'Copy MCP URL';

  return <div className={styles.copyField} role="group" aria-labelledby={titleId}>
    <span id={titleId} className={styles.copyLabel}>MCP server URL</span>
    <div className={styles.copyRow}>
      <code className={styles.selectable}>{endpoint}</code>
      <Button type="button" className={styles.copyButton} aria-busy={outcome === 'copying' || undefined} onClick={() => void copy()}>
        <span key={label} className={styles.copyButtonLabel} data-copied={copied || undefined}>
          <svg aria-hidden="true" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor"
            strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
            {copied ? <path d="m5 12 4 4L19 6" pathLength="1"/> : <>
              <rect x="8" y="8" width="12" height="12" rx="2.5"/>
              <path d="M16 8V6a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2v8a2 2 0 0 0 2 2h2"/>
            </>}
          </svg>
          {label}
        </span>
      </Button>
    </div>
    <span className={outcome === 'manual' ? styles.copyFallback : 'sr-only'} role="status">
      {copied ? 'MCP URL copied to the clipboard.' : outcome === 'manual' ? 'Select the URL above to copy it manually.' : null}
    </span>
  </div>;
}
