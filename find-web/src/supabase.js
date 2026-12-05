import {createClient} from '@supabase/supabase-js';

export const supabase = createClient(import.meta.env.VITE_SUPABASE_URL, import.meta.env.VITE_SUPABASE_PUBLISHABLE_KEY);

/** 피니드 서버(/api)에 보낼 로그인 표시. 서버는 이걸로 로그인한 사용자인지만 확인한다. */
export async function authHeaders() {
  const {data} = await supabase.auth.getSession(); // 만료가 가까우면 새 토큰으로 바꿔 준다
  return data.session ? {Authorization: `Bearer ${data.session.access_token}`} : {};
}

/** 로그인 없이 시작: 이 기기 전용 익명 계정(Supabase anonymous sign-in). 카드·RLS는 로그인과 똑같이 동작한다. */
export async function startWithoutLogin() {
  const {data, error} = await supabase.auth.signInAnonymously();
  if (error) throw new Error(/disabled/i.test(error.message) ? '지금은 로그인 없이 시작할 수 없어요(서버 설정이 꺼져 있음). 카카오로 시작해 주세요' : error.message);
  return data.session;
}

// 카카오 로그인은 Edge Function(kakao-auth)을 거친다 — 이메일 없이 openid만 요청하려고.
const KAKAO_FN = `${import.meta.env.VITE_SUPABASE_URL}/functions/v1/kakao-auth`;
const STATE_KEY = 'find.kakao.state';
const redirectUri = () => `${window.location.origin}/`;

export function signInWithKakao() {
  const state = crypto.randomUUID();
  sessionStorage.setItem(STATE_KEY, state);
  window.location.assign(`${KAKAO_FN}?${new URLSearchParams({redirect_uri: redirectUri(), state})}`);
}

let finishing = null; // StrictMode에서 두 번 불려도 code는 한 번만 쓴다

// 카카오에서 ?code=로 돌아왔으면 id_token으로 Supabase 세션을 만든다. 돌아온 게 아니면 아무것도 안 한다.
export function finishKakaoLogin() {
  finishing ??= (async () => {
    const p = new URLSearchParams(window.location.search);
    const code = p.get('code');
    const kakaoError = p.get('error_description') || p.get('error');
    if (!code && !kakaoError) return;
    window.history.replaceState(null, '', window.location.pathname);
    if (kakaoError) throw new Error(kakaoError);
    const expected = sessionStorage.getItem(STATE_KEY);
    sessionStorage.removeItem(STATE_KEY);
    if (!expected || p.get('state') !== expected) throw new Error('로그인 요청이 맞지 않습니다. 다시 시도해 주세요');
    const res = await fetch(KAKAO_FN, {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({code, redirect_uri: redirectUri()}),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.error || `로그인 서버 오류 (${res.status})`);
    const {error} = await supabase.auth.signInWithIdToken({provider: 'kakao', token: data.id_token});
    if (error) throw error;
  })();
  return finishing;
}
