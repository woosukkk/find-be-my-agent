import {useEffect, useRef, useState} from 'react';
import FINID from './finid.json';
import {createPlayer, nextAnchorMs} from './finidPlayer.js';

// 피니드 캐릭터 '피니'(페넥여우 픽셀 애니메이션). 그림은 art/finid/build.py가 패키지(v5)에서 public/finid/{states,moves}.webp(묶음)와
// finid.json(상태 6개·상태 사이 전환 30개의 칸·시간)으로 만든다. 사용자는 이름만 바꾼다(이 기기에 저장, 동기화로 폰·PC가 같다).
// 쓰는 곳: 화면 위쪽 띠(RoamingSlime), 로그인 화면·내 캐릭터 미리보기(Slime).
// 파일·함수 이름의 Slime은 예전 슬라임 캐릭터에서 남은 이름이다.
export const DEFAULT_MASCOT = {name: '피니'};
const OLD_DEFAULTS = ['핀이', '피니드']; // 예전 기본 이름을 그대로 둔 사람은 새 기본 이름으로

const KEY = 'find.mascot';

export function loadMascot() {
  try {
    const name = String(JSON.parse(localStorage.getItem(KEY))?.name ?? '').trim();
    return {name: name && !OLD_DEFAULTS.includes(name) ? name : DEFAULT_MASCOT.name};
  } catch {
    return DEFAULT_MASCOT;
  }
}

export function saveMascot(m) {
  const clean = {name: String(m.name || DEFAULT_MASCOT.name).trim().slice(0, 8) || DEFAULT_MASCOT.name};
  try {
    localStorage.setItem(KEY, JSON.stringify(clean));
    localStorage.setItem(`${KEY}.at`, String(Date.now())); // 동기화 때 나중에 고친 쪽을 고르려고
  } catch {
    /* 저장 못 해도 이번 화면에는 보인다 */
  }
  return clean;
}

/** 이름 뒤 조사: 받침이 있으면 withBatchim(과·이), 없으면 without(와·가). 한글이 아니면 without. */
export function josa(name, without, withBatchim) {
  const code = String(name).charCodeAt(String(name).length - 1) - 0xac00;
  return `${name}${code >= 0 && code <= 11171 && code % 28 ? withBatchim : without}`;
}

/**
 * 감정: 기본, 생각 중(대답 기다림), 작업 중(판정·정리·동기화·웹 찾기), 확인, 완료.
 * 앱 어디서든 react('happy')처럼 신호를 보내면 화면 위 캐릭터가 반응한다(App이 듣는다).
 * 실패('sad')는 따로 그리지 않고 기본으로 돌아간다.
 */
export const MOODS = {idle: '기본', think: '생각 중', work: '작업 중', ok: '확인', happy: '완료'};
export const react = (mood) => window.dispatchEvent(new CustomEvent('find:mood', {detail: mood === 'sad' ? 'idle' : mood}));

/** 판정 결과로 감정을 고른다: 하나라도 가능이면 완료(칭찬해 줘), 아니면 기본. */
export function moodFor(items) {
  return (items ?? []).some((p) => p.verdict === '가능') ? 'happy' : 'idle';
}

// 감정 → 상태. 생각 중은 고민(thinking), 작업 중은 안경 쓰고 노트북, 확인·완료는 고개 들고 눈 가늘게(칭찬 기다리는 자세로 유지).
const STATE = {idle: 'idle', think: 'thinking', work: 'working', ok: 'complete', happy: 'complete'};
const {cols: COLS, sheets: SHEETS, states: STATES} = FINID;
const url = (sheet) => `${import.meta.env.BASE_URL}finid/${sheet}.webp`;
const reduced = () => typeof window !== 'undefined' && window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;

// 상태 묶음(약 0.5MB)은 바로, 전환 묶음(약 1MB)은 화면이 뜨고 나서 천천히 받는다. 받기 전엔 전환 없이 바로 넘어간다.
let movesReady = false;
/** 상태 묶음을 다 받으면(또는 실패해도) 풀린다 — 시작 화면이 이걸 기다려 피니가 빈 칸으로 나오지 않게 한다. */
export const spritesReady =
  typeof Image === 'undefined' ? Promise.resolve() : new Promise((done) => Object.assign(new Image(), {onload: done, onerror: done}).src = url('states'));
if (typeof Image !== 'undefined') {
  setTimeout(() => Object.assign(new Image(), {onload: () => (movesReady = true)}).src = url('moves'), 3000);
}

/**
 * 재생기(패키지 mori-player.js와 같은 규칙): 지금 상태를 반복하다가 목표가 바뀌면 '전환 가능' 칸에서
 * 상태 사이 전환(예: working__idle = 노트북 넣고 일어서기)을 한 번 틀고 목표 상태로 넘어간다.
 * live가 아니거나 '움직임 줄이기'면 목표 상태의 첫 칸에 멈춘다.
 */
function usePlayer(goal, live, onState) {
  const goalRef = useRef(goal);
  goalRef.current = goal;
  const told = useRef(onState); // 상태(반복 동작)에 실제로 들어갔을 때 알려 준다 — 걷기 그림이 나와야 몸을 옮긴다
  told.current = onState;
  const [frame, setFrame] = useState(() => STATES[goal][0]);
  const still = !live || reduced();
  useEffect(() => {
    if (still) return undefined;
    const p = createPlayer(FINID, goalRef.current); // 규칙은 finidPlayer.js(테스트 있음)
    let t;
    const tick = () => {
      t = setTimeout(() => {
        const before = p.state;
        const entered = p.advance(goalRef.current, movesReady);
        if (entered) told.current?.(entered);
        else if (before && p.state === null) told.current?.(null); // 전환 시작 = 더는 그 동작(예: 뛰기) 중이 아니다
        setFrame(p.frame);
        tick();
      }, p.frame[2]);
    };
    setFrame(p.frame);
    told.current?.(p.state);
    tick();
    return () => clearTimeout(t);
  }, [still]);
  return still ? STATES[goal][0] : frame;
}

function Sprite({frame, size, label}) {
  const [sheet, cell] = frame;
  const rows = SHEETS[sheet];
  return (
    <span
      className="slime"
      role={label ? 'img' : undefined}
      aria-label={label}
      aria-hidden={label ? undefined : true}
      style={{
        width: size,
        height: size,
        backgroundImage: `url(${url(sheet)})`,
        backgroundSize: `${COLS * 100}% ${rows * 100}%`,
        backgroundPosition: `${((cell % COLS) * 100) / (COLS - 1)}% ${rows > 1 ? (Math.floor(cell / COLS) * 100) / (rows - 1) : 0}%`,
      }}
    />
  );
}

/** 피니 전신. mood: idle | think | work | ok | happy. move('walk'|'run')를 주면 걷기·뛰기. live면 움직인다. */
export function Slime({mood = 'idle', size = 64, live = false, move, label, onState}) {
  const frame = usePlayer(move ?? STATE[mood] ?? 'idle', live, onState);
  return <Sprite frame={frame} size={size} label={label} />;
}


const SIZE = 76; // 돌아다니는 피니 크기
const SPEED = 40; // 걷는 속도(px/초). 거리와 상관없이 같은 속도로 천천히 걷는다
const RUN = 140; // 불렀을 때 뛰어오는 속도(px/초)
const HOP = 140; // 혼자 돌아다닐 때 한 번에 가는 최대 거리(px)
const typing = () => ['INPUT', 'TEXTAREA'].includes(document.activeElement?.tagName);

/**
 * 화면 위쪽 띠를 돌아다니는 피니. 캐릭터는 이 한 곳에서 대화 상태를 알려 준다.
 * - 기본: 6~12초에 한 번 근처로 천천히 걸어간다(가는 쪽을 본다).
 * - 빈 곳을 두 번 누르면 그 자리로 뛰어온다. 작업 중(노트북)엔 자리를 지킨다.
 * - 입력 중이거나 '움직임 줄이기'면 돌아다니지 않는다. 누르면(Enter·Space도) 반응한다.
 */
export function RoamingSlime({mood = 'idle', onPoke, label}) {
  const stage = useRef(null);
  const body = useRef(null);
  const stop = useRef(0);
  const [x, setX] = useState(null); // 왼쪽에서부터 px. null이면 아직 재지 않음(가운데)
  const [ms, setMs] = useState(0); // 이번 걸음에 걸리는 시간
  const [facing, setFacing] = useState(-1); // 그림은 왼쪽을 본다
  const [move, setMove] = useState(null); // 'walk' | 'run' | null
  const now = useRef('idle'); // 그림이 지금 반복 중인 상태
  const pending = useRef(null); // 걷기·뛰기 그림이 나오면 갈 곳 {to, run}
  const going = useRef(false); // 출발을 기다리거나 가는 중 — 그동안 혼자 산책이 끼어들지 않게

  const room = () => Math.max(0, (stage.current?.offsetWidth ?? 0) - SIZE);
  // 지금 눈에 보이는 자리(걷는 도중이어도 그 자리)
  const here = () => (body.current && stage.current ? body.current.getBoundingClientRect().left - stage.current.getBoundingClientRect().left : room() / 2);
  /**
   * 실제로 옮긴다. 걷기·뛰기 그림이 막 시작된 때(fresh)라면 도착 시각을 다음 '멈출 수 있는 걸음'에 맞춰
   * 도착하자마자 멈추는 전환이 나오게 한다(안 맞추면 최대 한 걸음 주기 동안 제자리걸음).
   */
  const go = ({to, run}, fresh) => {
    const raw = Math.max(run ? 400 : 800, (Math.abs(to - here()) / (run ? RUN : SPEED)) * 1000);
    const dur = fresh ? nextAnchorMs(STATES[run ? 'run' : 'walk'], raw) : raw;
    setMs(dur);
    setX(to);
    clearTimeout(stop.current);
    stop.current = setTimeout(() => {
      going.current = false;
      setMove(null);
    }, Math.max(0, dur - 40)); // 그 칸이 오기 직전에 '서기'를 부탁
  };
  /** to까지 걷는다(run이면 뛴다). 서 있다가 걷기 시작하는 전환이 끝나 걷는 그림이 나올 때 몸을 옮긴다 — 미끄러지지 않게. */
  const moveTo = (to, run = false) => {
    const from = here();
    if (Math.abs(to - from) < 8) return; // 거의 제자리면 걷지 않는다(안 그러면 제자리걸음)
    setFacing(to > from ? 1 : -1);
    const kind = run ? 'run' : 'walk';
    clearTimeout(stop.current); // 걷던 중이면 그 걸음의 '도착하면 서기'를 취소(안 그러면 새로 뛰자마자 서 버린다)
    going.current = true;
    setMove(kind);
    if (reduced() || now.current === kind) return go({to, run}); // 이미 그 동작 중이거나 움직임 줄이기면 바로
    pending.current = {to, run};
    // 걷던 중에 뛰라고 하면 전환(걷기→뛰기)이 끝날 때까지 지금 자리에 선다 — 이전 걸음이 계속 미끄러지지 않게
    setMs(1);
    setX(Math.round(from));
  };
  const onState = (state) => {
    now.current = state;
    if (pending.current && state === (pending.current.run ? 'run' : 'walk')) {
      go(pending.current, true);
      pending.current = null;
    }
  };

  useEffect(() => {
    if (x === null) {
      setMs(1); // 처음 자리는 옮기는 애니메이션 없이 바로 가운데(안 그러면 왼쪽 끝에서 서 있는 채로 미끄러져 와 문워크처럼 보인다)
      setX(room() / 2);
    }
    if (mood !== 'idle') {
      // 완료·작업 중·생각 중엔 그 자리에 선다: 가려던 곳은 잊고, 걷던 중이면 지금 자리에서 멈춘다
      pending.current = null;
      going.current = false;
      clearTimeout(stop.current);
      setMove(null);
      if (x !== null) {
        setMs(0);
        setX(Math.round(here()));
      }
    }
    if (reduced() || mood !== 'idle') return undefined; // 다른 감정은 멈춰서 제자리에서
    let t;
    const next = () => {
      t = setTimeout(() => {
        // 근처로 산책: 지금 자리에서 좌우 최대 HOP만큼
        // 30~HOP px를 왼쪽이나 오른쪽으로. 벽에 막히면 반대쪽으로 간다(벽에 붙어 제자리걸음하지 않게)
        const dx = (30 + Math.random() * (HOP - 30)) * (Math.random() < 0.5 ? -1 : 1);
        const to = here() + dx < 0 || here() + dx > room() ? here() - dx : here() + dx;
        if (!typing() && !going.current) moveTo(Math.round(Math.min(Math.max(to, 0), room())));
        next();
      }, 6000 + Math.random() * 6000);
    };
    next();
    return () => clearTimeout(t);
  }, [mood]); // eslint-disable-line react-hooks/exhaustive-deps -- 감정이 바뀔 때만 다시 정한다

  const poke = () => onPoke?.();
  // 빈 곳을 두 번 누르면(마우스 더블클릭·폰 더블탭 모두 pointerup 두 번) 그 자리로 뛰어온다. 피니 자체를 누른 건 poke.
  const lastTap = useRef(0);
  const call = (e) => {
    if (e.target.closest('.find-roam') || mood === 'work') return;
    const now = e.timeStamp;
    if (now - lastTap.current > 350) return void (lastTap.current = now);
    lastTap.current = 0;
    const to = e.clientX - stage.current.getBoundingClientRect().left - SIZE / 2;
    moveTo(Math.round(Math.min(Math.max(to, 0), room())), true); // 움직임 줄이기면 CSS가 바로 옮긴다
  };
  return (
    <span ref={stage} className="find-stage" onPointerUp={call}>
      <span
        ref={body}
        className="find-roam"
        style={{transform: `translateX(${x ?? 0}px)`, opacity: x === null ? 0 : 1, ...(ms ? {transitionDuration: `${ms}ms, var(--duration-fast)`} : {})}}
        role="button"
        tabIndex={0}
        aria-label={label}
        onClick={poke}
        onKeyDown={(e) => {
          if (e.key === 'Enter' || e.key === ' ') {
            e.preventDefault();
            poke();
          }
        }}
      >
        <span className="find-face" style={{transform: `scaleX(${-facing})`}}>
          <Slime size={SIZE} mood={mood} move={move && mood === 'idle' ? move : undefined} live onState={onState} />
        </span>
      </span>
    </span>
  );
}
