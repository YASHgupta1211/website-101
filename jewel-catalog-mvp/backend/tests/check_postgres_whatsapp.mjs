// Checks SQL 019 on real PostgreSQL (PGlite): phone welcome credits once per number,
// never both email and phone on one account, the 5-credit cap, reruns and role permissions.
// Usage: node tests/check_postgres_whatsapp.mjs [path to @electric-sql/pglite's index.js]
import assert from 'node:assert/strict'
import { readdir, readFile } from 'node:fs/promises'
import { pathToFileURL } from 'node:url'

const { PGlite } = await import(process.argv[2] ? pathToFileURL(process.argv[2]).href : '@electric-sql/pglite')
const db = new PGlite()
const migrations = new URL('../supabase/migrations/', import.meta.url)
const apply = async file => db.exec(await readFile(new URL(file, migrations), 'utf8'))
const value = async (sql, params = []) => (await db.query(sql, params)).rows[0].value
const claim = (uid, email, phone, verified = true) => value(
  'select public.catalog_reconcile_contact_credits($1,$2,$3,$4) as value',
  [uid, email ? email.repeat(64) : null, phone ? phone.repeat(64) : null, verified])
const emailClaim = (uid, email, verified = false) => value(
  'select public.catalog_reconcile_profile_credits($1,$2,$3) as value', [uid, email.repeat(64), verified])
const balance = uid => value("select (public.catalog_wallet($1)->>'balance')::integer as value", [uid])

try {
  await db.exec(`create role anon; create role authenticated; create role service_role bypassrls;
    create schema storage; create table storage.buckets(id text primary key,name text,public boolean,allowed_mime_types text[]);`)
  const files = (await readdir(migrations)).filter(file => file.endsWith('.sql')).sort()
  for (const file of files.filter(file => file.slice(0, 3) <= '018')) await apply(file)
  await db.exec('set role service_role')
  assert.equal((await emailClaim('before-019', 'b')).awarded, 2)
  await db.exec('reset role')
  await apply('019_whatsapp_accounts.sql')
  await apply('019_whatsapp_accounts.sql')
  for (const table of ['onboarding_phones', 'whatsapp_conversations', 'whatsapp_messages']) {
    assert.equal(await value(`select has_table_privilege('authenticated','public.${table}','select') as value`), false)
    assert.equal(await value(`select has_table_privilege('anon','public.${table}','select') as value`), false)
  }
  assert.equal(await value("select has_function_privilege('authenticated','public.catalog_reconcile_contact_credits(text,text,text,boolean)','execute') as value"), false)
  await db.exec('set role service_role')

  // One claim per number; a second account with the same number gets nothing.
  assert.deepEqual(await claim('wa-seller', null, 'a'), {
    awarded: 2, profile_credits_remaining: 3,
    milestones: { email: 'unavailable', whatsapp: 'earned', profile: 'pending', phone: 'unavailable' },
  })
  assert.equal((await claim('wa-seller', null, 'a')).awarded, 0)
  assert.equal((await claim('other-account', null, 'a')).milestones.whatsapp, 'already_used')
  assert.equal(await balance('other-account'), 0)

  // Never both: email then phone, phone then email (including the old email-only function).
  assert.equal((await claim('before-019', 'b', 'c')).awarded, 0)
  assert.equal((await claim('wa-seller', 'd', 'a')).awarded, 0)
  assert.equal((await emailClaim('wa-seller', 'd')).awarded, 0)
  assert.equal(await balance('wa-seller'), 2)

  // Profile completion with a verified phone tops up to 5, once.
  await db.exec("reset role; insert into public.users(uid,name,name_confirmed,studio_role,city) values ('wa-seller','Asha',true,'personal','Pune'); set role service_role")
  assert.equal((await claim('wa-seller', null, 'a', false)).awarded, 0)
  assert.equal((await claim('wa-seller', null, 'a')).awarded, 3)
  assert.equal((await claim('wa-seller', null, 'a')).awarded, 0)
  assert.equal(await balance('wa-seller'), 5)

  // Legacy 10-credit accounts are untouched.
  await db.exec("reset role; insert into public.wallets(owner_id,balance) values ('legacy',10); insert into public.wallet_entries(entry_id,owner_id,amount,kind) values ('welcome:legacy','legacy',10,'welcome'); set role service_role")
  assert.equal((await claim('legacy', null, 'e')).milestones.whatsapp, 'legacy')
  assert.equal(await balance('legacy'), 10)

  await assert.rejects(claim('bad', null, null))
  await assert.rejects(value("select public.catalog_reconcile_contact_credits('bad',null,'not-a-key',true) as value"))
  console.log('PASS PostgreSQL WhatsApp accounts: one phone claim per number, no email+phone double welcome, 5-credit cap, legacy accounts, reruns and role permissions')
} finally { await db.close() }
