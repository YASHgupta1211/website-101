-- Atomic quotas, duplicate submission protection, and leased persistent jobs.
begin;
alter table public.jobs add column if not exists deleted_at bigint not null default 0;
alter table public.jobs add column if not exists purged_at bigint not null default 0;
alter table public.jobs add column if not exists request_key text;
alter table public.jobs add column if not exists request_hash text;
alter table public.jobs add column if not exists submitted_at bigint not null default 0;
alter table public.jobs add column if not exists source_ready boolean not null default true;
alter table public.jobs add column if not exists generation_mode text not null default 'mock';
alter table public.jobs add column if not exists attempts integer not null default 0;
alter table public.jobs add column if not exists lease_token text;
alter table public.jobs add column if not exists lease_until bigint not null default 0;
alter table public.jobs add column if not exists available_at bigint not null default 0;
alter table public.jobs add column if not exists error_code text;
create unique index if not exists jobs_owner_request on public.jobs(owner_id, request_key) where request_key is not null;
create index if not exists jobs_pending on public.jobs(status, available_at, lease_until);

create or replace function public.catalog_reserve(p_job jsonb, p_daily_user integer, p_daily_global integer, p_interval integer, p_active_user integer)
returns jsonb language plpgsql set search_path = '' as $$
declare
    existing public.jobs;
    saved public.jobs;
    v_now_epoch bigint := extract(epoch from clock_timestamp())::bigint;
    day_start bigint;
begin
    -- Serialize reservations so concurrent requests cannot exceed global quotas.
    perform pg_advisory_xact_lock(715901);
    day_start := v_now_epoch - mod(v_now_epoch, 86400);
    if p_job->>'request_key' is not null then
        select * into existing from public.jobs where owner_id=p_job->>'owner_id' and request_key=p_job->>'request_key';
        if found then
            if existing.deleted_at>0 or existing.request_hash is distinct from p_job->>'request_hash' then
                raise sqlstate 'PT409' using message='IDEMPOTENCY_MISMATCH';
            end if;
            return jsonb_build_object('job', to_jsonb(existing), 'created', false);
        end if;
    end if;
    if (select count(*) from public.jobs where owner_id=p_job->>'owner_id' and submitted_at>=day_start)>=p_daily_user then
        raise sqlstate 'PT429' using message='DAILY_LIMIT';
    end if;
    if (select count(*) from public.jobs where submitted_at>=day_start)>=p_daily_global then
        raise sqlstate 'PT429' using message='GLOBAL_LIMIT';
    end if;
    if exists(select 1 from public.jobs where owner_id=p_job->>'owner_id' and submitted_at>v_now_epoch-p_interval) then
        raise sqlstate 'PT429' using message='RATE_LIMIT';
    end if;
    if (select count(*) from public.jobs where owner_id=p_job->>'owner_id' and status in ('received','queued','processing'))>=p_active_user then
        raise sqlstate 'PT429' using message='ACTIVE_LIMIT';
    end if;
    insert into public.jobs(job_id,status,image_path,preferences_json,owner_id,filename,created_at,request_key,request_hash,submitted_at,source_ready,generation_mode)
    values(p_job->>'job_id','received',p_job->>'image_path',p_job->>'preferences_json',p_job->>'owner_id',p_job->>'filename',p_job->>'created_at',p_job->>'request_key',p_job->>'request_hash',v_now_epoch,coalesce((p_job->>'source_ready')::boolean,false),coalesce(p_job->>'generation_mode','mock'))
    returning * into saved;
    return jsonb_build_object('job',to_jsonb(saved),'created',true);
end $$;

create or replace function public.catalog_claim(p_job_id text default null, p_lease_seconds integer default 120)
returns jsonb language plpgsql set search_path = '' as $$
declare
    candidate public.jobs;
    v_now_epoch bigint := extract(epoch from clock_timestamp())::bigint;
begin
    update public.jobs set status='failed',error_code='INTERRUPTED_REAL_GENERATION',lease_token=null
    where status='processing' and generation_mode='real' and lease_until<v_now_epoch;
    update public.jobs set status='failed',error_code='UPLOAD_INTERRUPTED'
    where status in ('received','queued') and not source_ready and submitted_at<v_now_epoch-1800;
    select * into candidate from public.jobs
    where deleted_at=0 and source_ready and available_at<=v_now_epoch
      and (p_job_id is null or job_id=p_job_id)
      and (status in ('received','queued') or (status='processing' and lease_until<v_now_epoch and generation_mode='mock'))
    order by submitted_at,job_id for update skip locked limit 1;
    if not found then return null; end if;
    if candidate.attempts>=3 then
        update public.jobs set status='failed',error_code='RETRIES_EXHAUSTED' where job_id=candidate.job_id;
        return null;
    end if;
    update public.jobs set status='processing',attempts=attempts+1,
        lease_token=gen_random_uuid()::text,lease_until=v_now_epoch+p_lease_seconds
    where job_id=candidate.job_id returning * into candidate;
    return to_jsonb(candidate);
end $$;

create or replace function public.catalog_renew(p_job_id text,p_token text,p_lease_seconds integer default 120)
returns boolean language plpgsql set search_path = '' as $$
begin
    update public.jobs set lease_until=extract(epoch from clock_timestamp())::bigint+p_lease_seconds
    where job_id=p_job_id and lease_token=p_token and status='processing';
    return found;
end $$;
create or replace function public.catalog_finish(p_job_id text,p_token text,p_status text,p_error text default null)
returns boolean language plpgsql set search_path = '' as $$
begin
    if p_status not in ('completed','mock_completed','failed') then raise exception 'Invalid terminal status'; end if;
    update public.jobs set status=p_status,error_code=p_error,lease_token=null,lease_until=0
    where job_id=p_job_id and lease_token=p_token and status='processing';
    return found;
end $$;
create or replace function public.catalog_retry(p_job_id text,p_token text,p_delay integer)
returns void language sql set search_path = '' as $$
    update public.jobs set status='queued',lease_token=null,lease_until=0,
        available_at=extract(epoch from clock_timestamp())::bigint+p_delay
    where job_id=p_job_id and lease_token=p_token and status='processing';
$$;
revoke all on function public.catalog_reserve(jsonb,integer,integer,integer,integer),public.catalog_claim(text,integer),public.catalog_renew(text,text,integer),public.catalog_finish(text,text,text,text),public.catalog_retry(text,text,integer) from public,anon,authenticated;
grant execute on function public.catalog_reserve(jsonb,integer,integer,integer,integer),public.catalog_claim(text,integer),public.catalog_renew(text,text,integer),public.catalog_finish(text,text,text,text),public.catalog_retry(text,text,integer) to service_role;
commit;
notify pgrst, 'reload schema';
