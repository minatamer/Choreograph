import assert from 'node:assert/strict';
import test from 'node:test';
import {getMcpLandingFrame, mcpLandingDuration, mcpLandingFixture} from '../apps/frontend/lib/mcp-landing-timeline.ts';

const local = 'http://localhost:45860/mcp';
const published = 'https://trychoreograph.com/mcp';

test('landing storyboard keeps each cursor target in its scene and presses it before changing the panel', () => {
  const sceneTargets = {
    copy: ['copy'],
    copied: [],
    settings: ['url', 'save'],
    authenticate: ['authenticate'],
    approval: ['approve'],
    connected: [],
    compose: ['composer', 'send'],
    sent: [],
    offer: ['open-review'],
    review: ['book'],
    confirmed: ['open-customer'],
    minimize: [],
    booked: [],
  };
  const steps = [];
  const presses = [];
  let previous;

  for (let elapsed = 0; elapsed < mcpLandingDuration; elapsed += 10) {
    const frame = getMcpLandingFrame(elapsed, local);
    if (frame.step !== previous?.step) steps.push([frame.scene, frame.step]);
    if (frame.cursor) assert.ok(sceneTargets[frame.step].includes(frame.cursor.target));
    if (frame.cursor?.pressed && !previous?.cursor?.pressed) presses.push(frame.cursor.target);
    previous = frame;
  }

  assert.deepEqual(steps, [
    ['landing', 'copy'], ['landing', 'copied'], ['settings', 'settings'], ['settings', 'authenticate'],
    ['settings', 'approval'], ['settings', 'connected'],
    ['chat', 'compose'], ['chat', 'sent'], ['chat', 'offer'],
    ['chat', 'review'], ['chat', 'confirmed'], ['customer', 'minimize'], ['customer', 'booked'],
  ]);
  assert.deepEqual(presses, [
    'copy', 'url', 'save', 'authenticate', 'approve', 'composer', 'send', 'open-review', 'book', 'open-customer',
  ]);
  assert.equal(previous.cursor, null);
});

test('copy precedes paste, connection follows consent, and booking success follows site confirmation', () => {
  const frame = (elapsed) => getMcpLandingFrame(elapsed, local);
  assert.deepEqual(frame(410).cursor, {target: 'copy', pressed: true});
  assert.equal(frame(589).step, 'copy');
  assert.equal(frame(590).step, 'copied');
  assert.equal(frame(590).cursor, null);
  assert.equal(frame(1299).typedUrl, '');
  assert.equal(frame(1300).step, 'settings');
  assert.deepEqual(frame(4320).cursor, {target: 'approve', pressed: true});
  assert.equal(frame(4529).step, 'approval');
  assert.equal(frame(4530).step, 'connected');

  assert.equal(frame(10900).step, 'review');
  assert.deepEqual(frame(10900).cursor, {target: 'book', pressed: true});
  assert.equal(frame(11119).step, 'review');
  assert.equal(frame(11120).step, 'confirmed');
  assert.equal(frame(11120).scene, 'chat');
  assert.deepEqual(frame(13720).cursor, {target: 'open-customer', pressed: true});
  assert.equal(frame(14000).step, 'minimize');
  assert.equal(frame(14449).step, 'minimize');
  assert.equal(frame(14450).step, 'booked');
});

test('each endpoint holds its finished receipt and restarts the same sequence with empty input and no cursor', () => {
  for (const endpoint of [local, published]) {
    for (const cycle of [1, 2, 5]) {
      const restart = mcpLandingDuration * cycle;
      assert.equal(getMcpLandingFrame(restart - 1, endpoint).step, 'booked');
      for (const time of [0, 1650, 2200, 5350, 11120, 14000, 14450]) {
        assert.deepEqual(getMcpLandingFrame(restart + time, endpoint), getMcpLandingFrame(time, endpoint));
      }
    }
  }
});

test('both endpoint configurations and the chat prompt type after focus and finish before submission', () => {
  for (const endpoint of [local, published]) {
    const endpointFirstLetter = getMcpLandingFrame(1840, endpoint);
    const urlFrame = getMcpLandingFrame(2200, endpoint);
    assert.equal(getMcpLandingFrame(1769, endpoint).focus, null);
    assert.equal(getMcpLandingFrame(1809, endpoint).typedUrl, '');
    assert.equal(endpointFirstLetter.typedUrl, endpoint[0]);
    assert.equal(urlFrame.focus, 'url');
    assert.ok(urlFrame.typedUrl.length > 1 && urlFrame.typedUrl.length < endpoint.length);
    assert.ok(endpoint.startsWith(urlFrame.typedUrl));
    assert.equal(getMcpLandingFrame(2850, endpoint).typedUrl, endpoint);
  }

  const prompt = mcpLandingFixture.prompt;
  const chatFrame = getMcpLandingFrame(6800, local);
  assert.equal(getMcpLandingFrame(5819, local).focus, null);
  assert.equal(getMcpLandingFrame(5829, local).typedPrompt, '');
  assert.equal(getMcpLandingFrame(5860, local).typedPrompt, prompt[0]);
  assert.equal(chatFrame.focus, 'composer');
  assert.ok(chatFrame.typedPrompt.length > 1 && chatFrame.typedPrompt.length < prompt.length);
  assert.ok(prompt.startsWith(chatFrame.typedPrompt));
  assert.equal(getMcpLandingFrame(8040, local).typedPrompt, prompt);
});
