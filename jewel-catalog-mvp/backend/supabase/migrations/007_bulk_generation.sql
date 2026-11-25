-- Durable bulk uploads; apply after 006. Existing single jobs remain ungrouped.
begin;
alter table public.jobs add column if not exists batch_id text;
create index if not exists jobs_owner_batch on public.jobs(owner_id,batch_id,created_at,job_id) where batch_id is not null;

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
    if (select count(distinct coalesce(batch_id,job_id)) from public.jobs where owner_id=p_job->>'owner_id' and status in ('received','queued','processing'))>=p_active_user then
        raise sqlstate 'PT429' using message='ACTIVE_LIMIT';
    end if;
    insert into public.jobs(job_id,status,image_path,preferences_json,owner_id,filename,created_at,request_key,request_hash,submitted_at,source_ready,generation_mode)
    values(p_job->>'job_id','received',p_job->>'image_path',p_job->>'preferences_json',p_job->>'owner_id',p_job->>'filename',p_job->>'created_at',p_job->>'request_key',p_job->>'request_hash',v_now_epoch,coalesce((p_job->>'source_ready')::boolean,false),coalesce(p_job->>'generation_mode','mock'))
    returning * into saved;
    return jsonb_build_object('job',to_jsonb(saved),'created',true);
end $$;

create or replace function public.catalog_reserve_batch(p_jobs jsonb, p_batch_id text, p_hash text,
    p_daily_user integer, p_daily_global integer, p_interval integer, p_active_user integer)
returns jsonb language plpgsql set search_path='' as $$
declare
    v_owner text := p_jobs->0->>'owner_id';
    v_count integer := jsonb_array_length(p_jobs);
    v_now bigint := extract(epoch from clock_timestamp())::bigint;
    v_day bigint;
    v_existing jsonb;
    v_item jsonb;
begin
    if v_owner is null or length(v_owner)=0 or v_count<1 or v_count>40 or p_batch_id is null
        or p_batch_id !~ '^[A-Za-z0-9_-]{16,96}$' or p_hash is null
        or exists(select 1 from jsonb_array_elements(p_jobs) j where j->>'owner_id' is distinct from v_owner)
    then raise exception 'Invalid batch'; end if;
    perform pg_advisory_xact_lock(715901);
    select jsonb_agg(to_jsonb(j) order by j.created_at,j.job_id) into v_existing
        from public.jobs j where j.owner_id=v_owner and j.batch_id=p_batch_id;
    if v_existing is not null then
        if jsonb_array_length(v_existing)<>v_count or exists(select 1 from jsonb_array_elements(v_existing) j
            where (j->>'deleted_at')::bigint>0 or j->>'request_hash' is distinct from p_hash)
        then raise sqlstate 'PT409' using message='IDEMPOTENCY_MISMATCH'; end if;
        return jsonb_build_object('jobs',v_existing,'created',false);
    end if;
    v_day := v_now-mod(v_now,86400);
    if (select count(*) from public.jobs where owner_id=v_owner and submitted_at>=v_day)+v_count>p_daily_user
    then raise sqlstate 'PT429' using message='DAILY_LIMIT'; end if;
    if (select count(*) from public.jobs where submitted_at>=v_day)+v_count>p_daily_global
    then raise sqlstate 'PT429' using message='GLOBAL_LIMIT'; end if;
    if p_interval>0 and exists(select 1 from public.jobs where owner_id=v_owner and submitted_at>v_now-p_interval)
    then raise sqlstate 'PT429' using message='RATE_LIMIT'; end if;
    if (select count(distinct coalesce(batch_id,job_id)) from public.jobs
        where owner_id=v_owner and status in ('received','queued','processing'))>=p_active_user
    then raise sqlstate 'PT429' using message='ACTIVE_LIMIT'; end if;
    for v_item in select value from jsonb_array_elements(p_jobs) loop
        insert into public.jobs(job_id,status,image_path,preferences_json,owner_id,filename,created_at,
            request_key,request_hash,submitted_at,source_ready,generation_mode,batch_id)
        values(v_item->>'job_id','received','',v_item->>'preferences_json',v_owner,v_item->>'filename',
            v_item->>'created_at',v_item->>'request_key',p_hash,v_now,false,v_item->>'generation_mode',p_batch_id);
    end loop;
    select jsonb_agg(to_jsonb(j) order by j.created_at,j.job_id) into v_existing
        from public.jobs j where j.owner_id=v_owner and j.batch_id=p_batch_id;
    return jsonb_build_object('jobs',v_existing,'created',true);
end $$;

create or replace function public.catalog_activate_batch(p_batch_id text,p_owner text)
returns void language plpgsql set search_path='' as $$
begin
    perform pg_advisory_xact_lock(hashtextextended('batch:'||p_owner||':'||p_batch_id,0));
    if exists(select 1 from public.jobs where batch_id=p_batch_id and owner_id=p_owner
        and status='received' and image_path='') then raise exception 'Batch sources are not ready'; end if;
    update public.jobs set source_ready=true where batch_id=p_batch_id and owner_id=p_owner and status='received';
end $$;

revoke all on function public.catalog_reserve(jsonb,integer,integer,integer,integer),
    public.catalog_reserve_batch(jsonb,text,text,integer,integer,integer,integer),
    public.catalog_activate_batch(text,text) from public,anon,authenticated;
grant execute on function public.catalog_reserve(jsonb,integer,integer,integer,integer),
    public.catalog_reserve_batch(jsonb,text,text,integer,integer,integer,integer),
    public.catalog_activate_batch(text,text) to service_role;
create or replace function public.catalog_cancel_batch_upload(p_batch_id text,p_owner text)
returns jsonb language plpgsql set search_path='' as $$
begin
    perform pg_advisory_xact_lock(hashtextextended('batch:'||p_owner||':'||p_batch_id,0));
    if not exists(select 1 from public.jobs where batch_id=p_batch_id and owner_id=p_owner)
       or exists(select 1 from public.jobs where batch_id=p_batch_id and owner_id=p_owner
                 and (source_ready or status not in ('received','queued','failed')))
    then return '{"cancelled":false}'::jsonb; end if;
    update public.jobs set status='failed',error_code='UPLOAD_CANCELLED'
      where batch_id=p_batch_id and owner_id=p_owner and not source_ready and status in ('received','queued');
    return '{"cancelled":true}'::jsonb;
end $$;
revoke all on function public.catalog_cancel_batch_upload(text,text) from public,anon,authenticated;
grant execute on function public.catalog_cancel_batch_upload(text,text) to service_role;

commit;
notify pgrst,'reload schema';
