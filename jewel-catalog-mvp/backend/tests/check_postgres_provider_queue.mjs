// Execute the real queue SQL in isolated PostgreSQL. No cloud/provider requests.
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import { pathToFileURL } from 'node:url'
const { PGlite } = await import(process.argv[2] ? pathToFileURL(process.argv[2]).href : '@electric-sql/pglite')
const db = new PGlite()
const sql = file => readFile(new URL('../supabase/migrations/' + file, import.meta.url), 'utf8')
const value = async (query, params = []) => (await db.query(query, params)).rows[0].value
const claim = (id, concurrency = 1, interval = 0) => value('select public.catalog_provider_claim($1,$2,$3) as value', [id, concurrency, interval])
try {
  await db.exec(`create role anon; create role authenticated; create role service_role;
    create schema storage; create table storage.buckets(id text primary key,name text,public boolean,allowed_mime_types text[]);`)
  for (const file of ['001_catalog.sql', '002_launch_controls.sql', '003_fix_job_clock.sql', '004_wallet.sql', '005_business_suite.sql', '006_query_indexes.sql', '007_bulk_generation.sql', '008_provider_queue.sql']) await db.exec(await sql(file))
  await db.exec(await sql('008_provider_queue.sql'))
  await db.exec(`insert into public.wallets(owner_id,balance) values ('owner',10);
    insert into public.jobs(job_id,owner_id,status,image_path,source_ready,generation_mode,preferences_json)
    values ('first','owner','received','source.png',true,'real','{}'),
    ('second','owner','received','source.png',true,'real','{}'),
    ('mock','owner','received','source.png',true,'mock','{}');`)
  const first = await claim('first', 1, 6)
  assert.equal(first.status, 'processing')
  assert.equal(await claim('second'), null)
  assert.equal(await value("select attempts as value from public.jobs where job_id='second'"), 0)
  const mock = await claim('mock')
  assert.equal(mock.status, 'processing')
  assert.equal(await value('select public.catalog_provider_retry($1,$2,30,false) as value', ['first', first.lease_token]), true)
  assert.equal(await value("select status as value from public.jobs where job_id='first'"), 'queued')
  assert.equal(await value("select balance as value from public.wallets where owner_id='owner'"), 8)
  assert.equal(await claim('second'), null) // shared 429 cooldown
  await db.exec(`update public.generation_dispatch set next_at=0; update public.jobs set available_at=0 where job_id='first';`)
  const again = await claim('first')
  assert.equal(again.attempts, 2)
  assert.equal(await value('select public.catalog_provider_retry($1,$2,30,true) as value', ['first', first.lease_token]), false)
  assert.equal(await value('select public.catalog_provider_retry($1,$2,30,true) as value', ['first', again.lease_token]), true)
  assert.equal(await value("select balance as value from public.wallets where owner_id='owner'"), 9)
  assert.equal(await value('select public.catalog_provider_retry($1,$2,30,true) as value', ['first', again.lease_token]), false)
  await db.exec('update public.generation_dispatch set next_at=0;')
  const second = await claim('second')
  await db.exec("update public.jobs set lease_until=0 where job_id='second';")
  assert.equal(await claim('second'), null)
  assert.equal(await value("select error_code as value from public.jobs where job_id='second'"), 'INTERRUPTED_REAL_GENERATION')
  assert.equal(await value("select balance as value from public.wallets where owner_id='owner'"), 10)
  assert(second.lease_token)
  for (const signature of ['catalog_provider_claim(text,integer,integer)', 'catalog_provider_retry(text,text,integer,boolean)']) {
    for (const role of ['anon', 'authenticated', 'service_role']) assert.equal(await value('select has_function_privilege($1,$2,\'execute\') as value', [role, 'public.' + signature]), role === 'service_role')
  }
  assert.equal(await value("select has_table_privilege('anon','public.generation_dispatch','select') as value"), false)
  console.log('PASS PostgreSQL 008 rerun, pacing, shared cooldown, attempts, credits, stale tokens, interrupted-real safety and RPC isolation')
} finally { await db.close() }
