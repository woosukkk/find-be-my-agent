-- 핀드(find) Supabase 스키마. 프로필(나이·학교·일정)은 일부러 저장하지 않는다 — 기기에만 둔다.
-- 모든 표는 본인 행만 읽고 쓴다 (RLS: user_id = auth.uid()).

-- 카테고리: 지원서·공모전·기술 + 사용자가 추가한 것
create table public.categories (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null default auth.uid() references auth.users on delete cascade,
  key text not null,
  label text not null,
  judge text not null check (judge in ('eligibility', 'applicability')),
  about text,
  sources text[] not null default '{}', -- 사용자가 정한 링크: 있으면 그 사이트 위주로 찾는다
  created_at timestamptz not null default now(),
  unique (user_id, key)
);

-- 카드: 판정을 거친 항목 하나. 결정(진행·나중에·빼기)도 여기에
create table public.cards (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null default auth.uid() references auth.users on delete cascade,
  category text not null,
  item_id text not null,
  title text not null,
  url text,
  deadline timestamptz,
  deadline_text text,
  summary text,
  verdict text check (verdict in ('가능', '확인 필요', '불가')),
  reasons jsonb not null default '[]',
  conflicts jsonb not null default '[]',
  chance text check (chance in ('높음', '보통', '낮음', '안 돼요')),  -- 엔드포인트와 같은 묶음(서버 rules.score)
  score int,
  blocked text,  -- 안 돼요일 때 막힌 이유
  as_of date not null,
  decision text check (decision in ('진행', '나중에', '빼기')),
  decided_at timestamptz,
  created_at timestamptz not null default now(),
  unique (user_id, item_id)
);
create index cards_user_deadline on public.cards (user_id, deadline);

-- 세션: 카드를 '진행'하면 그 카테고리 아래 생기는 작업 공간
create table public.sessions (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null default auth.uid() references auth.users on delete cascade,
  card_id uuid references public.cards on delete set null,
  category text not null,
  title text not null,
  status text not null default '진행중' check (status in ('진행중', '완료')),
  created_at timestamptz not null default now(),
  completed_at timestamptz
);
create index sessions_user on public.sessions (user_id, created_at desc);
create index sessions_card on public.sessions (card_id);

-- 세션 대화
create table public.messages (
  id bigint generated always as identity primary key,
  session_id uuid not null references public.sessions on delete cascade,
  user_id uuid not null default auth.uid() references auth.users on delete cascade,
  role text not null check (role in ('user', 'assistant')),
  content text not null,
  created_at timestamptz not null default now()
);
create index messages_session on public.messages (session_id, id);
create index messages_user on public.messages (user_id);

-- RLS + 본인 행만
do $$
declare t text;
begin
  foreach t in array array['categories', 'cards', 'sessions', 'messages'] loop
    execute format('alter table public.%I enable row level security', t);
    execute format('grant select, insert, update, delete on public.%I to authenticated', t);
    execute format('create policy "own rows: select" on public.%I for select to authenticated using ((select auth.uid()) = user_id)', t);
    execute format('create policy "own rows: insert" on public.%I for insert to authenticated with check ((select auth.uid()) = user_id)', t);
    execute format('create policy "own rows: update" on public.%I for update to authenticated using ((select auth.uid()) = user_id) with check ((select auth.uid()) = user_id)', t);
    execute format('create policy "own rows: delete" on public.%I for delete to authenticated using ((select auth.uid()) = user_id)', t);
  end loop;
end $$;

-- 로그인 안 한 사용자(anon)는 표 자체에 접근 못 함
revoke all on public.categories, public.cards, public.sessions, public.messages from anon;

-- 세션 메시지는 본인 세션에만 달 수 있다
create policy "message session is mine" on public.messages as restrictive for insert to authenticated
  with check (exists (select 1 from public.sessions s where s.id = session_id and s.user_id = (select auth.uid())));

-- 폰·PC 실시간 동기화
alter publication supabase_realtime add table public.cards, public.sessions, public.messages;

-- (마이그레이션 find_sessions_per_card_and_message_data)
-- 카드 하나에 세션 하나 (메인 대화처럼 card_id 없는 세션은 제외)
create unique index sessions_user_card on public.sessions (user_id, card_id) where card_id is not null;
-- 답변에 붙는 구조화 데이터(찾은 항목·분류 결과 등)
alter table public.messages add column data jsonb;

-- (적용 대기) 사용자당 메인 대화는 1개 — 2026-11-30 생긴 빈 중복 메인 세션(f9280d17…)을 사용자가 정리한 뒤 적용
-- create unique index sessions_user_main on public.sessions (user_id) where card_id is null and category = 'main';

-- (마이그레이션 find_mcp_tokens) 외부 AI(MCP)용 개인 토큰. 원문은 저장하지 않고 SHA-256 해시만 둔다.
create table public.mcp_tokens (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null default auth.uid() references auth.users on delete cascade,
  token_hash text not null unique,
  label text,
  created_at timestamptz not null default now()
);
create index mcp_tokens_user on public.mcp_tokens (user_id);
alter table public.mcp_tokens enable row level security;
grant select, insert, delete on public.mcp_tokens to authenticated;
revoke all on public.mcp_tokens from anon;
create policy "own rows: select" on public.mcp_tokens for select to authenticated using ((select auth.uid()) = user_id);
create policy "own rows: insert" on public.mcp_tokens for insert to authenticated with check ((select auth.uid()) = user_id);
create policy "own rows: delete" on public.mcp_tokens for delete to authenticated using ((select auth.uid()) = user_id);

-- 폰·PC 동기화용 암호문 보관함: 판정용 프로필 + '나에 대한 문서'를 기기에서 사용자 암호로
-- 암호화(PBKDF2 → AES-GCM)한 덩어리만 저장한다. 암호·키는 서버로 오지 않아 서버는 내용을 읽을 수 없다.
create table public.vault (
  user_id uuid primary key default auth.uid() references auth.users on delete cascade,
  salt text not null,
  iv text not null,
  data text not null,
  updated_at timestamptz not null default now()
);
alter table public.vault enable row level security;
revoke all on public.vault from anon;
create policy "own rows: select" on public.vault for select to authenticated using ((select auth.uid()) = user_id);
create policy "own rows: insert" on public.vault for insert to authenticated with check ((select auth.uid()) = user_id);
create policy "own rows: update" on public.vault for update to authenticated using ((select auth.uid()) = user_id) with check ((select auth.uid()) = user_id);
create policy "own rows: delete" on public.vault for delete to authenticated using ((select auth.uid()) = user_id);
