// 세션: 메인 대화 1개 + '진행'한 카드마다 1개. 대화는 messages에 저장돼 폰·PC가 같이 본다.
import {authHeaders, supabase} from './supabase.js';

const MAIN = 'main';

const must = ({data, error}) => {
  if (error) throw error;
  return data;
};

export const listSessions = async () =>
  must(await supabase.from('sessions').select('id, card_id, category, title, status, created_at').order('created_at', {ascending: false}));

const findMain = async () =>
  must(await supabase.from('sessions').select('*').eq('category', MAIN).is('card_id', null).order('created_at').limit(1))[0]; // 여럿이면 가장 먼저 만든 것
let creatingMain = null; // 화면이 두 번 그려져도(StrictMode) 한 번만 만든다

/** 메인 대화 세션(없으면 만든다). 다른 기기와 동시에 만들어 여럿이 되면 가장 먼저 만든 것을 쓴다. */
export function mainSession(userId) {
  creatingMain ??= (async () => {
    const found = await findMain();
    if (found) return found;
    const {data, error} = await supabase.from('sessions').insert({user_id: userId, category: MAIN, title: '피니드와 대화'}).select().single();
    if (error?.code === '23505') return findMain(); // 다른 기기가 먼저 만들었다
    if (error) throw error;
    return data;
  })().finally(() => {
    creatingMain = null;
  });
  return creatingMain;
}

/** 카드를 '진행'하면 그 카테고리 아래 세션을 하나 만든다(이미 있으면 그대로). */
export async function ensureCardSession(card, userId) {
  const found = must(await supabase.from('sessions').select('*').eq('card_id', card.id).limit(1));
  if (found.length) return found[0];
  return must(await supabase.from('sessions').insert({user_id: userId, card_id: card.id, category: card.category, title: card.title}).select().single());
}

export const setSessionStatus = async (id, status) =>
  must(await supabase.from('sessions').update({status, completed_at: status === '완료' ? new Date().toISOString() : null}).eq('id', id));

export const loadMessages = async (sessionId) =>
  must(await supabase.from('messages').select('id, role, content, data, created_at').eq('session_id', sessionId).order('id'));

export const addMessage = async (sessionId, userId, role, content, data = null) =>
  must(await supabase.from('messages').insert({session_id: sessionId, user_id: userId, role, content, data}).select().single());

export const loadCard = async (cardId) => must(await supabase.from('cards').select('*').eq('id', cardId).single());

/** 세션 도우미: kind = checklist | ideas | chat. me = 그때만 보내는 나의 제약·기준(서버는 저장하지 않는다) */
export async function assist(card, kind, message = '', history = [], me = null) {
  const res = await fetch('/api/assist', {
    method: 'POST',
    headers: {'Content-Type': 'application/json', ...(await authHeaders())},
    body: JSON.stringify({card, kind, message, history, me}),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || `피니드 서버 오류 (${res.status})`);
  return data;
}
