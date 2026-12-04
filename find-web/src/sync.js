// 폰·PC 동기화: 판정용 프로필 + 피니드의 텍스트 파일을 사용자가 정한 동기화 암호로 잠가서 서버(vault)에 둔다.
// 암호와 키는 서버로 보내지 않는다 — 서버는 암호문만 갖고 있어 내용을 읽을 수 없다.
// 자동 동기화는 매일 9시 이후 처음 열 때 한 번(앱이 닫혀 있으면 돌 수 없다). 버튼으로는 언제든.
import {applyState, loadState} from './profile.js';
import {supabase} from './supabase.js';
import {deriveKey, dueAt9, mergeState, newSalt, open, seal} from './vault.js';

const KEY = 'find.sync.key'; // 암호에서 만든 키(암호 자체는 남기지 않는다)
const LAST = 'find.sync.last';
export const MIN_PASSPHRASE = 8;

const get = (k) => {
  try {
    return localStorage.getItem(k);
  } catch {
    return null;
  }
};
const put = (k, v) => {
  try {
    if (v === null) localStorage.removeItem(k);
    else localStorage.setItem(k, v);
  } catch {
    /* 저장소가 막혀 있으면 다음에 다시 암호를 물어본다 */
  }
};

export const syncReady = () => Boolean(get(KEY));
export const lastSync = () => Number(get(LAST)) || 0;
export const forgetSyncKey = () => put(KEY, null);

/**
 * 지금 동기화. passphrase는 이 기기에 키가 없을 때만 필요하다:
 * 서버에 아직 없으면 새 암호로 처음 올리고, 다른 기기에서 정한 게 있으면 같은 암호여야 열린다.
 */
export async function syncNow(userId, passphrase = '') {
  const {data: row, error} = await supabase.from('vault').select('salt, iv, data').maybeSingle();
  if (error) throw error;
  let key = get(KEY);
  const salt = row?.salt ?? newSalt();
  if (!key) {
    if (passphrase.length < MIN_PASSPHRASE) throw new Error(`동기화 암호를 ${MIN_PASSPHRASE}자 이상 넣어 주세요`);
    key = await deriveKey(passphrase, salt);
  }
  const local = loadState();
  const remote = row ? await open(key, row) : null; // 암호가 틀리면 여기서 멈춘다(아무것도 바꾸지 않음)
  const merged = remote ? mergeState(local, {files: {}, ...remote}) : local; // 예전 사본(문서 하나)에는 files가 없다
  applyState(merged);
  const box = await seal(key, merged);
  const {error: upErr} = await supabase.from('vault').upsert({user_id: userId, salt, ...box, updated_at: new Date().toISOString()});
  if (upErr) throw upErr;
  put(KEY, key);
  put(LAST, String(Date.now()));
  return {created: !row};
}

/** 9시 이후 처음 열 때 한 번. 이 기기에 동기화를 켠 적이 있을 때만(암호를 물을 수 없으니). */
export async function autoSync(userId) {
  if (!syncReady() || !dueAt9(lastSync())) return null;
  return syncNow(userId);
}
