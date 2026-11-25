"""Shared image validation for single and bulk generation requests."""
import asyncio
from io import BytesIO

from fastapi import HTTPException, UploadFile
from PIL import Image, UnidentifiedImageError

MAX_FILE_SIZE = 10 * 1024 * 1024


async def normalize_image(image: UploadFile) -> bytes:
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

    return await asyncio.to_thread(normalize_image_bytes, contents)


def normalize_image_bytes(contents: bytes) -> bytes:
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

    return png_bytes
