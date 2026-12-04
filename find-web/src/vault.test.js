// node --test src/vault.test.js
import assert from 'node:assert/strict';
import {test} from 'node:test';
import {deriveKey, dueAt9, dueAtTime, mergeState, newSalt, open, seal} from './vault.js';

test('sealed data opens only with the same passphrase', async () => {
  const salt = newSalt();
  const key = await deriveKey('correct horse battery', salt);
  const box = await seal(key, {profile: {school: '세종대'}, notes: '- 유럽 선호'});
  assert.equal(box.data.includes('세종대'), false); // 서버에 가는 것은 암호문뿐
  assert.deepEqual(await open(key, box), {profile: {school: '세종대'}, notes: '- 유럽 선호'});
  const wrong = await deriveKey('wrong passphrase', salt);
  await assert.rejects(open(wrong, box), /암호가 달라요/);
  assert.equal(await deriveKey('correct horse battery', salt), key); // 같은 암호·salt면 다른 기기에서도 같은 키
});

test('newer profile wins; each text file follows its newest copy', () => {
  const phone = {profile: {grade: 3}, profileAt: 200, files: {'나.md': {text: '- 토익 850', at: 300}, '일정.md': {text: '', at: 260, deleted: true}}};
  const pc = {profile: {grade: 2}, profileAt: 100, files: {'나.md': {text: '- 혼자 준비', at: 250}, '일정.md': {text: '- 기말', at: 100}, '관심-AI.md': {text: '- 공모전', at: 50}}};
  const m = mergeState(pc, phone);
  assert.deepEqual(m.profile, {grade: 3});
  assert.equal(m.profileAt, 200);
  assert.equal(m.files['나.md'].text, '- 토익 850');
  assert.equal(m.files['일정.md'].deleted, true); // 폰에서 지운 건 PC에서도 지워진다
  assert.equal(m.files['관심-AI.md'].text, '- 공모전'); // 한쪽에만 있는 파일은 그대로
  const c = mergeState({mascot: {name: '핀이'}, mascotAt: 1}, {mascot: {name: '말랑이'}, mascotAt: 5});
  assert.deepEqual([c.mascot, c.mascotAt], [{name: '말랑이'}, 5]); // 내 캐릭터도 나중에 고친 쪽
});

test('auto sync runs once after 9 each day', () => {
  const at = (d, h) => new Date(2026, 11, d, h, 0);
  assert.equal(dueAt9(0, at(1, 8)), true); // 처음
  assert.equal(dueAt9(at(1, 10).getTime(), at(1, 20)), false); // 오늘 9시 뒤에 이미 함
  assert.equal(dueAt9(at(1, 8).getTime(), at(1, 9)), true); // 아침 8시에 했어도 9시가 지나면 다시
  assert.equal(dueAt9(at(1, 10).getTime(), at(2, 8)), false); // 다음 날 9시 전에는 아직
  assert.equal(dueAt9(at(1, 10).getTime(), at(2, 9)), true);
});

test('morning report is due once after the chosen time (default 08:30)', () => {
  const at = (d, h, m = 0) => new Date(2026, 11, d, h, m);
  assert.equal(dueAtTime(at(1, 9).getTime(), '08:30', at(2, 8, 29)), false); // 8:29엔 아직
  assert.equal(dueAtTime(at(1, 9).getTime(), '08:30', at(2, 8, 30)), true); // 8:30부터
  assert.equal(dueAtTime(at(2, 8, 31).getTime(), '08:30', at(2, 22)), false); // 오늘 이미 보고함
  assert.equal(dueAtTime(at(1, 8).getTime(), '07:00', at(2, 7)), true); // 사용자가 7시로 바꾸면 7시부터
});
