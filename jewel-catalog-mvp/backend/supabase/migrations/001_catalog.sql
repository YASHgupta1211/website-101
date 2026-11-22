-- Run in the Supabase SQL Editor before selecting DATA_BACKEND=supabase.
-- Firebase identities are text. Only the FastAPI backend accesses these tables.
begin;

create table if not exists public.users (
    uid text primary key,
    name text not null default '',
    business text not null default ''
);
create table if not exists public.jobs (
    job_id text primary key,
    status text not null check (status in ('received', 'queued', 'processing', 'completed', 'failed', 'mock_completed')),
    image_path text not null,
    preferences_json text not null default '{}' check (jsonb_typeof(preferences_json::jsonb) = 'object'),
    owner_id text,
    filename text not null default 'Jewelry photo',
    created_at text not null default ''
);
create index if not exists jobs_owner_created on public.jobs (owner_id, created_at desc, job_id desc);
create table if not exists public.mock_sessions (
    session_id text primary key,
    status text not null,
    image_path text,
    answers_json text not null default '{}' check (jsonb_typeof(answers_json::jsonb) = 'object'),
    question_index integer not null default 0 check (question_index between 0 and 5),
    owner_id text
);

alter table public.users enable row level security;
alter table public.jobs enable row level security;
alter table public.mock_sessions enable row level security;
revoke all on public.users, public.jobs, public.mock_sessions from public, anon, authenticated;
grant select, insert, update, delete on public.users, public.jobs, public.mock_sessions to service_role;

insert into storage.buckets (id, name, public, allowed_mime_types)
values ('jewel-studio-private', 'jewel-studio-private', false, array['image/png', 'text/plain'])
on conflict (id) do nothing;
-- Never silently convert a pre-existing public bucket containing other data.
do $$
begin
    if exists (select 1 from storage.buckets where id = 'jewel-studio-private' and public) then
        raise exception 'jewel-studio-private must be a private bucket';
    end if;
end $$;

commit;
notify pgrst, 'reload schema';
