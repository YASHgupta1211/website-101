-- Apply after 004. Keeps existing balances; new credits require verified owner onboarding.
begin;
do $$
declare t text; first_install boolean := to_regclass('public.legacy_owners') is null;
begin
    foreach t in array array['shops','products','collections','shop_customers','favourites','callbacks','owner_leads','legacy_owners'] loop
        execute format('create table if not exists public.%I(id text primary key,shop_id text not null,owner_id text not null,data text not null default ''{}'',created_at bigint not null)',t);
        execute format('create index if not exists %I on public.%I(shop_id,owner_id)',t||'_tenant',t);
        execute format('alter table public.%I enable row level security',t);
        execute format('revoke all on public.%I from public,anon,authenticated',t);
        execute format('grant select,insert,update,delete on public.%I to service_role',t);
    end loop;
    if first_install then
        insert into public.legacy_owners(id,shop_id,owner_id,data,created_at)
        select distinct owner_id,'',owner_id,'{}',extract(epoch from clock_timestamp())::bigint
        from public.wallet_entries where kind='welcome';
    end if;
end $$;
create unique index if not exists shops_owner on public.shops(owner_id);
create unique index if not exists shops_slug on public.shops((data::jsonb->>'slug'));
create table if not exists public.welcome_claims(phone text primary key,owner_id text not null);
alter table public.welcome_claims enable row level security;
revoke all on public.welcome_claims from public,anon,authenticated;
grant select,insert,update,delete on public.welcome_claims to service_role;
alter table public.wallets alter column balance set default 0;

-- Retains the same response/API but never grants credits just for viewing a wallet.
create or replace function public.catalog_wallet(p_owner text)
returns jsonb language plpgsql set search_path='' as $$
declare v_wallet public.wallets;
begin
    if p_owner is null or length(p_owner)=0 then raise exception 'Owner required'; end if;
    insert into public.wallets(owner_id,balance) values(p_owner,0) on conflict(owner_id) do nothing;
    select * into v_wallet from public.wallets where owner_id=p_owner;
    return jsonb_build_object('balance',v_wallet.balance,'welcome_credits',10,
        'entries',coalesce((select jsonb_agg(e order by e.created_at desc,e.entry_id)
        from (select amount,kind,job_id,created_at,entry_id from public.wallet_entries
              where owner_id=p_owner order by created_at desc,entry_id limit 50) e),'[]'::jsonb));
end $$;

-- Invoked only by backend after verifying linked Google + phone and consent.
create or replace function public.suite_onboard(p_shop jsonb,p_lead jsonb,p_phone text)
returns jsonb language plpgsql set search_path='' as $$
declare v_uid text := p_shop->>'owner_id'; v_existing text;
begin
    if v_uid is null or p_phone is null or length(p_phone)<9 or p_lead->>'owner_id'<>v_uid then raise exception 'Invalid owner'; end if;
    perform pg_advisory_xact_lock(hashtextextended('suite-onboard',0));
    select owner_id into v_existing from public.welcome_claims where phone=p_phone;
    if found and v_existing<>v_uid then return '{"conflict":true}'::jsonb; end if;
    insert into public.welcome_claims(phone,owner_id) values(p_phone,v_uid) on conflict(phone) do nothing;
    perform public.catalog_wallet(v_uid);
    if not exists(select 1 from public.wallet_entries where owner_id=v_uid and kind='welcome') then
        update public.wallets set balance=balance+10 where owner_id=v_uid;
        insert into public.wallet_entries(entry_id,owner_id,amount,kind) values('welcome:'||v_uid,v_uid,10,'welcome');
    end if;
    insert into public.shops(id,shop_id,owner_id,data,created_at)
    values(p_shop->>'id',p_shop->>'shop_id',v_uid,p_shop->>'data',(p_shop->>'created_at')::bigint)
    on conflict(id) do update set data=excluded.data;
    insert into public.owner_leads(id,shop_id,owner_id,data,created_at)
    values(p_lead->>'id',p_lead->>'shop_id',v_uid,p_lead->>'data',(p_lead->>'created_at')::bigint)
    on conflict(id) do update set data=excluded.data;
    return '{"conflict":false}'::jsonb;
end $$;

create or replace function public.suite_callback(p_record jsonb)
returns jsonb language plpgsql set search_path='' as $$
begin
    perform pg_advisory_xact_lock(hashtextextended('callback:'||(p_record->>'owner_id'),0));
    if exists(select 1 from public.callbacks where id=p_record->>'id') then return '{"limited":false}'::jsonb; end if;
    if (select count(*) from public.callbacks where shop_id=p_record->>'shop_id'
        and owner_id=p_record->>'owner_id' and created_at>extract(epoch from clock_timestamp())::bigint-86400)>=5 then
        return '{"limited":true}'::jsonb;
    end if;
    insert into public.callbacks(id,shop_id,owner_id,data,created_at)
    values(p_record->>'id',p_record->>'shop_id',p_record->>'owner_id',p_record->>'data',(p_record->>'created_at')::bigint);
    return '{"limited":false}'::jsonb;
end $$;
revoke all on function public.catalog_wallet(text),public.suite_onboard(jsonb,jsonb,text),public.suite_callback(jsonb) from public,anon,authenticated;
grant execute on function public.catalog_wallet(text),public.suite_onboard(jsonb,jsonb,text),public.suite_callback(jsonb) to service_role;
commit;
notify pgrst,'reload schema';
