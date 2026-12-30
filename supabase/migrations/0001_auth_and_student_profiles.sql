-- Apply with the Supabase SQL Editor or Supabase CLI.
-- Private application records are tied to the authenticated user UUID.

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

alter table public.user_roles enable row level security;
alter table public.profiles enable row level security;
alter table public.student_profiles enable row level security;

drop policy if exists "Users read their own role" on public.user_roles;
create policy "Users read their own role"
  on public.user_roles for select to authenticated
  using (user_id = (select auth.uid()));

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

drop trigger if exists profiles_set_updated_at on public.profiles;
create trigger profiles_set_updated_at before update on public.profiles
  for each row execute function public.set_updated_at();

drop trigger if exists student_profiles_set_updated_at on public.student_profiles;
create trigger student_profiles_set_updated_at before update on public.student_profiles
  for each row execute function public.set_updated_at();

-- No client-side role assignment. Provision administrators through trusted SQL
-- or a server-only process using the service key.
revoke insert, update, delete on public.user_roles from anon, authenticated;
grant select on public.user_roles to authenticated;

grant select, insert, update on public.profiles to authenticated;
grant select, insert, update on public.student_profiles to authenticated;

-- Do not grant the service key to browser applications. It bypasses RLS.
