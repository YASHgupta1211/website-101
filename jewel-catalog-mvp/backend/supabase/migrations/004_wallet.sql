-- Apply after 001-003. Additive; existing requests are not charged retroactively.
begin;
alter table public.jobs add column if not exists credit_state text not null default 'none';
create table if not exists public.wallets (
    owner_id text primary key,
    balance integer not null default 10 check (balance >= 0)
);
create table if not exists public.wallet_entries (
    entry_id text primary key, owner_id text not null,
    amount integer not null, kind text not null, job_id text,
    created_at bigint not null default extract(epoch from clock_timestamp())::bigint
);
create index if not exists wallet_entries_owner on public.wallet_entries(owner_id,created_at);
alter table public.wallets enable row level security;
alter table public.wallet_entries enable row level security;
revoke all on public.wallets,public.wallet_entries from public,anon,authenticated;
grant select,insert,update,delete on public.wallets,public.wallet_entries to service_role;

create or replace function public.catalog_wallet(p_owner text)
returns jsonb language plpgsql set search_path = '' as $$
declare v_wallet public.wallets;
begin
    if p_owner is null or length(p_owner)=0 then raise exception 'Owner required'; end if;
    insert into public.wallets(owner_id) values(p_owner)
        on conflict(owner_id) do nothing returning * into v_wallet;
    if found then
        insert into public.wallet_entries(entry_id,owner_id,amount,kind)
        values('welcome:'||p_owner,p_owner,10,'welcome');
    end if;
    select * into v_wallet from public.wallets where owner_id=p_owner;
    return jsonb_build_object('balance',v_wallet.balance,'welcome_credits',10,
        'entries',coalesce((select jsonb_agg(e order by e.created_at desc,e.entry_id)
        from (select amount,kind,job_id,created_at,entry_id from public.wallet_entries
              where owner_id=p_owner order by created_at desc,entry_id limit 50) e),'[]'::jsonb));
end $$;

create or replace function public.catalog_job_credits()
returns trigger language plpgsql set search_path = '' as $$
begin
    if TG_OP='INSERT' then
        -- Legacy records/imports and mock-only requests do not spend credits.
        new.credit_state := 'none';
        if new.owner_id is not null and new.generation_mode='real'
            and new.status in ('received','queued','processing') then
            perform public.catalog_wallet(new.owner_id);
            update public.wallets set balance=balance-1 where owner_id=new.owner_id and balance>=1;
            if not found then raise sqlstate 'PT402' using message='INSUFFICIENT_CREDITS'; end if;
            insert into public.wallet_entries(entry_id,owner_id,amount,kind,job_id)
            values('job:'||new.job_id,new.owner_id,-1,'image',new.job_id);
            new.credit_state := 'reserved';
        end if;
    elsif old.credit_state='reserved' then
        if new.status in ('failed','mock_completed') then
            update public.wallets set balance=balance+1 where owner_id=new.owner_id;
            insert into public.wallet_entries(entry_id,owner_id,amount,kind,job_id)
            values('refund:'||new.job_id,new.owner_id,1,'refund',new.job_id);
            new.credit_state := 'refunded';
        elsif new.status='completed' then
            new.credit_state := 'spent';
        end if;
    end if;
    return new;
end $$;
drop trigger if exists catalog_job_credits on public.jobs;
create trigger catalog_job_credits before insert or update on public.jobs
for each row execute function public.catalog_job_credits();
revoke all on function public.catalog_wallet(text), public.catalog_job_credits() from public,anon,authenticated;
grant execute on function public.catalog_wallet(text), public.catalog_job_credits() to service_role;
commit;
notify pgrst,'reload schema';
