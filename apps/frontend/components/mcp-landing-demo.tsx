'use client';

import {useEffect, useRef, useState, type ReactNode} from 'react';
import {motion, useInView, useMotionValue} from 'motion/react';
import {getMcpLandingFrame, mcpLandingFixture as appointment} from '@/lib/mcp-landing-timeline';
import {Mark} from './ui';
import styles from './mcp-landing-demo.module.css';

type Frame = ReturnType<typeof getMcpLandingFrame>;
type Target = NonNullable<Frame['cursor']>['target'];
type Point = {x: number; y: number};
type CursorTravel = {target: Target; from: Point; to: Point; start: number};

const playbackRate = .75;
const cursorTravelMs = 170;
const sceneMotion = {duration: .2 / playbackRate, ease: [.2, .75, .25, 1] as const};
const journey = [['settings', 'Connect'], ['chat', 'Chat'], ['customer', 'Book']] as const;

function cue(frame: Frame, target: Target) {
  return {'data-target': target, 'data-pressed': frame.cursor?.target === target && frame.cursor.pressed ? true : undefined};
}

function sameFrame(a: Frame, b: Frame) {
  return a.step === b.step && a.focus === b.focus && a.typedUrl === b.typedUrl && a.typedPrompt === b.typedPrompt &&
    a.cursor?.target === b.cursor?.target && a.cursor?.pressed === b.cursor?.pressed;
}

function Check() {
  return <svg viewBox="0 0 20 20" width="18" height="18" fill="none" aria-hidden="true"><path d="m4.5 10.5 3.5 3.5 7.5-8" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"/></svg>;
}

function ScreenHeading({icon, title, subtitle}: {icon: ReactNode; title: string; subtitle: string}) {
  return <div className={styles.sceneHeading}>
    <span className={styles.sceneIcon}>{icon}</span>
    <span className={styles.sceneTitle}><strong>{title}</strong><small>{subtitle}</small></span>
  </div>;
}

function TypedText({full, value, focused, placeholder}: {full: string; value: string; focused: boolean; placeholder: string}) {
  return <span className={styles.typed} data-typing={focused || undefined}>
    <span className={styles.reserve}>{full}</span>
    <span className={styles.characters} data-placeholder={!value && !focused || undefined}>
      {value || (!focused ? placeholder : '')}
    </span>
  </span>;
}

function AgentIcon() {
  return <svg viewBox="0 0 24 24" fill="none" aria-hidden="true">
    <path d="M10 3c.9 4.2 2.8 6.1 7 7-4.2.9-6.1 2.8-7 7-.9-4.2-2.8-6.1-7-7 4.2-.9 6.1-2.8 7-7ZM18 14c.5 2.4 1.6 3.5 4 4-2.4.5-3.5 1.6-4 4-.5-2.4-1.6-3.5-4-4 2.4-.5 3.5-1.6 4-4Z" stroke="currentColor" strokeWidth="1.6" strokeLinejoin="round"/>
  </svg>;
}

function CopyScene({frame, endpoint}: {frame: Frame; endpoint: string}) {
  const copied = frame.step === 'copied';
  return <>
    <ScreenHeading title="Connect your agent" subtitle="Juniper Cleaning demo · Customer view" icon={<Mark/>}/>
    <div className={styles.sceneBody}>
      <div className={styles.settingsCard}>
        <span className={styles.fieldLabel}>MCP server URL</span>
        <code className={styles.input}>{endpoint}</code>
        <div className={styles.sceneActions}>
          <span className={styles.sceneNote}>Bring Juniper into your agent’s chat.</span>
          <span className={`${styles.sceneButton} ${styles.copyButton}`} {...cue(frame, 'copy')} data-copied={copied || undefined}>
            {copied ? <><Check/> Copied</> : 'Copy link'}
          </span>
        </div>
      </div>
    </div>
  </>;
}

function SettingsScene({frame, endpoint}: {frame: Frame; endpoint: string}) {
  const approving = frame.step === 'approval';
  const connected = frame.step === 'connected';
  const authenticating = frame.step === 'authenticate';
  return <>
    <ScreenHeading title={approving ? 'Choreograph' : 'Agent settings'} subtitle={approving ? 'Connection approval' : 'MCP servers'}
      icon={approving ? <Mark/> : <AgentIcon/>}/>
    <div className={styles.sceneBody}>
      {approving ? <motion.div key="approval" className={styles.approval} initial={{opacity: .55, y: 5}} animate={{opacity: 1, y: 0}} transition={sceneMotion}>
        <strong>Connect to Juniper</strong>
        <p>Let your agent check prices and openings in this Juniper demo.</p>
        <span className={styles.sceneButton} {...cue(frame, 'approve')}>Connect this demo</span>
      </motion.div> : <div className={styles.settingsCard}>
        <span className={styles.fieldLabel}>MCP server URL</span>
        <div className={styles.input} data-focused={frame.focus === 'url' || undefined} {...cue(frame, 'url')}>
          <TypedText full={endpoint} value={frame.typedUrl} focused={frame.focus === 'url'} placeholder="Paste the MCP URL"/>
        </div>
        <div className={styles.sceneActions}>
          <span className={styles.connectionName}>Juniper Cleaning</span>
          {connected ? <motion.span className={styles.connectedState} initial={{opacity: .55, x: 4}} animate={{opacity: 1, x: 0}} transition={sceneMotion}>
            <Check/> Connected
          </motion.span> : <span className={styles.sceneButton} {...cue(frame, authenticating ? 'authenticate' : 'save')}>
            {authenticating ? 'Authenticate' : 'Save server'}
          </span>}
        </div>
      </div>}
    </div>
  </>;
}

function ChatScene({frame}: {frame: Frame}) {
  const composing = frame.step === 'compose';
  const hasOffer = frame.step === 'offer';
  const reviewing = frame.step === 'review';
  const confirmed = frame.step === 'confirmed';
  return <>
    <ScreenHeading title="Agent chat" subtitle="Juniper Cleaning" icon={<AgentIcon/>}/>
    {reviewing ? <motion.div className={styles.reviewTransfer} initial={{opacity: .55, y: 5}} animate={{opacity: 1, y: 0}} transition={sceneMotion}>
      <span className={styles.reviewVisit}><Mark/> Confirm in Choreograph</span>
      <BookingCard frame={frame}/>
    </motion.div> : <div className={styles.chatBody}>
      <div className={styles.conversation}>
        {!hasOffer && !confirmed && <p className={styles.assistantBubble}><AgentIcon/><span>
          <span className={styles.openerContext}>I can check Juniper’s prices and availability. </span>What kind of clean can I help you book?
        </span></p>}
        {!composing && <motion.p className={styles.userBubble} initial={{opacity: .55, y: 6}} animate={{opacity: 1, y: 0}} transition={sceneMotion}>{appointment.prompt}</motion.p>}
        {hasOffer && <motion.div className={styles.offer} initial={{opacity: .55, y: 6}} animate={{opacity: 1, y: 0}} transition={sceneMotion}>
          <div>
            <strong>Friday is ready to review</strong>
            <span className={styles.when}>{appointment.date} · {appointment.time} · {appointment.offset}</span>
            <span className={styles.offerQuote}>{appointment.price} · {appointment.duration}</span>
          </div>
          <span className={styles.sceneButton} {...cue(frame, 'open-review')}>Review in Choreograph</span>
        </motion.div>}
        {confirmed && <BookedReply frame={frame} withAction/>}
      </div>
      {composing && <div className={styles.composer}>
        <div className={styles.messageField} data-focused={frame.focus === 'composer' || undefined} {...cue(frame, 'composer')}>
          <TypedText full={appointment.prompt} value={frame.typedPrompt} focused={frame.focus === 'composer'} placeholder="Message your agent"/>
        </div>
        <span className={styles.sendButton} {...cue(frame, 'send')}>Send</span>
      </div>}
    </div>}
  </>;
}

function BookedReply({frame, withAction = false}: {frame: Frame; withAction?: boolean}) {
  return <motion.div className={styles.offer} initial={{opacity: .55, y: 6}} animate={{opacity: 1, y: 0}} transition={sceneMotion}>
    <p>You’re booked for Friday at {appointment.time}.</p>
    {withAction && <span className={styles.sceneButton} {...cue(frame, 'open-customer')}>Open Customer view</span>}
  </motion.div>;
}

function BookingCard({frame, booked = false}: {frame: Frame; booked?: boolean}) {
  return <div className={styles.review} data-booked={booked || undefined}>
    <div className={styles.reviewHeading}>
      {booked && <span className={styles.receiptCheck}><Check/></span>}
      <strong>{booked ? 'Appointment confirmed' : 'Review your clean'}</strong>
    </div>
    <p className={styles.appointment}>{appointment.date} · {appointment.time} · {appointment.offset}</p>
    <div className={styles.bookingLine}>
      <div><strong>{appointment.service}</strong><small>{appointment.details}</small></div>
      <div className={styles.price}><strong>{appointment.price}</strong><small>{appointment.duration}</small></div>
    </div>
    {booked ? <small className={styles.savedNote}>Saved in this demo</small> :
      <span className={styles.sceneButton} {...cue(frame, 'book')}>Book this clean</span>}
  </div>;
}

function CustomerScene({frame}: {frame: Frame}) {
  return <>
    <ScreenHeading title="Juniper’s front desk" subtitle="Customer view" icon={<Mark/>}/>
    <div className={styles.sceneBody}><BookingCard frame={frame} booked/></div>
    {frame.step === 'minimize' && <motion.div className={styles.minimizingChat}
      initial={{opacity: 1, scale: 1, x: 0, y: 0}} animate={{opacity: [.98, .9, 0], scale: [1, .64, .16], x: [0, 6, 12], y: [0, -4, -12]}}
      transition={{duration: .42 / playbackRate, ease: [.32, 0, .25, 1]}}>
      <ScreenHeading title="Agent chat" subtitle="Juniper Cleaning" icon={<AgentIcon/>}/>
      <BookedReply frame={frame}/>
    </motion.div>}
  </>;
}

export function McpLandingDemo({endpoint}: {endpoint: string}) {
  const stage = useRef<HTMLDivElement>(null);
  const inView = useInView(stage);
  const [visible, setVisible] = useState(true);
  const [frame, setFrame] = useState(() => getMcpLandingFrame(0, endpoint));
  const current = useRef(frame);
  const elapsed = useRef(0);
  const travel = useRef<CursorTravel | null>(null);
  const lastSize = useRef('');
  const cursorX = useMotionValue(0);
  const cursorY = useMotionValue(0);
  const running = inView && visible;

  useEffect(() => {
    const readVisibility = () => setVisible(!document.hidden);
    readVisibility();
    document.addEventListener('visibilitychange', readVisibility);
    return () => document.removeEventListener('visibilitychange', readVisibility);
  }, []);

  useEffect(() => {
    const surface = stage.current;
    if (!surface) return;
    const surfaceSize = () => `${surface.clientWidth}/${surface.clientHeight}`;

    function steer(target: Target, area: HTMLElement, snap = false) {
      if (target !== travel.current?.target || snap) {
        const control = area.querySelector<HTMLElement>(`[data-target="${target}"]`);
        if (!control) return;
        const stageBounds = area.getBoundingClientRect();
        const bounds = control.getBoundingClientRect();
        const to = {
          x: Math.max(0, Math.min(stageBounds.width - 20, bounds.left + bounds.width / 2 - stageBounds.left)),
          y: Math.max(0, Math.min(stageBounds.height - 22, bounds.top + bounds.height / 2 - stageBounds.top)),
        };
        const from = !travel.current ? {x: stageBounds.width * .74, y: stageBounds.height * .74} :
          {x: cursorX.get(), y: cursorY.get()};
        travel.current = {target, from: snap ? to : from, to, start: elapsed.current};
      }
      const {from, to, start} = travel.current!;
      const progress = 1 - (1 - Math.min(1, (elapsed.current - start) / cursorTravelMs)) ** 3;
      cursorX.set(from.x + (to.x - from.x) * progress);
      cursorY.set(from.y + (to.y - from.y) * progress);
    }

    const sizes = new ResizeObserver(() => {
      const size = surfaceSize();
      if (size === lastSize.current) return;
      lastSize.current = size;
      const target = current.current.cursor?.target;
      if (target) steer(target, surface, true);
    });
    sizes.observe(surface);

    let request = 0;
    let previous: number | undefined;
    const advance = (now: number) => {
      if (document.hidden) {
        previous = undefined;
        request = requestAnimationFrame(advance);
        return;
      }
      if (previous !== undefined) elapsed.current += Math.min(80, now - previous) * playbackRate;
      previous = now;
      const next = getMcpLandingFrame(elapsed.current, endpoint);
      if (next.step === 'copy' && current.current.step === 'booked') travel.current = null;
      if (next.cursor) steer(next.cursor.target, surface);
      if (!sameFrame(next, current.current)) {
        current.current = next;
        setFrame(next);
      }
      request = requestAnimationFrame(advance);
    };
    if (running) request = requestAnimationFrame(advance);
    return () => {
      sizes.disconnect();
      cancelAnimationFrame(request);
    };
  }, [cursorX, cursorY, endpoint, running]);

  return <figure className={styles.preview} data-mcp-preview data-playing={running} data-step={frame.step}>
    <figcaption className={styles.chrome}>
      <span className={styles.example}>Example</span>
      <span className="sr-only">A visitor opens the Juniper demo and copies its MCP link from Customer view. They connect their agent, ask for a Friday clean, and confirm the appointment in Choreograph. The same Customer view shows the saved booking.</span>
      <div className={styles.journey} aria-hidden="true">
        {journey.map(([scene, label]) => <span key={scene} data-active={scene === (frame.scene === 'landing' ? 'settings' : frame.scene) || undefined}>{label}</span>)}
      </div>
    </figcaption>
    <div ref={stage} className={styles.stage} data-mcp-stage aria-hidden="true">
      <motion.div key={frame.scene} className={styles.screen} initial={{opacity: .45, y: 7}} animate={{opacity: 1, y: 0}} transition={sceneMotion}>
        {frame.scene === 'landing' ? <CopyScene frame={frame} endpoint={endpoint}/> :
          frame.scene === 'settings' ? <SettingsScene frame={frame} endpoint={endpoint}/> :
          frame.scene === 'chat' ? <ChatScene frame={frame}/> : <CustomerScene frame={frame}/>}
      </motion.div>
      {frame.cursor && <motion.div className={styles.cursor} style={{x: cursorX, y: cursorY}} data-cursor-target={frame.cursor.target} data-pressed={frame.cursor.pressed || undefined}>
        {frame.cursor.pressed && <span className={styles.clickRipple}/>}
        <svg className={styles.cursorIcon} width="22" height="26" viewBox="0 0 22 26" aria-hidden="true"><path d="M2 2v18l5-4.4L10.6 23l3.3-1.4-3.6-7.4H18Z" fill="var(--blue-800)" stroke="white" strokeWidth="1.5" strokeLinejoin="round"/></svg>
      </motion.div>}
    </div>
  </figure>;
}
