import hashlib
import hmac
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4
from io import BytesIO
from app.worker import job_queue
from app.job_dispatch import enqueue_saved_job
from app.job_policy import PilotLimits, check_invitation
from app.persistence import get_repository
from app.supabase_backend import get_files
import asyncio

from fastapi import Depends, File, UploadFile
from app.auth import AuthUser, require_verified_user
from PIL import Image, UnidentifiedImageError
from pydantic import BaseModel
from fastapi import APIRouter, BackgroundTasks, HTTPException, Query, Request
from fastapi.responses import PlainTextResponse
from app.whatsapp_bot import handle_webhook_payload
from app.whatsapp_store import whatsapp_enabled

router = APIRouter(prefix="/webhooks/whatsapp", tags=["WhatsApp"])


def require_mock_user(user: AuthUser = Depends(require_verified_user)) -> AuthUser:
    if os.getenv("APP_ENV") == "production":
        raise HTTPException(status_code=404, detail="Not found.")
    return user


@router.get("")
async def verify_webhook(
    hub_mode: str | None = Query(None, alias="hub.mode"),
    hub_verify_token: str | None = Query(None, alias="hub.verify_token"),
    hub_challenge: str | None = Query(None, alias="hub.challenge"),
):
    expected_token = os.getenv("WHATSAPP_VERIFY_TOKEN")

    if (
        hub_mode == "subscribe"
        and expected_token
        and hmac.compare_digest(hub_verify_token or "", expected_token)
        and hub_challenge is not None
    ):
        return PlainTextResponse(hub_challenge)

    raise HTTPException(status_code=403, detail="Verification failed")


@router.post("")
async def receive_webhook(request: Request, background_tasks: BackgroundTasks):
    app_secret = os.getenv("WHATSAPP_APP_SECRET")
    signature = request.headers.get("X-Hub-Signature-256")

    if not app_secret or not signature:
        raise HTTPException(status_code=401, detail="Missing signature")

    body = await request.body()
    expected_signature = (
        "sha256="
        + hmac.new(
            app_secret.encode("utf-8"),
            body,
            hashlib.sha256,
        ).hexdigest()
    )

    if not hmac.compare_digest(signature, expected_signature):
        raise HTTPException(status_code=401, detail="Invalid signature")

    try:
        payload = json.loads(body)
    except json.JSONDecodeError:
        raise HTTPException(status_code=400, detail="Invalid JSON")

    # Acknowledge at once; Meta retries slow webhooks. Messages are handled after the
    # response, and each message id only once (see app/whatsapp_bot.py).
    if isinstance(payload, dict) and payload.get("object") == "whatsapp_business_account" and whatsapp_enabled():
        background_tasks.add_task(handle_webhook_payload, payload)

    return {"received": True}


DB_PATH = Path("jobs.db")
MOCK_UPLOAD_DIR = Path("uploads/mock_whatsapp")
MOCK_UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
MAX_IMAGE_SIZE = 10 * 1024 * 1024

QUESTIONS = [
    {
        "key": "model_type",
        "question": "What type of model do you prefer?",
        "options": ["Female", "Male", "Product only"],
    },
    {
        "key": "age_range",
        "question": "What age range should the model appear to be?",
        "options": ["Young adult", "Mature adult"],
    },
    {
        "key": "skin_tone",
        "question": "What skin tone do you prefer?",
        "options": [
            "Fair", "Light-medium", "Medium", "Deep", "Choose for me"
        ],
    },
    {
        "key": "outfit",
        "question": "What outfit style and colour do you prefer?",
        "options": [
            "Traditional", "Contemporary", "Formal", "Custom"
        ],
    },
    {
        "key": "background",
        "question": "What background or overall look do you prefer?",
        "options": [
            "Luxury studio", "Wedding", "Festive", "Minimal", "Choose for me"
        ],
    },
]


def init_mock_sessions():
    get_repository(DB_PATH).initialize()


class MockMessage(BaseModel):
    message: str


def get_session(session_id: str, owner_id: str):
    row = get_repository(DB_PATH).get_session(session_id, owner_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Session not found.")
    return row


def prepare_generation_request(session: dict) -> dict:
    if session["status"] != "ready_for_generation":
        raise HTTPException(
            status_code=409,
            detail="Session is not ready for generation.",
        )

    answers = json.loads(session["answers_json"])

    return {
        "session_id": session["session_id"],
        "image_path": session["image_path"],
        "customer_preferences": answers,
        "inference_requirements": {
            "jewelry_type": "Identify from the uploaded image.",
            "styling": "Choose styling appropriate for the jewelry and customer preferences.",
            "outfit_color": "Choose a complementary color; do not assume a customer-specified color.",
            "pose_and_camera_angle": "Choose to showcase the jewelry clearly.",
            "lighting_and_background": "Choose to suit the requested background and jewelry.",
            "resolution": "Determine suitable output dimensions for a jewelry catalog.",
        },
        "generation_mode": "mock_not_started",
    }


@router.post("/mock/start")
def start_mock_conversation(user: AuthUser = Depends(require_mock_user)):
    session_id = str(uuid4())

    get_repository(DB_PATH).create_session({"session_id": session_id, "owner_id": user.uid})

    return {
        "session_id": session_id,
        "status": "awaiting_photo",
        "message": "Upload your jewelry photo to begin.",
    }


@router.post("/mock/{session_id}/photo")
async def upload_mock_photo(
    session_id: str,
    image: UploadFile = File(...),
    user: AuthUser = Depends(require_mock_user),
):
    session = await asyncio.to_thread(get_session, session_id, user.uid)

    if session["status"] != "awaiting_photo":
        raise HTTPException(
            status_code=409,
            detail="This session is not waiting for a photo.",
        )

    if not image.content_type or not image.content_type.startswith("image/"):
        raise HTTPException(status_code=400, detail="Upload an image.")

    contents = await image.read(MAX_IMAGE_SIZE + 1)

    if not contents:
        raise HTTPException(status_code=400, detail="Image is empty.")

    if len(contents) > MAX_IMAGE_SIZE:
        raise HTTPException(status_code=413, detail="Image exceeds 10 MB.")

    try:
        with Image.open(BytesIO(contents)) as img:
            img.verify()

        with Image.open(BytesIO(contents)) as img:
            if img.width * img.height > 25_000_000:
                raise HTTPException(
                    status_code=413,
                    detail="Image dimensions are too large.",
                )

            img.load()
            normalized = img.convert(
                "RGBA" if "A" in img.getbands() else "RGB"
            )
            buffer = BytesIO()
            normalized.save(buffer, format="PNG")

    except Image.DecompressionBombError:
        raise HTTPException(status_code=413, detail="Image dimensions are too large.")
    except (UnidentifiedImageError, OSError, ValueError):
        raise HTTPException(status_code=400, detail="Invalid image file.")
    finally:
        await image.close()

    def save_photo():
        files = get_files(uploads=MOCK_UPLOAD_DIR)
        path = files.save_source(user.uid, session_id, buffer.getvalue())
        get_repository(DB_PATH).update_session(session_id, user.uid, {
            "image_path": path, "status": "collecting_answers",
        })
    await asyncio.to_thread(save_photo)

    return {
        "session_id": session_id,
        "status": "collecting_answers",
        "question_number": 1,
        **QUESTIONS[0],
    }


@router.post("/mock/{session_id}/message")
def answer_mock_question(session_id: str, body: MockMessage, user: AuthUser = Depends(require_mock_user)):
    session = get_session(session_id, user.uid)

    if session["status"] != "collecting_answers":
        raise HTTPException(
            status_code=409,
            detail="Upload the photo before answering questions.",
        )

    
    
    index = session["question_index"]
    if index >= len(QUESTIONS):
        raise HTTPException(status_code=409, detail="Questions are complete.")

    answer = body.message.strip()
    if not answer:
        raise HTTPException(status_code=400, detail="Answer cannot be empty.")


    allowed = QUESTIONS[index]["options"]
    if answer.casefold() not in [option.casefold() for option in allowed]:
        raise HTTPException(
            status_code=422,
            detail={"message": "Choose a listed option.", "options": allowed},
        )

    answer = next(
        option for option in allowed
        if option.casefold() == answer.casefold()
    )


    answers = json.loads(session["answers_json"])
    question = QUESTIONS[index]
    answers[question["key"]] = answer
    next_index = index + 1
    complete = next_index == len(QUESTIONS)
    status = "ready_for_generation" if complete else "collecting_answers"

    get_repository(DB_PATH).update_session(session_id, user.uid, {
        "answers_json": json.dumps(answers), "question_index": next_index, "status": status,
    })

    if complete:
        return {
            "session_id": session_id,
            "status": status,
            "message": "All five answers collected. No generation job was started.",
            "request": {
                "image_path": session["image_path"],
                "specifications": answers,
                "generation_mode": "mock_not_started",
            },
        }

    return {
        "session_id": session_id,
        "status": status,
        "question_number": next_index + 1,
        **QUESTIONS[next_index],
    }


@router.post("/mock/{session_id}/create-job", status_code=201)
def create_mock_job(session_id: str, user: AuthUser = Depends(require_mock_user)):
    check_invitation(user.uid)
    session = get_session(session_id, user.uid)

    if session["status"] != "ready_for_generation":
        raise HTTPException(
            status_code=409,
            detail="Session is not ready for generation.",
        )

    request_data = prepare_generation_request(session)

    job_id = str(uuid4())

    saved, _ = get_repository(DB_PATH).reserve_job({
        "job_id": job_id, "status": "received", "image_path": request_data["image_path"],
        "preferences_json": json.dumps(request_data["customer_preferences"]),
        "owner_id": user.uid, "filename": "WhatsApp photo",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "request_key": "whatsapp-" + session_id,
        "request_hash": hashlib.sha256(json.dumps(request_data["customer_preferences"], sort_keys=True).encode()).hexdigest(),
        "source_ready": True, "generation_mode": "mock",
    }, PilotLimits.from_env())
    job_id = saved["job_id"]

    enqueue_saved_job(job_id, job_queue)

    return {
        "job_id": job_id,
        "status": "received",
        "message": "Mock job created and queued.",
    }


@router.get("/mock/{session_id}")
def inspect_mock_session(session_id: str, user: AuthUser = Depends(require_mock_user)):
    session = get_session(session_id, user.uid)
    return {
        "session_id": session["session_id"],
        "status": session["status"],
        "image_path": session["image_path"],
        "answers": json.loads(session["answers_json"]),
        "questions_answered": session["question_index"],
    }




