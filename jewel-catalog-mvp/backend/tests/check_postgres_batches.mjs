// Isolated PostgreSQL checks. No Supabase connection, provider call or app dependency.
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import { pathToFileURL } from 'node:url'
const { PGlite } = await import(process.argv[2] ? pathToFileURL(process.argv[2]).href : '@electric-sql/pglite')
const db = new PGlite()
const sql = name => readFile(new URL('../supabase/migrations/' + name, import.meta.url), 'utf8')
const jobs = (name, owner, count) => Array.from({ length: count }, (_, i) => ({
  job_id: name + '-' + i, owner_id: owner, filename: 'fixture.png', preferences_json: '{}',
  created_at: `2026-11-25T00:00:${String(i).padStart(2, '0')}Z`, request_key: name + '-output-' + i, generation_mode: 'real',
}))
async function reserve(items, id, hash = 'fingerprint') {
  return (await db.query('select public.catalog_reserve_batch($1::jsonb,$2,$3,null,null,0,2) as batch', [JSON.stringify(items), id, hash])).rows[0].batch
}
try {
  await db.exec(`create role anon; create role authenticated; create role service_role;
    create schema storage; create table storage.buckets(id text primary key,name text,public boolean,allowed_mime_types text[]);`)
  for (const file of ['001_catalog.sql', '002_launch_controls.sql', '003_fix_job_clock.sql', '004_wallet.sql', '005_business_suite.sql', '006_query_indexes.sql', '007_bulk_generation.sql']) await db.exec(await sql(file))
  await db.exec(await sql('007_bulk_generation.sql'))
  await db.exec(`insert into public.wallets(owner_id,balance) values ('owner',10),('other',5);`)
  const batchId = 'postgres-batch-0001'
  const items = jobs('batch', 'owner', 3)
  const accepted = await reserve(items, batchId)
  assert.equal(accepted.created, true)
  assert.equal(accepted.jobs.length, 3)
  assert(accepted.jobs.every(job => !job.source_ready && job.batch_id === batchId))
  assert.equal((await db.query(`select balance from public.wallets where owner_id='owner'`)).rows[0].balance, 7)
  assert.equal((await reserve(items, batchId)).created, false)
  assert.equal((await db.query(`select balance from public.wallets where owner_id='owner'`)).rows[0].balance, 7)
  await assert.rejects(reserve(items, batchId, 'changed'), error => error.code === 'PT409')
  // All rows, ledger changes and deductions roll back when the last credit fails.
  await assert.rejects(reserve(jobs('too-many', 'other', 6), 'postgres-too-many1'), error => error.code === 'PT402')
  assert.equal((await db.query(`select count(*)::int as n from public.jobs where owner_id='other'`)).rows[0].n, 0)
  assert.equal((await db.query(`select balance from public.wallets where owner_id='other'`)).rows[0].balance, 5)
  assert.equal((await db.query(`select public.catalog_claim('batch-0',120) as job`)).rows[0].job, null)
  // Three output rows are one active group, so a second group fits active limit 2.
  const single = { ...jobs('single', 'owner', 1)[0], image_path: '', generation_mode: 'mock', source_ready: false }
  await assert.rejects(db.query('select public.catalog_reserve($1::jsonb,null,null,0,1)', [JSON.stringify(single)]), error => error.code === 'PT429')
  await db.query('select public.catalog_reserve($1::jsonb,null,null,0,2)', [JSON.stringify(single)])
  await assert.rejects(db.query('select public.catalog_activate_batch($1,$2)', [batchId, 'owner']))
  assert.equal((await db.query('select public.catalog_cancel_batch_upload($1,$2) as result', [batchId, 'other'])).rows[0].result.cancelled, false)
  for (let i = 0; i < 2; i++) assert.equal((await db.query('select public.catalog_cancel_batch_upload($1,$2) as result', [batchId, 'owner'])).rows[0].result.cancelled, true)
  assert.equal((await db.query(`select balance from public.wallets where owner_id='owner'`)).rows[0].balance, 10)
  const ready = await reserve(jobs('ready', 'other', 2), 'postgres-ready-01')
  await db.exec(`update public.jobs set image_path='private/fixture.png' where batch_id='postgres-ready-01';`)
  await db.query(`select public.catalog_activate_batch('postgres-ready-01','other')`)
  assert.equal((await db.query(`select public.catalog_cancel_batch_upload('postgres-ready-01','other') as result`)).rows[0].result.cancelled, false)
  const claim = (await db.query('select public.catalog_claim($1,120) as job', [ready.jobs[0].job_id])).rows[0].job
  assert.equal(claim.status, 'processing')
  await db.query(`select public.catalog_finish($1,$2,'failed','TEST_FAILURE')`, [claim.job_id, claim.lease_token])
  assert.equal((await db.query(`select balance from public.wallets where owner_id='other'`)).rows[0].balance, 4)
  for (const signature of ['catalog_reserve_batch(jsonb,text,text,integer,integer,integer,integer)', 'catalog_activate_batch(text,text)', 'catalog_cancel_batch_upload(text,text)']) {
    for (const role of ['anon', 'authenticated', 'service_role']) assert.equal((await db.query('select has_function_privilege($1,$2,\'execute\') as allowed', [role, 'public.' + signature])).rows[0].allowed, role === 'service_role')
  }
  console.log('PASS PostgreSQL 007 rerun, atomic credits/rollback/refund, idempotency, grouped limits, source activation, cancellation and RPC isolation')
} finally { await db.close() }
