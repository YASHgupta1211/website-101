-- Apply after 007 before enabling real generation on updated API/workers.
-- Shared across workers using this database and provider account.
begin;
create table if not exists public.generation_dispatch (
    id integer primary key check(id=1), next_at bigint not null default 0
);
insert into public.generation_dispatch(id) values(1) on conflict do nothing;
alter table public.generation_dispatch enable row level security;
revoke all on public.generation_dispatch from public,anon,authenticated;
grant select,update on public.generation_dispatch to service_role;

create or replace function public.catalog_provider_claim(
    p_job_id text default null, p_concurrency integer default 1, p_interval integer default 6)
returns jsonb language plpgsql set search_path='' as $$
declare
    v_now bigint := floor(extract(epoch from clock_timestamp()))::bigint;
    v_next bigint;
    v_active integer;
    v_id text;
    v_job jsonb;
begin
    if p_concurrency is null or p_concurrency<1 or p_concurrency>20
        or p_interval is null or p_interval<0 or p_interval>3600 then
        raise exception 'Invalid provider queue settings';
    end if;
    -- Claim and pacing update are one transaction, even across API/worker hosts.
    select next_at into v_next from public.generation_dispatch where id=1 for update;
    update public.jobs set status='failed',error_code='INTERRUPTED_REAL_GENERATION',lease_token=null
        where status='processing' and generation_mode='real' and lease_until<v_now;
    update public.jobs set status='failed',error_code='UPLOAD_INTERRUPTED'
        where status in ('received','queued') and not source_ready and submitted_at<v_now-1800;
    select count(*) into v_active from public.jobs
        where status='processing' and generation_mode='real' and lease_until>=v_now;
    select job_id into v_id from public.jobs
        where deleted_at=0 and source_ready and status in ('received','queued','processing')
          and available_at<=v_now and (p_job_id is null or job_id=p_job_id)
          and (status in ('received','queued') or (status='processing' and lease_until<v_now and generation_mode='mock'))
          and (generation_mode!='real' or (v_next<=v_now and v_active<p_concurrency))
        order by submitted_at,job_id for update skip locked limit 1;
    if v_id is null then return null; end if;
    v_job := public.catalog_claim(v_id,120);
    if v_job->>'generation_mode'='real' then
        update public.generation_dispatch set next_at=case when p_interval=0 then 0
            else ceil(extract(epoch from clock_timestamp()))::bigint+p_interval end where id=1;
    end if;
    return v_job;
end $$;

create or replace function public.catalog_provider_retry(
    p_job_id text,p_token text,p_delay integer,p_exhausted boolean default false)
returns boolean language plpgsql set search_path='' as $$
declare
    v_until bigint := ceil(extract(epoch from clock_timestamp()))::bigint+p_delay;
    v_changed integer;
begin
    if p_delay is null or p_delay<1 or p_delay>3600 or p_exhausted is null then
        raise exception 'Invalid retry delay';
    end if;
    -- Use the same lock order as claims to avoid worker/429 deadlocks.
    perform 1 from public.generation_dispatch where id=1 for update;
    update public.jobs set status=case when p_exhausted then 'failed' else 'queued' end,
        error_code=case when p_exhausted then 'PROVIDER_RATE_LIMIT_EXHAUSTED' else 'PROVIDER_RATE_LIMIT' end,
        available_at=v_until,lease_token=null,lease_until=0
        where job_id=p_job_id and lease_token=p_token and status='processing';
    get diagnostics v_changed = row_count;
    if v_changed>0 then
        update public.generation_dispatch set next_at=greatest(next_at,v_until) where id=1;
    end if;
    return v_changed>0;
end $$;

revoke all on function public.catalog_provider_claim(text,integer,integer),
    public.catalog_provider_retry(text,text,integer,boolean) from public,anon,authenticated;
grant execute on function public.catalog_provider_claim(text,integer,integer),
    public.catalog_provider_retry(text,text,integer,boolean) to service_role;
commit;
notify pgrst,'reload schema';
