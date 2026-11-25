// Optional migration check using an isolated in-memory PostgreSQL (PGlite).
// Install PGlite outside the app; supply its module path as the first argument.
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import { pathToFileURL } from 'node:url'

const { PGlite } = await import(process.argv[2] ? pathToFileURL(process.argv[2]).href : '@electric-sql/pglite')
const db = new PGlite()
const migration = name => readFile(new URL('../supabase/migrations/' + name, import.meta.url), 'utf8')
try {
  // Only the Supabase roles/bucket table are simulated; migrations/functions
  // execute in PostgreSQL. This never connects to a real cloud project.
  await db.exec(`create role anon; create role authenticated; create role service_role;
    create schema storage;
    create table storage.buckets(id text primary key, name text, public boolean, allowed_mime_types text[]);`)
  for (const name of ['001_catalog.sql', '002_launch_controls.sql', '003_fix_job_clock.sql', '004_wallet.sql', '005_business_suite.sql']) await db.exec(await migration(name))
  await db.exec(`insert into public.jobs(job_id,status,image_path) values ('legacy','completed','preserve.png');`)
  const before = (await db.query(`select * from public.jobs where job_id='legacy'`)).rows[0]
  const sql = await migration('006_query_indexes.sql')
  await db.exec(sql)
  await db.exec(sql)
  assert.deepEqual((await db.query(`select * from public.jobs where job_id='legacy'`)).rows[0], before)
  const expected = ['jobs_claim_queue', 'jobs_expired_real', 'jobs_incomplete_upload', 'jobs_owner_submitted',
    'jobs_submitted', 'jobs_owner_active', 'jobs_owner_history', 'products_shop_order',
    'collections_shop_order', 'shop_customers_shop_order', 'callbacks_shop_order', 'callbacks_customer_order']
  const names = new Set((await db.query(`select indexname from pg_indexes where schemaname='public'`)).rows.map(row => row.indexname))
  for (const name of expected) assert(names.has(name), name)
  await db.exec(`insert into public.jobs(job_id,status,image_path,owner_id,created_at,submitted_at,deleted_at)
    select 'history-'||n, 'completed', 'fixture.png', 'owner-'||(n%20), '2026-11-25', 1600000000+n,
      case when n<1000 then 1 else 0 end from generate_series(1,3000) n;
    insert into public.jobs(job_id,status,image_path,submitted_at)
      values ('pending','received','fixture.png',1700000000), ('delayed','queued','fixture.png',1700000001);
    update public.jobs set available_at=9999999999 where job_id='delayed';
    insert into public.jobs(job_id,status,image_path,generation_mode,lease_until)
      values ('real-interrupted','processing','fixture.png','real',0);
    analyze public.jobs;`)
  const plans = []
  for (const query of [
    `select * from public.jobs where owner_id='owner-3' and deleted_at=0 order by created_at desc,job_id desc limit 12`,
    `select * from public.jobs where deleted_at=0 and source_ready and status in ('received','queued','processing')
       and available_at<=1800000000 and (status in ('received','queued') or
         (status='processing' and lease_until<1800000000 and generation_mode='mock')) order by submitted_at,job_id limit 1`,
  ]) plans.push(JSON.stringify((await db.query('explain (format json) ' + query)).rows))
  assert(plans[0].includes('jobs_owner_history'), plans[0])
  assert(plans[1].includes('jobs_claim_queue'), plans[1])
  const claim = (await db.query(`select public.catalog_claim(null,120) as job`)).rows[0].job
  assert.equal(claim.job_id, 'pending')
  assert.equal((await db.query(`select public.catalog_claim('pending',120) as job`)).rows[0].job, null)
  assert.equal((await db.query(`select public.catalog_claim('delayed',120) as job`)).rows[0].job, null)
  assert.equal((await db.query(`select error_code from public.jobs where job_id='real-interrupted'`)).rows[0].error_code, 'INTERRUPTED_REAL_GENERATION')
  for (const role of ['anon', 'authenticated']) {
    const rights = (await db.query(`select has_function_privilege($1,'public.catalog_claim(text,integer)','execute') as allowed`, [role])).rows[0]
    assert.equal(rights.allowed, false)
  }
  assert.equal((await db.query(`select has_function_privilege('service_role','public.catalog_claim(text,integer)','execute') as allowed`)).rows[0].allowed, true)
  console.log('PASS PostgreSQL migrations 001-006, all 12 indexes, rerun/data preservation, history/queue query plans, claim/retry safety and RPC permissions')
} finally { await db.close() }
