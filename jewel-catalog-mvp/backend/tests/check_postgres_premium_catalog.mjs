import assert from 'node:assert/strict'
import { readdir, readFile } from 'node:fs/promises'
import { pathToFileURL } from 'node:url'

const { PGlite } = await import(process.argv[2] ? pathToFileURL(process.argv[2]).href : '@electric-sql/pglite')
const db = new PGlite()
const migrations = new URL('../supabase/migrations/', import.meta.url)
const sql = file => readFile(new URL(file, migrations), 'utf8')
const value = async (query, params = []) => (await db.query(query, params)).rows[0].value
try {
  await db.exec(`create role anon; create role authenticated; create role service_role bypassrls;
    create schema storage; create table storage.buckets(id text primary key,name text,public boolean,allowed_mime_types text[]);`)
  for (const file of (await readdir(migrations)).filter(file => file.endsWith('.sql') && file.slice(0, 3) <= '014').sort()) {
    if (file.startsWith('009_')) {
      await db.exec(`insert into public.wallets(owner_id,balance) values ('existing',7);
        insert into public.wallet_entries(entry_id,owner_id,amount,kind) values ('welcome:existing','existing',10,'welcome');`)
    }
    await db.exec(await sql(file))
  }
  await db.exec(await sql('009_premium_catalog.sql'))
  assert.equal(await value("select has_function_privilege('service_role','public.suite_onboard(jsonb,jsonb,text)','execute') as value"), false)
  assert.equal(await value("select has_function_privilege('authenticated','public.catalog_claim_welcome(text,text)','execute') as value"), false)
  assert.equal(await value("select has_table_privilege('service_role','public.shop_entitlements','update') as value"), false)
  await db.exec('set role service_role;')
  const claim = (uid, phone) => value('select public.catalog_claim_welcome($1,$2) as value', [uid, phone])
  const wallet = uid => value('select public.catalog_wallet($1) as value', [uid])
  assert.equal(await claim('existing', '+919999999991'), 'already_claimed')
  assert.equal((await wallet('existing')).balance, 7)
  const row = { id: 'draft', shop_id: 'draft', owner_id: 'seller', data: '{}', created_at: 1 }
  await db.query('select public.suite_save_shop($1::jsonb,$2::jsonb)', [JSON.stringify(row), JSON.stringify({ ...row, id: 'seller' })])
  assert.equal((await wallet('seller')).balance, 0)
  assert.equal(await claim('seller', '+919999999992'), 'granted')
  assert.equal(await claim('seller', '+919999999992'), 'already_claimed')
  assert.equal(await claim('other', '+919999999992'), 'phone_claimed')
  assert.equal((await wallet('seller')).balance, 10)
  assert.equal((await wallet('seller')).welcome_claimed, true)
  assert.equal((await wallet('other')).balance, 0)
  assert.equal(await value("select count(*)::int as value from public.shop_entitlements"), 0)
  console.log('PASS PostgreSQL 009 rerun, prior balance, one-time claims, private shop creation, and permissions')
} finally { await db.close() }
