// node --test src/files.test.js
import assert from 'node:assert/strict';
import {test} from 'node:test';
import {FILES_MAX, FILE_MAX, MAIN, applyUpdates, cleanName, exportText, liveFiles, mergeFiles} from './files.js';

test('file names are short Korean topic words ending in .md', () => {
  assert.equal(cleanName('관심 교환학생'), '관심-교환학생.md');
  assert.equal(cleanName('../etc/passwd'), 'etcpasswd.md'); // 경로·이상한 글자는 뺀다
  assert.equal(cleanName('일정.md'), '일정.md');
  assert.equal(cleanName('  '), null);
  assert.equal(cleanName('가'.repeat(41)), null);
});

test('replace, append without repeats, delete, and limits', () => {
  let {store, changed} = applyUpdates({}, [{name: '관심 교환학생', about: '교환학생 조건', text: '- 유럽 선호'}], 1);
  assert.deepEqual(changed, ['관심-교환학생.md']);
  ({store, changed} = applyUpdates(store, [{name: '관심-교환학생.md', mode: 'append', text: '- 유럽 선호\n- 토익 850'}], 2));
  assert.equal(store['관심-교환학생.md'].text, '- 유럽 선호\n- 토익 850');
  assert.equal(store['관심-교환학생.md'].about, '교환학생 조건'); // 설명은 그대로
  ({changed} = applyUpdates(store, [{name: '관심-교환학생.md', mode: 'append', text: '- 유럽 선호'}], 3));
  assert.deepEqual(changed, []); // 새 줄이 없으면 안 바뀐다
  ({store} = applyUpdates(store, [{name: '관심-교환학생.md', delete: true}], 4));
  assert.deepEqual(liveFiles(store), []);
  assert.equal(store['관심-교환학생.md'].deleted, true); // 지운 표시는 남는다(동기화용)
  assert.deepEqual(applyUpdates({}, [{name: 'a', text: 'x'.repeat(FILE_MAX + 1)}]).changed, []);
  const full = Object.fromEntries(Array.from({length: FILES_MAX}, (_, i) => [`f${i}.md`, {text: 'x', at: 1}]));
  assert.deepEqual(applyUpdates(full, [{name: '하나-더', text: 'y'}]).changed, []);
});

test('나.md comes first; newer file wins when syncing; export is one markdown', () => {
  const a = {[MAIN]: {text: '- 세종대', about: '기본', at: 5}, '일정.md': {text: '- 기말 12/15', about: '일정', at: 1}};
  const b = {'일정.md': {text: '', about: '', at: 9, deleted: true}, '관심-AI.md': {text: '- 공모전', about: 'AI', at: 3}};
  const merged = mergeFiles(a, b);
  assert.deepEqual(liveFiles(merged).map((f) => f.name), [MAIN, '관심-AI.md']); // 다른 기기에서 지운 일정.md는 지워진다
  assert.match(exportText(merged), /^# 나\.md\n> 기본\n\n- 세종대/);
});
