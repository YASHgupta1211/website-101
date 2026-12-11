-- Profile details and staged welcome credits. Apply after 014.
begin;

alter table public.users
    add column if not exists city text not null default '',
    add column if not exists studio_role text not null default '',
    add column if not exists age_range text not null default '',
    add column if not exists name_confirmed boolean not null default false,
    add column if not exists avatar_version text;

create table if not exists public.onboarding_emails (
    email_key text primary key,
    owner_id text not null
);
alter table public.onboarding_emails enable row level security;
revoke all on public.onboarding_emails from public, anon, authenticated;
grant select,insert on public.onboarding_emails to service_role;

create or replace function public.catalog_reconcile_onboarding(
    p_owner text, p_email_key text, p_phone text, p_phone_enabled boolean
) returns jsonb language plpgsql set search_path='' as $$
declare
    v_legacy boolean;
    v_email_owned boolean;
    v_profile_ready boolean;
    v_phone_owned boolean := false;
    v_awarded integer;
    v_earned jsonb;
begin
    if coalesce(p_owner,'')='' or coalesce(p_email_key,'') !~ '^[0-9a-f]{64}$' or
       (p_phone is not null and p_phone !~ '^[+][1-9][0-9]{7,14}$') then
        raise exception 'Invalid verified account';
    end if;
    perform pg_advisory_xact_lock(hashtextextended('suite-onboard',0));
    insert into public.onboarding_emails(email_key,owner_id) values(p_email_key,p_owner)
        on conflict(email_key) do nothing;
    select owner_id=p_owner into v_email_owned from public.onboarding_emails where email_key=p_email_key;
    select exists(select 1 from public.wallet_entries where owner_id=p_owner and kind='welcome') into v_legacy;

    if p_phone_enabled and p_phone is not null and (v_legacy or v_email_owned) and
       not exists(select 1 from public.wallet_entries where entry_id='onboarding_phone:'||p_owner) then
        insert into public.welcome_claims(phone,owner_id) values(p_phone,p_owner) on conflict(phone) do nothing;
        select owner_id=p_owner into v_phone_owned from public.welcome_claims where phone=p_phone;
    end if;
    if v_legacy then
        return jsonb_build_object('awarded',0,'milestones',jsonb_build_object('email','legacy','profile','legacy','phone','legacy'));
    end if;

    select exists(select 1 from public.users where uid=p_owner and name_confirmed and name<>'' and city<>'' and studio_role<>'')
        into v_profile_ready;
    with awarded as (
        insert into public.wallet_entries(entry_id,owner_id,amount,kind)
        select kind||':'||p_owner,p_owner,amount,kind from (values
            ('onboarding_email',1,v_email_owned),
            ('onboarding_profile',2,v_email_owned and v_profile_ready),
            ('onboarding_phone',2,v_phone_owned)
        ) as milestones(kind,amount,eligible) where eligible
        on conflict(entry_id) do nothing returning amount
    ) select coalesce(sum(amount),0) into v_awarded from awarded;

    if v_awarded>0 then
        insert into public.wallets(owner_id,balance) values(p_owner,v_awarded)
            on conflict(owner_id) do update set balance=wallets.balance+excluded.balance;
    end if;
    select coalesce(jsonb_object_agg(kind,true),'{}'::jsonb) into v_earned from public.wallet_entries
        where owner_id=p_owner and kind in ('onboarding_email','onboarding_profile','onboarding_phone');
    return jsonb_build_object('awarded',v_awarded,'milestones',jsonb_build_object(
        'email',case when v_earned ? 'onboarding_email' then 'earned' when not v_email_owned then 'already_used' else 'pending' end,
        'profile',case when v_earned ? 'onboarding_profile' then 'earned' else 'pending' end,
        'phone',case when v_earned ? 'onboarding_phone' then 'earned' when not p_phone_enabled then 'unavailable'
            when v_email_owned and p_phone is not null and not v_phone_owned then 'already_used' else 'pending' end
    ));
end $$;

create or replace function public.catalog_swap_profile_avatar(p_owner text, p_version text)
returns text language plpgsql set search_path='' as $$
declare v_previous text;
begin
    if p_version is not null and p_version !~ '^[0-9a-f]{32}$' then raise exception 'Invalid picture reference'; end if;
    select avatar_version into strict v_previous from public.users where uid=p_owner for update;
    update public.users set avatar_version=p_version where uid=p_owner;
    return v_previous;
end $$;

revoke all on function public.catalog_reconcile_onboarding(text,text,text,boolean),
    public.catalog_swap_profile_avatar(text,text) from public,anon,authenticated;
grant execute on function public.catalog_reconcile_onboarding(text,text,text,boolean),
    public.catalog_swap_profile_avatar(text,text) to service_role;
revoke execute on function public.catalog_claim_welcome(text,text),
    public.catalog_claim_email_welcome(text) from service_role;

commit;
notify pgrst, 'reload schema';
