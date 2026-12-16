begin;

create table if not exists public.shop_entitlements (
    shop_id text primary key references public.shops(id),
    expires_at bigint not null
);
alter table public.shop_entitlements enable row level security;
revoke all on public.shop_entitlements from public, anon, authenticated, service_role;
grant select on public.shop_entitlements to service_role;

create or replace function public.catalog_wallet(p_owner text)
returns jsonb language plpgsql set search_path='' as $$
declare v_balance integer;
begin
    if coalesce(p_owner,'')='' then raise exception 'Owner required'; end if;
    insert into public.wallets(owner_id,balance) values(p_owner,0) on conflict(owner_id) do nothing;
    select balance into v_balance from public.wallets where owner_id=p_owner;
    return jsonb_build_object('balance',v_balance,'welcome_credits',10,
        'welcome_claimed',exists(select 1 from public.wallet_entries where owner_id=p_owner and kind='welcome'),
        'entries',coalesce((select jsonb_agg(e order by e.created_at desc,e.entry_id)
            from (select amount,kind,job_id,created_at,entry_id from public.wallet_entries
                  where owner_id=p_owner order by created_at desc,entry_id limit 50) e),'[]'::jsonb));
end $$;

create or replace function public.catalog_claim_welcome(p_owner text, p_phone text)
returns text language plpgsql set search_path='' as $$
begin
    if coalesce(p_owner,'')='' or coalesce(p_phone,'') !~ '^[+][1-9][0-9]{7,14}$' then
        raise exception 'Invalid verified account';
    end if;
    perform pg_advisory_xact_lock(hashtextextended('suite-onboard',0));
    if exists(select 1 from public.wallet_entries where owner_id=p_owner and kind='welcome') then
        return 'already_claimed';
    end if;
    if exists(select 1 from public.welcome_claims where phone=p_phone and owner_id<>p_owner) then
        return 'phone_claimed';
    end if;
    insert into public.welcome_claims(phone,owner_id) values(p_phone,p_owner) on conflict(phone) do nothing;
    insert into public.wallets(owner_id,balance) values(p_owner,10)
        on conflict(owner_id) do update set balance=wallets.balance+10;
    insert into public.wallet_entries(entry_id,owner_id,amount,kind) values('welcome:'||p_owner,p_owner,10,'welcome');
    return 'granted';
end $$;

create or replace function public.suite_save_shop(p_shop jsonb,p_lead jsonb)
returns void language plpgsql set search_path='' as $$
declare v_uid text := p_shop->>'owner_id';
begin
    if coalesce(v_uid,'')='' or p_lead->>'owner_id' is distinct from v_uid then
        raise exception 'Invalid owner';
    end if;
    insert into public.shops(id,shop_id,owner_id,data,created_at)
    values(p_shop->>'id',p_shop->>'shop_id',v_uid,p_shop->>'data',(p_shop->>'created_at')::bigint)
    on conflict(id) do update set data=excluded.data;
    insert into public.owner_leads(id,shop_id,owner_id,data,created_at)
    values(p_lead->>'id',p_lead->>'shop_id',v_uid,p_lead->>'data',(p_lead->>'created_at')::bigint)
    on conflict(id) do update set data=excluded.data;
end $$;

revoke all on function public.suite_onboard(jsonb,jsonb,text) from public, anon, authenticated, service_role;
revoke all on function public.catalog_claim_welcome(text,text), public.suite_save_shop(jsonb,jsonb) from public, anon, authenticated;
grant execute on function public.catalog_claim_welcome(text,text), public.suite_save_shop(jsonb,jsonb) to service_role;
commit;
notify pgrst,'reload schema';
