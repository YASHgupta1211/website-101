-- Isolated PostgreSQL only; all fixtures roll back.
begin;
do $$
declare
    w jsonb;
    request jsonb := jsonb_build_object('job_id','wallet-sql-1','owner_id','wallet-sql-owner',
        'image_path','','filename','synthetic.png','created_at','','preferences_json','{}',
        'request_key','wallet-sql-key','request_hash','hash','source_ready',true,'generation_mode','real');
    saved jsonb;
    claim jsonb;
    blocked boolean := false;
begin
    if current_database()<>'pilot_sql' then raise exception 'Use isolated pilot_sql database'; end if;
    w := public.catalog_wallet('wallet-sql-owner');
    w := public.catalog_wallet('wallet-sql-owner');
    if (w->>'balance')::int<>10 or jsonb_array_length(w->'entries')<>1 then raise exception 'Welcome must grant exactly once'; end if;
    saved := public.catalog_reserve(request,null,null,0,100);
    saved := public.catalog_reserve(request,null,null,0,100);
    if (public.catalog_wallet('wallet-sql-owner')->>'balance')::int<>9 then raise exception 'Duplicate charged twice'; end if;
    claim := public.catalog_claim('wallet-sql-1',120);
    if public.catalog_finish('wallet-sql-1','wrong','failed',null) then raise exception 'Stale token accepted'; end if;
    perform public.catalog_finish('wallet-sql-1',claim->>'lease_token','failed',null);
    perform public.catalog_finish('wallet-sql-1',claim->>'lease_token','failed',null);
    if (public.catalog_wallet('wallet-sql-owner')->>'balance')::int<>10 then raise exception 'Refund not exactly once'; end if;
    for i in 2..11 loop
        perform public.catalog_reserve(request||jsonb_build_object('job_id','wallet-sql-'||i,'request_key','wallet-sql-key-'||i),null,null,0,100);
    end loop;
    begin
        perform public.catalog_reserve(request||'{"job_id":"wallet-sql-excess","request_key":"wallet-sql-excess"}'::jsonb,null,null,0,100);
    exception when sqlstate 'PT402' then blocked:=true;
    end;
    if not blocked then raise exception 'Overdraft accepted'; end if;
    claim := public.catalog_claim('wallet-sql-2',120);
    perform public.catalog_finish('wallet-sql-2',claim->>'lease_token','completed',null);
    update public.jobs set deleted_at=1 where job_id='wallet-sql-2';
    if (public.catalog_wallet('wallet-sql-owner')->>'balance')::int<>0 then raise exception 'Deletion refunded completed image'; end if;
    if (public.catalog_wallet('wallet-sql-other')->>'balance')::int<>10 then raise exception 'Account isolation failed'; end if;
    if has_table_privilege('anon','public.wallets','select') or has_table_privilege('authenticated','public.wallet_entries','insert') then raise exception 'Browser wallet grants found'; end if;
    if has_function_privilege('anon','public.catalog_wallet(text)','execute') then raise exception 'Browser wallet RPC exposed'; end if;
    raise notice 'Wallet SQL checks passed';
end $$;
rollback;
