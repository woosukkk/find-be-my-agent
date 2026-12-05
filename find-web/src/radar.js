// 판정 실행: 피니드 MCP 서버 HTTP API로 찾고 판정한 뒤, 결과를 내 카드(Supabase cards)에 저장한다.
// 서버는 상태가 없고, 저장은 로그인한 내 세션으로 한다(RLS: 본인 행만).
import {liveFiles, loadFiles, writeFiles} from './files.js';
import {loadMessages, mainSession} from './sessions.js';
import {authHeaders, supabase} from './supabase.js';
import {dueAt9, dueAtTime} from './vault.js';

// shortcut: 데모 스냅샷 날짜로 고정 — 수집 배치가 매일 스냅샷을 만들면 오늘 날짜로 바꾼다.
export const AS_OF = '2026-12-10';

async function api(path, init = {}) {
  const res = await fetch(`/api/${path}`, {...init, headers: {...init.headers, ...(await authHeaders())}});
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || `피니드 서버 오류 (${res.status})`);
  return data;
}

/** 마감 안 지난 항목 찾기. category·query는 없으면 전체. */
export const search = ({category, query} = {}) =>
  api(`search?${new URLSearchParams({as_of: AS_OF, ...(category ? {category} : {}), ...(query ? {query} : {})})}`);

export const classify = (text) =>
  api('classify', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({text})});

/** 정해진 출처가 없는 관심 분야를 웹에서 찾는다(sources가 있으면 그 사이트 위주). 같은 날 같은 검색은 같은 결과. */
// 검색에는 학교·전공·학년·재학과 사실 중 상태·소속만 보낸다(나이·일정·사는 곳은 보내지 않는다).
const pick = (k, v) => (k === 'facts' ? v.filter((f) => f.label === '상태' || f.label === '소속') : v);
// known: 이 분야에 이미 있는 카드 [{title, url}] — 같은 공고를 다른 링크로 찾으면 서버가 그 링크로 맞춰 카드가 2장 되지 않는다.
export const discover = (query, sources = [], profile = null, about = '', known = []) => {
  const me = profile ? Object.fromEntries(['school', 'major', 'grade', 'student', 'facts'].filter((k) => profile[k] !== undefined).map((k) => [k, pick(k, profile[k])])) : null;
  return post('discover', {query, sources, profile: me, about, known, as_of: AS_OF});
};

/** 관심 분야 기준 '말로 정하기': 지금 기준 + 한 말 → {about, missing}. 저장은 setCriteria로. */
export const refineCriteria = (label, about, text) => post('criteria', {label, about, text});

/** 관심 분야 기준 저장(categories.about에 '무엇: …' 줄들). */
export async function setCriteria(key, about) {
  const {error} = await supabase.from('categories').update({about}).eq('key', key);
  if (error) throw error;
}

/** 기준 글 → [[이름, 값], …] (무엇·왜·조건·빼기). 예전 한 줄 설명은 '무엇'. 서버 category.parse_criteria와 같다. */
export function criteriaRows(about) {
  const rows = (about ?? '').split('\n').map((l) => l.match(/^\s*(무엇|왜|조건|빼기)\s*:\s*(.*)$/)).filter((m) => m && m[2].trim()).map((m) => [m[1], m[2].trim()]);
  return rows.length || !(about ?? '').trim() ? rows : [['무엇', about.trim()]];
}
export const criteriaMissing = (about) => ['무엇', '왜'].filter((k) => !criteriaRows(about).some(([n]) => n === k));

const BUILT_IN = ['job', 'contest', 'tech'];

/** 메인 대화 에이전트. 바꾸는 일은 actions로만 돌아온다(사용자가 [확인]해야 실행). Claude를 못 쓰면 {fallback: true}. */
export const agent = (messages, context) => post('agent', {messages, context, as_of: AS_OF});

const ORGANIZED_ID = 'find.files.organizedId'; // 여기까지 정리한 마지막 메시지 id
const ORGANIZED_AT = 'find.files.organizedAt';
const num = (k) => {
  try {
    return Number(localStorage.getItem(k)) || 0;
  } catch {
    return 0;
  }
};

/** 여기까지는 보관함 문서로 정리됐다(이 id 뒤의 메시지만 아직 대화로 남아 있다). */
export const organizedId = () => num(ORGANIZED_ID);

// 메인 대화에서 정리 안 된 메시지가 이만큼 쌓이면 '컨텍스트가 찼다'고 보고 문서로 정리한다
export const CONTEXT_LIMIT = 30;

/**
 * 지난번 정리 뒤의 메인 대화를 요약해 주제별 텍스트 파일로 정리한다(이름은 Claude가 규칙대로 짓는다).
 * 언제: 하루 한 번(9시 이후 처음 열 때), 대화가 CONTEXT_LIMIT만큼 쌓였을 때, [지금 대화 정리하기](force).
 * 정리할 새 대화가 없으면 아무것도 안 한다.
 */
let organizing = null; // 자동 정리와 버튼이 겹치면 한 번만 돈다
export function organizeChat(userId, {force = false} = {}) {
  if (!force && !dueAt9(num(ORGANIZED_AT))) return Promise.resolve(null);
  organizing ??= organizeOnce(userId).finally(() => {
    organizing = null;
  });
  return organizing;
}

async function organizeOnce(userId) {
  const since = num(ORGANIZED_ID);
  const main = await mainSession(userId);
  const fresh = (await loadMessages(main.id)).filter((m) => m.id > since && m.content);
  if (!fresh.length) return {count: 0, changed: []};
  const files = liveFiles(loadFiles()).map(({name, about, text}) => ({name, about, text}));
  const r = await post('organize', {messages: fresh.slice(-80).map(({role, content}) => ({role, content})), files, as_of: AS_OF});
  if (r.fallback) throw new Error('Claude를 쓸 수 없어 정리하지 못했어요');
  const changed = writeFiles(r.files.map((f) => ({...f, mode: 'replace'})));
  try {
    localStorage.setItem(ORGANIZED_ID, String(fresh.at(-1).id));
    localStorage.setItem(ORGANIZED_AT, String(Date.now()));
  } catch {
    /* 저장 못 하면 다음에 같은 대화를 한 번 더 정리한다(결과는 같다) */
  }
  return {count: fresh.length, changed, summary: r.summary};
}

export const MAX_INTERESTS = 5;

// 피니드가 모아 두는 분야. 고정 탭이 아니라 고를 수 있는 관심 분야다 — 고르면 데스크 탭이 되고 [판정하기]로 찾는다.
export const CATALOG = {
  contest: {label: '공모전', judge: 'eligibility'},
  job: {label: '지원서', judge: 'eligibility'},
  tech: {label: '기술', judge: 'applicability'},
};
const CATALOG_WORDS = {공모전: 'contest', 해커톤: 'contest', 대외활동: 'contest', 지원서: 'job', 인턴: 'job', 채용: 'job', 취업: 'job', 기술: 'tech', '개발 도구': 'tech'};

/** 관심 분야(= 데스크 탭) 하나 추가. 공모전·지원서·기술이면 그 분야로, 아니면 대화로 만든 분야로. 최대 5개. */
export async function addInterest(userId, label, about = '', sources = []) {
  const name = String(label).trim();
  const builtIn = CATALOG[name] ? name : CATALOG_WORDS[name];
  const key = builtIn ?? name;
  const shown = builtIn ? CATALOG[builtIn].label : name;
  await ensureInterestRoom(key);
  const {error} = await supabase
    .from('categories')
    .upsert({user_id: userId, key, label: shown, judge: builtIn ? CATALOG[builtIn].judge : 'eligibility', about, sources}, {onConflict: 'user_id,key', ignoreDuplicates: true});
  if (error) throw error;
  return {key, label: shown, builtIn: Boolean(builtIn)};
}

/** 내 관심 분야 중 모아 두는 분야(공모전·지원서·기술)의 공고만 찾아 판정한다. */
export async function judgeCatalog(profile, userId, keys) {
  const lists = await Promise.all(keys.filter((k) => CATALOG[k]).map((k) => search({category: k})));
  const ids = lists.flat().map((p) => p.id);
  return ids.length ? runRadar(profile, userId, ids) : 0;
}

/** 관심 분야(데스크 탭)는 최대 5개 — 공모전·지원서·기술도 같이 센다. 이미 있는 분야를 다시 넣는 건 괜찮다. */
export async function ensureInterestRoom(key) {
  const {data, error} = await supabase.from('categories').select('key');
  if (error) throw error;
  const mine = data ?? [];
  if (mine.some((c) => c.key === key)) return;
  // shortcut: 앱에서만 막는다(DB 트리거는 보류) — 두 기기에서 동시에 추가하면 6개가 될 수 있다
  if (mine.length >= MAX_INTERESTS) throw new Error(`관심 분야는 최대 ${MAX_INTERESTS}개예요. 데스크에서 하나를 지우고 다시 추가해 주세요.`);
}

/** 피니드가 찾아낸 공식 페이지를 그 분야의 출처로 기억한다. 다음부터 거기를 먼저 본다. */
export async function learnSources(cat, found) {
  const sources = [...new Set([...(cat.sources ?? []), ...(found ?? [])])];
  if (sources.length === (cat.sources ?? []).length) return cat.sources ?? [];
  const {error} = await supabase.from('categories').update({sources}).eq('key', cat.key);
  if (error) throw error;
  return sources;
}

/** 그 분야(폴더)에 이미 있는 카드 [{title, url}] — discover의 known으로 넘긴다. */
export async function knownCards(key) {
  const {data, error} = await supabase.from('cards').select('title, url').eq('category', key).limit(50);
  if (error) throw error;
  return data ?? [];
}

/** 관심 분야 하나: 내 정보에 맞춰 찾고 → 출처를 기억하고 → 판정해 그 폴더에 넣는다. */
export async function refreshInterest(profile, userId, cat) {
  const snap = await discover(cat.label, cat.sources ?? [], profile, cat.about ?? '', await knownCards(cat.key)); // 분야 기준(무엇·왜·조건·빼기)으로 찾는다
  await learnSources(cat, snap.found_sources);
  const n = snap.items.length && profile ? await runRadar(profile, userId, snap.items.map((p) => p.id), cat.key) : 0;
  return {snap, n};
}

/** 서버가 매일 찾아 넣은 '판정 대기' 카드(verdict 없음)를 이 기기의 내 정보로 판정한다. 판정한 수. */
export async function judgePending(profile, userId) {
  if (!profile) return 0;
  const {data, error} = await supabase.from('cards').select('item_id, category').is('verdict', null);
  if (error) throw error;
  const byCat = Object.groupBy(data ?? [], (c) => c.category);
  let n = 0;
  for (const [category, rows] of Object.entries(byCat)) n += await runRadar(profile, userId, rows.map((c) => c.item_id), category);
  return n;
}

// 아침 보고 시각: 기본 08:30, 사용자가 대화로 바꾼다(이 기기에 저장).
const MORNING = 'find.morning';
export const MORNING_DEFAULT = '08:30';
const HHMM = /^([01]\d|2[0-3]):[0-5]\d$/;
export function morningTime() {
  try {
    const t = localStorage.getItem(MORNING);
    return t && HHMM.test(t) ? t : MORNING_DEFAULT;
  } catch {
    return MORNING_DEFAULT;
  }
}
export function setMorningTime(t) {
  if (!HHMM.test(t)) throw new Error('시각은 07:30처럼 써 주세요');
  localStorage.setItem(MORNING, t);
}

/** 서버가 매일 자동 수집을 하는지(find.auto). 그러면 앱은 열 때 따로 찾지 않는다. */
export const serverAuto = () => api('auto').then((r) => Boolean(r.enabled)).catch(() => false);

/** 내 관심 분야 전부를 새로 찾는다. force가 아니면 이 기기에서 하루 한 번, 아침 보고 시각 이후 처음 열 때(서버가 매일 찾으면 건너뜀). */
export async function refreshInterests(profile, userId, {force = false, onStart} = {}) {
  if (!profile) return null;
  if (!force) {
    if (await serverAuto()) return null;
    const mark = 'find.auto.last';
    try {
      if (!dueAtTime(Number(localStorage.getItem(mark)) || 0, morningTime())) return null;
      localStorage.setItem(mark, String(Date.now())); // 먼저 표시해 두 번 돌지 않게(StrictMode·탭 여러 개)
    } catch {
      return null; // 저장소가 막힌 브라우저에서는 자동으로 돌리지 않는다(매번 돌면 비용)
    }
  }
  const {data, error} = await supabase.from('categories').select('key, label, sources, about');
  if (error) throw error;
  const mine = (data ?? []).filter((c) => !BUILT_IN.includes(c.key));
  if (mine.length) onStart?.(mine.length);
  let total = 0;
  for (const cat of mine) total += (await refreshInterest(profile, userId, cat)).n;
  return {count: mine.length, total};
}

/** 찾아서(ids가 없으면 전체) 판정하고 카드로 저장. 이미 있는 카드는 판정만 새로 쓰고 결정(decision)은 그대로 둔다.
 *  category를 주면 그 폴더(내 관심 분야 key)로 넣는다. */
export async function runRadar(profile, userId, ids = null, category = null) {
  const targets = ids ?? (await search()).map((p) => p.id);
  if (!targets.length) return 0;
  const judged = await api('check', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({profile, ids: targets, as_of: AS_OF}),
  });
  return saveCards(judged.filter((c) => !c.error).map((c) => (category ? {...c, category} : c)), userId);
}

/** 판정 결과(check·analyze의 모양)를 내 카드로 저장. 결정(decision)은 건드리지 않는다. */
export async function saveCards(judged, userId) {
  const rows = judged.map((c) => ({
    user_id: userId, category: c.category, item_id: c.id, title: c.title, url: c.url,
    deadline: c.deadline, deadline_text: c.deadline_text, summary: c.summary,
    verdict: c.verdict, reasons: c.reasons, conflicts: c.conflicts, as_of: AS_OF,
    chance: c.group ?? null, score: c.score ?? null, blocked: c.blocked ?? null, // 엔드포인트와 같은 묶음·점수
  }));
  const {error} = await supabase.from('cards').upsert(rows, {onConflict: 'user_id,item_id'});
  if (error) throw error;
  return rows.length;
}

const post = (path, body) => api(path, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)});

/** 카드들의 마감을 .ics 파일로 내려받는다(마감 없는 카드는 빠짐). */
export async function downloadIcs(cards) {
  const res = await fetch('/api/ics', {
    method: 'POST',
    headers: {'Content-Type': 'application/json', ...(await authHeaders())},
    body: JSON.stringify({items: cards.map((c) => ({id: c.item_id, title: c.title, deadline: c.deadline, url: c.url})), as_of: AS_OF}),
  });
  if (!res.ok) throw new Error(`캘린더를 만들지 못했어요 (${res.status})`);
  const url = URL.createObjectURL(await res.blob());
  const a = Object.assign(document.createElement('a'), {href: url, download: 'find-deadlines.ics'});
  a.click();
  URL.revokeObjectURL(url);
}

/** 데모 초기화: 내 대화·세션·카드를 모두 지운다(되돌릴 수 없음). 프로필은 기기에 그대로 둔다. */
export async function resetMyData(userId) {
  for (const table of ['messages', 'sessions', 'cards']) {
    const {error} = await supabase.from(table).delete().eq('user_id', userId);
    if (error) throw error;
  }
}

/** 외부 AI(MCP)용 개인 토큰 발급. 원문은 이번 한 번만 보여 주고, DB에는 SHA-256 해시만 저장한다. */
export async function issueMcpToken(userId) {
  const bytes = crypto.getRandomValues(new Uint8Array(32));
  const token = 'find_' + btoa(String.fromCharCode(...bytes)).replace(/[+/=]/g, (c) => ({'+': '-', '/': '_', '=': ''})[c]);
  const digest = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(token));
  const hash = [...new Uint8Array(digest)].map((b) => b.toString(16).padStart(2, '0')).join('');
  const {error} = await supabase.from('mcp_tokens').insert({user_id: userId, token_hash: hash, label: 'MCP'});
  if (error) throw error;
  return token;
}

/** 발급한 토큰을 모두 폐기 */
export async function revokeMcpTokens(userId) {
  const {error} = await supabase.from('mcp_tokens').delete().eq('user_id', userId);
  if (error) throw error;
}

/** 붙여 넣은 공고 본문 → 추출 + 판정 (check 한 건과 같은 모양 + source) */
export const analyze = (text, profile) => post('analyze', {text, profile: profile ?? {}, as_of: AS_OF});
/** 새 관심 분야 초안 {key, label, judge, about, source} */
export const draftCategory = (text) => post('category-draft', {text});
/** 말에서 프로필의 바뀐 칸만 {changes, source} — 서버는 저장하지 않는다 */
export const extractProfile = (text) => post('profile-extract', {text, as_of: AS_OF});

export async function decide(cardId, decision) {
  const {error} = await supabase
    .from('cards')
    .update({decision, decided_at: decision ? new Date().toISOString() : null})
    .eq('id', cardId);
  if (error) throw error;
}
