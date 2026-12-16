-- Apply after 015. Reconcile welcome awards to two credits for verified email and five after profile completion.
begin;

create or replace function public.catalog_reconcile_profile_credits(
    p_owner text, p_email_key text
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
        return jsonb_build_object('awarded',0,'milestones',jsonb_build_object(
            'email','legacy','profile','legacy','phone','legacy'));
    end if;

    v_profile_earned := v_entries ? 'onboarding_profile';
    if v_email_owned then
        v_profile_earned := v_profile_earned or exists(
            select 1 from public.users where uid=p_owner and name_confirmed and name<>'' and city<>'' and studio_role<>''
        );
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
    return jsonb_build_object('awarded',v_awarded,'milestones',jsonb_build_object(
        'email',case when v_email_owned then 'earned' else 'already_used' end,
        'profile',case when v_profile_earned then 'earned' else 'pending' end,
        'phone',case when v_entries ? 'onboarding_phone' then 'earned' else 'unavailable' end
    ));
end $$;

-- In-flight requests from the old API must reconcile with the same policy during deployment.
create or replace function public.catalog_reconcile_onboarding(
    p_owner text, p_email_key text, p_phone text, p_phone_enabled boolean
) returns jsonb language sql set search_path='' as $$
    select public.catalog_reconcile_profile_credits(p_owner,p_email_key)
$$;

revoke all on function public.catalog_reconcile_profile_credits(text,text),
    public.catalog_reconcile_onboarding(text,text,text,boolean) from public,anon,authenticated;
grant execute on function public.catalog_reconcile_profile_credits(text,text),
    public.catalog_reconcile_onboarding(text,text,text,boolean) to service_role;

commit;
notify pgrst, 'reload schema';
