-- KITE — complete Supabase schema.
-- Run this once in Supabase Dashboard -> SQL Editor (or `supabase db push`).
-- Safe to run again: every statement is idempotent.
--
-- Contents:
--   1. Shared helpers and triggers
--   2. Auth profiles / roles / student_profiles (used by the Kite server when KITE_AUTH_BACKEND=supabase)
--   3. Kite Phase 1 workspace tables (browser sync with the public anon/publishable key)
--   4. Zero-login explorer leads (written only by the server secret key)
--   5. Row Level Security policies for every table
--
-- Browser sync uses Supabase Auth anonymous sign-in:
--   Dashboard -> Authentication -> Sign In / Providers -> enable "Allow anonymous sign-ins".
-- The public anon/publishable key is returned by /api/client-config and is safe in the browser.
-- Never put SUPABASE_SECRET_KEY in client code or in a public env var.

-- ---------------------------------------------------------------------------
-- 1. Shared helpers and triggers
-- ---------------------------------------------------------------------------

create or replace function public.set_updated_at()
returns trigger
language plpgsql
set search_path = ''
as $$
begin
  new.updated_at = now();
  return new;
end;
$$;

-- ---------------------------------------------------------------------------
-- 2. Auth profiles / roles / student profiles (server-side auth)
-- ---------------------------------------------------------------------------

create table if not exists public.user_roles (
  user_id uuid primary key references auth.users(id) on delete cascade,
  role text not null default 'student' check (role in ('student', 'professional', 'admin')),
  created_at timestamptz not null default now()
);

create table if not exists public.profiles (
  id uuid primary key references auth.users(id) on delete cascade,
  display_name text not null default '',
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table if not exists public.student_profiles (
  user_id uuid primary key references auth.users(id) on delete cascade,
  class_level smallint check (class_level is null or class_level between 9 and 13),
  stream text,
  interests jsonb not null default '[]'::jsonb check (jsonb_typeof(interests) = 'array'),
  goals jsonb not null default '[]'::jsonb check (jsonb_typeof(goals) = 'array'),
  preferences jsonb not null default '{}'::jsonb check (jsonb_typeof(preferences) = 'object'),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create index if not exists student_profiles_class_stream
  on public.student_profiles (class_level, stream);

create or replace function public.handle_new_auth_user()
returns trigger
language plpgsql
security definer
set search_path = ''
as $$
begin
  insert into public.profiles (id, display_name)
  values (new.id, coalesce(new.raw_user_meta_data ->> 'name', ''))
  on conflict (id) do nothing;
  insert into public.user_roles (user_id, role)
  values (new.id, 'student')
  on conflict (user_id) do nothing;
  return new;
end;
$$;

drop trigger if exists on_auth_user_created on auth.users;
create trigger on_auth_user_created
  after insert on auth.users
  for each row execute function public.handle_new_auth_user();

create or replace function public.has_role(required_role text)
returns boolean
language sql
stable
security definer
set search_path = ''
as $$
  select exists (
    select 1 from public.user_roles
    where user_id = (select auth.uid()) and role = required_role
  );
$$;

revoke all on function public.has_role(text) from public;
grant execute on function public.has_role(text) to authenticated;

-- ---------------------------------------------------------------------------
-- 3. Kite Phase 1 workspace tables (per-student browser sync)
-- ---------------------------------------------------------------------------

-- One profile row per student. Mirrors the onboarding/profile fields in the browser.
create table if not exists public.kite_profiles (
  user_id uuid primary key references auth.users(id) on delete cascade,
  name text not null default '',
  stage text not null default 'exploring',
  class_level text not null default '',
  stream text not null default '',
  location text not null default '',
  subjects jsonb not null default '[]'::jsonb check (jsonb_typeof(subjects) = 'array'),
  performance text not null default '',
  interests jsonb not null default '[]'::jsonb check (jsonb_typeof(interests) = 'array'),
  career_note text not null default '',
  preferences jsonb not null default '[]'::jsonb check (jsonb_typeof(preferences) = 'array'),
  onboard_step integer not null default 0,
  sidebar_collapsed boolean not null default false,
  recent jsonb not null default '[]'::jsonb check (jsonb_typeof(recent) = 'array'),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

-- The current quiz answers and completion state for each student.
create table if not exists public.kite_quiz_results (
  user_id uuid primary key references auth.users(id) on delete cascade,
  answers jsonb not null default '{}'::jsonb check (jsonb_typeof(answers) = 'object'),
  completed boolean not null default false,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

-- Bookmarked careers, courses, exams and colleges.
create table if not exists public.kite_saved_items (
  id bigint generated by default as identity primary key,
  user_id uuid not null references auth.users(id) on delete cascade,
  item_type text not null check (item_type in ('careers', 'courses', 'exams', 'colleges', 'career', 'course', 'exam', 'college')),
  ref_id text not null,
  title text not null default '',
  subtitle text not null default '',
  href text not null default '',
  created_at timestamptz not null default now(),
  unique (user_id, item_type, ref_id)
);

create index if not exists kite_saved_items_user_idx
  on public.kite_saved_items (user_id);
create index if not exists kite_saved_items_user_type_idx
  on public.kite_saved_items (user_id, item_type);

-- Degrees/careers/steps added to My Roadmap, with their progress status.
create table if not exists public.kite_roadmap_items (
  id bigint generated by default as identity primary key,
  user_id uuid not null references auth.users(id) on delete cascade,
  local_id text not null,
  item_type text not null check (item_type in ('career', 'course', 'exam', 'college', 'step')),
  ref_id text not null default '',
  title text not null default '',
  subtitle text not null default '',
  status text not null default 'upcoming' check (status in ('completed', 'current', 'upcoming', 'optional')),
  href text not null default '',
  note text not null default '',
  position integer not null default 0,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (user_id, local_id)
);

create index if not exists kite_roadmap_items_user_idx
  on public.kite_roadmap_items (user_id);
create index if not exists kite_roadmap_items_user_position_idx
  on public.kite_roadmap_items (user_id, position);

-- ---------------------------------------------------------------------------
-- 4. Zero-login explorer leads (server secret key only)
-- ---------------------------------------------------------------------------

create table if not exists public.explore_leads (
  id bigint generated by default as identity primary key,
  email text not null unique,
  whatsapp_or_telegram text,
  stream text,
  status text,
  pain_point text,
  work_style text,
  vibes jsonb not null default '[]'::jsonb,
  goal text,
  shortlisted_career_ids jsonb not null default '[]'::jsonb,
  feature_interest text,
  plan_requested boolean not null default false,
  plan_source text,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create index if not exists explore_leads_created_idx
  on public.explore_leads (created_at desc);

-- ---------------------------------------------------------------------------
-- 5. Row Level Security
-- ---------------------------------------------------------------------------

alter table public.user_roles enable row level security;
alter table public.profiles enable row level security;
alter table public.student_profiles enable row level security;
alter table public.kite_profiles enable row level security;
alter table public.kite_quiz_results enable row level security;
alter table public.kite_saved_items enable row level security;
alter table public.kite_roadmap_items enable row level security;
alter table public.explore_leads enable row level security;

-- user_roles: read own role; nobody writes from the browser.
drop policy if exists "Users read their own role" on public.user_roles;
create policy "Users read their own role"
  on public.user_roles for select to authenticated
  using (user_id = (select auth.uid()));

-- profiles
drop policy if exists "Users read their own profile" on public.profiles;
create policy "Users read their own profile"
  on public.profiles for select to authenticated
  using (id = (select auth.uid()));

drop policy if exists "Users create their own profile" on public.profiles;
create policy "Users create their own profile"
  on public.profiles for insert to authenticated
  with check (id = (select auth.uid()));

drop policy if exists "Users update their own profile" on public.profiles;
create policy "Users update their own profile"
  on public.profiles for update to authenticated
  using (id = (select auth.uid()))
  with check (id = (select auth.uid()));

-- student_profiles
drop policy if exists "Users read their own student profile" on public.student_profiles;
create policy "Users read their own student profile"
  on public.student_profiles for select to authenticated
  using (user_id = (select auth.uid()));

drop policy if exists "Users create their own student profile" on public.student_profiles;
create policy "Users create their own student profile"
  on public.student_profiles for insert to authenticated
  with check (user_id = (select auth.uid()));

drop policy if exists "Users update their own student profile" on public.student_profiles;
create policy "Users update their own student profile"
  on public.student_profiles for update to authenticated
  using (user_id = (select auth.uid()))
  with check (user_id = (select auth.uid()));

-- kite_profiles: each authenticated user (including anonymous users) owns one row.
drop policy if exists "Students manage their own kite profile" on public.kite_profiles;
create policy "Students manage their own kite profile"
  on public.kite_profiles for all to authenticated
  using (user_id = (select auth.uid()))
  with check (user_id = (select auth.uid()));

-- kite_quiz_results
drop policy if exists "Students manage their own quiz results" on public.kite_quiz_results;
create policy "Students manage their own quiz results"
  on public.kite_quiz_results for all to authenticated
  using (user_id = (select auth.uid()))
  with check (user_id = (select auth.uid()));

-- kite_saved_items
drop policy if exists "Students manage their own saved items" on public.kite_saved_items;
create policy "Students manage their own saved items"
  on public.kite_saved_items for all to authenticated
  using (user_id = (select auth.uid()))
  with check (user_id = (select auth.uid()));

-- kite_roadmap_items
drop policy if exists "Students manage their own roadmap items" on public.kite_roadmap_items;
create policy "Students manage their own roadmap items"
  on public.kite_roadmap_items for all to authenticated
  using (user_id = (select auth.uid()))
  with check (user_id = (select auth.uid()));

-- explore_leads has RLS on and no public policies: only the server secret key
-- (which bypasses RLS) writes/reads it.

-- ---------------------------------------------------------------------------
-- Triggers
-- ---------------------------------------------------------------------------

drop trigger if exists profiles_set_updated_at on public.profiles;
create trigger profiles_set_updated_at before update on public.profiles
  for each row execute function public.set_updated_at();

drop trigger if exists student_profiles_set_updated_at on public.student_profiles;
create trigger student_profiles_set_updated_at before update on public.student_profiles
  for each row execute function public.set_updated_at();

drop trigger if exists kite_profiles_set_updated_at on public.kite_profiles;
create trigger kite_profiles_set_updated_at before update on public.kite_profiles
  for each row execute function public.set_updated_at();

drop trigger if exists kite_quiz_results_set_updated_at on public.kite_quiz_results;
create trigger kite_quiz_results_set_updated_at before update on public.kite_quiz_results
  for each row execute function public.set_updated_at();

drop trigger if exists kite_roadmap_items_set_updated_at on public.kite_roadmap_items;
create trigger kite_roadmap_items_set_updated_at before update on public.kite_roadmap_items
  for each row execute function public.set_updated_at();

drop trigger if exists explore_leads_set_updated_at on public.explore_leads;
create trigger explore_leads_set_updated_at before update on public.explore_leads
  for each row execute function public.set_updated_at();

-- ---------------------------------------------------------------------------
-- Grants
-- ---------------------------------------------------------------------------

revoke insert, update, delete on public.user_roles from anon, authenticated;
grant select on public.user_roles to authenticated;

grant select, insert, update on public.profiles to authenticated;
grant select, insert, update on public.student_profiles to authenticated;

grant select, insert, update, delete on public.kite_profiles to authenticated;
grant select, insert, update, delete on public.kite_quiz_results to authenticated;
grant select, insert, update, delete on public.kite_saved_items to authenticated;
grant select, insert, update, delete on public.kite_roadmap_items to authenticated;

revoke all on public.explore_leads from anon, authenticated;
revoke all on public.kite_profiles from anon;
revoke all on public.kite_quiz_results from anon;
revoke all on public.kite_saved_items from anon;
revoke all on public.kite_roadmap_items from anon;
