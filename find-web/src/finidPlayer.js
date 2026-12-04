// 피니 애니메이션 재생 규칙(화면과 떼어 놓아 테스트할 수 있게). 패키지 mori-player.js와 같은 규칙:
// 지금 상태를 반복하다가 목표가 바뀌면 '전환 가능'(anchor) 칸에서 상태 사이 전환을 한 번 틀고 목표 상태로 넘어간다.
// data = finid.json 모양: states.<상태> = [[묶음, 칸, ms, anchor(0/1)], ...], transitions['a__b'] = [[묶음, 칸, ms], ...]

/** 재생기 하나. advance(want, movesReady)로 한 칸씩 넘긴다. 새 상태(반복)에 들어가면 그 이름을 돌려준다. */
export function createPlayer(data, start) {
  let state = start;
  let clip = data.states[start];
  let next = null; // 전환 중이면 도착할 상태
  let i = 0;
  return {
    get frame() {
      return clip[i];
    },
    /** 반복 중인 상태. 전환 중이면 null. */
    get state() {
      return next ? null : state;
    },
    advance(want, movesReady = true) {
      let entered = null;
      i += 1;
      if (i >= clip.length) {
        i = 0;
        if (next) {
          [state, clip, next] = [next, data.states[next], null];
          entered = state;
        }
      }
      if (!next && want !== state && clip[i][3]) {
        const move = movesReady && data.transitions[`${state}__${want}`];
        if (move) [clip, next] = [move, want];
        else [state, clip, entered] = [want, data.states[want], want];
        i = 0;
      }
      return entered;
    },
  };
}

/** 상태를 처음부터 반복할 때, ms 이후 처음 오는 '전환 가능' 칸의 시각(ms). 걸어서 도착하는 시각을 여기에 맞추면 멈출 때 제자리걸음이 없다. */
export function nextAnchorMs(frames, ms) {
  const total = frames.reduce((s, f) => s + f[2], 0);
  const at = [];
  frames.reduce((t, f) => (f[3] && at.push(t), t + f[2]), 0);
  const loops = Math.floor(ms / total);
  const rest = ms - loops * total;
  const hit = at.find((t) => t >= rest);
  return hit === undefined ? (loops + 1) * total + at[0] : loops * total + hit;
}
