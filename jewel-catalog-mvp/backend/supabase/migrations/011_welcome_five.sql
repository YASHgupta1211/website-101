-- Keep past welcome claims and wallet balances intact.
begin;

alter table public.wallets alter column balance set default 0;

create or replace function public.catalog_wallet(p_owner text)
returns jsonb language plpgsql set search_path='' as $$
declare v_balance integer;
begin
    if coalesce(p_owner,'')='' then raise exception 'Owner required'; end if;
    insert into public.wallets(owner_id,balance) values(p_owner,0) on conflict(owner_id) do nothing;
    select balance into v_balance from public.wallets where owner_id=p_owner;
    return jsonb_build_object('balance',v_balance,'welcome_credits',5,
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
    insert into public.wallets(owner_id,balance) values(p_owner,5)
        on conflict(owner_id) do update set balance=wallets.balance+5;
    insert into public.wallet_entries(entry_id,owner_id,amount,kind) values('welcome:'||p_owner,p_owner,5,'welcome');
    return 'granted';
end $$;

commit;
notify pgrst, 'reload schema';
