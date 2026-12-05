// 피니드 화면: 로그인 → 오른쪽 위 메뉴로 대화 / 데스크(항목별 폴더) / 내 정보 / 계정을 오간다.
import {useCallback, useEffect, useState} from 'react';
import {Badge} from '@astryxdesign/core/Badge';
import {Banner} from '@astryxdesign/core/Banner';
import {Button} from '@astryxdesign/core/Button';
import {Card} from '@astryxdesign/core/Card';
import {Collapsible} from '@astryxdesign/core/Collapsible';
import {Drawer} from '@astryxdesign/core/Drawer';
import {EmptyState} from '@astryxdesign/core/EmptyState';
import {Heading} from '@astryxdesign/core/Heading';
import {HStack} from '@astryxdesign/core/HStack';
import {Icon} from '@astryxdesign/core/Icon';
import {IconButton} from '@astryxdesign/core/IconButton';
import {Layout, LayoutContent, LayoutFooter, LayoutHeader} from '@astryxdesign/core/Layout';
import {List, ListItem} from '@astryxdesign/core/List';
import {StackItem} from '@astryxdesign/core/Stack';
import {Tab, TabList} from '@astryxdesign/core/TabList';
import {ProgressBar} from '@astryxdesign/core/ProgressBar';
import {SideNav, SideNavItem, SideNavSection} from '@astryxdesign/core/SideNav';
import {StatusDot} from '@astryxdesign/core/StatusDot';
import {Text} from '@astryxdesign/core/Text';
import {TextArea} from '@astryxdesign/core/TextArea';
import {TextInput} from '@astryxdesign/core/TextInput';
import {VStack} from '@astryxdesign/core/VStack';
import Chat, {Loading, morningReport} from './Chat.jsx';
import Guide, {guideDue} from './Guide.jsx';
import {FILE_MAX, MAIN, exportText, liveFiles, loadFiles, writeFiles} from './files.js';
import {MOODS, RoamingSlime, Slime, josa, spritesReady, loadMascot, react, saveMascot} from './Slime.jsx';
import {BoxIcon, ChatIcon, CompassIcon, KakaoIcon, MeIcon} from './icons.jsx';
import {items, loadProfile, mergeProfile, removeItem, saveProfile, summary} from './profile.js';
import {AS_OF, CATALOG, addInterest, criteriaMissing, criteriaRows, decide, downloadIcs, extractProfile, issueMcpToken, judgeCatalog, judgePending, organizeChat, refineCriteria, refreshInterests, resetMyData, revokeMcpTokens, setCriteria} from './radar.js';
import {ensureCardSession} from './sessions.js';
import {MIN_PASSPHRASE, autoSync, forgetSyncKey, lastSync, syncNow, syncReady} from './sync.js';
import {finishKakaoLogin, signInWithKakao, startWithoutLogin, supabase} from './supabase.js';

const CATEGORY = {job: '지원서', contest: '공모전', tech: '기술'};
const VERDICT = {'가능': 'success', '확인 필요': 'warning', '불가': 'error'};
// 엔드포인트 답과 같은 묶음·기호(서버 rules.score). 예전 카드(chance 없음)는 판정 글자로.
const CHANCE = {'높음': ['◎', 'success'], '보통': ['○', 'warning'], '낮음': ['△', 'neutral'], '안 돼요': ['✕', 'error']};
const chanceLabel = (c) => (c.chance ? `${CHANCE[c.chance][0]} ${c.chance}${c.score != null ? ` ${c.score}점` : ''}` : c.verdict ?? '판정 대기');
const chanceTone = (c) => (c.chance ? CHANCE[c.chance][1] : VERDICT[c.verdict] ?? 'neutral');
/** 판정 기준일(as_of)에서 마감까지 남은 날. 마감은 한국 시각 날짜로 센다. */
function dDay(c) {
  if (!c.deadline || !c.as_of) return '';
  const kst = new Date(new Date(c.deadline).getTime() + 9 * 3600e3).toISOString().slice(0, 10);
  const n = Math.round((Date.parse(kst) - Date.parse(c.as_of)) / 86400e3);
  return n === 0 ? 'D-day' : n > 0 ? `D-${n}` : '마감 지남';
}
// 종류 색: 판정 색(초록·주황·빨강)과 겹치지 않는 파랑 계열만 쓴다.
const CATEGORY_TONE = {job: 'blue', contest: 'cyan', tech: 'teal'};
const DECISIONS = [['진행', 'primary'], ['나중에', 'secondary'], ['빼기', 'ghost']];
const OLD = '~old'; // 데스크 '지난 분야' 탭 키(관심 분야 키와 겹치지 않게)
const MOOD_LABEL = {idle: '', think: '생각 중', work: '작업 중', ok: '확인', happy: '완료'};
// 반응은 잠깐만 보여 주고 기본으로 돌아온다. 작업 중은 끝 신호가 안 와도 90초 뒤엔 풀린다.
const MOOD_HOLD = {ok: 1200, happy: 3000, work: 90000};

/** 시작 화면(실제 앱처럼): 피니와 이름을 보여 주는 동안 로그인 확인·피니 그림 받기를 끝낸다. 너무 빨리 깜빡이지 않게 최소 0.8초. */
function Splash({onReady}) {
  useEffect(() => {
    let alive = true;
    Promise.all([spritesReady, new Promise((r) => setTimeout(r, 800))]).then(() => alive && onReady());
    return () => {
      alive = false;
    };
  }, []); // eslint-disable-line react-hooks/exhaustive-deps -- 처음 한 번
  return (
    <Layout padding={6} contentWidth={420}>
      {/* role=status: 화면 낭독기에 '불러오는 중'을 알린다 */}
      <LayoutContent role="status" label="피니드 불러오는 중">
        <VStack gap={4} hAlign="center" vAlign="center" minHeight="100%">
          <Slime size={128} mood="idle" live label="피니드 캐릭터" />
          <Text type="display-2" as="h1" weight="semibold">
            피니드
          </Text>
          <Text type="supporting" color="secondary">
            불러오는 중
          </Text>
        </VStack>
      </LayoutContent>
    </Layout>
  );
}

function Login() {
  const [error, setError] = useState('');
  useEffect(() => {
    finishKakaoLogin().catch((e) => setError(e.message));
  }, []);
  // 앱 첫 화면처럼: 가운데에 살아 있는 피니(전신) → 이름·한 줄 → 하는 일 세 줄, 시작 버튼은 아래에 붙인다
  return (
    <Layout
      padding={6}
      contentWidth={420}
      footer={
        <LayoutFooter padding={4}>
          <VStack gap={2} hAlign="stretch">
            {/* 카카오 로그인 디자인 가이드: 노란 바탕·검은 글씨·말풍선 기호 */}
            <span className="kakao">
              <Button size="lg" width="100%" icon={<KakaoIcon />} label="카카오로 시작하기" clickAction={signInWithKakao} />
            </span>
            <Button size="lg" width="100%" variant="ghost" label="로그인 없이 시작하기" clickAction={() => startWithoutLogin().catch((e) => setError(e.message))} />
            <Text type="supporting" color="secondary" justify="center">
              이메일·프로필은 받지 않아요. 판정용 정보는 이 기기에만 저장돼요.
            </Text>
          </VStack>
        </LayoutFooter>
      }
    >
      <LayoutContent>
        <VStack gap={6} hAlign="center" vAlign="center" minHeight="100%">
          <Slime size={128} mood="idle" live label={`피니드 캐릭터 ${loadMascot().name}`} />
          <VStack gap={2} hAlign="center">
            <Text type="display-2" as="h1" weight="semibold">
              피니드
            </Text>
            <Text type="large" color="secondary" justify="center" textWrap="balance">
              모래알처럼 많은 정보 속에서
              <br />
              필요한 것만 찾아 주는 나만의 에이전트
            </Text>
          </VStack>
          <List density="compact" edge="flush">
            {[
              ['search', '관심 있는 걸 말하면 매일 알아서 찾아요'],
              ['check', '내 조건과 일정으로 지원 가능한지 알려 줘요'],
              ['calendar', '하기로 한 일은 마감까지 챙겨요'],
            ].map(([icon, text]) => (
              <ListItem key={icon} startContent={<Icon icon={icon} />} label={<Text>{text}</Text>} />
            ))}
          </List>
          {error ? <Banner status="error" title="로그인하지 못했습니다" description={error} /> : null}
        </VStack>
      </LayoutContent>
    </Layout>
  );
}

/** 피니드가 아는 나: 대화에서 알게 된 것만 항목별로. 폼 대신 지우기 + 말로 고치기. 이 기기에만 저장한다. */
function KnownMe({profile, onSave, version}) {
  const [say, setSay] = useState('');
  const [state, setState] = useState('');
  const [store, setStore] = useState(loadFiles);
  useEffect(() => {
    setStore(loadFiles()); // 동기화로 바뀌면 다시 읽는다
  }, [version]);
  const main = liveFiles(store).find((f) => f.name === MAIN);
  const lines = (main?.text ?? '').split('\n').filter((l) => l.trim().startsWith('-'));
  const rows = items(profile);

  const tell = async () => {
    setState('알아듣는 중');
    react('think');
    try {
      const {changes} = await extractProfile(say);
      if (!Object.keys(changes).length) {
        setState("알아들은 게 없어요. '이제 직장인이야', '부산에 살아'처럼 적어 주세요.");
        return react('sad');
      }
      onSave(mergeProfile(profile, changes));
      setSay('');
      setState(`저장했어요: ${summary(changes)}`);
      react('ok');
    } catch (e) {
      setState(e.message);
      react('sad');
    }
  };
  const dropLine = (line) => {
    writeFiles([{name: MAIN, about: main.about, text: main.text.split('\n').filter((l) => l !== line).join('\n'), mode: 'replace'}]);
    setStore(loadFiles());
    react('ok');
  };

  return (
    <Card>
      <VStack gap={3}>
        <Heading level={2}>피니드가 아는 나</Heading>
        <Text color="secondary">대화에서 알게 된 것만 있어요. 공고 조건을 판정할 때 쓰고, 이 기기에만 저장돼요. 틀린 건 지우고, 바뀐 건 말로 알려 주세요.</Text>
        {rows.length ? (
          <List hasDividers density="compact" edge="flush">
            {rows.map((x) => (
              <ListItem
                key={x.key}
                label={x.text}
                description={x.label}
                endContent={
                  <IconButton variant="ghost" size="sm" label={`${x.label} 지우기`} icon={<Icon icon="close" />} onClick={() => onSave(removeItem(profile, x.key))} />
                }
              />
            ))}
          </List>
        ) : (
          <Text color="secondary">아직 아는 게 없어요. 대화에서 하는 일(학생·직장인 등)·나이·사는 곳을 말하거나 아래에 적어 주세요.</Text>
        )}
        <HStack gap={2} vAlign="end">
          <StackItem size="fill">
            <TextInput label="말로 고치기" value={say} onChange={setSay} placeholder="예: 이제 직장인이야, 부산에 살아" />
          </StackItem>
          <Button variant="primary" label="알려 주기" isDisabled={!say.trim() || state === '알아듣는 중'} clickAction={tell} />
        </HStack>
        {state ? <Text color="secondary">{state}</Text> : null}
        {lines.length ? (
          <List hasDividers density="compact" edge="flush" header={<Text weight="semibold">대화에서 기억한 것 ({MAIN})</Text>}>
            {lines.map((l) => (
              <ListItem
                key={l}
                label={<Text>{l.replace(/^\s*-\s*/, '')}</Text>}
                endContent={<IconButton variant="ghost" size="sm" label="이 줄 지우기" icon={<Icon icon="close" />} onClick={() => dropLine(l)} />}
              />
            ))}
          </List>
        ) : null}
      </VStack>
    </Card>
  );
}

/** 관심 분야 기준: 이름만으론 무엇을 찾을지 몰라서(영화 = 영화제 자원봉사? 시나리오 공모전?) 무엇·왜·조건·빼기를 정한다. 말로 정한다. */
function Criteria({cat}) {
  const [say, setSay] = useState('');
  const [state, setState] = useState('');
  const rows = criteriaRows(cat.about);
  const missing = criteriaMissing(cat.about);
  const tell = async () => {
    setState('알아듣는 중');
    react('think');
    try {
      const r = await refineCriteria(cat.label, cat.about ?? '', say);
      await setCriteria(cat.key, r.about); // 데스크 탭 목록은 실시간으로 다시 읽힌다
      setSay('');
      setState(r.missing.length ? `저장했어요. ${r.missing.join('·')}도 알려 주면 더 맞게 찾아요.` : '저장했어요. 다음 찾기부터 이 기준으로 찾아요.');
      react('ok');
    } catch (e) {
      setState(e.message);
      react('sad');
    }
  };
  return (
    <Card variant="muted">
      <VStack gap={2}>
        <Text weight="semibold">{cat.label}, 이렇게 찾아요</Text>
        {rows.length ? (
          <List hasDividers density="compact" edge="flush">
            {rows.map(([k, v]) => (
              <ListItem key={k} label={v} description={k} />
            ))}
          </List>
        ) : null}
        {missing.length ? (
          <Text color="secondary">
            {missing.join('·')}을(를) 아직 몰라요. 예: &quot;영화제 자원봉사, 경력 쌓으려고&quot;처럼 적거나 대화에서 말해 주세요.
          </Text>
        ) : null}
        <HStack gap={2} vAlign="end">
          <StackItem size="fill">
            <TextInput label="기준 말로 정하기" value={say} onChange={setSay} placeholder="예: 서울에서 주말에만, 유료는 빼 줘" />
          </StackItem>
          <Button variant="primary" label="알려 주기" isDisabled={!say.trim() || state === '알아듣는 중'} clickAction={tell} />
        </HStack>
        {state ? <Text color="secondary">{state}</Text> : null}
      </VStack>
    </Card>
  );
}

function CardItem({card, onDecide, labelOf}) {
  const conflicts = card.conflicts ?? [];
  const unsure = (card.reasons ?? []).filter((r) => r.ok === null).map((r) => r.text.replace(/^직접 확인: /, ''));
  // 한 줄 이유: 안 되면 막힌 이유, 아니면 원문에서 확인할 것 — 근거를 펼치지 않아도 보이게
  const why = card.blocked ? `안 되는 이유 · ${card.blocked}` : unsure.length ? `확인할 것 · ${unsure[0]}${unsure.length > 1 ? ` 외 ${unsure.length - 1}개` : ''}` : '';
  return (
    <Card>
      <VStack gap={2}>
        <Text weight="semibold" size="lg">{card.title}</Text>
        <HStack gap={2} vAlign="center" wrap="wrap">
          <Badge variant={chanceTone(card)} label={chanceLabel(card)} />
          <Badge variant={CATEGORY_TONE[card.category] ?? 'neutral'} label={labelOf(card.category)} />
          {card.decision ? <Badge variant="info" label={card.decision} /> : null}
        </HStack>
        <Text color="secondary">{[dDay(card), `마감 ${card.deadline_text || '표기 없음'}`].filter(Boolean).join(' · ')}</Text>
        {why ? <Text>{why}</Text> : null}
        {conflicts.length ? (
          // 일정 주의: 노란 상자 대신 차분한 줄 + 경고 점(모래색 강조와 경쟁하지 않게)
          <VStack gap={1}>
            {conflicts.map((c) => (
              <HStack key={c.kind} gap={2} vAlign="center">
                <StatusDot variant="warning" label="일정 주의" />
                <Text color="secondary">일정 주의 · {c.text.replace(`${card.title}: `, '')}</Text>
              </HStack>
            ))}
          </VStack>
        ) : null}
        <Collapsible trigger={<Text color="secondary">판정 근거 {card.reasons?.length ?? 0}개</Text>} defaultIsOpen={false}>
          <VStack gap={1}>
            {(card.reasons ?? []).map((r, i) => (
              <Text key={i}>
                {r.ok === true ? '통과' : r.ok === false ? '탈락' : '확인'} · {r.text}
              </Text>
            ))}
          </VStack>
        </Collapsible>
        <HStack gap={2} wrap="wrap">
          {card.decision ? (
            <Button size="sm" variant="ghost" label="되돌리기" clickAction={() => onDecide(card, null)} />
          ) : (
            DECISIONS.map(([d, v]) => <Button key={d} size="sm" variant={v} label={d} clickAction={() => onDecide(card, d)} />)
          )}
          {card.url ? <Button size="sm" variant="ghost" label="원문" href={card.url} target="_blank" /> : null}
        </HStack>
      </VStack>
    </Card>
  );
}

/** 내 카드. 다른 기기에서 바뀐 것도 바로 반영한다. */
function useCards(enabled) {
  const [cards, setCards] = useState(null);
  const [error, setError] = useState('');
  const load = useCallback(async () => {
    const {data, error: e} = await supabase.from('cards').select('*').order('deadline', {nullsFirst: false}).order('item_id');
    if (e) setError(`카드를 불러오지 못했습니다: ${e.message}`);
    else setCards(data);
  }, []);
  useEffect(() => {
    if (!enabled) return undefined;
    load();
    const ch = supabase.channel('cards').on('postgres_changes', {event: '*', schema: 'public', table: 'cards'}, load).subscribe();
    return () => supabase.removeChannel(ch);
  }, [enabled, load]);
  return {cards, error, load};
}

/** 대화에서 추가한 내 카테고리(예: 교환학생). 데스크 폴더가 된다. */
function useCategories(enabled) {
  const [list, setList] = useState([]);
  useEffect(() => {
    if (!enabled) return undefined;
    const load = () =>
      supabase.from('categories').select('key, label, about').order('created_at').then(({data}) => setList(data ?? []));
    load();
    const ch = supabase.channel('categories').on('postgres_changes', {event: '*', schema: 'public', table: 'categories'}, load).subscribe();
    window.addEventListener('find:categories', load); // 실시간 알림이 안 와도 대화에서 바꾸면 바로 반영
    return () => {
      supabase.removeChannel(ch);
      window.removeEventListener('find:categories', load);
    };
  }, [enabled]);
  return list;
}

function Desk({userId, profile, cards, error, reload, folder, folderLabel, folders, count, inFolder, cat, onFolder, labelOf, goProfile, auto}) {
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState(null); // {status, title}

  const judge = async () => {
    setBusy(true);
    react('work');
    try {
      // 내 관심 분야만: 모아 두는 분야(공모전·지원서·기술)는 모아 둔 공고에서, 나머지는 웹에서 찾는다
      const n = await judgeCatalog(profile, userId, folders.map(([k]) => k));
      const web = await refreshInterests(profile, userId, {force: true});
      const pending = await judgePending(profile, userId); // 서버가 찾아 둔 판정 대기 카드까지
      setNote({status: 'success', title: `내 관심 분야에서 ${n + (web?.total ?? 0) + pending}건을 판정해 넣었어요 (기준일 ${AS_OF})`});
      await reload();
      react('happy');
    } catch (e) {
      setNote({status: 'error', title: e.message});
      react('sad');
    } finally {
      setBusy(false);
    }
  };

  const onDecide = async (card, d) => {
    try {
      await decide(card.id, d);
      if (d === '진행') await ensureCardSession(card, userId); // 대화 화면에 이 항목의 세션이 생긴다
      await reload();
      react(d === '진행' ? 'happy' : 'ok');
    } catch (e) {
      setNote({status: 'error', title: e.message});
      react('sad');
    }
  };

  const mine = (cards ?? []).filter((c) => inFolder(c, folder));
  const open = mine.filter((c) => !c.decision);
  const done = mine.filter((c) => c.decision);
  return (
    <VStack gap={4}>
      {/* 데스크 탭 = 내 관심 분야(최대 5개, 1개로 시작해도 충분) + 전체. 많으면 가로로 밀린다 */}
      <TabList value={folder} onChange={onFolder} size="sm">
        {folders.map(([k, label]) => (
          <Tab key={k} value={k} label={label} endContent={<Text size="sm" color="secondary" hasTabularNumbers>{count(k)}</Text>} />
        ))}
      </TabList>
      {!folders.some(([k]) => k !== 'all' && k !== OLD) ? (
        <Card variant="muted">
          <VStack gap={2}>
            <Text weight="semibold">관심 분야를 하나 정해 주세요</Text>
            <Text color="secondary">하나만 정해도 충분해요. 정하면 데스크에 탭이 생기고 그 분야를 챙겨요. 교환학생·장학금처럼 다른 분야는 대화로 말해 주세요.</Text>
            <HStack gap={2} wrap="wrap">
              {Object.values(CATALOG).map((c) => (
                <Button
                  key={c.label}
                  size="sm"
                  label={c.label}
                  clickAction={async () => {
                    try {
                      const r = await addInterest(userId, c.label);
                      onFolder(r.key);
                      react('happy');
                    } catch (e) {
                      setNote({status: 'error', title: e.message});
                      react('sad');
                    }
                  }}
                />
              ))}
            </HStack>
          </VStack>
        </Card>
      ) : null}
      {folder === OLD ? <Text color="secondary">지운 관심 분야에 남아 있던 카드예요. 진행하기로 한 건 여기서 계속 챙길 수 있어요.</Text> : null}
      {cat && !CATALOG[cat.key] ? <Criteria key={cat.key} cat={cat} /> : null}
      {folder !== 'all' && folder !== OLD ? (
        <HStack hAlign="between" vAlign="center" gap={2} wrap="wrap">
          <Text color="secondary">{CATALOG[folder] ? '피니드가 모아 둔 공고에서 찾아요.' : '대화로 만든 관심 분야예요. 하루 한 번 알아서 새로 찾아요.'}</Text>
          <Button
            size="sm"
            variant="ghost"
            label="관심 분야 지우기"
            clickAction={async () => {
              if (!window.confirm(`'${folderLabel}' 관심 분야를 지울까요? 더는 알아서 찾지 않아요. 이미 넣은 카드는 '지난 분야'에 남아요.`)) return;
              const {error: e} = await supabase.from('categories').delete().eq('key', folder);
              if (e) return setNote({status: 'error', title: e.message});
              onFolder('all');
              react('ok');
            }}
          />
        </HStack>
      ) : null}
      {profile ? (
        <Card variant="muted">
          <VStack gap={2}>
            <Text weight="semibold">이 정보로 판정할게요</Text>
            <Text>{summary(profile)}</Text>
            <HStack gap={2} wrap="wrap">
              <Button variant="primary" label={busy ? '판정 중' : '판정하기'} isLoading={busy} clickAction={judge} />
              <Button variant="ghost" label="내 정보 수정" clickAction={goProfile} />
            </HStack>
          </VStack>
        </Card>
      ) : (
        <Card variant="muted">
          <VStack gap={2}>
            <Text weight="semibold">판정하려면 내 정보가 필요해요</Text>
            <Text color="secondary">대화에서 하는 일(학생·직장인 등)·나이 같은 걸 말해 주면 알아서 기억해요. 이 기기에만 저장돼요.</Text>
            <HStack>
              <Button variant="primary" label="내 정보 보기" clickAction={goProfile} />
            </HStack>
          </VStack>
        </Card>
      )}
      {auto ? <Banner status={auto.status} title={auto.title} /> : null}
      {note ? <Banner status={note.status} title={note.title} /> : null}
      {error ? <Banner status="error" title={error} /> : null}
      {cards === null && !error ? <Loading shapes={[['100%', 160], ['100%', 160]]} /> : null}
      {cards && !mine.length ? (
        <EmptyState
          title={folder === 'all' ? '아직 카드가 없습니다' : `${folderLabel}에 넣은 카드가 아직 없어요`}
          description={folder === 'all' || CATALOG[folder] ? '[판정하기]를 누르면 내 관심 분야의 공고를 찾아 내 조건으로 판정해 여기에 쌓아요' : '피니드가 하루 한 번 내 정보에 맞춰 알아서 찾아요. 지금 찾으려면 [판정하기]를 누르세요'}
        />
      ) : null}
      {mine.length ? (
        <ProgressBar
          label="결정한 카드"
          value={done.length}
          max={mine.length}
          hasValueLabel
          formatValueLabel={(v, m) => `${v} / ${m}`}
        />
      ) : null}
      {open.length ? <Heading level={2}>결정 전 {open.length}</Heading> : null}
      {open.map((c) => <CardItem key={c.id} card={c} onDecide={onDecide} labelOf={labelOf} />)}
      {done.length ? (
        <HStack hAlign="between" vAlign="center" gap={2} wrap="wrap">
          <Heading level={2}>결정함 {done.length}</Heading>
          <Button
            size="sm"
            label="진행 마감 캘린더(.ics)"
            isDisabled={!done.some((c) => c.decision === '진행')}
            clickAction={() => downloadIcs(done.filter((c) => c.decision === '진행')).catch((e) => setNote({status: 'error', title: e.message}))}
          />
        </HStack>
      ) : null}
      {done.map((c) => <CardItem key={c.id} card={c} onDecide={onDecide} labelOf={labelOf} />)}
    </VStack>
  );
}

/** 내 정보: 판정용 프로필. 서버가 아니라 이 기기에만 저장한다. */
/** 폰·PC 동기화: 동기화 암호로 잠가서 서버에 둔다. 암호는 서버로 보내지 않는다. */
function SyncCard({userId, onSynced}) {
  const [ready, setReady] = useState(syncReady);
  const [pass, setPass] = useState('');
  const [state, setState] = useState('');
  const last = lastSync();
  const run = async () => {
    setState('동기화 중');
    react('work');
    try {
      const r = await syncNow(userId, pass);
      setPass('');
      setReady(true);
      setState(r.created ? '암호를 정하고 처음 올렸어요. 다른 기기에서 같은 암호로 동기화하세요.' : '동기화했어요.');
      onSynced();
      react('happy');
    } catch (e) {
      setState(e.message);
      react('sad');
    }
  };
  return (
    <Card>
      <VStack gap={2}>
        <Heading level={2}>폰·PC 동기화</Heading>
        <Text color="secondary">
          판정용 프로필과 나에 대한 문서를 동기화 암호로 잠가서 서버에 둬요. 암호는 서버로 보내지 않아서 서버도 내용을 읽을 수 없어요. 매일 9시 이후 처음 열 때 자동으로 맞춰요.
        </Text>
        {ready ? (
          <Text>{last ? `마지막 동기화: ${new Date(last).toLocaleString('ko-KR')}` : '아직 동기화하지 않았어요'}</Text>
        ) : (
          <TextInput
            type="password"
            label="동기화 암호"
            description={`처음이면 새로 정하고, 다른 기기에서 정했다면 같은 암호를 넣으세요. ${MIN_PASSPHRASE}자 이상. 잊으면 서버 사본은 복구할 수 없어요(각 기기의 원본은 그대로예요).`}
            value={pass}
            onChange={setPass}
          />
        )}
        <HStack gap={2} wrap="wrap" vAlign="center">
          <Button
            size="sm"
            variant="primary"
            label="지금 동기화"
            isDisabled={state === '동기화 중' || (!ready && pass.length < MIN_PASSPHRASE)}
            clickAction={run}
          />
          {ready ? (
            <Button
              size="sm"
              variant="ghost"
              label="이 기기에서 암호 지우기"
              clickAction={() => {
                forgetSyncKey();
                setReady(false);
                setState('이 기기에서 지웠어요. 다시 동기화하려면 암호를 넣으세요.');
              }}
            />
          ) : null}
        </HStack>
        {state ? <Text color="secondary">{state}</Text> : null}
      </VStack>
    </Card>
  );
}

/** 텍스트 파일 하나: 펼쳐서 보고 고치고 지운다. */
function FileItem({file, onChange}) {
  const [text, setText] = useState(file.text);
  const [about, setAbout] = useState(file.about);
  const dirty = text !== file.text || about !== file.about;
  return (
    <Collapsible trigger={<Text>{file.name} — {file.about || '설명 없음'} ({file.text.length}자)</Text>} defaultIsOpen={false}>
      <VStack gap={2}>
        <TextInput label="한 줄 설명" value={about} onChange={setAbout} />
        <TextArea label={file.name} isLabelHidden value={text} onChange={(v) => setText(v.slice(0, FILE_MAX))} description={`${text.length}/${FILE_MAX}자`} />
        <HStack gap={2}>
          <Button size="sm" variant="primary" label="저장" isDisabled={!dirty} clickAction={() => onChange([{name: file.name, about, text, mode: 'replace'}])} />
          <Button
            size="sm"
            variant="ghost"
            label="지우기"
            clickAction={() => window.confirm(`${file.name}을(를) 지울까요?`) && onChange([{name: file.name, delete: true}])}
          />
        </HStack>
      </VStack>
    </Collapsible>
  );
}

/** 피니드의 텍스트 파일: 대화를 요약해 주제별로 나눠 둔 메모. 이 기기에 있고, 동기화를 켜면 암호로 잠가 맞춘다. */
function FilesCard({userId, version}) {
  const [store, setStore] = useState(loadFiles);
  const [state, setState] = useState('');
  useEffect(() => {
    setStore(loadFiles()); // 동기화로 바뀌면 다시 읽는다
  }, [version]);
  const files = liveFiles(store);
  const change = (updates) => {
    writeFiles(updates);
    setStore(loadFiles());
    react('ok');
  };
  const organize = async () => {
    setState('정리하는 중이에요 (30초쯤)');
    react('work');
    try {
      const r = await organizeChat(userId, {force: true});
      setStore(loadFiles());
      setState(!r.count ? '새로 정리할 대화가 없어요.' : r.changed.length ? `${r.summary} (${r.changed.join(', ')})` : '대화를 읽었지만 새로 남길 게 없었어요.');
      react(r.changed?.length ? 'happy' : 'ok');
    } catch (e) {
      setState(`정리하지 못했어요: ${e.message}`);
      react('sad');
    }
  };
  const download = () => {
    const url = URL.createObjectURL(new Blob([exportText(store)], {type: 'text/markdown;charset=utf-8'}));
    Object.assign(document.createElement('a'), {href: url, download: 'find-기록.md'}).click();
    URL.revokeObjectURL(url);
  };
  return (
    <Card>
      <VStack gap={2}>
        <Heading level={2}>피니드가 기억하는 것</Heading>
        <Text color="secondary">
          대화를 요약해 주제별 텍스트 파일로 정리해 둬요. 매일 9시 이후 처음 열 때 지난 대화를 알아서 정리하고, 대화 중에도 새로 안 것을 덧붙여요. 피니드는 평소 목록과 나.md만 보고 필요할 때 파일을 꺼내 읽어요. 이
          기기에 저장돼요.
        </Text>
        <HStack gap={2} wrap="wrap">
          <Button size="sm" variant="primary" label="지금 대화 정리하기" isDisabled={state.startsWith('정리하는 중')} clickAction={organize} />
          <Button size="sm" variant="ghost" label="모두 내려받기(.md)" isDisabled={!files.length} clickAction={download} />
        </HStack>
        {state ? <Text color="secondary">{state}</Text> : null}
        {files.length ? files.map((f) => <FileItem key={`${f.name}:${f.at}`} file={f} onChange={change} />) : <Text color="secondary">아직 파일이 없어요.</Text>}
      </VStack>
    </Card>
  );
}

// 나 탭: 피니드가 아는 나가 먼저, 캐릭터·동기화·계정은 아래로.
function Me({profile, onSave, userId, onSynced, onMascot, reload, onGuide}) {
  const [version, setVersion] = useState(0);
  return (
    <VStack gap={3}>
      <KnownMe profile={profile} onSave={onSave} version={version} />
      <MascotCard key={`m${version}`} onChange={onMascot} />
      <SyncCard
        userId={userId}
        onSynced={() => {
          setVersion((v) => v + 1);
          onSynced();
        }}
      />
      <Account userId={userId} reload={reload} />
      <Button variant="ghost" label="사용법 다시 보기" clickAction={onGuide} />
    </VStack>
  );
}

/** 내 캐릭터: 이름을 정하고 움직임을 미리 본다. 피니드는 대화에서 이 이름으로 자기를 부른다. */
function MascotCard({onChange}) {
  const [m, setM] = useState(loadMascot);
  const [mood, setMood] = useState('idle');
  const pick = (next) => {
    const saved = saveMascot({...m, ...next});
    setM(saved);
    onChange(saved);
  };
  return (
    <Card>
      <VStack gap={3}>
        <Heading level={2}>내 캐릭터</Heading>
        <HStack gap={4} vAlign="center" wrap="wrap">
          <Slime size={112} mood={mood} live key={mood} label={`${m.name} 미리보기`} />
          <VStack gap={2}>
            <TextInput label="이름" value={m.name} onChange={(v) => setM({...m, name: v.slice(0, 8)})} description="피니드가 대화에서 이 이름으로 자기를 불러요" />
            <HStack gap={2}>
              <Button size="sm" variant="primary" label="이름 저장" clickAction={() => pick({name: m.name})} />
            </HStack>
          </VStack>
        </HStack>
        <Text weight="semibold">움직임 미리보기</Text>
        <HStack gap={2} wrap="wrap">
          {Object.entries(MOODS).map(([k, label]) => (
            <Button key={k} size="sm" variant={mood === k ? 'primary' : 'ghost'} label={label} clickAction={() => setMood(k)} />
          ))}
        </HStack>
      </VStack>
    </Card>
  );
}

/** 계정: 로그인, 외부 AI 연결, 데이터 초기화. */
function Account({userId, reload}) {
  const [note, setNote] = useState(null);
  const [anon, setAnon] = useState(false);
  useEffect(() => {
    supabase.auth.getUser().then(({data}) => setAnon(Boolean(data.user?.is_anonymous)));
  }, []);
  const fail = (e) => setNote({status: 'error', title: e.message});
  return (
    <VStack gap={4}>
      {note ? <Banner status={note.status} title={note.title} /> : null}
      <Card>
        <VStack gap={2}>
          <Heading level={2}>로그인</Heading>
          {anon ? (
            <>
              <Text>로그인 없이 이 기기에서 쓰는 중이에요. 카드와 대화는 이 기기 전용 계정에 저장돼요.</Text>
              <Text color="secondary">폰·PC에서 같이 쓰려면 카카오로 로그인하세요. 지금 기기의 카드는 옮겨지지 않아요.</Text>
              <HStack>
                <span className="kakao">
                  <Button icon={<KakaoIcon />} label="카카오로 로그인" clickAction={signInWithKakao} />
                </span>
              </HStack>
            </>
          ) : (
            <>
              <Text>카카오로 로그인했어요. 이메일·프로필은 받지 않았어요.</Text>
              <HStack>
                <Button variant="secondary" label="로그아웃" clickAction={() => supabase.auth.signOut()} />
              </HStack>
            </>
          )}
        </VStack>
      </Card>
      <Card>
        <VStack gap={2}>
          <Heading level={2}>외부 AI 연결</Heading>
          <Text color="secondary">Claude 같은 다른 AI가 피니드 MCP로 내 카드를 보고 결정하게 하려면 토큰을 발급해 그 AI의 설정에 넣으세요.</Text>
          <HStack gap={2} wrap="wrap">
            <Button
              label="연결 토큰 발급"
              clickAction={() =>
                issueMcpToken(userId).then(
                  (t) => setNote({status: 'info', title: `MCP 토큰(이번에만 보여요): ${t} — Claude 등의 피니드 MCP 설정에 token으로 넣으세요`}),
                  fail,
                )
              }
            />
            <Button
              variant="ghost"
              label="토큰 모두 폐기"
              clickAction={() => revokeMcpTokens(userId).then(() => setNote({status: 'success', title: '발급한 MCP 토큰을 모두 폐기했어요'}), fail)}
            />
          </HStack>
        </VStack>
      </Card>
      <Card>
        <VStack gap={2}>
          <Heading level={2}>데이터</Heading>
          <Text color="secondary">내 카드·세션·대화를 모두 지워요. 내 정보는 이 기기에 그대로 남아요.</Text>
          <HStack>
            <Button
              variant="destructive"
              label="데모 초기화"
              clickAction={async () => {
                if (!window.confirm('내 카드·세션·대화를 모두 지웁니다. 되돌릴 수 없어요. 계속할까요?')) return;
                try {
                  await resetMyData(userId);
                  await reload();
                  setNote({status: 'success', title: '초기화했어요. 데스크의 [판정하기]로 다시 시작할 수 있어요.'});
                } catch (e) {
                  fail(e);
                }
              }}
            />
          </HStack>
        </VStack>
      </Card>
    </VStack>
  );
}

export default function App() {
  const [session, setSession] = useState(undefined);
  const [guide, setGuide] = useState(guideDue); // 처음 쓸 때 사용법 팝업
  const [booted, setBooted] = useState(false); // 시작 화면: 피니 그림을 받고 잠깐(0.8초) 보여 준 뒤 넘어간다
  const [view, setView] = useState('chat'); // chat | desk | box | me (아래 탭)
  const [mood, setMood] = useState('idle'); // 가운데 캐릭터 표정: 대화가 알려 준다
  const [chats, setChats] = useState({list: [], current: null}); // 왼쪽 메뉴의 대화 목록(Chat이 알려 준다)
  const [pick, setPick] = useState(null); // 왼쪽 메뉴에서 고른 대화
  const [folder, setFolder] = useState('all');
  const [menuOpen, setMenuOpen] = useState(false);
  const [profile, setProfile] = useState(loadProfile);
  const [auto, setAuto] = useState(null); // 자동 찾기 상태 {status, title}
  const [mascot, setMascot] = useState(loadMascot);
  const signedIn = Boolean(session);
  const {cards, error, load} = useCards(signedIn);
  const custom = useCategories(signedIn);

  useEffect(() => {
    // 로그인 없이 바로 시작: 세션이 없으면 이 기기 전용 익명 계정으로. 카카오에서 돌아오는 중(?code=)이면 Login이 마무리한다.
    supabase.auth.getSession().then(async ({data}) => {
      if (new URLSearchParams(window.location.search).has('code')) {
        // 카카오에서 돌아옴(익명에서 바꾸는 중일 수도): 여기서 마무리한다. 실패하면 Login이 같은 오류를 보여 준다
        return finishKakaoLogin().then(() => supabase.auth.getSession()).then(({data: d}) => setSession(d.session), () => setSession(null));
      }
      if (data.session) return setSession(data.session);
      setSession(await startWithoutLogin().catch(() => null)); // 실패하면 시작 화면(카카오·다시 시도)
    });
    const {data} = supabase.auth.onAuthStateChange((_e, s) => setSession(s));
    return () => data.subscription.unsubscribe();
  }, []);

  // 열 때마다 확인, 각각 하루 한 번: ① 폰·PC 동기화(9시 이후) → ② 관심 분야 새로 찾기 → ③ 아침 보고(둘 다 아침 보고 시각, 기본 8:30 이후).
  // 사용자가 할 일은 없다. 앱이 닫혀 있으면 아무것도 돌 수 없어서 '정각'이 아니라 '그 시각 이후 첫 실행'이다.
  useEffect(() => {
    if (!signedIn || !session?.user) return undefined;
    let alive = true;
    const uid = session.user.id;
    (async () => {
      try {
        if (await autoSync(uid)) alive && setProfile(loadProfile()); // 다른 기기에서 고친 내 정보·파일을 먼저 받는다
      } catch (e) {
        alive && setAuto({status: 'warning', title: `폰·PC 동기화를 못 했어요(${e.message}). 내 정보 화면에서 다시 해 주세요`});
      }
      try {
        // 지난 대화를 요약해 텍스트 파일로 정리하고, 바뀐 게 있으면 다른 기기에도 바로 맞춘다
        const o = await organizeChat(uid);
        if (o?.changed?.length && syncReady()) await syncNow(uid);
      } catch {
        /* 정리는 다음에 다시 — 대화·판정에는 영향 없음 */
      }
      const me = loadProfile();
      if (me) {
        // 서버가 밤사이 찾아 둔 카드는 여기서(내 정보는 기기에만) 판정한다
        const judged = await judgePending(me, uid).catch(() => 0);
        if (judged && alive) {
          setAuto({status: 'success', title: `새로 찾아 둔 ${judged}건을 내 조건으로 판정했어요`});
          load();
        }
        const r = await refreshInterests(me, uid, {
          onStart: (n) => {
            if (!alive) return;
            setAuto({status: 'info', title: `관심 분야 ${n}개를 새로 찾는 중이에요 (1분쯤 걸려요)`});
            setMood('work');
          },
        });
        if (alive && r?.count) {
          setMood(r.total ? 'happy' : 'idle');
          setAuto(
            r.total || me.school
              ? {status: 'success', title: `관심 분야 ${r.count}개에서 ${r.total}건을 찾아 판정해 넣었어요`}
              : {status: 'warning', title: "학교마다 뽑는 분야는 다니는 학교를 알아야 찾을 수 있어요. 대화에서 '나 OO대 다녀'라고 말해 주세요"},
          );
          load();
        }
      }
      // 찾기·판정이 끝난 뒤 아침 보고(하루 한 번, 아침 보고 시각 이후) — 대화 탭에 피니 메시지로 남는다
      await morningReport(uid).catch(() => null);
    })().catch((e) => alive && setAuto({status: 'error', title: `관심 분야를 찾지 못했어요: ${e.message}`}));
    return () => {
      alive = false;
    };
  }, [signedIn]); // eslint-disable-line react-hooks/exhaustive-deps -- 로그인할 때 한 번

  // 앱 어디서든 react('happy')처럼 보낸 감정 신호를 위 가운데 캐릭터가 받는다
  useEffect(() => {
    const on = (e) => setMood(e.detail);
    window.addEventListener('find:mood', on);
    return () => window.removeEventListener('find:mood', on);
  }, []);

  // 확인·완료는 잠깐 보여 주고 기본 자세로 돌아온다(생각 중은 답이 올 때까지)
  useEffect(() => {
    if (!MOOD_HOLD[mood]) return undefined;
    const t = setTimeout(() => setMood('idle'), MOOD_HOLD[mood]);
    return () => clearTimeout(t);
  }, [mood]);

  if (session === undefined || !booted) return <Splash onReady={() => setBooted(true)} />;
  if (!session) return <Login />;

  // 데스크 탭 = 전체 + 내 관심 분야(공모전·지원서·기술도 고른 것만). 고정 탭은 없다.
  const keys = custom.map((c) => c.key);
  // 지운 관심 분야에 남은 카드(진행 중인 것도 있다)는 '지난 분야'로 모은다 — 탭 숫자를 더하면 전체와 같게
  const inFolder = (c, k) => k === 'all' || (k === OLD ? !keys.includes(c.category) : c.category === k);
  const folders = [
    ['all', '전체'],
    ...custom.map((c) => [c.key, CATALOG[c.key]?.label ?? c.label]),
    ...((cards ?? []).some((c) => inFolder(c, OLD)) ? [[OLD, '지난 분야']] : []),
  ];
  const folderLabel = folders.find(([k]) => k === folder)?.[1] ?? folder;
  const count = (k) => (cards ?? []).filter((c) => inFolder(c, k)).length;
  const go = (v, f) => {
    setView(v);
    if (f) setFolder(f);
    setProfile(loadProfile()); // 대화에서 바꾼 내 정보도 반영
    setMenuOpen(false);
    // 탭을 바꾸면 위에서부터(Layout의 스크롤 영역은 탭끼리 같아서 이전 위치가 남는다). 대화는 스스로 맨 아래로 간다.
    requestAnimationFrame(() => document.querySelector('.astryx-layout-content')?.scrollTo({top: 0}));
  };
  const userId = session.user.id;

  return (
    <Layout
      padding={4}
      contentWidth={720}
      footer={
        <LayoutFooter hasDivider>
          {/* 아래 탭: 대화 · 데스크(찾은 공고) · 보관함(피니드의 텍스트 파일) · 나 */}
          <TabList layout="fill" value={view} onChange={(v) => go(v)}>
            <Tab value="chat" label="대화" icon={<ChatIcon />} isLabelHidden />
            <Tab value="desk" label="데스크" icon={<CompassIcon />} isLabelHidden />
            <Tab value="box" label="보관함" icon={<BoxIcon />} isLabelHidden />
            <Tab value="me" label="나" icon={<MeIcon />} isLabelHidden />
          </TabList>
        </LayoutFooter>
      }
      header={
        <LayoutHeader>
          <HStack vAlign="center" gap={2}>
            <IconButton variant="secondary" label="메뉴: 대화 목록" icon={<Icon icon="menu" />} onClick={() => setMenuOpen(true)} />
            {/* 위쪽 띠: 피니가 돌아다닌다. 캐릭터는 여기 한 곳에만 — 대화 상태를 표정·움직임으로 알려 준다 */}
            <StackItem size="fill">
              <RoamingSlime
                mascot={mascot}
                mood={mood}
                label={`${mascot.name} ${MOOD_LABEL[mood]}`}
                onPoke={() => mood === 'idle' && setMood('ok')}
              />
            </StackItem>
          </HStack>
        </LayoutHeader>
      }
    >
      <Drawer isOpen={menuOpen} onOpenChange={setMenuOpen} label="대화 목록" side="start" width={300}>
        <SideNav>
          {/* 메인 대화는 맨 위 고정(길어지면 보관함 문서로 정리하며 이어 간다). 진행 중인 일은 앱에서 일마다 쓰는 작업 대화 */}
          <SideNavSection title="대화">
            {chats.list
              .filter((s) => !s.card_id)
              .map((s) => (
                <SideNavItem
                  key={s.id}
                  label={`${josa(mascot.name, '와', '과')} 대화`}
                  isSelected={view === 'chat' && chats.current === s.id}
                  onClick={() => {
                    setPick(s.id);
                    go('chat');
                  }}
                  endContent={<Text size="sm" color="secondary">고정</Text>}
                />
              ))}
          </SideNavSection>
          {chats.list.some((s) => s.card_id) ? (
            <SideNavSection title={`진행 중인 일 ${chats.list.filter((s) => s.card_id && s.status !== '완료').length}`}>
              {chats.list
                .filter((s) => s.card_id)
                .sort((a, b) => (a.status === '완료') - (b.status === '완료')) // 끝낸 일은 아래로
                .map((s) => (
                  <SideNavItem
                    key={s.id}
                    label={s.title}
                    isSelected={view === 'chat' && chats.current === s.id}
                    onClick={() => {
                      setPick(s.id);
                      go('chat');
                    }}
                    endContent={s.status === '완료' ? <Text size="sm" color="secondary">완료</Text> : null}
                  />
                ))}
            </SideNavSection>
          ) : null}
        </SideNav>
      </Drawer>
      <LayoutContent>
        {/* 스크롤된 대화가 위쪽에서 스르르 흐려지며 헤더 밑으로 사라진다. 대화 탭에서만 — 다른 탭은 맨 위 내용이 가려지지 않게 */}
        {view === 'chat' ? <span className="find-fade" aria-hidden="true" /> : null}
        {view === 'chat' ? (
          <Chat userId={userId} onMood={setMood} pick={pick} onSessions={(list, current) => setChats({list, current})} />
        ) : null}
        {view === 'desk' ? (
          <Desk
            userId={userId}
            profile={profile}
            cards={cards}
            error={error}
            reload={load}
            folder={folder}
            folderLabel={folderLabel}
            folders={folders}
            count={count}
            inFolder={inFolder}
            cat={custom.find((c) => c.key === folder)}
            onFolder={setFolder}
            labelOf={(k) => folders.find(([f]) => f === k)?.[1] ?? CATALOG[k]?.label ?? k}
            goProfile={() => go('me')}
            auto={auto}
          />
        ) : null}
        {view === 'me' ? (
          <Me
            onGuide={() => setGuide(true)}
            profile={profile}
            userId={userId}
            onSynced={() => {
              setProfile(loadProfile());
              setMascot(loadMascot());
            }}
            onMascot={setMascot}
            onSave={(p) => {
              saveProfile(p);
              setProfile(p);
            }}
            reload={load}
          />
        ) : null}
        {view === 'box' ? <FilesCard userId={userId} version={0} /> : null}
      </LayoutContent>
      <Guide isOpen={guide} onClose={() => setGuide(false)} />
    </Layout>
  );
}
