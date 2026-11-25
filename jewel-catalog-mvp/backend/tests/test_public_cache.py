"""Public cache behavior, bounded storage, and private response isolation."""
import json
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import Mock, patch

import httpx
from app.public_cache import PublicBytesCache, etag_matches, plans_cache, public_cached_bytes


class PublicCacheTests(unittest.TestCase):
    def test_hit_expiry_and_content_etag(self):
        now = [0.0]
        cache = PublicBytesCache(ttl=10, clock=lambda: now[0])
        factory = Mock(return_value=b'first')
        original = cache.get_or_create('plans', factory)
        self.assertIs(cache.get_or_create('plans', factory), original)
        self.assertEqual(factory.call_count, 1)
        now[0] = 10
        factory.return_value = b'updated'
        fresh = cache.get_or_create('plans', factory)
        self.assertEqual(fresh.body, b'updated')
        self.assertNotEqual(fresh.etag, original.etag)
        self.assertEqual(factory.call_count, 2)

    def test_entry_and_byte_limits_evict_old_entries(self):
        cache = PublicBytesCache(ttl=60, max_entries=2, max_bytes=4)
        cache.get_or_create('a', lambda: b'aa')
        cache.get_or_create('b', lambda: b'bb')
        cache.get_or_create('a', lambda: b'no')  # Make a most recently used.
        cache.get_or_create('c', lambda: b'cc')
        factory = Mock(return_value=b'BB')
        self.assertEqual(cache.get_or_create('b', factory).body, b'BB')
        factory.assert_called_once()
        oversized = Mock(return_value=b'oversized')
        cache.get_or_create('large', oversized)
        cache.get_or_create('large', oversized)
        self.assertEqual(oversized.call_count, 2)

    def test_errors_and_disabled_cache_are_not_retained(self):
        cache = PublicBytesCache(ttl=60)
        with self.assertRaises(ValueError):
            cache.get_or_create('broken', Mock(side_effect=ValueError('render failed')))
        self.assertEqual(cache.get_or_create('broken', lambda: b'recovered').body, b'recovered')
        disabled = PublicBytesCache(ttl=0)
        factory = Mock(return_value=b'uncached')
        disabled.get_or_create('x', factory)
        disabled.get_or_create('x', factory)
        self.assertEqual(factory.call_count, 2)

    def test_concurrent_misses_render_once(self):
        cache = PublicBytesCache(ttl=60)
        factory = Mock(return_value=b'shared public render')
        with ThreadPoolExecutor(max_workers=8) as pool:
            values = list(pool.map(lambda _: cache.get_or_create('same', factory).body, range(20)))
        self.assertEqual(values, [b'shared public render'] * 20)
        factory.assert_called_once()

    def test_etag_matching_accepts_lists_weak_tags_and_wildcard(self):
        for header in ['"abc"', 'W/"abc"', '"old", W/"abc"', '*']:
            self.assertTrue(etag_matches(header, '"abc"'))
        for header in [None, '', '"other"']:
            self.assertFalse(etag_matches(header, '"abc"'))

    def test_hosting_cache_policies(self):
        config = json.loads((Path(__file__).resolve().parents[2] / 'firebase.json').read_text(encoding='utf-8-sig'))
        rules = {rule['source']: {h['key']: h['value'] for h in rule['headers']} for rule in config['hosting']['headers'] if any(h['key'] == 'Cache-Control' for h in rule['headers'])}
        self.assertEqual(rules['**']['Cache-Control'], 'no-cache')
        self.assertIn('immutable', rules['/assets/**']['Cache-Control'])
        self.assertIn('must-revalidate', rules['/images/**']['Cache-Control'])
        self.assertEqual(rules['/shop-sw.js']['Cache-Control'], 'no-cache')


class PublicCacheApiTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        from app.main import app
        self.app = app
        plans_cache.clear()
        self.client = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://test')

    async def asyncTearDown(self):
        await self.client.aclose()
        plans_cache.clear()

    async def test_public_plans_revalidate_without_caching_sensitive_routes(self):
        response = await self.client.get('/plans')
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()['checkout_enabled'])
        self.assertEqual(response.headers['cache-control'], 'public, max-age=60, s-maxage=60, must-revalidate')
        self.assertEqual(response.headers['age'], '0')
        etag = response.headers['etag']
        hit = await self.client.get('/plans', headers={'If-None-Match': 'W/' + etag})
        self.assertEqual(hit.status_code, 304)
        self.assertEqual(hit.content, b'')
        mismatch = await self.client.get('/plans', headers={'If-None-Match': '"old"'})
        self.assertEqual(mismatch.status_code, 200)
        self.assertEqual(mismatch.content, response.content)
        for path in ['/me', '/wallet', '/jobs', '/suite/account']:
            protected = await self.client.get(path)
            self.assertEqual(protected.status_code, 401, path)
            self.assertEqual(protected.headers['cache-control'], 'private, no-store')
            self.assertNotIn('etag', protected.headers)
        self.assertEqual((await self.client.get('/generation-settings')).headers['cache-control'], 'no-store')
        self.assertEqual((await self.client.get('/health')).headers['cache-control'], 'no-store')

class SharedPublicCacheTests(unittest.TestCase):
    def test_shared_hit_then_expiry_falls_back_to_origin(self):
        import base64
        import time
        body = b'public catalog snapshot'
        redis = Mock()
        redis.get.return_value = json.dumps({'stored_at': time.time(), 'body': base64.b64encode(body).decode()})
        factory = Mock(return_value=b'fresh database snapshot')
        with patch.dict('os.environ', {'REDIS_CACHE_URL': 'redis://cache.invalid/0'}), patch('app.public_cache.redis_cache_client', return_value=redis):
            result = public_cached_bytes('catalog', factory, PublicBytesCache(30), origin=True)
            self.assertEqual(result.body, body)
            factory.assert_not_called()
            redis.get.return_value = json.dumps({'stored_at': time.time() - 31, 'body': base64.b64encode(body).decode()})
            result = public_cached_bytes('catalog', factory, PublicBytesCache(30), origin=True)
            self.assertEqual(result.body, b'fresh database snapshot')
            redis.set.assert_called_once()
            self.assertLessEqual(redis.set.call_args.kwargs['ex'], 30)

    def test_redis_outage_and_corruption_do_not_block_origin(self):
        redis = Mock()
        for value in [b'bad json', b'{}']:
            redis.get.return_value = value
            with patch.dict('os.environ', {'REDIS_CACHE_URL': 'redis://cache.invalid/0'}), patch('app.public_cache.redis_cache_client', return_value=redis):
                with self.assertLogs('app.public_cache', level='WARNING'):
                    self.assertEqual(public_cached_bytes('x', lambda: b'origin', PublicBytesCache(30), origin=True).body, b'origin')
        redis.get.side_effect = ConnectionError('password-never-log')
        redis.set.side_effect = ConnectionError('password-never-log')
        with patch.dict('os.environ', {'REDIS_CACHE_URL': 'redis://cache.invalid/0'}), patch('app.public_cache.redis_cache_client', return_value=redis):
            with self.assertLogs('app.public_cache', level='WARNING') as logs:
                self.assertEqual(public_cached_bytes('x', lambda: b'origin', PublicBytesCache(30), origin=True).body, b'origin')
            self.assertNotIn('password-never-log', str(logs.output))

    def test_failed_origin_and_oversized_bodies_are_never_stored(self):
        redis = Mock()
        redis.get.return_value = None
        cache = PublicBytesCache(30, max_bytes=4)
        with patch.dict('os.environ', {'REDIS_CACHE_URL': 'redis://cache.invalid/0'}), patch('app.public_cache.redis_cache_client', return_value=redis):
            with self.assertRaises(RuntimeError):
                public_cached_bytes('failed', Mock(side_effect=RuntimeError('database unavailable')), cache, origin=True)
            public_cached_bytes('large', lambda: b'too large', cache, origin=True)
            redis.set.assert_not_called()

    def test_origin_cache_does_not_renew_remaining_freshness(self):
        from app.public_cache import public_catalog_response, catalog_cache
        from starlette.requests import Request
        from time import monotonic
        request = Request({'type': 'http', 'headers': []})
        catalog_cache.clear()
        factory = Mock(return_value=b'public')
        with patch.dict('os.environ', {'REDIS_CACHE_URL': ''}):
            initial = public_catalog_response(request, 'lifetime', factory, 'application/json')
            self.assertIn('s-maxage=', initial.headers['cache-control'])
            with patch('app.public_cache.monotonic', return_value=monotonic() + 20):
                later = public_catalog_response(request, 'lifetime', factory, 'application/json')
            remaining = int(later.headers['cache-control'].split('max-age=')[1].split(',')[0])
            self.assertLessEqual(remaining, 10)
            factory.assert_called_once()
        catalog_cache.clear()
