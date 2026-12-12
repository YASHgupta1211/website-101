-- Account-level Premium subscriptions, so an owner can subscribe before creating a shop.
-- Apply after 017. Required only when PREMIUM_SUBSCRIPTION_MODE is not 'off'; off mode never reads it.
-- Cloud test subscriptions run only on the temporary share link (--premium-test); a real payment flow
-- must write this table server-side.
begin;

create table if not exists public.owner_subscriptions (
    owner_id text primary key,
    expires_at bigint not null,
    source text not null
);
alter table public.owner_subscriptions enable row level security;
revoke all on public.owner_subscriptions from public, anon, authenticated;
grant select, insert, update on public.owner_subscriptions to service_role;

commit;
notify pgrst, 'reload schema';
