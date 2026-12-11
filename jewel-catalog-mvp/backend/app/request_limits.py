"""Bound request bodies and simultaneous uploads before multipart parsing."""
import asyncio
import os
from collections.abc import AsyncIterator
from contextlib import nullcontext

from fastapi import Depends, HTTPException, Request
from starlette.datastructures import Headers
from starlette.responses import JSONResponse
from app.auth import AuthUser
from app.job_policy import check_generation_enabled, check_invitation, generation_upload_concurrency
from app.routers.suite import require_studio_access


async def require_generation_upload(request: Request, user: AuthUser = Depends(require_studio_access)) -> AsyncIterator[AuthUser]:
    check_generation_enabled()
    check_invitation(user.uid)
    # Acquire after body parsing and verification. Hold until the normalized
    # upload is persisted so waiting requests do not retain decoded images.
    async with getattr(request.state, 'generation_preparation', nullcontext()):
        yield user


class RequestLimits:
    def __init__(self, app):
        self.app = app
        self.active_uploads = {'default': 0, 'generation': 0}
        self.generation_preparation = None

    async def __call__(self, scope, receive, send):
        if scope['type'] != 'http' or scope['method'] not in ('POST', 'PUT', 'PATCH'):
            await self.app(scope, receive, send)
            return
        headers = Headers(scope=scope)
        path = scope['path'].rstrip('/')
        multipart = headers.get('content-type', '').lower().startswith('multipart/form-data')
        limit = (51 if path == '/batches' else 11) * 1024 * 1024 if multipart else 256 * 1024
        length = headers.get('content-length', '')
        if length and (not length.isascii() or not length.isdecimal() or len(length) > 10 or int(length) > limit):
            await JSONResponse({'detail': 'Request is too large.'}, status_code=413)(scope, receive, send)
            return
        throttle = multipart and os.getenv('APP_ENV') == 'production'
        generation_limit = 2
        if throttle and scope['method'] == 'POST' and path in ('/jobs', '/batches'):
            generation_limit = generation_upload_concurrency()
        expanded_generation = generation_limit > 2
        pool = 'generation' if expanded_generation else 'default'
        if throttle and self.active_uploads[pool] >= generation_limit:
            await JSONResponse({'detail': 'Uploads are busy. Please try again shortly.'}, status_code=429,
                               headers={'Retry-After': '10'})(scope, receive, send)
            return
        received = 0

        async def limited_receive():
            nonlocal received
            message = await receive()
            received += len(message.get('body', b''))
            if received > limit:
                raise HTTPException(413, 'Request is too large.')
            return message

        if throttle:
            if expanded_generation:
                if self.active_uploads[pool] == 0:
                    self.generation_preparation = asyncio.Semaphore(1)
                scope.setdefault('state', {})['generation_preparation'] = self.generation_preparation
            self.active_uploads[pool] += 1
        try:
            await self.app(scope, limited_receive, send)
        finally:
            if throttle:
                self.active_uploads[pool] -= 1
