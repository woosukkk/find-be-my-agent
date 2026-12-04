// 카카오 로그인(OIDC) 중계. 이메일을 요청하지 않으려고 Supabase 기본 카카오 OAuth 대신 쓴다
// (기본 OAuth는 account_email을 항상 요청 → 비즈 앱이 아니면 KOE205).
// GET  ?redirect_uri=&state=  → 카카오 동의 화면으로 보냄 (scope: openid 만)
// POST {code, redirect_uri}   → client_secret으로 토큰 교환 후 id_token만 돌려줌 (access_token은 넘기지 않음)
// 로그인 전에 불리므로 JWT 검증을 끄고 배포한다. redirect_uri는 카카오가 등록된 주소와 대조해 막는다.
import "jsr:@supabase/functions-js/edge-runtime.d.ts";

const KEY = Deno.env.get("KAKAO_REST_API_KEY");
const SECRET = Deno.env.get("KAKAO_CLIENT_SECRET");
const CORS = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Headers": "content-type",
  "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
};
const fail = (msg: string, status = 400) => Response.json({ error: msg }, { status, headers: CORS });

Deno.serve(async (req) => {
  if (req.method === "OPTIONS") return new Response(null, { headers: CORS });
  if (!KEY || !SECRET) return fail("서버에 카카오 키가 설정되지 않았습니다", 500);

  if (req.method === "GET") {
    const p = new URL(req.url).searchParams;
    const redirect = p.get("redirect_uri");
    const state = p.get("state");
    if (!redirect || !state) return fail("redirect_uri와 state가 필요합니다");
    const to = new URL("https://kauth.kakao.com/oauth/authorize");
    to.search = new URLSearchParams({ client_id: KEY, redirect_uri: redirect, response_type: "code", scope: "openid", state }).toString();
    return Response.redirect(to.toString(), 302);
  }

  if (req.method !== "POST") return fail("지원하지 않는 요청입니다", 405);
  const { code, redirect_uri } = await req.json().catch(() => ({}));
  if (!code || !redirect_uri) return fail("code와 redirect_uri가 필요합니다");
  const res = await fetch("https://kauth.kakao.com/oauth/token", {
    method: "POST",
    headers: { "Content-Type": "application/x-www-form-urlencoded;charset=utf-8" },
    body: new URLSearchParams({ grant_type: "authorization_code", client_id: KEY, client_secret: SECRET, redirect_uri, code }),
  });
  const data = await res.json().catch(() => ({}));
  if (!data.id_token) return fail(data.error_description || data.error || "카카오에서 id_token을 받지 못했습니다");
  return Response.json({ id_token: data.id_token }, { headers: CORS });
});
