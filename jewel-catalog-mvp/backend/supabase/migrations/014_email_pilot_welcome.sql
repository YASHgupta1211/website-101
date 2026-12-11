-- Allow the backend to grant welcome credits to an invited, email-verified UID.
-- Independent of checkout and shop-photo migrations 012 and 013.
begin;

create or replace function public.catalog_claim_email_welcome(p_owner text)
returns text language plpgsql set search_path='' as $$
begin
    if coalesce(btrim(p_owner),'')='' then raise exception 'Owner required'; end if;
    perform pg_advisory_xact_lock(hashtextextended('suite-onboard',0));
    if exists(select 1 from public.wallet_entries where owner_id=p_owner and kind='welcome') then
        return 'already_claimed';
    end if;
    insert into public.wallets(owner_id,balance) values(p_owner,5)
        on conflict(owner_id) do update set balance=wallets.balance+5;
    insert into public.wallet_entries(entry_id,owner_id,amount,kind)
        values('welcome:'||p_owner,p_owner,5,'welcome');
    return 'granted';
end $$;

revoke all on function public.catalog_claim_email_welcome(text) from public, anon, authenticated;
grant execute on function public.catalog_claim_email_welcome(text) to service_role;
commit;
notify pgrst, 'reload schema';
