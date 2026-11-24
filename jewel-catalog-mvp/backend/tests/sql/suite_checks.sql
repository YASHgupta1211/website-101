-- Run after migrations 001-005 in isolated pilot_sql only.
begin;
do $$
declare
    shop jsonb := jsonb_build_object('id','suite-shop','shop_id','suite-shop','owner_id','suite-owner','data','{"slug":"suite-shop","name":"Test Shop","published":false}','created_at',1);
    lead jsonb := jsonb_build_object('id','suite-owner','shop_id','suite-shop','owner_id','suite-owner','data','{}','created_at',1);
    callback jsonb := jsonb_build_object('id','suite-callback','shop_id','suite-shop','owner_id','suite-customer','data','{"product_id":"product"}','created_at',extract(epoch from clock_timestamp())::bigint);
    result jsonb;
begin
    if current_database()<>'pilot_sql' then raise exception 'Use isolated pilot_sql'; end if;
    if (public.catalog_wallet('suite-customer')->>'balance')::int<>0 then raise exception 'Customer got welcome credits'; end if;
    perform public.suite_onboard(shop,lead,'+919999999991');
    perform public.suite_onboard(shop,lead,'+919999999991');
    if (public.catalog_wallet('suite-owner')->>'balance')::int<>10 then raise exception 'Onboarding bonus is not exactly once'; end if;
    if (select count(*) from public.wallet_entries where owner_id='suite-owner' and kind='welcome')<>1 then raise exception 'Repeated welcome entry'; end if;
    result:=public.suite_onboard(shop||'{"id":"other-shop","owner_id":"other-owner"}'::jsonb,lead||'{"id":"other-owner","owner_id":"other-owner"}'::jsonb,'+919999999991');
    if not (result->>'conflict')::boolean then raise exception 'Phone reuse was allowed'; end if;
    if exists(select 1 from public.shops where owner_id='other-owner') then raise exception 'Conflicting onboarding was partially committed'; end if;
    update public.wallets set balance=7 where owner_id='suite-owner';
    perform public.suite_onboard(shop,lead,'+919999999991');
    if (public.catalog_wallet('suite-owner')->>'balance')::int<>7 then raise exception 'Balance was reset'; end if;
    perform public.suite_callback(callback);
    perform public.suite_callback(callback);
    if (select count(*) from public.callbacks where owner_id='suite-customer')<>1 then raise exception 'Duplicate callback recorded'; end if;
    for i in 2..5 loop perform public.suite_callback(callback||jsonb_build_object('id','callback-'||i)); end loop;
    result:=public.suite_callback(callback||'{"id":"callback-six"}'::jsonb);
    if not (result->>'limited')::boolean then raise exception 'Callback throttle failed'; end if;
    if has_table_privilege('anon','public.shop_customers','select') or has_table_privilege('authenticated','public.owner_leads','select') then raise exception 'Private leads exposed'; end if;
    if has_function_privilege('anon','public.suite_onboard(jsonb,jsonb,text)','execute') then raise exception 'Public grant function exposed'; end if;
    raise notice 'Suite SQL checks passed';
end $$;
rollback;
