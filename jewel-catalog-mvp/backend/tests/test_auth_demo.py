"""Demo auth must not load real Admin credentials or work in production."""
import os
import unittest
from unittest.mock import patch
from fastapi import HTTPException
from app.auth import firebase_app, EmulatorCredentials


class DemoAuthTests(unittest.TestCase):
    def tearDown(self):
        firebase_app.cache_clear()

    def test_demo_emulator_uses_anonymous_credentials(self):
        firebase_app.cache_clear()
        with patch.dict(os.environ, {'APP_ENV':'development','FIREBASE_PROJECT_ID':'demo-jewel-free-test','FIREBASE_AUTH_EMULATOR_HOST':'127.0.0.1:9099'}), \
             patch('app.auth.firebase_admin.get_app', side_effect=ValueError()), \
             patch('app.auth.credentials.ApplicationDefault', side_effect=AssertionError('Must not load production ADC')), \
             patch('app.auth.firebase_admin.initialize_app', return_value='demo-app') as initialize:
            self.assertEqual(firebase_app(),'demo-app')
            self.assertIsInstance(initialize.call_args.args[0],EmulatorCredentials)

    def test_real_project_cannot_use_emulator(self):
        firebase_app.cache_clear()
        with patch.dict(os.environ, {'APP_ENV':'development','FIREBASE_PROJECT_ID':'real-project','FIREBASE_AUTH_EMULATOR_HOST':'127.0.0.1:9099'}):
            with self.assertRaises(HTTPException) as error:
                firebase_app()
            self.assertEqual(error.exception.status_code,503)

    def test_production_cannot_use_demo_emulator(self):
        firebase_app.cache_clear()
        with patch.dict(os.environ, {'APP_ENV':'production','FIREBASE_PROJECT_ID':'demo-jewel-free-test','FIREBASE_AUTH_EMULATOR_HOST':'127.0.0.1:9099'}):
            with self.assertRaises(HTTPException) as error:
                firebase_app()
            self.assertEqual(error.exception.status_code,503)
