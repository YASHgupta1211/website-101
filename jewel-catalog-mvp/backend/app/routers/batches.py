"""Owner-scoped, durable multi-photo/multi-output generation requests."""
import asyncio
import hashlib
import json
import re
from datetime import datetime, timedelta, timezone
from uuid import uuid4
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, UploadFile
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from app import worker
from app.auth import AuthUser, require_verified_user
from app.job_dispatch import notify_saved_job
from app.job_policy import PilotLimits
from app.persistence import get_repository
from app.request_limits import require_generation_upload
from app.services.preferences import SURPRISE_SHOT, CatalogPreferences
from app.services.uploads import normalize_image
from app.job_status import progress
from app.supabase_backend import get_files

router = APIRouter(prefix='/batches', tags=['Bulk generation'])


class PhotoBrief(BaseModel):
    model_config = ConfigDict(extra='forbid')
    outputs: list[CatalogPreferences] = Field(min_length=1, max_length=8)

    @model_validator(mode='after')
    def unique_outputs(self):
        if any(item.shot_style for item in self.outputs):
            if len({item.jewellery_type for item in self.outputs}) != 1 or not all(item.shot_style for item in self.outputs):
                raise ValueError('Choose one product per studio request.')
            if len({item.shot_style for item in self.outputs}) != len(self.outputs):
                raise ValueError('Choose each shot style once.')
            if len(self.outputs) > 1 and any(item.shot_style == SURPRISE_SHOT for item in self.outputs):
                raise ValueError('Surprise me creates one image on its own.')
            return self
        if len({(item.model_type, item.shot_type) for item in self.outputs}) != len(self.outputs):
            raise ValueError('Choose each output type once per photo.')
        return self


class BatchBrief(BaseModel):
    model_config = ConfigDict(extra='forbid')
    photos: list[PhotoBrief] = Field(min_length=1, max_length=10)


    @model_validator(mode='after')
    def one_studio_product(self):
        if len(self.photos) > 1 and any(photo.outputs[0].shot_style for photo in self.photos):
            raise ValueError('Upload one product photo for studio styles.')
        return self


def batch_response(batch_id, jobs):
    return {'batch_id': batch_id, 'upload_complete': all(job['source_ready'] or job['status'] not in ('received', 'queued') for job in jobs), 'jobs': [{
        'job_id': job['job_id'], 'batch_id': batch_id, 'status': job['status'],
        'filename': job['filename'], 'created_at': job['created_at'],
        'preferences': json.loads(job['preferences_json']),
        **progress(job),
    } for job in jobs]}


@router.get('/{batch_id}')
def get_batch(batch_id: str, user: AuthUser = Depends(require_verified_user)):
    from app.main import DB_PATH
    if not re.fullmatch(r'[A-Za-z0-9_-]{16,96}', batch_id):
        raise HTTPException(404, 'Batch not found.')
    jobs = get_repository(DB_PATH).get_batch_jobs(batch_id, user.uid)
    if not jobs:
        raise HTTPException(404, 'Batch not found.')
    return batch_response(batch_id, jobs)


@router.delete('/{batch_id}')
def cancel_incomplete_upload(batch_id: str, user: AuthUser = Depends(require_verified_user)):
    from app.main import DB_PATH
    get_batch(batch_id, user)
    if not get_repository(DB_PATH).cancel_batch_upload(batch_id, user.uid):
        raise HTTPException(409, 'This batch has already reached the processing queue. Check its individual requests.')
    return get_batch(batch_id, user)


@router.post('', status_code=202)
async def create_batch(
    images: list[UploadFile] = File(...),
    brief: str = Form(..., max_length=65536),
    expected_mode: Literal['mock', 'real'] | None = Form(None),
    idempotency_key: str = Header(..., min_length=16, max_length=96, pattern='^[A-Za-z0-9_-]+$'),
    user: AuthUser = Depends(require_generation_upload, scope='function'),
):
    from app.main import DB_PATH, UPLOAD_DIR, GENERATED_DIR
    actual_mode = 'mock' if worker.MOCK_GENERATION else 'real'
    if expected_mode and expected_mode != actual_mode:
        raise HTTPException(412, 'Generation mode changed. Refresh the studio and review the credit cost before confirming.')
    try:
        choices = BatchBrief.model_validate_json(brief)
    except ValidationError:
        raise HTTPException(422, 'Check the jewellery type, unique shot styles and preferences for each photo.') from None
    if len(images) != len(choices.photos):
        raise HTTPException(422, 'Each uploaded photo needs its own guided answers.')
    if sum(image.size or 0 for image in images) > 50 * 1024 * 1024:
        raise HTTPException(413, 'Choose up to 50 MB of photos in one batch.')
    photos, normalized_size = [], 0
    for image, photo in zip(images, choices.photos):
        png = await normalize_image(image)
        normalized_size += len(png)
        if normalized_size > 100 * 1024 * 1024:
            raise HTTPException(413, 'These photos expand beyond the batch limit. Use smaller images.')
        photos.append((image.filename, png, [item.for_generation() for item in photo.outputs]))
    digest = hashlib.sha256()
    for filename, png, outputs in photos:
        digest.update(hashlib.sha256(png).digest())
        digest.update(json.dumps([filename, outputs], sort_keys=True).encode())
    fingerprint = digest.hexdigest()
    jobs, now = [], datetime.now(timezone.utc)
    from pathlib import Path
    for filename, _, outputs in photos:
        for preferences in outputs:
            index = len(jobs)
            jobs.append({'job_id': str(uuid4()), 'status': 'received', 'image_path': '',
                'owner_id': user.uid, 'filename': Path((filename or 'Jewellery photo').replace('\\', '/')).name[:255],
                'preferences_json': json.dumps(preferences, sort_keys=True),
                'created_at': (now + timedelta(microseconds=index)).isoformat(),
                'request_key': f'bulk:{idempotency_key}:{index}', 'source_ready': False,
                'generation_mode': 'mock' if worker.MOCK_GENERATION else 'real'})

    def persist():
        repository = get_repository(DB_PATH)
        saved, created = repository.reserve_batch(jobs, idempotency_key, fingerprint, PilotLimits.from_env())
        if created or any(job['status'] == 'received' and not job['source_ready'] for job in saved):
            files = get_files(UPLOAD_DIR, GENERATED_DIR)
            offset = 0
            for _, png, outputs in photos:
                group = saved[offset:offset + len(outputs)]
                location = files.save_source(user.uid, group[0]['job_id'], png)
                for job in group:
                    repository.set_source(job['job_id'], location)
                offset += len(outputs)
            # Publish all rows atomically only after every source is durable.
            repository.activate_batch(idempotency_key, user.uid)
        return repository.get_batch_jobs(idempotency_key, user.uid)

    saved = await asyncio.to_thread(persist)
    for job in saved:
        if job['source_ready'] and job['status'] in ('received', 'queued'):
            if not await notify_saved_job(job['job_id'], worker.job_queue):
                break  # Beat recovers the durable rows; do not wait on an outage 40 times.
    return batch_response(idempotency_key, saved)
