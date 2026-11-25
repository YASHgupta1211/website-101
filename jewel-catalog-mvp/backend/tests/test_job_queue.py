"""Real task handlers and DB claims, with isolated storage and no provider calls."""
import asyncio
import importlib
import json
import os
import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from unittest.mock import AsyncMock, patch


class CeleryQueueTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.root = Path(self.directory.name)
        self.env = patch.dict(os.environ, {'APP_ENV': 'development', 'DATA_BACKEND': 'sqlite',
            'GENERATION_MODE': 'mock', 'JOB_EXECUTOR': 'celery', 'REDIS_CACHE_URL': '',
            'CELERY_BROKER_URL': 'redis://127.0.0.1:6399/0'})
        self.env.start()
        from app import worker
        from app.persistence import get_repository
        self.worker = worker
        self.patches = [patch.object(worker, 'DB_PATH', self.root / 'jobs.db'),
                        patch.object(worker, 'GENERATED_DIR', self.root / 'generated'),
                        patch.object(worker, 'MOCK_GENERATION', True)]
        for item in self.patches:
            item.start()
        self.tasks = importlib.import_module('app.celery_app')
        self.tasks.initialize_runtime.cache_clear()
        self.repository = get_repository(worker.DB_PATH)
        self.repository.initialize()

    def tearDown(self):
        self.tasks.initialize_runtime.cache_clear()
        for item in reversed(self.patches):
            item.stop()
        self.env.stop()
        self.directory.cleanup()

    def job(self, job_id='queue-job'):
        self.repository.create_job({'job_id': job_id, 'owner_id': 'queue-owner',
            'status': 'received', 'image_path': 'synthetic.png', 'generation_mode': 'mock',
            'preferences_json': json.dumps({'model_type': 'Product only', 'background': 'Soft ivory'})})
        return job_id

    def test_dispatch_only_sends_id_and_leaves_inline_queue_empty(self):
        from app.job_dispatch import enqueue_saved_job
        queue = asyncio.Queue()
        with patch.object(self.tasks.celery_app, 'send_task') as send:
            self.assertTrue(enqueue_saved_job(self.job(), queue))
        send.assert_called_once_with('jewel.process_job', args=['queue-job'], retry=False)
        self.assertTrue(queue.empty())

    def test_broker_failure_keeps_durable_job_and_periodic_recovery_finishes_it(self):
        from app.job_dispatch import enqueue_saved_job
        job_id = self.job()
        with patch.object(self.tasks.celery_app, 'send_task', side_effect=RuntimeError('secret-token')):
            with self.assertLogs('app.job_dispatch', level='WARNING') as logs:
                self.assertFalse(enqueue_saved_job(job_id, asyncio.Queue()))
        self.assertNotIn('secret-token', str(logs.output))
        self.assertEqual(self.repository.get_job(job_id)['status'], 'received')
        self.tasks.recover_jobs.run()
        self.assertEqual(self.repository.get_job(job_id)['status'], 'mock_completed')

    def test_duplicate_concurrent_deliveries_claim_and_finish_once(self):
        job_id = self.job()
        self.tasks.ensure_runtime()
        with ThreadPoolExecutor(max_workers=3) as pool:
            list(pool.map(lambda _: self.tasks.run_job.run(job_id), range(3)))
        self.assertEqual(self.repository.get_job(job_id)['attempts'], 1)
        self.assertEqual(self.repository.get_job(job_id)['status'], 'mock_completed')
        self.assertTrue((self.root / 'generated' / (job_id + '.txt')).is_file())
        self.tasks.run_job.run(job_id)
        self.assertEqual(self.repository.get_job(job_id)['attempts'], 1)

    def test_recovery_obeys_retry_delay_and_never_replays_interrupted_real_call(self):
        delayed = self.job('delayed')
        with closing(sqlite3.connect(self.worker.DB_PATH)) as conn, conn:
            conn.execute('UPDATE jobs SET available_at=9999999999 WHERE job_id=?', (delayed,))
        real = self.job('real-interrupted')
        with closing(sqlite3.connect(self.worker.DB_PATH)) as conn, conn:
            conn.execute("UPDATE jobs SET status='processing',generation_mode='real',lease_until=0 WHERE job_id=?", (real,))
        with patch.object(self.worker, 'generate_catalog_image') as provider:
            self.tasks.recover_jobs.run()
        provider.assert_not_called()
        self.assertEqual(self.repository.get_job(delayed)['status'], 'received')
        self.assertEqual(self.repository.get_job(real)['status'], 'failed')
        self.assertEqual(self.repository.get_job(real)['error_code'], 'INTERRUPTED_REAL_GENERATION')

    def test_celery_configuration_uses_json_no_result_store_and_verified_tls(self):
        import ssl
        with patch.dict(os.environ, {'CELERY_BROKER_URL': 'rediss://127.0.0.1:6399/0'}):
            app = self.tasks.make_celery()
        self.assertEqual(app.conf.accept_content, ['json'])
        self.assertTrue(app.conf.task_ignore_result)
        self.assertIsNone(app.conf.result_backend)
        self.assertTrue(app.conf.task_acks_late)
        self.assertEqual(app.conf.worker_prefetch_multiplier, 1)
        self.assertEqual(app.conf.broker_use_ssl['ssl_cert_reqs'], ssl.CERT_REQUIRED)
        self.assertIn('recover-durable-jobs', app.conf.beat_schedule)
        app.close()

    def test_invalid_executor_and_broker_fail_configuration_without_echoing_secrets(self):
        from app.job_policy import validate_deployment
        for values in [{'JOB_EXECUTOR': 'unknown'}, {'CELERY_BROKER_URL': ''},
                       {'CELERY_BROKER_URL': 'https://user:secret-token@example.com'}]:
            with patch.dict(os.environ, values):
                with self.assertRaises(ValueError) as caught:
                    validate_deployment()
            self.assertNotIn('secret-token', str(caught.exception))

    def test_actual_celery_consumer_delivers_serialized_task(self):
        from celery.contrib.testing.worker import start_worker
        app = self.tasks.make_celery()
        app.conf.update(broker_url='memory://', broker_transport_options={}, worker_hijack_root_logger=False)
        job_id = self.job()
        app.task(name='jewel.process_job')(self.tasks.run_job.run)
        self.tasks.ensure_runtime()
        with patch.dict(os.environ, {'CELERY_BROKER_URL': 'memory://'}), start_worker(app, pool='solo', perform_ping_check=False, shutdown_timeout=10):
            app.send_task('jewel.process_job', args=[job_id])
            import time
            deadline = time.monotonic() + 8
            while self.repository.get_job(job_id)['status'] != 'mock_completed' and time.monotonic() < deadline:
                time.sleep(.05)
            self.assertEqual(self.repository.get_job(job_id)['status'], 'mock_completed')
        app.close()


class QueueLifespanTests(unittest.IsolatedAsyncioTestCase):
    async def test_celery_api_does_not_start_in_process_generation_or_cleanup(self):
        from app import main
        with patch.dict(os.environ, {'JOB_EXECUTOR': 'celery', 'CELERY_BROKER_URL': 'redis://127.0.0.1:6399/0'}), \
             patch.object(main, 'validate_deployment'), patch.object(main, 'init_db'), \
             patch.object(main, 'worker_loop', new_callable=AsyncMock) as jobs, \
             patch.object(main, 'maintenance_loop', new_callable=AsyncMock) as cleanup:
            async with main.lifespan(main.app):
                await asyncio.sleep(0)
            jobs.assert_not_called()
            cleanup.assert_not_called()

    async def test_inline_mode_preserves_local_queue(self):
        from app.job_dispatch import notify_saved_job
        queue = asyncio.Queue()
        with patch.dict(os.environ, {'JOB_EXECUTOR': 'inline'}):
            self.assertTrue(await notify_saved_job('local-job', queue))
        self.assertEqual(queue.get_nowait(), 'local-job')
