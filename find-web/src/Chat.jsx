// 대화: 왼쪽은 세션 목록(메인 대화 + 카테고리별 '진행' 세션), 오른쪽은 고른 세션의 대화.
// 메인 대화는 요청을 분류(classify)해 찾기·판정·할 일을 처리하고, 카드 세션은 도우미(assist)가 돕는다.
// 모든 대화는 messages에 저장돼 폰·PC가 같이 본다.
import {Fragment, useCallback, useEffect, useRef, useState} from 'react';
import {Badge} from '@astryxdesign/core/Badge';
import {Button} from '@astryxdesign/core/Button';
import {Card} from '@astryxdesign/core/Card';
import {HStack} from '@astryxdesign/core/HStack';
import {Heading} from '@astryxdesign/core/Heading';
import {IconButton} from '@astryxdesign/core/IconButton';
import {SendIcon} from './icons.jsx';
import {StackItem} from '@astryxdesign/core/Stack';
import {Text} from '@astryxdesign/core/Text';
import {TextInput} from '@astryxdesign/core/TextInput';
import {Skeleton} from '@astryxdesign/core/Skeleton';
import {VisuallyHidden} from '@astryxdesign/core/VisuallyHidden';
import {VStack} from '@astryxdesign/core/VStack';
import {MAIN, liveFiles, loadFiles, writeFiles} from './files.js';
import {loadMascot, moodFor, react} from './Slime.jsx';
import {loadProfile, mergeProfile, saveProfile, summary} from './profile.js';
import {
  CONTEXT_LIMIT,
  addInterest,
  agent,
  analyze,
  classify,
  decide,
  discover,
  draftCategory,
  ensureInterestRoom,
  extractProfile,
  judgeCatalog,
  knownCards,
  morningTime,
  setMorningTime,
  learnSources,
  organizeChat,
  organizedId,
  refreshInterest,
  setCriteria,
  runRadar,
  saveCards,
  search,
} from './radar.js';
import {addMessage, assist, ensureCardSession, listSessions, loadCard, loadMessages, mainSession, setSessionStatus} from './sessions.js';
import {supabase} from './supabase.js';
import {dueAtTime} from './vault.js';

const CATEGORY = {job: '지원서', contest: '공모전', tech: '기술', none: '전체'};
const CATEGORY_TONE = {job: 'blue', contest: 'cyan', tech: 'teal'};
const VERDICT = {'가능': 'success', '확인 필요': 'warning', '불가': 'error'};
const BUILT_IN = ['job', 'contest', 'tech'];
const URL_RE = /https?:\/\/[^\s)>\]]+/g;
const linksIn = (text) => [...new Set(text.match(URL_RE) ?? [])];
// 분야 이름의 가장 긴 낱말(예: '해외 교환학생' → '교환학생')이 말에 나오면 그 분야 이야기로 본다
const headWord = (label) => label.split(/\s+/).sort((x, y) => y.length - x.length)[0];
const mentioned = (text, mine) => mine.find((m) => headWord(m.label).length >= 2 && text.includes(headWord(m.label)));
async function myCategories() {
  const {data, error} = await supabase.from('categories').select('key, label, sources, about');
  if (error) throw error;
  return data ?? [];
}

/** 정해진 출처가 없는 분야는 웹에서 찾는다. saveAs: 판정해서 넣을 폴더 {key, label, isNew}. */
async function findWeb(label, sources, saveAs, lead = '') {
  const profile = loadProfile();
  const snap = await discover(label, sources, profile, '', saveAs.isNew ? [] : await knownCards(saveAs.key));
  const items = snap.items.map(({id, title, deadline_text}) => ({id, title, deadline_text}));
  const found = snap.found_sources ?? [];
  // 찾아낸 공식 페이지는 그 분야 출처로 기억한다(새 분야면 폴더를 만들 때 같이)
  if (found.length && !saveAs.isNew) await learnSources({key: saveAs.key, sources}, found);
  if (saveAs.isNew) saveAs = {...saveAs, sources: found};
  const where = sources.length ? '기억해 둔 공식 페이지 위주로' : profile?.school ? `${profile.school} 기준으로` : '웹에서';
  const learned = found.length ? ` 다음부터는 ${found.map((u) => new URL(u).hostname).join(', ')}도 먼저 볼게요.` : '';
  const text = items.length
    ? `${lead}${where} '${label}' 공고 ${items.length}건을 찾았어요.${learned}`
    : `${lead}${where} '${label}' 공고를 찾지 못했어요.${snap.note ? ` ${snap.note}.` : ''}${learned}${profile?.school ? '' : ' 다니는 학교를 알려 주면 그 학교 기준으로 찾아요.'}`;
  return {category: 'web', intent: 'search', source: 'llm', text, items, saveAs};
}

const IDEAS_LABEL = {contest: '아이디어 5개', job: '작성 방향 A/B', tech: '적용안 3개'};
const SHOW = 5;
const HISTORY = 20; // 도우미에 넘기는 최근 대화 수
const HELP = '편하게 말해 보세요: "나 직장인이고 주말에만 시간 돼", "영화 쪽에 관심 있어", "이번 달 마감 공모전 찾아 줘", "진행 중인 거 마감순으로"';

/** 불러오는 동안 글자 대신 자리 모양(스켈레톤). 스켈레톤은 화면 읽기에서 숨겨지니 말은 따로 남긴다. */
export const Loading = ({shapes = [['70%', 56], ['45%', 40], ['85%', 96]]}) => (
  <VStack gap={3}>
    <VisuallyHidden>불러오는 중</VisuallyHidden>
    {shapes.map(([w, h], i) => <Skeleton key={i} width={w} height={h} index={i} />)}
  </VStack>
);

// 에이전트에 넘길 대화: 앞 답의 목록은 [id] 제목으로 덧붙여 '첫 번째 거'를 알아듣게 한다
const toTurn = (m) => ({
  role: m.role,
  content: m.role === 'assistant' && m.data?.items?.length
    ? `${m.content}\n(목록: ${m.data.items.map((i) => `[${i.id}] ${i.title}`).join('; ')})`
    : m.content,
});

/** 피니드가 아는 나: 매 대화마다 에이전트에 보낸다. 서버는 저장하지 않는다. */
async function agentContext() {
  const cardsQuery = supabase.from('cards').select('item_id, title, category, deadline_text, verdict, decision').order('deadline', {nullsFirst: false}).limit(30);
  const [interests, {data: cards, error}] = await Promise.all([myCategories(), cardsQuery]);
  if (error) throw error;
  // 파일은 본문까지 보내지만 Claude에게는 목록과 나.md만 보이고, 나머지는 필요할 때 read_file로 읽는다
  const files = liveFiles(loadFiles()).map(({name, about, text}) => ({name, about, text}));
  // 관심 분야 = 데스크 탭 전부(모아 두는 분야인지 표시해서 보낸다)
  const mine = interests.map((c) => ({...c, builtIn: BUILT_IN.includes(c.key)}));
  return {profile: loadProfile(), files, name: loadMascot().name, interests: mine, cards: cards ?? [], morning: morningTime()};
}

/**
 * 아침 보고: 하루 한 번, 아침 보고 시각(기본 08:30) 이후 처음 열 때 피니가 메인 대화에 정리해 남긴다.
 * 지난 보고 뒤 새로 들어온 카드 + 챙길 마감. 앱이 닫혀 있으면 돌 수 없어서 '정각'이 아니라 '그 시각 이후 첫 실행'이다.
 * shortcut: 폰 알림(웹 푸시)은 없다 — 배포 뒤 필요하면 서비스 워커 푸시를 붙인다.
 */
const MORNING_LAST = 'find.morning.last';
let reporting = null; // StrictMode·탭 여러 개에서 두 번 돌지 않게
export function morningReport(userId) {
  reporting ??= reportOnce(userId).finally(() => {
    reporting = null;
  });
  return reporting;
}

async function reportOnce(userId) {
  let last = 0;
  try {
    last = Number(localStorage.getItem(MORNING_LAST)) || 0;
  } catch {
    return null; // 저장소가 막힌 브라우저에서는 매번 보고하지 않게 건너뛴다
  }
  const [h, m] = morningTime().split(':').map(Number);
  if (new Date().setHours(h, m, 0, 0) > Date.now()) return null; // 오늘 보고 시각 전(새벽)에는 어제 몫을 몰아 하지 않는다
  if (!dueAtTime(last, morningTime())) return null;
  if (!(await myCategories()).length) return null; // 관심 분야가 없으면 보고할 게 없다 — 표시도 안 남겨서 정한 뒤 첫 아침에 '처음' 안내가 간다
  const since = new Date(last || Date.now() - 24 * 3600 * 1000).toISOString();
  const {data: fresh, error} = await supabase.from('cards').select('title, category, deadline_text, verdict').gt('created_at', since).order('deadline', {nullsFirst: false}).limit(20);
  if (error) throw error;
  const r = await agent([{role: 'user', content: `[아침 보고]${last ? '' : ' 처음'}`}], {...(await agentContext()), fresh: fresh ?? []});
  if (r.fallback || !r.reply) return null; // Claude를 못 쓰면 다음에 열 때 다시
  const main = await mainSession(userId);
  await addMessage(main.id, userId, 'assistant', r.reply, {source: 'llm', kind: 'morning'});
  localStorage.setItem(MORNING_LAST, String(Date.now()));
  return r.reply;
}

/** 에이전트로 답한다. Claude를 못 쓰면 null — 규칙 대화(answer)가 대신한다. */
async function agentAnswer(text, earlier) {
  const context = await agentContext();
  // 보관함 문서로 정리된 대화는 다시 보내지 않는다 — 그 내용은 파일(나.md·목록)로 간다. 정리 뒤 대화만 최근 것부터
  const fresh = earlier.filter((m) => m.id > organizedId());
  const turns = [...fresh.slice(-(HISTORY - 1)).map(toTurn), {role: 'user', content: text}];
  const r = await agent(turns, context);
  if (r.fallback) return null;
  for (const l of r.learned ?? []) {
    // 찾아낸 공식 페이지는 그 분야 출처로 기억한다(다음부터 거기를 먼저 본다)
    const cat = context.interests.find((c) => c.key === l.interest || c.label === l.interest);
    if (cat) await learnSources(cat, l.sources);
  }
  const filed = r.files?.length ? writeFiles(r.files.map((f) => ({...f, mode: 'replace'}))) : []; // 서버가 합친 전체 내용
  return {category: 'none', intent: 'agent', source: 'llm', text: r.reply, items: r.items, actions: r.actions, steps: r.steps, filed};
}

const Lines = ({text, color}) => (
  <VStack gap={0.5}>
    {String(text).split('\n').map((line, i) => (
      <Text key={i} color={color}>{line}</Text>
    ))}
  </VStack>
);

async function answer(text, userId) {
  const mine = await myCategories();
  const hit = mentioned(text, mine);
  const links = linksIn(text);
  // "교환학생은 이 링크 위주로 https://..." — 공고 본문이 아니라 짧은 말 + 링크면 그 분야의 출처로 저장
  if (hit && links.length && text.replace(URL_RE, '').trim().length < 80) {
    const sources = [...new Set([...(hit.sources ?? []), ...links])];
    const {error} = await supabase.from('categories').update({sources}).eq('key', hit.key);
    if (error) throw error;
    return findWeb(hit.label, sources, {key: hit.key, label: hit.label}, `앞으로 '${hit.label}'은 이 링크 위주로 찾을게요. `);
  }
  const c = await classify(text);
  const tag = {category: c.category, intent: c.intent, source: c.source};
  if (c.intent === 'search') {
    if (hit && !BUILT_IN.includes(hit.key)) return findWeb(hit.label, hit.sources ?? [], {key: hit.key, label: hit.label});
    const category = c.category === 'none' ? null : c.category;
    let items = await search({category, query: c.query});
    let note = '';
    if (!items.length && c.query) {
      // 피니드가 모으는 분야(공모전·지원서·기술)에 없는 관심사 → 웹에서 찾는다
      if (!category) return findWeb(c.query, [], {key: c.query, label: c.query, isNew: true});
      items = await search({category}); // 검색어가 너무 좁으면 카테고리 전체로
      note = ` ('${c.query}'로는 없어서 ${CATEGORY[category] === '전체' ? '' : `${CATEGORY[category]} `}전체를 보여 드려요)`;
    }
    const brief = items.map(({id, title, deadline_text}) => ({id, title, deadline_text}));
    const what = category ? `${CATEGORY[category]} ` : '';
    return {...tag, text: `${what}${items.length}건을 찾았어요${note}. 마감이 가까운 순서예요.`, items: brief};
  }
  if (c.intent === 'todo') {
    const {data, error} = await supabase.from('cards').select('title, deadline_text').eq('decision', '진행').order('deadline', {nullsFirst: false});
    if (error) throw error;
    return {...tag, text: data.length ? `진행 중인 항목 ${data.length}건이에요. 왼쪽 세션에서 하나씩 이어 갈 수 있어요.` : '진행 중인 항목이 없어요. 데스크에서 [진행]을 누르면 세션이 생겨요.', todo: data};
  }
  if (c.intent === 'paste') {
    const profile = loadProfile();
    const card = await analyze(text, profile);
    if (hit) card.category = hit.key; // 내가 추가한 분야 이름이 본문에 있으면 그 폴더로
    await saveCards([card], userId);
    const head = `분석해서 데스크에 넣었어요: ${card.title} — ${card.verdict}`;
    const tail = profile ? '' : ' (프로필이 없어 조건은 모두 확인 필요로 판정했어요. 나이·하는 일(학생·직장인 등)을 말해 주면 다시 판정할 수 있어요)';
    return {...tag, text: head + tail, analyzed: {verdict: card.verdict, reasons: card.reasons, conflicts: card.conflicts, deadline_text: card.deadline_text, extracted_by: card.source}};
  }
  if (c.intent === 'add_category') {
    const draft = await draftCategory(text);
    return {...tag, text: `새 관심 분야를 이렇게 추가할까요? 이름은 고쳐도 돼요.${draft.about ? ` (${draft.about})` : ''}`, draft: {...draft, sources: links}};
  }
  if (c.intent === 'profile') {
    const {changes, source} = await extractProfile(text);
    if (!Object.keys(changes).length) return {...tag, text: '말씀에서 프로필로 쓸 내용을 찾지 못했어요. 예: "31살 직장인이고 부산에 살아", "12/15~12/21 기말이야"'};
    return {...tag, text: '이렇게 바꿀까요? 확인 누르면 저장할게요.', profileChanges: changes, extractedBy: source};
  }
  return {...tag, text: `피니드는 공고·소식을 찾고 내 조건으로 판정해 정리해요. 공고 본문을 붙여 넣거나, 내 정보를 말해 주거나, 새 관심 분야를 알려 줘도 돼요. ${HELP}`};
}

/** 카테고리 초안: 이름을 고쳐서 추가 */
function DraftCategory({draft, userId}) {
  const [label, setLabel] = useState(draft.label);
  const [state, setState] = useState('');
  const add = async () => {
    try {
      await ensureInterestRoom(draft.key); // 관심 분야는 최대 5개
    } catch (e) {
      react('sad');
      return setState(e.message);
    }
    const {error} = await supabase
      .from('categories')
      .upsert({user_id: userId, key: draft.key, label: label.trim() || draft.label, judge: draft.judge, about: draft.about, sources: draft.sources ?? []}, {onConflict: 'user_id,key'});
    const name = label.trim() || draft.label;
    if (error) return setState(`추가하지 못했어요: ${error.message}`);
    const profile = loadProfile();
    if (!profile) return setState(`추가했어요. 나에 대해 조금 알려 주면 '${name}' 공고를 알아서 찾아 판정해 드려요.`);
    setState(`추가했어요. 내 정보에 맞춰 '${name}' 공고를 찾는 중이에요 (1분쯤)`);
    react('work');
    try {
      const {n} = await refreshInterest(profile, userId, {key: draft.key, label: name, sources: draft.sources ?? []});
      setState(n ? `추가했어요. ${n}건을 찾아 판정해 '${name}' 폴더에 넣었어요. 앞으로 하루 한 번 알아서 새로 찾아요.` : `추가했어요. 지금은 '${name}' 공고를 찾지 못했어요. 하루 한 번 알아서 다시 찾아요.`);
      react(n ? 'happy' : 'ok');
    } catch (e) {
      setState(`추가했어요. 찾기는 실패했어요: ${e.message}`);
      react('sad');
    }
  };
  return (
    <VStack gap={1}>
      <HStack gap={2} vAlign="end">
        <TextInput label="카테고리 이름" value={label} onChange={setLabel} />
        <Button size="sm" variant="primary" label="추가" isDisabled={!!state} clickAction={add} />
      </HStack>
      <Text color="secondary">판정 방식: {draft.judge === 'applicability' ? '내 환경에 맞는지(적용 판정)' : '자격 조건(자격 판정)'}</Text>
      {state ? <Text color="secondary">{state}</Text> : null}
    </VStack>
  );
}

/** 대화로 받은 프로필 변경: 합친 결과를 보여 주고 확인받아 기기에 저장 */
function ProfileChanges({changes, onSaved}) {
  const [saved, setSaved] = useState(false);
  const next = mergeProfile(loadProfile(), changes);
  const save = () => {
    saveProfile(next);
    setSaved(true);
    react('ok');
    onSaved?.(); // 메인 대화에 판정 안 한 공고가 있으면 바로 판정을 이어간다
  };
  return (
    <VStack gap={1}>
      <Text>{summary(next)}</Text>
      <HStack gap={2} vAlign="center">
        <Button size="sm" variant="primary" label="저장" isDisabled={saved} clickAction={save} />
        {saved ? <Text color="secondary">{onSaved ? '저장했어요. 찾은 공고를 바로 판정할게요.' : '저장했어요. 다음 판정부터 이 정보로 판정해요.'}</Text> : null}
      </HStack>
    </VStack>
  );
}

/** 웹에서 찾은 것을 넣을 폴더. 처음 찾은 관심사면 그 이름으로 내 분야를 만든다. */
async function folderFor(saveAs, userId) {
  if (!saveAs) return null;
  if (saveAs.isNew) {
    await ensureInterestRoom(saveAs.key); // 관심 분야는 최대 5개
    const {error} = await supabase
      .from('categories')
      .upsert({user_id: userId, key: saveAs.key, label: saveAs.label, judge: 'eligibility', sources: saveAs.sources ?? []}, {onConflict: 'user_id,key', ignoreDuplicates: true});
    if (error) throw error;
  }
  return saveAs.key;
}

function Reply({msg, userId}) {
  const [state, setState] = useState('');
  const profile = loadProfile();
  const items = msg.items ?? [];
  const judge = async () => {
    setState('판정 중');
    react('work');
    try {
      const n = await runRadar(profile, userId, items.map((p) => p.id), await folderFor(msg.saveAs, userId));
      setState(`${n}건을 판정해 ${msg.saveAs ? `'${msg.saveAs.label}' 폴더에` : '데스크에'} 넣었어요`);
      react('happy');
    } catch (e) {
      setState(`판정하지 못했어요: ${e.message}`);
      react('sad');
    }
  };
  return (
    <Card variant="muted">
      <VStack gap={2}>
        <Lines text={msg.text} />
        {items.slice(0, SHOW).map((p) => (
          <Text key={p.id}>· {p.title} — {p.deadline_text || '마감 표기 없음'}</Text>
        ))}
        {items.length > SHOW ? <Text color="secondary">외 {items.length - SHOW}건</Text> : null}
        {(msg.todo ?? []).map((t, i) => (
          <Text key={i}>· {t.title} — {t.deadline_text || '마감 표기 없음'}</Text>
        ))}
        {msg.analyzed ? (
          <VStack gap={0.5}>
            <Text color="secondary">마감: {msg.analyzed.deadline_text || '본문에서 찾지 못함 — 원문 확인'} · 추출: {msg.analyzed.extracted_by === 'llm' ? 'Claude' : '규칙'}</Text>
            {msg.analyzed.reasons.map((r, i) => (
              <Text key={i}>{r.ok === true ? '통과' : r.ok === false ? '탈락' : '확인'} · {r.text}</Text>
            ))}
            {msg.analyzed.conflicts.map((c) => (
              <Text key={c.kind}>일정 주의: {c.text}</Text>
            ))}
          </VStack>
        ) : null}
        {msg.draft ? <DraftCategory draft={msg.draft} userId={userId} /> : null}
        {msg.profileChanges ? <ProfileChanges changes={msg.profileChanges} /> : null}
        {items.length ? (
          profile ? (
            <VStack gap={1}>
              <Text color="secondary">이 정보로 판정할게요: {summary(profile)}</Text>
              <HStack gap={2} vAlign="center">
                <Button size="sm" variant="primary" label={`${items.length}건 판정해서 ${msg.saveAs ? `'${msg.saveAs.label}' 폴더에` : '데스크에'} 넣기`} isDisabled={state === '판정 중'} clickAction={judge} />
                {state ? <Text color="secondary">{state}</Text> : null}
              </HStack>
            </VStack>
          ) : (
            <Text color="secondary">판정하려면 오른쪽 위 메뉴의 [내 정보]를 먼저 입력해 주세요.</Text>
          )
        ) : null}
      </VStack>
    </Card>
  );
}

/** 저장된 대화를 그린다. 내 말은 오른쪽, 피니드 답은 카드. */
/** 에이전트가 제안한 일 하나. 사용자가 누를 때만 실행한다(같은 걸 두 번 눌러도 결과는 같다). */
function AgentAction({action: a, items, userId, onSaved}) {
  const [state, setState] = useState('');
  if (a.type === 'update_profile') return <ProfileChanges changes={a.changes} onSaved={onSaved} />;
  const title = (id) => items.find((p) => p.id === id)?.title ?? id;
  const label = {
    save_cards: `${a.ids?.length ?? 0}건 ${a.folder ? `'${a.folder}' 폴더에` : '데스크에'} 넣기`,
    add_interest: `관심 분야 '${a.label}' 추가`,
    set_criteria: `'${a.label}' 기준 저장`,
    decide: `'${a.title ?? title(a.item_id)}' ${a.decision}`,
    set_morning: `아침 보고 ${a.time}로 바꾸기`,
  }[a.type];
  if (!label) return null;
  const run = async () => {
    setState('하는 중');
    react('work');
    try {
      const profile = loadProfile();
      if (a.type === 'save_cards') {
        if (!profile) throw new Error('메뉴의 [내 정보]를 먼저 채워 주세요');
        const folder = a.folder ? await folderFor({key: a.folder, label: a.folder, isNew: true}, userId) : null;
        const n = await runRadar(profile, userId, a.ids, folder);
        setState(`${n}건을 판정해 넣었어요`);
      } else if (a.type === 'add_interest') {
        // 관심 분야 = 데스크 탭(최대 5개 — 넘으면 '하지 못했어요'로 알려 준다). 공모전·지원서·기술이면 모아 둔 공고에서 찾는다
        const r = await addInterest(userId, a.label, a.about);
        window.dispatchEvent(new Event('find:categories')); // 데스크 탭을 바로 다시 읽게
        if (!profile) return (setState(`'${r.label}' 탭을 만들었어요. 나에 대해 조금 알려 주면 알아서 찾아요.`), react('ok'));
        setState('추가했어요. 내 정보에 맞춰 찾는 중이에요');
        const n = r.builtIn ? await judgeCatalog(profile, userId, [r.key]) : (await refreshInterest(profile, userId, {key: r.key, label: r.label, sources: [], about: a.about})).n;
        setState(`데스크에 '${r.label}' 탭을 만들고 ${n}건을 판정해 넣었어요.${r.builtIn ? '' : ' 앞으로 하루 한 번 알아서 찾아요.'}`);
      } else if (a.type === 'set_criteria') {
        await setCriteria(a.key, a.about);
        window.dispatchEvent(new Event('find:categories'));
        const cat = (await myCategories()).find((c) => c.key === a.key);
        if (!profile || !cat || BUILT_IN.includes(a.key)) return (setState('기준을 저장했어요. 다음 찾기부터 이 기준으로 찾아요.'), react('ok'));
        setState('기준을 저장했어요. 이 기준으로 다시 찾는 중이에요');
        setState(`기준을 저장하고 ${(await refreshInterest(profile, userId, cat)).n}건을 판정해 넣었어요.`);
      } else if (a.type === 'set_morning') {
        setMorningTime(a.time);
        setState(`앞으로 매일 ${a.time}에 정리해 드릴게요`);
      } else if (a.type === 'decide') {
        const {data: card, error} = await supabase.from('cards').select('*').eq('item_id', a.item_id).single();
        if (error) throw error;
        await decide(card.id, a.decision);
        if (a.decision === '진행') await ensureCardSession(card, userId);
        setState(a.decision === '진행' ? '진행으로 정했어요. 세션 목록에 생겼어요.' : `${a.decision}로 정했어요`);
      }
      react('happy');
    } catch (e) {
      setState(`하지 못했어요: ${e.message}`);
      react('sad');
    }
  };
  const done = state && state !== '하는 중' && !state.startsWith('하지 못') && !state.includes('찾는 중');
  return (
    <HStack gap={2} vAlign="center" wrap="wrap">
      <Button size="sm" variant="primary" label={label} isDisabled={Boolean(done) || state === '하는 중'} clickAction={run} />
      {state ? <Text color="secondary">{state}</Text> : null}
    </HStack>
  );
}

function AgentReply({msg, userId, onSaved}) {
  const found = msg.items ?? [];
  const items = found.some((p) => p.verdict) ? found.filter((p) => p.verdict) : found; // 판정했으면 판정한 것만
  return (
    <Card variant="muted">
      <VStack gap={2}>
        {msg.steps?.length ? <Text color="secondary">{msg.steps.join(' · ')}</Text> : null}
        <Lines text={msg.text} />
        {items.slice(0, 10).map((p) => (
          <HStack key={p.id} gap={1} vAlign="center" wrap="wrap">
            {p.verdict ? <Badge variant={VERDICT[p.verdict] ?? 'neutral'} label={p.verdict} /> : null}
            <Text>
              {p.title} — {p.deadline_text || '마감 표기 없음'}
            </Text>
          </HStack>
        ))}
        {items.length > 10 ? <Text color="secondary">외 {items.length - 10}건</Text> : null}
        {msg.filed?.length ? <Text color="secondary">정리했어요: {msg.filed.join(', ')}</Text> : null}
        {(msg.actions ?? []).map((a, i) => (
          <AgentAction key={i} action={a} items={found} userId={userId} onSaved={onSaved} />
        ))}
      </VStack>
    </Card>
  );
}

// 캐릭터는 화면 위 가운데 하나만 — 답마다 붙이지 않고, 표정으로 대화 상태를 알려 준다(App의 onMood)
const verdictsOf = (msg) => [...(msg.items ?? []), ...(msg.analyzed ? [msg.analyzed] : [])];

/** 메신저처럼 '오늘 오후 12:36' — 시간이 30분 넘게 벌어지면 가운데에 한 줄. */
const GAP = 30 * 60 * 1000;
function when(iso) {
  const d = new Date(iso);
  const now = new Date();
  const time = d.toLocaleTimeString('ko-KR', {hour: 'numeric', minute: '2-digit'});
  const yesterday = new Date(now.getTime() - 864e5);
  const day =
    d.toDateString() === now.toDateString() ? '오늘' : d.toDateString() === yesterday.toDateString() ? '어제' : d.toLocaleDateString('ko-KR', {month: 'long', day: 'numeric'});
  return `${day} ${time}`;
}

function Thread({messages, userId, onSend}) {
  // 판정 안 한 채 찾아 둔 공고가 대화에 있으면, 프로필을 저장하자마자 판정을 이어간다(메인 대화만)
  // 공고 id는 링크로 만든 코드라 같은 공고면 같다 — 뒤에서 한 번이라도 판정된 id는 다시 판정하지 않는다
  const judged = new Set(messages.flatMap((m) => (m.data?.items ?? []).filter((p) => p.verdict).map((p) => p.id)));
  const unjudged = onSend && messages.some((m) => m.data?.items?.some((p) => !p.verdict && !judged.has(p.id)));
  const onSaved = unjudged ? () => onSend('저장했어. 아까 찾은 공고 판정해 줘') : null;
  return messages.map((m, i) => {
    const prev = messages[i - 1];
    const stamp = m.created_at && (!prev?.created_at || new Date(m.created_at) - new Date(prev.created_at) > GAP);
    const bubble =
      m.role === 'user' ? (
        <HStack hAlign="end">
          <Card>
            <Text>{m.content}</Text>
          </Card>
        </HStack>
      ) : m.data?.intent === 'agent' ? (
        <AgentReply msg={{...m.data, text: m.content}} userId={userId} onSaved={onSaved} />
      ) : (
        <Reply msg={{...(m.data ?? {}), text: m.content}} userId={userId} />
      );
    return (
      <Fragment key={m.id}>
        {stamp ? (
          <HStack hAlign="center">
            <Text size="sm" color="secondary">
              {when(m.created_at)}
            </Text>
          </HStack>
        ) : null}
        {bubble}
      </Fragment>
    );
  });
}

function Composer({placeholder, busy, onSend}) {
  const [text, setText] = useState('');
  const send = () => {
    const t = text.trim();
    if (!t || busy) return;
    setText('');
    onSend(t);
  };
  return (
    <HStack gap={2} vAlign="end">
      <StackItem size="fill">
        <TextInput label="피니드에게 요청" isLabelHidden value={text} onChange={setText} onEnter={send} placeholder={placeholder} />
      </StackItem>
      <IconButton variant="primary" label={busy ? '생각 중' : '보내기'} icon={<SendIcon />} isLoading={busy} clickAction={send} />
    </HStack>
  );
}

function MainChat({session, userId, messages, reload, onMood}) {
  const [busy, setBusy] = useState(false);
  const end = useRef(null);
  // 빨리 오는 답(인사 등)에는 위 캐릭터의 '생각 중'만 — 5초 넘게 걸릴 때만 안내 문구를 띄운다
  const [slow, setSlow] = useState(false);
  const [filed, setFiled] = useState(null); // 컨텍스트가 차서 방금 정리한 파일 이름들
  useEffect(() => {
    if (!busy) return setSlow(false);
    const t = setTimeout(() => setSlow(true), 5000);
    return () => clearTimeout(t);
  }, [busy]);
  // 메신저처럼 가장 최근 대화가 보이게 — 새 말이 오거나 생각을 시작하면 아래로
  useEffect(() => {
    end.current?.scrollIntoView({block: 'end'}); // 반환값(일부 브라우저는 Promise)을 돌려주지 않게 중괄호로
  }, [messages.length, busy]);
  const onSend = async (t) => {
    setBusy(true);
    onMood?.(Math.random() < 0.5 ? 'think' : 'work'); // 답을 만드는 동안은 고민·작업 중 하나를 그때그때 고른다
    let mood = 'idle';
    try {
      await addMessage(session.id, userId, 'user', t);
      await reload();
      let reply = null;
      try {
        reply = await agentAnswer(t, messages); // Claude가 대화를 보고 도구를 골라 답한다
      } catch {
        reply = null; // 에이전트가 안 되면 규칙 대화로
      }
      try {
        reply ??= await answer(t, userId);
      } catch (e) {
        reply = {category: 'none', intent: 'other', source: 'rules', text: `처리하지 못했어요: ${e.message}`};
      }
      const {text, ...data} = reply;
      mood = moodFor(verdictsOf(data)); // 판정 가능이 있으면 칭찬해 달라는 얼굴
      await addMessage(session.id, userId, 'assistant', text, data);
      await reload();
    } finally {
      setBusy(false);
      onMood?.(mood);
    }
    // 컨텍스트가 차면(정리 안 된 메시지 CONTEXT_LIMIT개) 뒤에서 조용히 보관함 문서로 정리한다 — 답을 기다리게 하지 않는다
    if (messages.filter((m) => m.id > organizedId()).length + 2 >= CONTEXT_LIMIT) {
      organizeChat(userId, {force: true})
        .then((r) => r?.changed?.length && setFiled(r.changed))
        .catch(() => {}); // 실패하면 다음 기회(9시 정리·다음 메시지)에 다시
    }
  };
  return (
    <VStack gap={3}>
      {!messages.length ? <Text color="secondary">{HELP}</Text> : null}
      <Thread messages={messages} userId={userId} onSend={onSend} />
      {slow ? <Text color="secondary">조금 오래 걸리고 있어요. 웹에서 찾으면 1분쯤 걸려요.</Text> : null}
      {filed ? (
        <HStack hAlign="center">
          <Text size="sm" color="secondary">
            대화가 길어져서 보관함에 정리했어요 · {filed.join(', ')}
          </Text>
        </HStack>
      ) : null}
      <Composer placeholder="메시지 보내기" busy={busy} onSend={onSend} />
      <span ref={end} aria-hidden="true" />
    </VStack>
  );
}

/** 도우미에 그때만 보내는 나의 제약·기준: 바쁜 기간·사실(기기의 내 정보), 나.md, 이 카드 분야의 기준. 서버는 저장하지 않는다. */
async function assistContext(card) {
  const p = loadProfile() ?? {};
  const notes = liveFiles(loadFiles()).find((f) => f.name === MAIN)?.text ?? '';
  const criteria = (await myCategories().catch(() => [])).find((c) => c.key === card.category)?.about ?? '';
  return {busy: p.busy ?? [], facts: p.facts ?? [], notes, criteria};
}

function CardSession({session, userId, messages, reload}) {
  const [card, setCard] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    loadCard(session.card_id).then(setCard, (e) => setError(e.message));
  }, [session.card_id]);

  const run = async (kind, userText) => {
    setBusy(true);
    setError('');
    try {
      const history = messages.slice(-HISTORY).map((m) => ({role: m.role, content: m.content}));
      await addMessage(session.id, userId, 'user', userText);
      await reload();
      const r = await assist(card, kind, userText, history, await assistContext(card));
      await addMessage(session.id, userId, 'assistant', r.text, {source: r.source, kind});
      await reload();
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  };

  const done = session.status === '완료';
  if (!card) return error ? <Text>{error}</Text> : <Loading />;
  return (
    <VStack gap={3}>
      <Card>
        <VStack gap={1}>
          <HStack gap={1} wrap="wrap">
            <Badge variant={CATEGORY_TONE[card.category] ?? 'neutral'} label={CATEGORY[card.category] ?? card.category} />
            {card.verdict ? <Badge variant={VERDICT[card.verdict] ?? 'neutral'} label={card.verdict} /> : null}
            <Badge variant={done ? 'success' : 'info'} label={session.status} />
          </HStack>
          <Text weight="semibold">{card.title}</Text>
          <Text color="secondary">{card.deadline_text || '마감 표기 없음'}</Text>
          <HStack gap={2} wrap="wrap">
            <Button size="sm" label="체크리스트" isDisabled={busy} clickAction={() => run('checklist', '체크리스트 만들어 줘')} />
            <Button size="sm" label={IDEAS_LABEL[card.category] ?? '제안 받기'} isDisabled={busy} clickAction={() => run('ideas', `${IDEAS_LABEL[card.category] ?? '제안'} 줘`)} />
            <Button size="sm" variant="ghost" label={done ? '다시 열기' : '완료'} clickAction={async () => { await setSessionStatus(session.id, done ? '진행중' : '완료'); await reload(); }} />
            {card.url ? <Button size="sm" variant="ghost" label="원문" href={card.url} target="_blank" /> : null}
          </HStack>
        </VStack>
      </Card>
      {error ? <Text>{error}</Text> : null}
      <Thread messages={messages} userId={userId} />
      <Composer placeholder="이 항목에 대해 물어보세요" busy={busy} onSend={(t) => run('chat', t)} />
    </VStack>
  );
}


/**
 * 대화 화면. 세션 목록은 실제 메신저 앱처럼 왼쪽 메뉴(App)에 있다:
 * onSessions로 목록·지금 세션을 알려 주고, pick으로 고른 세션을 연다.
 */
export default function Chat({userId, onMood, pick, onSessions}) {
  const [sessions, setSessions] = useState([]);
  const [mainId, setMainId] = useState(null);
  const [current, setCurrent] = useState(null);
  const [messages, setMessages] = useState([]);
  const [error, setError] = useState('');

  const refreshSessions = useCallback(async () => {
    const list = await listSessions();
    setSessions(list);
    setCurrent((cur) => (cur ? list.find((s) => s.id === cur.id) ?? cur : cur));
  }, []);

  const reload = useCallback(async () => {
    if (!current) return;
    setMessages(await loadMessages(current.id));
    await refreshSessions();
  }, [current, refreshSessions]);

  useEffect(() => {
    (async () => {
      try {
        const main = await mainSession(userId);
        setMainId(main.id);
        setCurrent(main);
        await refreshSessions();
      } catch (e) {
        setError(e.message);
      }
    })();
  }, [userId, refreshSessions]);

  useEffect(() => {
    if (!current) return undefined;
    loadMessages(current.id).then(setMessages, (e) => setError(e.message));
    // 다른 기기에서 보낸 메시지·새 세션도 바로 보이게
    const ch = supabase
      .channel(`chat-${current.id}`)
      .on('postgres_changes', {event: 'INSERT', schema: 'public', table: 'messages', filter: `session_id=eq.${current.id}`}, () =>
        loadMessages(current.id).then(setMessages),
      )
      .on('postgres_changes', {event: '*', schema: 'public', table: 'sessions'}, refreshSessions)
      .subscribe();
    return () => supabase.removeChannel(ch);
  }, [current?.id, refreshSessions]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    const s = pick && sessions.find((x) => x.id === pick);
    if (s) setCurrent(s);
  }, [pick, sessions]);

  useEffect(() => {
    onSessions?.(sessions.filter((s) => s.category !== 'main' || s.id === mainId), current?.id ?? null);
  }, [sessions, mainId, current?.id]); // eslint-disable-line react-hooks/exhaustive-deps

  if (error) return <Text>{error}</Text>;
  if (!current) return <Loading />;
  return (
    <VStack gap={3}>
      {current.card_id ? <Heading level={2}>{current.title}</Heading> : null}
      {current.card_id ? (
        <CardSession key={current.id} session={current} userId={userId} messages={messages} reload={reload} />
      ) : (
        <MainChat session={current} userId={userId} messages={messages} reload={reload} onMood={onMood} />
      )}
    </VStack>
  );
}
