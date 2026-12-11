import assert from 'node:assert/strict'
import { readdir, readFile } from 'node:fs/promises'
import { pathToFileURL } from 'node:url'

const { PGlite } = await import(process.argv[2] ? pathToFileURL(process.argv[2]).href : '@electric-sql/pglite')
const db = new PGlite()
const migrations = new URL('../supabase/migrations/', import.meta.url)
const apply = async file => db.exec(await readFile(new URL(file, migrations), 'utf8'))
const value = async (sql, params = []) => (await db.query(sql, params)).rows[0].value
const claimBeforeUpdate = (uid, email, phone = null, enabled = false) => value(
  'select public.catalog_reconcile_onboarding($1,$2,$3,$4) as value', [uid, email.repeat(64), phone, enabled])
const claim = (uid, email) => value(
  'select public.catalog_reconcile_profile_credits($1,$2) as value', [uid, email.repeat(64)])
const claimWithPhone = (uid, email, phoneVerified) => value(
  'select public.catalog_reconcile_profile_credits($1,$2,$3) as value', [uid, email.repeat(64), phoneVerified])
const balance = uid => value("select (public.catalog_wallet($1)->>'balance')::integer as value", [uid])

try {
  await db.exec(`create role anon; create role authenticated; create role service_role bypassrls;
    create schema storage; create table storage.buckets(id text primary key,name text,public boolean,allowed_mime_types text[]);`)
  const files = (await readdir(migrations)).filter(file => file.endsWith('.sql')).sort()
  for (const file of files.filter(file => file.slice(0, 3) <= '014')) await apply(file)
  await value("select public.catalog_claim_email_welcome('legacy') as value")
  await db.exec("insert into public.users(uid,name) values ('seller','Seller')")
  await apply('015_profile_onboarding.sql')
  await apply('015_profile_onboarding.sql')
  assert.equal(await value("select has_function_privilege('authenticated','public.catalog_reconcile_onboarding(text,text,text,boolean)','execute') as value"), false)
  assert.equal(await value("select has_function_privilege('service_role','public.catalog_claim_email_welcome(text)','execute') as value"), false)
  await db.exec('set role service_role')
  assert.equal((await claimBeforeUpdate('legacy', 'a')).milestones.profile, 'legacy')
  assert.deepEqual(await claimBeforeUpdate('seller', 'b', '+919999999991'), {
    awarded: 1, milestones: { email: 'earned', profile: 'pending', phone: 'unavailable' },
  })
  await db.exec("update public.users set name_confirmed=true,studio_role='shop_owner',city='Pune' where uid='seller'")
  assert.equal((await claimBeforeUpdate('seller', 'b')).awarded, 2)
  assert.equal((await claimBeforeUpdate('seller', 'b', '+919999999991', true)).awarded, 2)
  assert.equal((await claimBeforeUpdate('partly-verified', 'c', '+919999999992', true)).awarded, 3)
  assert.equal((await claimBeforeUpdate('old-email', 'd')).awarded, 1)
  await db.exec("update public.wallets set balance=0 where owner_id='old-email'")
  await db.exec("insert into public.wallet_entries(entry_id,owner_id,amount,kind) values ('spend:old-email','old-email',-1,'image')")
  await db.exec("reset role")
  await apply('016_profile_welcome_credits.sql')
  await apply('016_profile_welcome_credits.sql')
  assert.equal(await value("select has_function_privilege('authenticated','public.catalog_reconcile_profile_credits(text,text)','execute') as value"), false)
  await db.exec('set role service_role')
  assert.equal((await claim('legacy', 'a')).awarded, 0)
  assert.equal((await claim('seller', 'b')).awarded, 0)
  assert.equal(await balance('seller'), 5)
  assert.equal(await balance('legacy'), 5)
  assert.equal((await claim('duplicate', 'b')).milestones.email, 'already_used')
  assert.equal((await claim('old-email', 'd')).awarded, 1)
  assert.equal(await balance('old-email'), 1)
  assert.equal((await claim('old-email', 'd')).awarded, 0)
  assert.equal((await claim('partly-verified', 'c')).awarded, 0)
  await db.exec("insert into public.users(uid,name,name_confirmed,studio_role,city) values ('partly-verified','Seller',true,'shop_owner','Pune')")
  assert.equal((await claim('partly-verified', 'c')).awarded, 2)
  assert.equal(await balance('partly-verified'), 5)

  assert.deepEqual(await claim('new-seller', 'e'), {
    awarded: 2, milestones: {email: 'earned', profile: 'pending', phone: 'unavailable'},
  })
  assert.equal(await balance('new-seller'), 2)
  assert.equal((await claimBeforeUpdate('new-seller', 'e', '+919999999993', true)).awarded, 0)
  await db.exec("insert into public.users(uid,name,name_confirmed,studio_role,city) values ('new-seller','New Seller',true,'shop_owner','Pune')")
  assert.equal((await claim('new-seller', 'e')).awarded, 3)
  assert.equal((await claim('new-seller', 'e')).awarded, 0)
  assert.equal(await balance('new-seller'), 5)
  const version = 'd'.repeat(32)
  assert.equal(await value("select public.catalog_swap_profile_avatar('seller',$1) as value", [version]), null)
  assert.equal(await value("select public.catalog_swap_profile_avatar('seller',null) as value"), version)
  await db.exec('reset role')
  await apply('017_complete_profile_welcome_credits.sql')
  await apply('017_complete_profile_welcome_credits.sql')
  assert.equal(await value("select has_function_privilege('authenticated','public.catalog_reconcile_profile_credits(text,text,boolean)','execute') as value"), false)
  await db.exec('set role service_role')
  assert.equal((await claimWithPhone('new-seller', 'e', false)).milestones.profile, 'earned')
  assert.equal(await balance('new-seller'), 5)
  assert.deepEqual(await claimWithPhone('business', 'f', false), {
    awarded: 2, profile_credits_remaining: 3, milestones: {email: 'earned', profile: 'pending', phone: 'unavailable'},
  })
  await db.exec(`insert into public.users(uid,name,name_confirmed,studio_role,city)
    values ('business','New Business',true,'shop_owner','Pune'),
           ('personal','Personal Account',true,'personal','Pune')`)
  assert.equal((await claimWithPhone('business', 'f', true)).awarded, 0)
  await db.exec("update public.users set business='New Jewellery' where uid='business'")
  assert.equal((await claim('business', 'f')).awarded, 0)
  assert.equal((await claimWithPhone('business', 'f', false)).awarded, 0)
  assert.equal((await claimWithPhone('business', 'f', true)).awarded, 3)
  assert.equal((await claimWithPhone('business', 'f', true)).awarded, 0)
  assert.equal(await balance('business'), 5)
  assert.equal((await claimWithPhone('personal', '9', false)).awarded, 2)
  assert.equal((await claimWithPhone('personal', '9', true)).awarded, 3)
  assert.equal(await balance('personal'), 5)
  console.log('PASS PostgreSQL staged welcome credits, verified phone and business requirements, personal exemption, historical awards, duplicate emails, avatar swap, and role permissions')
} finally { await db.close() }
