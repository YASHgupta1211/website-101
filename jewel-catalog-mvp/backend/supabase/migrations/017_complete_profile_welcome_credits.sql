-- Apply after 016. The last three welcome credits require a verified phone and completed profile.
begin;

create or replace function public.catalog_reconcile_profile_credits(
    p_owner text, p_email_key text, p_phone_verified boolean
) returns jsonb language plpgsql set search_path='' as $$
declare
    v_email_owned boolean;
    v_profile_earned boolean;
    v_entries jsonb;
    v_previous integer;
    v_awarded integer := 0;
    v_kind text;
    v_target integer;
    v_amount integer;
begin
    if coalesce(p_owner,'')='' or coalesce(p_email_key,'') !~ '^[0-9a-f]{64}$' then
        raise exception 'Invalid verified account';
    end if;

    perform pg_advisory_xact_lock(hashtextextended('suite-onboard',0));
    insert into public.onboarding_emails(email_key,owner_id) values(p_email_key,p_owner)
        on conflict(email_key) do nothing;
    select owner_id=p_owner into v_email_owned from public.onboarding_emails where email_key=p_email_key;

    select coalesce(jsonb_object_agg(kind,amount),'{}'::jsonb), coalesce(sum(amount),0)
        into v_entries, v_previous
        from (
            select kind,sum(amount) as amount from public.wallet_entries
            where owner_id=p_owner and kind in ('welcome','onboarding_email','onboarding_profile',
                'onboarding_phone','onboarding_email_topup','onboarding_profile_topup')
            group by kind
        ) as awards;
    if v_entries ? 'welcome' then
        return jsonb_build_object('awarded',0,'profile_credits_remaining',0,'milestones',jsonb_build_object(
            'email','legacy','profile','legacy','phone','legacy'));
    end if;

    v_profile_earned := v_entries ? 'onboarding_profile' and v_previous>=5;
    if v_email_owned then
        if coalesce(p_phone_verified,false) then
            v_profile_earned := v_profile_earned or exists(
                select 1 from public.users where uid=p_owner and name_confirmed
                    and btrim(name)<>'' and btrim(city)<>'' and btrim(studio_role)<>''
                    and (studio_role='personal' or btrim(business)<>'')
            );
        end if;
        for v_kind, v_target in
            select kind,target from (values ('onboarding_email',2,true),('onboarding_profile',5,v_profile_earned))
                as milestones(kind,target,eligible) where eligible order by target
        loop
            v_amount := v_target-v_previous-v_awarded;
            if v_amount>0 then
                if v_entries ? v_kind then
                    v_kind := v_kind||'_topup';
                end if;
                insert into public.wallet_entries(entry_id,owner_id,amount,kind)
                    values(v_kind||':'||p_owner,p_owner,v_amount,v_kind);
                v_awarded := v_awarded+v_amount;
            end if;
        end loop;
    end if;

    if v_awarded>0 then
        insert into public.wallets(owner_id,balance) values(p_owner,v_awarded)
            on conflict(owner_id) do update set balance=wallets.balance+excluded.balance;
    end if;
    return jsonb_build_object('awarded',v_awarded,'profile_credits_remaining',
        case when v_email_owned then greatest(0,5-v_previous-v_awarded) else 0 end,
        'milestones',jsonb_build_object(
        'email',case when v_email_owned then 'earned' else 'already_used' end,
        'profile',case when v_profile_earned then 'earned' else 'pending' end,
        'phone',case when v_entries ? 'onboarding_phone' then 'earned' else 'unavailable' end
    ));
end $$;

-- The 016 API can still grant email credits during rollout, with no phone proof.
create or replace function public.catalog_reconcile_profile_credits(
    p_owner text, p_email_key text
) returns jsonb language sql set search_path='' as $$
    select public.catalog_reconcile_profile_credits(p_owner,p_email_key,false)
$$;

-- The 015 API supplied the linked phone from the verified Firebase token.
create or replace function public.catalog_reconcile_onboarding(
    p_owner text, p_email_key text, p_phone text, p_phone_enabled boolean
) returns jsonb language sql set search_path='' as $$
    select public.catalog_reconcile_profile_credits(
        p_owner,p_email_key,coalesce(p_phone ~ '^[+][1-9][0-9]{7,14}$',false))
$$;

revoke all on function public.catalog_reconcile_profile_credits(text,text,boolean),
    public.catalog_reconcile_profile_credits(text,text),
    public.catalog_reconcile_onboarding(text,text,text,boolean) from public,anon,authenticated;
grant execute on function public.catalog_reconcile_profile_credits(text,text,boolean),
    public.catalog_reconcile_profile_credits(text,text),
    public.catalog_reconcile_onboarding(text,text,text,boolean) to service_role;

commit;
notify pgrst, 'reload schema';
