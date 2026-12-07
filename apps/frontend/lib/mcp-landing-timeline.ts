type Scene = 'landing' | 'settings' | 'chat' | 'customer';
type Step = 'copy' | 'copied' | 'settings' | 'authenticate' | 'approval' | 'connected' |
  'compose' | 'sent' | 'offer' | 'review' | 'confirmed' | 'minimize' | 'booked';
type CursorTarget = 'copy' | 'url' | 'save' | 'authenticate' | 'approve' | 'composer' | 'send' |
  'open-review' | 'book' | 'open-customer';

type LandingFrame = {
  scene: Scene;
  step: Step;
  typedUrl: string;
  typedPrompt: string;
  focus: 'url' | 'composer' | null;
  cursor: {target: CursorTarget; pressed: boolean} | null;
};

export const mcpLandingDuration = 16_600;

export const mcpLandingFixture = {
  prompt: 'Hey, can you book a regular two-bedroom clean with the oven for Friday afternoon?',
  date: 'Fri, Dec 11',
  time: '2:00 pm',
  offset: 'UTC+02:00',
  service: 'Regular clean',
  details: 'Two bedrooms · Inside oven',
  price: '$105',
  duration: '2 hr 30 min',
} as const;

const transition = {
  copied: 590,
  settings: 1300,
  authenticate: 3050,
  approval: 3620,
  connected: 4530,
  compose: 5350,
  sent: 8240,
  offer: 8500,
  review: 9680,
  confirmed: 11120,
  minimize: 14000,
  booked: 14450,
};

const storyboard = [
  {at: 0, scene: 'landing', step: 'copy'},
  {at: transition.copied, scene: 'landing', step: 'copied'},
  {at: transition.settings, scene: 'settings', step: 'settings'},
  {at: transition.authenticate, scene: 'settings', step: 'authenticate'},
  {at: transition.approval, scene: 'settings', step: 'approval'},
  {at: transition.connected, scene: 'settings', step: 'connected'},
  {at: transition.compose, scene: 'chat', step: 'compose'},
  {at: transition.sent, scene: 'chat', step: 'sent'},
  {at: transition.offer, scene: 'chat', step: 'offer'},
  {at: transition.review, scene: 'chat', step: 'review'},
  {at: transition.confirmed, scene: 'chat', step: 'confirmed'},
  {at: transition.minimize, scene: 'customer', step: 'minimize'},
  {at: transition.booked, scene: 'customer', step: 'booked'},
] as const;

const pressDuration = 120;
const urlPress = 1650;
const savePress = 2850;
const composerPress = 5700;
const sendPress = 8040;

// Keep a target through its pressed state, then release it before its panel changes.
const cursorCues = [
  {target: 'copy', enter: 140, press: 410, leave: transition.copied},
  {target: 'url', enter: 1420, press: urlPress, leave: 2620},
  {target: 'save', enter: 2620, press: savePress, leave: transition.authenticate},
  {target: 'authenticate', enter: 3180, press: 3420, leave: transition.approval},
  {target: 'approve', enter: 4080, press: 4320, leave: transition.connected},
  {target: 'composer', enter: 5460, press: composerPress, leave: 7800},
  {target: 'send', enter: 7800, press: sendPress, leave: transition.sent},
  {target: 'open-review', enter: 9250, press: 9490, leave: transition.review},
  {target: 'book', enter: 10650, press: 10900, leave: transition.confirmed},
  {target: 'open-customer', enter: 13480, press: 13720, leave: transition.minimize},
] as const;

function reveal(value: string, time: number, start: number, finish: number): string {
  const progress = Math.min(1, Math.max(0, (time - start) / (finish - start)));
  return value.slice(0, Math.floor(value.length * progress));
}

export function getMcpLandingFrame(elapsed: number, endpoint: string): LandingFrame {
  const time = Math.max(0, elapsed) % mcpLandingDuration;
  const {scene, step} = storyboard.findLast(({at}) => at <= time) ?? storyboard[0];
  const cue = cursorCues.find(({enter, leave}) => time >= enter && time < leave);
  const focus = time >= urlPress + pressDuration && time < savePress ? 'url' :
    time >= composerPress + pressDuration && time < sendPress ? 'composer' : null;
  return {
    scene,
    step,
    typedUrl: reveal(endpoint, time, 1810, 2570),
    typedPrompt: reveal(mcpLandingFixture.prompt, time, 5830, 7750),
    focus,
    cursor: cue ? {target: cue.target, pressed: time >= cue.press && time < cue.press + pressDuration} : null,
  };
}
