// node --test src/profile.test.js
import assert from 'node:assert/strict';
import {test} from 'node:test';
import {items, mergeProfile, removeItem, summary} from './profile.js';

const STUDENT = {
  age: 23, student: true, grade: 3, school: '세종대', major: '소프트웨어학과', solo: true,
  busy: [{name: '기말고사', start: '2026-12-15', end: '2026-12-21'}],
  env: {os: 'windows', runtimes: ['python', 'node'], free_only: true},
};
const WORKER = {age: 31, student: false, facts: [{label: '상태', value: '직장인'}, {label: '사는 곳', value: '부산'}]};

test('a student profile shows only what is known, one row each', () => {
  assert.deepEqual(items(STUDENT).map((x) => x.text), [
    '23세', '재학 중', '세종대', '3학년', '소프트웨어학과', '혼자', '기말고사 12/15~12/21', 'windows', 'python, node', '무료만',
  ]);
  assert.equal(summary(STUDENT), '23세 · 재학 중 · 세종대 · 3학년 · 소프트웨어학과 · 혼자 · 기말고사 12/15~12/21');
});

test('a non-student profile is not forced into school fields', () => {
  assert.equal(summary(WORKER), '직장인 · 부산 · 31세'); // 상태가 있으면 '재학 아님'은 따로 안 보인다
  assert.equal(summary({}), '아직 아는 게 없어요');
  assert.deepEqual(items(null), []);
});

test('conversation changes merge into the device profile', () => {
  const next = mergeProfile(STUDENT, {age: 24, env: {free_only: false}, busy: []});
  assert.equal(next.age, 24);
  assert.deepEqual(next.env, {os: 'windows', runtimes: ['python', 'node'], free_only: false});
  assert.deepEqual(next.busy, []);
  assert.equal(next.major, '소프트웨어학과');
  assert.equal(mergeProfile(null, {age: 23}).student, undefined); // 학생이라고 가정하지 않는다
});

test('facts with the same label are replaced, others kept', () => {
  const next = mergeProfile(WORKER, {student: false, facts: [{label: '상태', value: '구직 중'}]});
  assert.deepEqual(next.facts, [{label: '사는 곳', value: '부산'}, {label: '상태', value: '구직 중'}]);
});

test('removing a row drops just that field so the rules answer 확인 필요', () => {
  assert.equal('age' in removeItem(STUDENT, 'age'), false);
  assert.deepEqual(removeItem(STUDENT, 'busy:0').busy, []);
  assert.equal('os' in removeItem(STUDENT, 'env:os').env, false);
  const w = removeItem(WORKER, 'fact:상태');
  assert.deepEqual(w.facts, [{label: '사는 곳', value: '부산'}]);
  assert.equal('student' in w, false);
});
