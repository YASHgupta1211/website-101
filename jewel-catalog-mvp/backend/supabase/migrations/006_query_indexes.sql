-- Apply after 005. Non-destructive and rerunnable; no ownership/credit changes.
-- Pilot migration: ordinary index builds block writes while running. For a large live
-- database, use the concurrent-build procedure in docs/DATABASE_INDEXES.md.
begin;

create index if not exists jobs_claim_queue on public.jobs(submitted_at, job_id)
    where deleted_at=0 and source_ready and status in ('received','queued','processing');
create index if not exists jobs_expired_real on public.jobs(lease_until)
    where status='processing' and generation_mode='real';
create index if not exists jobs_incomplete_upload on public.jobs(submitted_at)
    where status in ('received','queued') and not source_ready;
create index if not exists jobs_owner_submitted on public.jobs(owner_id, submitted_at);
create index if not exists jobs_submitted on public.jobs(submitted_at);
create index if not exists jobs_owner_active on public.jobs(owner_id)
    where status in ('received','queued','processing');
create index if not exists jobs_owner_history on public.jobs(owner_id, created_at desc, job_id desc)
    where deleted_at=0;

create index if not exists products_shop_order on public.products(shop_id, created_at, id);
create index if not exists collections_shop_order on public.collections(shop_id, created_at, id);
create index if not exists shop_customers_shop_order on public.shop_customers(shop_id, created_at, id);
create index if not exists callbacks_shop_order on public.callbacks(shop_id, created_at, id);
create index if not exists callbacks_customer_order on public.callbacks(shop_id, owner_id, created_at, id);

-- The redundant active-status condition makes the partial queue predicate
-- explicit to the planner; claim eligibility, leases and ordering stay the same.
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
    where deleted_at=0 and source_ready and status in ('received','queued','processing')
      and available_at<=v_now_epoch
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


revoke all on function public.catalog_claim(text,integer) from public,anon,authenticated;
grant execute on function public.catalog_claim(text,integer) to service_role;
commit;
notify pgrst, 'reload schema';
