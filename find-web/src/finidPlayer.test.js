// 피니 재생 규칙을 실제 그림 데이터(finid.json)로 하나씩 확인한다: node --test src/finidPlayer.test.js
import assert from 'node:assert/strict';
import test from 'node:test';
import data from './finid.json' with {type: 'json'};
import {createPlayer, nextAnchorMs} from './finidPlayer.js';

const STATES = Object.keys(data.states);
const ms = (clip) => clip.reduce((s, f) => s + f[2], 0);

/** 시간을 칸 단위로 흘린다. goalAt(t)가 그 시각의 목표. [[시각, 들어간 상태], ...] */
function play(p, goalAt, until, movesReady = true) {
  const log = [];
  for (let t = 0; t < until; ) {
    t += p.frame[2];
    const e = p.advance(goalAt(t), movesReady);
    if (e) log.push([t, e]);
  }
  return log;
}

test('all 30 transitions between the 6 states exist', () => {
  for (const a of STATES) for (const b of STATES) if (a !== b) assert.ok(data.transitions[`${a}__${b}`], `${a}__${b}`);
});

test('idle → working plays the laptop transition, then keeps working', () => {
  const p = createPlayer(data, 'idle');
  const log = play(p, () => 'working', 10000);
  // idle은 0ms가 '전환 가능' 칸이라 첫 칸이 끝나면(120ms 뒤) 다음 전환 가능 칸(1080ms)에서 전환이 시작된다
  assert.deepEqual(log, [[1080 + ms(data.transitions.idle__working), 'working']]);
  assert.equal(p.state, 'working');
});

test('working → idle puts the laptop away first', () => {
  const p = createPlayer(data, 'working');
  const log = play(p, () => 'idle', 5000);
  assert.deepEqual(log, [[ms(data.states.working) + ms(data.transitions.working__idle), 'idle']]);
});

test('complete holds its pose until the goal changes, then goes through complete__idle', () => {
  const p = createPlayer(data, 'idle');
  const log = play(p, (t) => (t < 6000 ? 'complete' : 'idle'), 12000);
  assert.equal(log[0][1], 'complete');
  assert.equal(log[1][1], 'idle');
  assert.ok(log[1][0] >= 6000 && log[1][0] <= 6000 + ms(data.states.complete) + ms(data.transitions.complete__idle));
  assert.equal(log.length, 2); // 완료 중에는 다른 상태로 새지 않는다
});

test('before the transition sheet loads, it switches directly at the anchor', () => {
  const p = createPlayer(data, 'working');
  assert.deepEqual(play(p, () => 'idle', 3000, false), [[ms(data.states.working), 'idle']]);
});

test('walking stops right on arrival when the arrival time is on a step anchor', () => {
  const walk = data.states.walk;
  const arrive = nextAnchorMs(walk, 1500); // 1.5초 거리 → 다음 걸음 주기 끝(2160ms)에 도착
  assert.equal(arrive, 2 * ms(walk));
  const p = createPlayer(data, 'walk');
  // 도착 조금 전(40ms)에 '서기'를 부탁하면, 도착 시각의 칸에서 바로 멈추는 전환이 시작된다
  const log = play(p, (t) => (t < arrive - 40 ? 'walk' : 'idle'), 6000);
  assert.deepEqual(log, [[arrive + ms(data.transitions.walk__idle), 'idle']]);
});

test('nextAnchorMs finds the next anchor, across loops', () => {
  assert.equal(nextAnchorMs(data.states.walk, 0), 0);
  assert.equal(nextAnchorMs(data.states.walk, 1000), 1080);
  assert.equal(nextAnchorMs(data.states.run, 700), 1200);
  assert.equal(nextAnchorMs(data.states.idle, 7000), 8040);
});
