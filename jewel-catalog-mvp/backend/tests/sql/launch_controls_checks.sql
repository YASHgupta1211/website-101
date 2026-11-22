-- Run only in an isolated database named pilot_sql after migrations 001-003.
begin;
do $$
declare
    request jsonb := jsonb_build_object(
        'job_id','pilot-sql-1','owner_id','pilot-sql-owner','status','received',
        'image_path','synthetic.png','filename','synthetic.png','created_at','',
        'preferences_json','{}','request_key','pilot-sql-reference',
        'request_hash','synthetic-hash','source_ready',true,'generation_mode','mock');
    reserved jsonb;
    duplicate jsonb;
    first_claim jsonb;
    next_claim jsonb;
    blocked boolean := false;
begin
    if current_database() <> 'pilot_sql' then
        raise exception 'Use the isolated pilot_sql test database';
    end if;
    reserved := public.catalog_reserve(request,5,50,0,10);
    if not (reserved->>'created')::boolean then raise exception 'Reservation was not created'; end if;
    if (reserved->'job'->>'submitted_at')::bigint < 1000000000 then raise exception 'Invalid epoch clock'; end if;
    duplicate := public.catalog_reserve(request,0,0,1000,1);
    if (duplicate->>'created')::boolean then raise exception 'Duplicate created another job'; end if;
    begin
        perform public.catalog_reserve(request || '{"request_hash":"different"}'::jsonb,5,50,0,10);
    exception when sqlstate 'PT409' then blocked := true;
    end;
    if not blocked then raise exception 'Different content reused a request reference'; end if;
    blocked := false;
    begin
        perform public.catalog_reserve(request || '{"job_id":"pilot-sql-extra","request_key":"pilot-sql-extra"}'::jsonb,1,50,0,10);
    exception when sqlstate 'PT429' then blocked := sqlerrm='DAILY_LIMIT';
    end;
    if not blocked then raise exception 'Daily quota was not enforced'; end if;
    blocked := false;
    begin
        perform public.catalog_reserve(request || '{"job_id":"pilot-sql-global","request_key":"pilot-sql-global","owner_id":"another-owner"}'::jsonb,5,1,0,10);
    exception when sqlstate 'PT429' then blocked := sqlerrm='GLOBAL_LIMIT';
    end;
    if not blocked then raise exception 'Global quota was not enforced'; end if;
    first_claim := public.catalog_claim('pilot-sql-1',120);
    if first_claim->>'status' <> 'processing' then raise exception 'Claim failed'; end if;
    if public.catalog_claim('pilot-sql-1',120) is not null then raise exception 'Unexpired job claimed twice'; end if;
    perform public.catalog_renew('pilot-sql-1',first_claim->>'lease_token',-2);
    next_claim := public.catalog_claim('pilot-sql-1',120);
    if next_claim->>'lease_token' = first_claim->>'lease_token' then raise exception 'Expired lease was not replaced'; end if;
    if public.catalog_finish('pilot-sql-1',first_claim->>'lease_token','completed',null) then raise exception 'Stale worker changed a job'; end if;
    if not public.catalog_finish('pilot-sql-1',next_claim->>'lease_token','mock_completed',null) then raise exception 'Current worker could not finish'; end if;
    insert into public.jobs(job_id,status,image_path,generation_mode,lease_until)
    values('pilot-interrupted-real','processing','synthetic.png','real',0);
    if public.catalog_claim('pilot-interrupted-real',120) is not null then raise exception 'Interrupted real job was replayed'; end if;
    if (select status from public.jobs where job_id='pilot-interrupted-real') <> 'failed' then raise exception 'Interrupted real job not marked failed'; end if;
    if has_function_privilege('anon','public.catalog_reserve(jsonb,integer,integer,integer,integer)','execute') then raise exception 'Anonymous role can reserve jobs'; end if;
    if has_table_privilege('authenticated','public.jobs','select') then raise exception 'Browser role can read private jobs'; end if;
    raise notice 'PASS real PostgreSQL reservations, idempotency, quotas, leases, stale workers, interruption handling, and role permissions';
end $$;
rollback;
