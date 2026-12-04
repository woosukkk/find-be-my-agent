// 판정용 프로필 = "피니드가 아는 나". 이 기기 브라우저 저장소에만 두고 서버에는 저장하지 않는다(판정 요청 때만 보낸다).
// 열린 형식이다: 학생을 전제하지 않는다. 대화에서 나온 것만 있다.
//  - 판정 규칙이 읽는 칸(age·student·school·grade·major·solo·busy·env)은 있으면 쓰고, 없으면 규칙이 '확인 필요'로 답한다.
//  - 그 밖의 사실(상태=직장인/재학/휴학/구직, 소속, 사는 곳 …)은 facts: [{label, value}].
import {loadFiles, saveFiles} from './files.js';

const KEY = 'find.profile';

const md = (d) => `${Number(d.slice(5, 7))}/${Number(d.slice(8, 10))}`;

/** 화면에 한 줄씩 보여 줄 항목 [{key, label, text}]. key로 removeItem 한다. */
export function items(p) {
  if (!p) return [];
  const facts = p.facts ?? [];
  const env = p.env ?? {};
  const hasStatus = facts.some((f) => f.label === '상태');
  return [
    ...facts.map((f) => ({key: `fact:${f.label}`, label: f.label, text: f.value})),
    p.age !== undefined && {key: 'age', label: '나이', text: `${p.age}세`},
    // 상태(재학·휴학·직장인…)를 말했으면 재학 여부는 따로 보이지 않는다(같은 말이라)
    p.student !== undefined && !hasStatus && {key: 'student', label: '재학', text: p.student ? '재학 중' : '재학 아님'},
    p.school && {key: 'school', label: '학교', text: p.school},
    p.grade !== undefined && {key: 'grade', label: '학년', text: `${p.grade}학년`},
    p.major && {key: 'major', label: '전공', text: p.major},
    p.solo !== undefined && {key: 'solo', label: '참가', text: p.solo ? '혼자' : '팀'},
    ...(p.busy ?? []).map((b, i) => ({key: `busy:${i}`, label: '바쁜 기간', text: `${b.name} ${md(b.start)}~${md(b.end)}`})),
    env.os && {key: 'env:os', label: 'OS', text: env.os},
    env.runtimes?.length && {key: 'env:runtimes', label: '설치된 도구', text: env.runtimes.join(', ')},
    env.free_only && {key: 'env:free_only', label: '도구', text: '무료만'},
  ].filter(Boolean);
}

/** 항목 하나를 지운 새 프로필. 지운 칸은 판정 때 '확인 필요'가 된다. */
export function removeItem(p, key) {
  const next = {...p, env: {...(p.env ?? {})}};
  const [kind, rest] = key.split(':');
  if (kind === 'fact') next.facts = (p.facts ?? []).filter((f) => f.label !== rest);
  else if (kind === 'busy') next.busy = (p.busy ?? []).filter((_, i) => i !== Number(rest));
  else if (kind === 'env') delete next.env[rest];
  else delete next[kind];
  if (key === 'fact:상태') delete next.student; // 상태를 지우면 그 상태로 정한 재학 여부도 같이
  return next;
}

/** "이 정보로 판정할게요" 뒤에 붙는 한 줄 */
export function summary(p) {
  return items(p).filter((x) => !x.key.startsWith('env')).map((x) => x.text).join(' · ') || '아직 아는 게 없어요';
}

/** 대화로 받은 바뀐 칸을 지금 프로필에 합친다. env는 칸별로, facts는 같은 이름(label)끼리 바꾸고, busy는 새로 말한 것으로 바꾼다. */
export function mergeProfile(current, changes) {
  const base = current ?? {};
  const next = {...base, ...changes};
  if (base.env || changes.env) next.env = {...(base.env ?? {}), ...(changes.env ?? {})};
  if (changes.facts) {
    const said = new Set(changes.facts.map((f) => f.label));
    next.facts = [...(base.facts ?? []).filter((f) => !said.has(f.label)), ...changes.facts];
  }
  return next;
}

// 저장소가 막힌 브라우저(사생활 보호 모드 등)에서도 화면은 돌아가야 한다.
export function loadProfile() {
  try {
    return JSON.parse(localStorage.getItem(KEY)) ?? null;
  } catch {
    return null;
  }
}

export function saveProfile(p) {
  try {
    localStorage.setItem(KEY, JSON.stringify(p));
    localStorage.setItem(`${KEY}.at`, String(Date.now())); // 폰·PC 동기화 때 나중에 고친 쪽을 고르려고
  } catch {
    /* 저장 못 해도 이번 판정에는 쓴다 */
  }
}

const MASCOT = 'find.mascot'; // 내 캐릭터(Slime.jsx) — 동기화에만 여기서 같이 다룬다

/** 동기화용: 이 기기의 내 정보 전체(판정용 프로필 + 텍스트 파일 + 내 캐릭터)와 각각 고친 시각. */
export function loadState() {
  const read = (k, json) => {
    try {
      const v = localStorage.getItem(k);
      return json ? JSON.parse(v) : Number(v) || 0;
    } catch {
      return json ? null : 0;
    }
  };
  return {
    profile: loadProfile(),
    profileAt: read(`${KEY}.at`),
    files: loadFiles(),
    mascot: read(MASCOT, true),
    mascotAt: read(`${MASCOT}.at`),
  };
}

/** 동기화 결과를 이 기기에 쓴다. 고친 시각도 합친 값 그대로(새로 고친 것으로 치지 않는다). */
export function applyState(s) {
  try {
    if (s.profile) localStorage.setItem(KEY, JSON.stringify(s.profile));
    localStorage.setItem(`${KEY}.at`, String(s.profileAt ?? 0));
    if (s.mascot) localStorage.setItem(MASCOT, JSON.stringify(s.mascot));
    localStorage.setItem(`${MASCOT}.at`, String(s.mascotAt ?? 0));
  } catch {
    /* 저장소가 막혀 있으면 이번엔 못 맞춘다 */
  }
  saveFiles(s.files ?? {});
}
