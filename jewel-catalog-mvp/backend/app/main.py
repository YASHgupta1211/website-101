from pathlib import Path
from uuid import uuid4
from datetime import datetime, timezone
import os
import json
import asyncio
import hashlib
from contextlib import asynccontextmanager

from fastapi.params import Form
from app.worker import GENERATED_DIR, job_queue, worker_loop
from app import worker

from fastapi import Request, Header, Depends, FastAPI, File, HTTPException, UploadFile, Query
from io import BytesIO
from PIL import Image, UnidentifiedImageError
from fastapi.responses import Response, JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from app.routers.whatsapp import router as whatsapp_router
from app.services.preferences import CatalogPreferences
from pydantic import BaseModel, Field, ValidationError
from app.auth import AuthUser, require_user, require_verified_user
from app.persistence import get_repository
from app.supabase_backend import DataStoreError, get_files
from app.job_policy import PilotLimits, SubmissionError, check_invitation, validate_deployment
from app.maintenance import maintenance_loop
from app.wallet import PLANS
from app.public_cache import plans_cache, etag_matches
from app.routers.suite import router as suite_router, require_studio_owner


@asynccontextmanager
async def lifespan(app: FastAPI):
    validate_deployment()
    await asyncio.to_thread(init_db)
    worker_task = asyncio.create_task(worker_loop())
    cleanup_task = asyncio.create_task(maintenance_loop())
    try:
        yield
    finally:
        worker_task.cancel()
        cleanup_task.cancel()
        await asyncio.gather(worker_task, cleanup_task, return_exceptions=True)


app = FastAPI(
    title="Jewelry Catalog API",
    lifespan=lifespan,
)

app.include_router(whatsapp_router)
app.include_router(suite_router)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in os.getenv(
        "ALLOWED_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
    ).split(",") if origin.strip()],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def private_responses(request, call_next):
    response = await call_next(request)
    if request.url.path.startswith(("/jobs", "/me", "/wallet", "/suite", "/webhooks/whatsapp/mock")):
        response.headers["Cache-Control"] = "private, no-store"
    response.headers.setdefault("Cache-Control", "no-store")
    return response


UPLOAD_DIR = Path("uploads")
UPLOAD_DIR.mkdir(exist_ok=True)

DB_PATH = Path("jobs.db")
MAX_FILE_SIZE = 10 * 1024 * 1024  # 10 MB
CATALOG_BACKGROUNDS = {
    "ivory": "Soft ivory",
    "sand": "Warm sand",
    "midnight": "Midnight",
}


def init_db():
    get_repository(DB_PATH).initialize()


@app.exception_handler(DataStoreError)
async def cloud_error(request, exc):
    return JSONResponse(status_code=503, content={"detail": "Cloud data is temporarily unavailable. Please try again."}, headers={"Cache-Control": "private, no-store"})


@app.exception_handler(SubmissionError)
async def submission_error(request, exc):
    headers = {"Cache-Control": "private, no-store"}
    if exc.status_code == 429:
        headers['Retry-After'] = '60'
    return JSONResponse(status_code=exc.status_code, content={"detail": str(exc)}, headers=headers)


@app.get("/health")
def health_check():
    return {"status": "ok"}


@app.get('/generation-settings')
def generation_settings():
    return {'mode': 'mock' if worker.MOCK_GENERATION else 'real', 'credit_cost': 0 if worker.MOCK_GENERATION else 1}


@app.get('/wallet')
def get_wallet(user: AuthUser = Depends(require_studio_owner)):
    return get_repository(DB_PATH).get_wallet(user.uid)


@app.get('/plans')
def get_plans(request: Request):
    cached = plans_cache.get_or_create('plans-v1', lambda: json.dumps(
        {'currency': 'INR', 'checkout_enabled': False, 'plans': PLANS},
        separators=(',', ':'), ensure_ascii=False,
    ).encode('utf-8'))
    headers = {'Cache-Control': 'public, max-age=60, must-revalidate', 'ETag': cached.etag}
    if etag_matches(request.headers.get('if-none-match'), cached.etag):
        return Response(status_code=304, headers=headers)
    return Response(cached.body, media_type='application/json', headers=headers)


@app.post("/jobs", status_code=202)
async def create_job(
    image: UploadFile = File(...),
    style: str = Form("ivory"),
    preferences: str | None = Form(None),
    user: AuthUser = Depends(require_studio_owner),
    idempotency_key: str | None = Header(None, min_length=16, max_length=128, pattern="^[A-Za-z0-9_-]+$"),
):
    check_invitation(user.uid)
    if style not in CATALOG_BACKGROUNDS:
        raise HTTPException(status_code=400, detail="Invalid catalog style.")
    try:
        if preferences is None:
            customer_preferences = CatalogPreferences(
                background=CATALOG_BACKGROUNDS[style]
            )
        else:
            customer_preferences = CatalogPreferences.model_validate_json(preferences)
    except ValidationError:
        raise HTTPException(
            status_code=422,
            detail="Choose a supported option for each catalog preference.",
        )

    # 1. Check the declared content type.
    if not image.content_type or not image.content_type.startswith("image/"):
        raise HTTPException(
            status_code=400,
            detail="Please upload an image.",
        )

    # 2. Read at most 10 MB + 1 byte to detect oversized uploads.
    contents = await image.read(MAX_FILE_SIZE + 1)

    if not contents:
        raise HTTPException(status_code=400, detail="Image is empty.")

    if len(contents) > MAX_FILE_SIZE:
        raise HTTPException(
            status_code=413,
            detail="Image exceeds 10 MB.",
        )

    # 3. Verify that the uploaded bytes contain a valid image.
    try:
        with Image.open(BytesIO(contents)) as img:
            img.verify()

        # Reopen after verify(), then normalize to PNG.
        with Image.open(BytesIO(contents)) as img:
            if img.width * img.height > 25_000_000:
                raise HTTPException(
                    status_code=413,
                    detail="Image dimensions are too large.",
                )

            img.load()

            # Preserve transparency where possible.
            if img.mode in ("RGBA", "LA") or "transparency" in img.info:
                normalized = img.convert("RGBA")
            else:
                normalized = img.convert("RGB")

            buffer = BytesIO()
            normalized.save(buffer, format="PNG")
            png_bytes = buffer.getvalue()

    except Image.DecompressionBombError:
        raise HTTPException(status_code=413, detail="Image dimensions are too large.")
    except (UnidentifiedImageError, OSError, ValueError):
        raise HTTPException(
            status_code=400,
            detail="The uploaded file is not a valid supported image.",
        )

    job_id = str(uuid4())
    generation_preferences = json.dumps(customer_preferences.for_generation(), sort_keys=True)
    fingerprint = hashlib.sha256(png_bytes + generation_preferences.encode()).hexdigest()

    def persist_upload():
        repository = get_repository(DB_PATH)
        files = get_files(UPLOAD_DIR, GENERATED_DIR)
        job = {
            "job_id": job_id, "status": "received", "image_path": "",
            "preferences_json": generation_preferences, "owner_id": user.uid,
            "filename": Path((image.filename or "Jewelry photo").replace("\\", "/")).name[:255],
            "created_at": datetime.now(timezone.utc).isoformat(),
            "request_key": idempotency_key, "request_hash": fingerprint,
            "source_ready": False, "generation_mode": 'mock' if worker.MOCK_GENERATION else 'real',
        }
        saved, created = repository.reserve_job(job, PilotLimits.from_env())
        if not created and (saved['source_ready'] or saved['status'] not in ('received', 'queued')):
            return saved
        # The reserved row is invisible to workers until the source is durable.
        location = files.save_source(user.uid, saved['job_id'], png_bytes)
        repository.set_source(saved['job_id'], location)
        repository.activate_job(saved['job_id'])
        return repository.get_job(saved['job_id'], user.uid)

    saved = await asyncio.to_thread(persist_upload)
    await job_queue.put(saved['job_id'])
    return {"job_id": saved['job_id'], "status": saved['status']}


@app.get("/jobs")
def list_jobs(
    user: AuthUser = Depends(require_verified_user),
    limit: int = Query(12, ge=1, le=100),
):
    rows = get_repository(DB_PATH).list_jobs(user.uid, limit)
    return [{
        "job_id": row["job_id"], "status": row["status"],
        "preferences": json.loads(row["preferences_json"]),
        "filename": row["filename"], "created_at": row["created_at"],
    } for row in rows]


class ProfileUpdate(BaseModel):
    name: str = Field(max_length=80)
    business: str = Field(max_length=120)


@app.get("/me")
def get_profile(user: AuthUser = Depends(require_user)):
    row = get_repository(DB_PATH).get_profile(user.uid, user.name)
    return {
        "uid": user.uid, "name": row["name"], "business": row["business"],
        "email": user.email, "phone": user.phone,
        "email_verified": user.email_verified,
    }


@app.put("/me")
def update_profile(body: ProfileUpdate, user: AuthUser = Depends(require_user)):
    get_repository(DB_PATH).save_profile(user.uid, body.name.strip(), body.business.strip())
    return get_profile(user)


@app.get("/jobs/{job_id}")
def get_job(job_id: str, user: AuthUser = Depends(require_verified_user)):
    job = owned_job(job_id, user.uid)
    return {"job_id": job["job_id"], "status": job["status"]}


def owned_job(job_id, owner_id):
    job = get_repository(DB_PATH).get_job(job_id, owner_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found.")
    return job


def image_response(location, filename=None):
    try:
        data = get_files(UPLOAD_DIR, GENERATED_DIR).read(location)
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="Image is unavailable.")
    headers = {"Cache-Control": "private, no-store"}
    if filename:
        headers["Content-Disposition"] = f'attachment; filename="{filename}"'
    return Response(content=data, media_type="image/png", headers=headers)


@app.get("/jobs/{job_id}/result")
def get_job_result(job_id: str, user: AuthUser = Depends(require_verified_user)):
    job = owned_job(job_id, user.uid)
    if job["status"] != "completed":
        raise HTTPException(status_code=409, detail=f"Image is not ready. Current status: {job['status']}")
    files = get_files(UPLOAD_DIR, GENERATED_DIR)
    return image_response(files.location(user.uid, job_id, 'result.png'), f"{job_id}.png")


@app.get("/jobs/{job_id}/source")
def get_job_source(job_id: str, user: AuthUser = Depends(require_verified_user)):
    job = owned_job(job_id, user.uid)
    if not job.get("source_ready", True) or not job["image_path"]:
        raise HTTPException(status_code=409, detail="The photo upload is not ready yet.")
    return image_response(job["image_path"])


@app.delete('/jobs/{job_id}', status_code=204)
def delete_job(job_id: str, user: AuthUser = Depends(require_verified_user)):
    try:
        deleted = get_repository(DB_PATH).mark_deleted(job_id, user.uid)
    except ValueError as error:
        raise HTTPException(status_code=409, detail=str(error))
    if not deleted:
        raise HTTPException(status_code=404, detail='Job not found.')
    return Response(status_code=204, headers={'Cache-Control': 'private, no-store'})
