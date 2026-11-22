"""Concurrency and production configuration checks without cloud/provider calls."""
import os
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from app.job_policy import PilotLimits, SubmissionError, validate_deployment
from app.persistence import SQLiteRepository


class LaunchPolicyTests(unittest.TestCase):
    def test_concurrent_reservations_cannot_exceed_global_quota(self):
        with tempfile.TemporaryDirectory() as directory:
            repository = SQLiteRepository(Path(directory) / 'jobs.db')
            repository.initialize()
            limits = PilotLimits(100, 2, 0, 100)
            def reserve(index):
                try:
                    repository.reserve_job({'job_id': str(uuid4()), 'owner_id': f'user-{index}', 'status': 'received', 'image_path': '', 'created_at': '', 'filename': 'test.png'}, limits)
                    return True
                except SubmissionError:
                    return False
            with ThreadPoolExecutor(max_workers=8) as pool:
                self.assertEqual(sum(pool.map(reserve, range(8))), 2)

    def test_production_configuration_rejects_http_and_emulator(self):
        with patch.dict(os.environ, {'APP_ENV': 'production', 'DATA_BACKEND': 'supabase', 'GENERATION_MODE': 'mock', 'ALLOWED_ORIGINS': 'http://localhost:5173', 'FIREBASE_AUTH_EMULATOR_HOST': ''}):
            with self.assertRaises(ValueError):
                validate_deployment()
            os.environ['ALLOWED_ORIGINS'] = 'https://studio.example.com'
            validate_deployment()
            os.environ['FIREBASE_AUTH_EMULATOR_HOST'] = '127.0.0.1:9099'
            with self.assertRaises(ValueError):
                validate_deployment()
