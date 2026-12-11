-- Backend-only shared recognition state, retained with its owner-scoped jobs.
alter table public.jobs add column if not exists photo_check text;
