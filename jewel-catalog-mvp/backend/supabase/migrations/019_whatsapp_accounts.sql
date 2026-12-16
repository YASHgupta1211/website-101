-- Apply after 018. WhatsApp image requests: one account per phone number,
-- 2 welcome credits once per number, and the chat state the bot needs.
-- Additive only: existing wallets, ledger entries and email claims are unchanged.
begin;

-- One welcome claim per phone number (SHA-256 of the E.164 number), like onboarding_emails.
create table if not exists public.onboarding_phones (
    phone_key text primary key check (phone_key ~ '^[0-9a-f]{64}$'),
    owner_id text not null
);
create index if not exists onboarding_phones_owner on public.onboarding_phones(owner_id);

-- The bot's place in each chat. phone is needed to reply; the table is backend-only.
create table if not exists public.whatsapp_conversations (
    wa_key text primary key check (wa_key ~ '^[0-9a-f]{64}$'),
    owner_id text not null,
    phone text not null,
    state text not null default 'idle',
    answers_json text not null default '{}',
    image_path text,
    request_id text,
    job_id text,
    delivery_attempts integer not null default 0,
    updated_at bigint not null default 0
);
create index if not exists whatsapp_conversations_waiting
    on public.whatsapp_conversations(updated_at) where state='generating';
create index if not exists whatsapp_conversations_image on public.whatsapp_conversations(image_path);

-- Meta can deliver the same message more than once; each id is handled once.
create table if not exists public.whatsapp_messages (
    message_id text primary key,
    received_at bigint not null
);
create index if not exists whatsapp_messages_received on public.whatsapp_messages(received_at);

alter table public.onboarding_phones enable row level security;
alter table public.whatsapp_conversations enable row level security;
alter table public.whatsapp_messages enable row level security;
revoke all on public.onboarding_phones, public.whatsapp_conversations, public.whatsapp_messages
    from public, anon, authenticated;
grant select, insert on public.onboarding_phones to service_role;
grant select, insert, update, delete on public.whatsapp_conversations, public.whatsapp_messages to service_role;

-- Same staged rewards as 017, with a phone number as an alternative first claim:
-- 2 credits for a new email or a new phone number (once each, never both on one account),
-- then up to 5 in total with a verified phone and a completed profile.
create or replace function public.catalog_reconcile_contact_credits(
    p_owner text, p_email_key text, p_phone_key text, p_phone_verified boolean
) returns jsonb language plpgsql set search_path='' as $$
declare
    v_email_owned boolean := false;
    v_phone_owned boolean := false;
    v_profile_earned boolean;
    v_entries jsonb;
    v_previous integer;
    v_awarded integer := 0;
    v_kind text;
    v_target integer;
    v_amount integer;
begin
    if coalesce(p_owner,'')='' or (p_email_key is null and p_phone_key is null)
            or coalesce(p_email_key,'0'::text) !~ '^([0-9a-f]{64}|0)$'
            or coalesce(p_phone_key,'0'::text) !~ '^([0-9a-f]{64}|0)$' then
        raise exception 'Invalid verified account';
    end if;

    perform pg_advisory_xact_lock(hashtextextended('suite-onboard',0));
    if p_email_key is not null then
        insert into public.onboarding_emails(email_key,owner_id) values(p_email_key,p_owner)
            on conflict(email_key) do nothing;
        select owner_id=p_owner into v_email_owned from public.onboarding_emails where email_key=p_email_key;
    end if;
    if p_phone_key is not null then
        insert into public.onboarding_phones(phone_key,owner_id) values(p_phone_key,p_owner)
            on conflict(phone_key) do nothing;
        select owner_id=p_owner into v_phone_owned from public.onboarding_phones where phone_key=p_phone_key;
    end if;

    select coalesce(jsonb_object_agg(kind,amount),'{}'::jsonb), coalesce(sum(amount),0)
        into v_entries, v_previous
        from (
            select kind,sum(amount) as amount from public.wallet_entries
            where owner_id=p_owner and kind in ('welcome','onboarding_email','onboarding_profile',
                'onboarding_phone','onboarding_whatsapp','onboarding_email_topup',
                'onboarding_profile_topup','onboarding_whatsapp_topup')
            group by kind
        ) as awards;
    if v_entries ? 'welcome' then
        return jsonb_build_object('awarded',0,'profile_credits_remaining',0,'milestones',jsonb_build_object(
            'email','legacy','whatsapp','legacy','profile','legacy','phone','legacy'));
    end if;

    v_profile_earned := v_entries ? 'onboarding_profile' and v_previous>=5;
    if v_email_owned or v_phone_owned then
        if coalesce(p_phone_verified,false) then
            v_profile_earned := v_profile_earned or exists(
                select 1 from public.users where uid=p_owner and name_confirmed
                    and btrim(name)<>'' and btrim(city)<>'' and btrim(studio_role)<>''
                    and (studio_role='personal' or btrim(business)<>'')
            );
        end if;
        for v_kind, v_target in
            select kind,target from (values
                (case when v_email_owned then 'onboarding_email' else 'onboarding_whatsapp' end,2,true),
                ('onboarding_profile',5,v_profile_earned)
            ) as milestones(kind,target,eligible) where eligible order by target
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
        case when v_email_owned or v_phone_owned then greatest(0,5-v_previous-v_awarded) else 0 end,
        'milestones',jsonb_build_object(
        'email',case when v_email_owned then 'earned' when p_email_key is not null then 'already_used' else 'unavailable' end,
        'whatsapp',case when v_phone_owned then 'earned' when p_phone_key is not null then 'already_used' else 'unavailable' end,
        'profile',case when v_profile_earned then 'earned' else 'pending' end,
        'phone',case when v_entries ? 'onboarding_phone' then 'earned' else 'unavailable' end
    ));
end $$;

-- Email-only claims (the 015-017 functions) now use the same rules, so an account that
-- earned its first credits on WhatsApp is never paid again for adding an email.
create or replace function public.catalog_reconcile_profile_credits(
    p_owner text, p_email_key text, p_phone_verified boolean
) returns jsonb language sql set search_path='' as $$
    select public.catalog_reconcile_contact_credits(p_owner,p_email_key,null,p_phone_verified)
$$;

revoke all on function public.catalog_reconcile_contact_credits(text,text,text,boolean),
    public.catalog_reconcile_profile_credits(text,text,boolean) from public,anon,authenticated;
grant execute on function public.catalog_reconcile_contact_credits(text,text,text,boolean),
    public.catalog_reconcile_profile_credits(text,text,boolean) to service_role;

commit;
notify pgrst, 'reload schema';
