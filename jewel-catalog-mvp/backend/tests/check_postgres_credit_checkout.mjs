// Run against isolated PostgreSQL, without any live credentials or payment calls.
import assert from 'node:assert/strict'
import { readdir, readFile } from 'node:fs/promises'
import { pathToFileURL } from 'node:url'
const { PGlite } = await import(process.argv[2] ? pathToFileURL(process.argv[2]).href : '@electric-sql/pglite')
const db = new PGlite()
const migrations = new URL('../supabase/migrations/', import.meta.url)
const sql = name => readFile(new URL(name, migrations), 'utf8')
const value = async (command, params = []) => (await db.query(command, params)).rows[0].value
const first = 'daec2fb0-51af-45d7-8940-281ec4b4c915'
const second = 'daec2fb0-51af-45d7-8940-281ec4b4c916'
try {
  await db.exec(`create role anon; create role authenticated; create role service_role bypassrls;
    create schema storage; create table storage.buckets(id text primary key,name text,public boolean,allowed_mime_types text[]);`)
  for (const file of (await readdir(migrations)).filter(file => file.endsWith('.sql') && file.slice(0, 3) <= '014').sort()) await db.exec(await sql(file))
  await db.exec(await sql('011_welcome_five.sql'))
  await db.exec(await sql('012_credit_checkout.sql'))
  assert.equal(await value("select has_table_privilege('anon','public.credit_orders','select') as value"), false)
  assert.equal(await value("select has_function_privilege('authenticated','public.catalog_capture_purchase(text,text,integer)','execute') as value"), false)
  await db.exec('set role service_role')
  const claim = (uid, phone) => value('select public.catalog_claim_welcome($1,$2) as value', [uid, phone])
  const wallet = async () => (await value("select public.catalog_wallet('buyer') as value")).balance
  const pack = id => value("select public.catalog_start_purchase($1,'buyer','starter',9900,10) as value", [id])
  const capture = amount => value("select public.catalog_capture_purchase('order_fixture','pay_fixture',$1) as value", [amount])
  const balanceOfOrder = () => value('select remaining as value from public.credit_orders where id=$1', [first])
  const beginRefund = () => value("select public.catalog_begin_cash_refund($1,'staff','service_issue') as value", [first])
  const refund = status => value("select public.catalog_cash_refund_status($1,1,'rfnd_fixture',$2) as value", [first, status])
  assert.equal(await claim('buyer','+919999999991'), 'granted')
  assert.equal(await claim('buyer','+919999999991'), 'already_claimed')
  assert.equal(await claim('other','+919999999991'), 'phone_claimed')
  assert.equal(await wallet(), 5)
  assert.equal((await pack(first)).create, true)
  assert.equal((await pack(first)).create, false)
  await value("select public.catalog_link_purchase($1,'order_fixture') as value", [first])
  assert.equal((await pack(second)).order.id, first)
  assert.equal(await capture(1), false)
  assert.equal(await capture(9900), true)
  assert.equal(await capture(9900), true)
  assert.equal(await wallet(), 15)
  for (let index = 0; index < 6; index += 1) {
    await db.query("insert into public.jobs(job_id,owner_id,status,image_path,source_ready,generation_mode) values ($1,'buyer','received','source.png',true,'real')", [`image-${index}`])
  }
  assert.equal(await balanceOfOrder(), 9)
  assert.equal(await beginRefund(), null)
  await db.exec("update public.jobs set status='failed' where job_id='image-5'")
  assert.equal(await balanceOfOrder(), 10)
  assert.equal((await beginRefund()).held, 10)
  assert.equal(await wallet(), 0)
  assert.equal(await refund('processed'), true)
  assert.equal(await refund('processed'), false)
  assert.equal(await capture(9900), true)
  assert.equal(await wallet(), 0)
  console.log('PASS five-credit grant, captured-order replay, paid credit allocation, refund hold, refund replay, and role restrictions')
} finally { await db.close() }
