// 피니드의 텍스트 파일: 대화를 요약·정리해 주제별 이름으로 나눠 둔 메모(.md). 이 기기에 두는 개인 앱 데이터.
// 에이전트는 평소엔 파일 목록(이름·한 줄 설명)과 나.md만 보고, 필요할 때 파일을 골라 읽는다.
// 저장 모양: {[이름.md]: {text, about, at, deleted?}} — 지운 파일도 잠시 표시를 남겨 동기화 때 되살아나지 않게 한다.
const FILES = 'find.files';
export const FILE_MAX = 4000; // 파일 하나 길이
export const FILES_MAX = 30; // 파일 수
export const MAIN = '나.md'; // 기본 정보·성향 — 매 대화에 함께 간다

/** 이름 규칙: 한글·영문·숫자와 - _ . 만, 띄어쓰기는 -, .md로 끝, 40자 이내. 안 맞으면 null. */
export function cleanName(name) {
  let n = String(name ?? '').trim().replace(/\s+/g, '-').replace(/[^가-힣A-Za-z0-9._-]/g, '').replace(/^[.-]+/, '');
  if (!n || n === '.md') return null;
  if (!n.endsWith('.md')) n += '.md';
  return n.length <= 40 ? n : null;
}

/** 지우지 않은 파일, 나.md 먼저 이름순. */
export const liveFiles = (store) =>
  Object.entries(store)
    .filter(([, f]) => !f.deleted)
    .map(([name, f]) => ({name, about: f.about ?? '', text: f.text ?? '', at: f.at ?? 0}))
    .sort((a, b) => (a.name === MAIN ? -1 : b.name === MAIN ? 1 : a.name.localeCompare(b.name, 'ko')));

/**
 * 고칠 것들을 반영한 새 저장소와 바뀐 이름들. update: {name, about?, text?, mode?: 'replace'|'append', delete?}
 * append는 이미 있는 줄을 건너뛰고 덧붙인다. 길이·개수 한도를 넘는 것은 반영하지 않는다.
 */
export function applyUpdates(store, updates, now = Date.now()) {
  const next = {...store};
  const changed = [];
  for (const u of updates ?? []) {
    const name = cleanName(u.name);
    if (!name) continue;
    const cur = next[name] && !next[name].deleted ? next[name] : null;
    if (u.delete) {
      if (cur) {
        next[name] = {text: '', about: '', at: now, deleted: true};
        changed.push(name);
      }
      continue;
    }
    if (!cur && liveFiles(next).length >= FILES_MAX) continue;
    let text = String(u.text ?? '').trim();
    if (u.mode === 'append' && cur) {
      const add = text.split('\n').filter((l) => l.trim() && !cur.text.includes(l.trim()));
      if (!add.length) continue;
      text = [cur.text.trimEnd(), ...add].join('\n');
    }
    if (text.length > FILE_MAX) continue;
    next[name] = {text, about: String(u.about ?? cur?.about ?? '').slice(0, 80), at: now};
    changed.push(name);
  }
  return {store: next, changed};
}

/** 두 기기의 파일을 합친다: 파일마다 나중에 고친 쪽(지운 표시 포함). */
export function mergeFiles(a = {}, b = {}) {
  const out = {...a};
  for (const [name, f] of Object.entries(b)) if (!out[name] || (f.at ?? 0) > (out[name].at ?? 0)) out[name] = f;
  return out;
}

/** 모두 내려받기용 마크다운 한 덩어리. */
export const exportText = (store) =>
  liveFiles(store)
    .map((f) => `# ${f.name}\n> ${f.about}\n\n${f.text}`)
    .join('\n\n---\n\n');

// ── 이 기기 저장소 ───────────────────────────────
export function loadFiles() {
  try {
    const raw = localStorage.getItem(FILES);
    if (raw) return JSON.parse(raw);
    // 예전 '나에 대한 문서'(find.notes)나 기억 목록(find.memory)을 나.md로 옮긴다
    const notes = localStorage.getItem('find.notes') ?? (JSON.parse(localStorage.getItem('find.memory')) ?? []).map((m) => `- ${m}`).join('\n');
    return notes ? {[MAIN]: {text: notes, about: '기본 정보·성향·선호', at: Number(localStorage.getItem('find.notes.at')) || Date.now()}} : {};
  } catch {
    return {};
  }
}

export function saveFiles(store) {
  try {
    localStorage.setItem(FILES, JSON.stringify(store));
  } catch {
    /* 저장 못 해도 이번 대화에는 쓴다 */
  }
  return store;
}

/** 고칠 것들을 이 기기에 바로 반영하고 바뀐 이름을 돌려준다. */
export function writeFiles(updates) {
  const {store, changed} = applyUpdates(loadFiles(), updates);
  if (changed.length) saveFiles(store);
  return changed;
}
