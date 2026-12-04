// 동기화의 순수한 부분: 암호화(PBKDF2 → AES-GCM), 두 기기 상태 합치기, '매일 9시' 규칙.
// 브라우저와 Node(테스트) 모두의 Web Crypto로 돈다. 서버와는 말하지 않는다(그건 sync.js).
import {mergeFiles} from './files.js';

const enc = new TextEncoder();
const dec = new TextDecoder();
const b64 = (buf) => btoa(String.fromCharCode(...new Uint8Array(buf)));
const unb64 = (s) => Uint8Array.from(atob(s), (c) => c.charCodeAt(0));

export const ITERATIONS = 310000; // 암호를 맞히려는 시도를 느리게(OWASP 권장 수준)

export const newSalt = () => b64(crypto.getRandomValues(new Uint8Array(16)));

/** 암호 → AES-256 키(base64). 기기에는 이 키만 남기고 암호는 버린다. 암호·키는 서버로 보내지 않는다. */
export async function deriveKey(passphrase, salt) {
  const base = await crypto.subtle.importKey('raw', enc.encode(passphrase), 'PBKDF2', false, ['deriveBits']);
  const bits = await crypto.subtle.deriveBits({name: 'PBKDF2', salt: unb64(salt), iterations: ITERATIONS, hash: 'SHA-256'}, base, 256);
  return b64(bits);
}

const aes = (keyB64, use) => crypto.subtle.importKey('raw', unb64(keyB64), 'AES-GCM', false, [use]);

export async function seal(keyB64, obj) {
  const iv = crypto.getRandomValues(new Uint8Array(12));
  const data = await crypto.subtle.encrypt({name: 'AES-GCM', iv}, await aes(keyB64, 'encrypt'), enc.encode(JSON.stringify(obj)));
  return {iv: b64(iv), data: b64(data)};
}

/** 암호가 틀리면(또는 서버 사본이 바뀌었으면) 열리지 않는다. */
export async function open(keyB64, {iv, data}) {
  let plain;
  try {
    plain = await crypto.subtle.decrypt({name: 'AES-GCM', iv: unb64(iv)}, await aes(keyB64, 'decrypt'), unb64(data));
  } catch {
    throw new Error('동기화 암호가 달라요');
  }
  return JSON.parse(dec.decode(plain));
}

/**
 * 두 기기의 상태 {profile, profileAt, files}를 합친다.
 * 프로필은 나중에 고친 쪽, 텍스트 파일은 파일마다 나중에 고친 쪽(다른 기기에서 지운 파일은 지워진다).
 */
export function mergeState(local, remote) {
  const newer = (k) => ((local[`${k}At`] ?? 0) >= (remote[`${k}At`] ?? 0) ? local : remote);
  return {
    profile: newer('profile').profile ?? null,
    profileAt: Math.max(local.profileAt ?? 0, remote.profileAt ?? 0),
    files: mergeFiles(local.files, remote.files),
    mascot: newer('mascot').mascot ?? null, // 내 캐릭터도 나중에 고친 쪽
    mascotAt: Math.max(local.mascotAt ?? 0, remote.mascotAt ?? 0),
  };
}

/** 하루 한 번, 9시 기준: 가장 최근의 9시가 지난 뒤 아직 안 했으면 true. 앱이 닫혀 있으면 돌 수 없으니 '9시 이후 처음 열 때'다. */
export const dueAt9 = (lastMs, now = new Date()) => dueAtTime(lastMs, '09:00', now);

/** dueAt9와 같은 규칙을 'HH:MM' 시각으로(아침 보고는 사용자가 정한 시각, 기본 08:30). */
export function dueAtTime(lastMs, time, now = new Date()) {
  const [h, m] = time.split(':').map(Number);
  const at = new Date(now);
  at.setHours(h, m, 0, 0);
  if (now < at) at.setDate(at.getDate() - 1);
  return !lastMs || lastMs < at.getTime();
}
