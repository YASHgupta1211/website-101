begin;

create table if not exists public.credit_orders (
    id uuid primary key,
    owner_id text not null,
    pack_id text not null,
    amount integer not null check (amount > 0),
    credits integer not null check (credits > 0),
    state text not null default 'creating' check (state in ('creating','pending','unavailable','credited','refunding','refunded')),
    gateway_order text unique,
    gateway_payment text unique,
    gateway_refund text unique,
    remaining integer not null default 0 check (remaining >= 0 and remaining <= credits),
    held integer not null default 0 check (held >= 0 and remaining + held <= credits),
    refund_attempt integer not null default 0,
    refund_requested_by text,
    refund_reason text,
    created_at bigint not null default (extract(epoch from clock_timestamp())::bigint),
    next_check_at bigint not null default 0
);
create index if not exists credit_orders_owner_idx on public.credit_orders(owner_id, created_at desc);
create index if not exists credit_orders_check_idx on public.credit_orders(next_check_at) where state in ('pending','refunding');
create table if not exists public.paid_credit_jobs (
    job_id text primary key, order_id uuid not null references public.credit_orders(id)
);
create index if not exists paid_credit_jobs_order_idx on public.paid_credit_jobs(order_id);
alter table public.credit_orders enable row level security;
alter table public.paid_credit_jobs enable row level security;
revoke all on public.credit_orders, public.paid_credit_jobs from public, anon, authenticated, service_role;
grant select on public.credit_orders to service_role;

create or replace function public.catalog_start_purchase(p_id uuid, p_owner text, p_pack text, p_amount integer, p_credits integer)
returns jsonb language plpgsql security definer set search_path='' as $$
declare v_order public.credit_orders;
begin
    perform pg_advisory_xact_lock(hashtextextended('checkout:' || p_owner,0));
    select * into v_order from public.credit_orders where id=p_id and owner_id=p_owner;
    if found then return jsonb_build_object('order',to_jsonb(v_order), 'create',false); end if;
    select * into v_order from public.credit_orders where owner_id=p_owner and pack_id=p_pack
        and (state='pending' and created_at > extract(epoch from clock_timestamp())::bigint-86400
          or state='creating' and created_at > extract(epoch from clock_timestamp())::bigint-120)
        order by created_at desc,id desc limit 1;
    if found then return jsonb_build_object('order',to_jsonb(v_order), 'create',false); end if;
    if (select count(*) from public.credit_orders where owner_id=p_owner
        and created_at > extract(epoch from clock_timestamp())::bigint - 600) >= 5 then
        return jsonb_build_object('limited',true);
    end if;
    insert into public.credit_orders(id,owner_id,pack_id,amount,credits)
        values(p_id,p_owner,p_pack,p_amount,p_credits) returning * into v_order;
    return jsonb_build_object('order',to_jsonb(v_order),'create',true);
end $$;

create or replace function public.catalog_link_purchase(p_id uuid,p_gateway text)
returns jsonb language plpgsql security definer set search_path='' as $$
declare v_order public.credit_orders;
begin
    update public.credit_orders set gateway_order=p_gateway, state='pending'
      where id=p_id and state='creating' returning * into v_order;
    return to_jsonb(v_order);
end $$;

create or replace function public.catalog_capture_purchase(p_gateway text,p_payment text,p_amount integer)
returns boolean language plpgsql security definer set search_path='' as $$
declare v_id uuid; v_owner text; v_order public.credit_orders;
begin
    select id,owner_id into v_id,v_owner from public.credit_orders where gateway_order=p_gateway;
    if not found then return false; end if;
    insert into public.wallets(owner_id,balance) values(v_owner,0) on conflict(owner_id) do nothing;
    perform 1 from public.wallets where owner_id=v_owner for update;
    select * into v_order from public.credit_orders where id=v_id for update;
    if v_order.amount<>p_amount then return false; end if;
    if v_order.state in ('credited','refunding','refunded') then return v_order.gateway_payment=p_payment; end if;
    if v_order.state<>'pending' then return false; end if;
    update public.credit_orders set state='credited', gateway_payment=p_payment, remaining=credits where id=v_id;
    update public.wallets set balance=balance+v_order.credits where owner_id=v_owner;
    insert into public.wallet_entries(entry_id,owner_id,amount,kind) values('purchase:'||v_id,v_owner,v_order.credits,'purchase');
    return true;
end $$;

-- Wallet changes take the wallet lock first. Spend free credits first, then
-- allocate paid usage to the oldest purchase so a cash refund affects that pack alone.
create or replace function public.catalog_allocate_paid_credit()
returns trigger language plpgsql security definer set search_path='' as $$
declare v_order uuid;
begin
    if new.kind='image' then
        if (select balance from public.wallets where owner_id=new.owner_id) >=
           (select coalesce(sum(remaining),0) from public.credit_orders where owner_id=new.owner_id) then
            return new;
        end if;
        select id into v_order from public.credit_orders where owner_id=new.owner_id and remaining>0
            and state='credited' order by created_at,id limit 1 for update;
        if not found then raise exception 'Paid credit allocation unavailable'; end if;
        update public.credit_orders set remaining=remaining-1 where id=v_order;
        insert into public.paid_credit_jobs(job_id,order_id) values(new.job_id,v_order);
    elsif new.kind='refund' then
        update public.credit_orders set remaining=remaining+1
          where id=(select order_id from public.paid_credit_jobs where job_id=new.job_id) and state='credited';
    end if;
    return new;
end $$;
drop trigger if exists allocate_paid_credit on public.wallet_entries;
create trigger allocate_paid_credit after insert on public.wallet_entries for each row
when (new.kind in ('image','refund')) execute function public.catalog_allocate_paid_credit();

create or replace function public.catalog_begin_cash_refund(p_id uuid,p_staff text,p_reason text)
returns jsonb language plpgsql security definer set search_path='' as $$
declare v_owner text; v_order public.credit_orders;
begin
    select owner_id into v_owner from public.credit_orders where id=p_id;
    if not found then return null; end if;
    perform 1 from public.wallets where owner_id=v_owner for update;
    select * into v_order from public.credit_orders where id=p_id for update;
    if v_order.state in ('refunding','refunded') then return to_jsonb(v_order); end if;
    if v_order.state<>'credited' then return null; end if;
    if exists(select 1 from public.paid_credit_jobs a join public.jobs j using(job_id)
        where a.order_id=p_id and j.credit_state='reserved') then return null; end if;
    update public.wallets set balance=balance-v_order.remaining where owner_id=v_owner;
    update public.credit_orders set state='refunding', held=remaining, remaining=0, gateway_refund=null,
        refund_attempt=refund_attempt+1, refund_requested_by=p_staff,refund_reason=p_reason,next_check_at=0
        where id=p_id returning * into v_order;
    return to_jsonb(v_order);
end $$;

create or replace function public.catalog_cash_refund_status(p_id uuid,p_attempt integer,p_refund text,p_state text)
returns boolean language plpgsql security definer set search_path='' as $$
declare v_owner text; v_order public.credit_orders;
begin
    select owner_id into v_owner from public.credit_orders where id=p_id;
    if not found then return false; end if;
    perform 1 from public.wallets where owner_id=v_owner for update;
    select * into v_order from public.credit_orders where id=p_id for update;
    if v_order.state<>'refunding' or v_order.refund_attempt<>p_attempt
        or (v_order.gateway_refund is not null and v_order.gateway_refund<>p_refund) then return false; end if;
    if p_state='processed' then
        update public.credit_orders set state='refunded',held=0,gateway_refund=p_refund where id=p_id;
        insert into public.wallet_entries(entry_id,owner_id,amount,kind)
            values('cash-refund:'||p_id,v_owner,-v_order.held,'cash_refund');
    elsif p_state='failed' then
        update public.wallets set balance=balance+v_order.held where owner_id=v_owner;
        update public.credit_orders set state='credited',remaining=held,held=0,gateway_refund=p_refund where id=p_id;
    elsif p_state='pending' then
        update public.credit_orders set gateway_refund=p_refund where id=p_id;
    else return false;
    end if;
    return true;
end $$;

create or replace function public.catalog_claim_payment_check(p_id uuid)
returns jsonb language plpgsql security definer set search_path='' as $$
declare v_order public.credit_orders; v_now bigint := extract(epoch from clock_timestamp())::bigint;
begin
    update public.credit_orders set next_check_at=v_now+(case
        when state='refunding' or created_at>v_now-600 then 60
        when created_at>v_now-86400 then 600 else 21600 end)
        where id=p_id and state in ('pending','refunding') and next_check_at<=v_now returning * into v_order;
    return to_jsonb(v_order);
end $$;

revoke all on function public.catalog_start_purchase(uuid,text,text,integer,integer),public.catalog_link_purchase(uuid,text),
    public.catalog_capture_purchase(text,text,integer),public.catalog_allocate_paid_credit(),
    public.catalog_begin_cash_refund(uuid,text,text),public.catalog_cash_refund_status(uuid,integer,text,text),
    public.catalog_claim_payment_check(uuid) from public,anon,authenticated,service_role;
grant execute on function public.catalog_start_purchase(uuid,text,text,integer,integer),public.catalog_link_purchase(uuid,text),
    public.catalog_capture_purchase(text,text,integer),public.catalog_begin_cash_refund(uuid,text,text),
    public.catalog_cash_refund_status(uuid,integer,text,text),public.catalog_claim_payment_check(uuid) to service_role;

commit;
notify pgrst, 'reload schema';
