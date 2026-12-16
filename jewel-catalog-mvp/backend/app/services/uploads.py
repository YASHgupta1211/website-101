"""Shared image validation for single and bulk generation requests."""
import asyncio
from io import BytesIO

from fastapi import HTTPException, UploadFile
from PIL import Image, ImageOps, UnidentifiedImageError

MAX_FILE_SIZE = 5 * 1024 * 1024
MAX_SHOP_PHOTO_SIZE = 10 * 1024 * 1024
# WebP is accepted quietly; customer-facing messages still say JPG or PNG.
UPLOAD_TYPES = ('image/jpeg', 'image/png', 'image/webp')
UPLOAD_FORMATS = ('JPEG', 'PNG', 'WEBP')


async def normalize_shop_photo(image: UploadFile) -> bytes:
    if image.content_type not in UPLOAD_TYPES:
        raise HTTPException(400, 'Choose a JPG or PNG shop photo.')
    contents = await image.read(MAX_SHOP_PHOTO_SIZE + 1)
    if len(contents) > MAX_SHOP_PHOTO_SIZE:
        raise HTTPException(413, 'Shop photos must be 10 MB or smaller.')
    return await asyncio.to_thread(_square_thumbnail, contents, 'shop photo', 'WEBP')


async def normalize_profile_picture(image: UploadFile) -> bytes:
    if image.content_type not in UPLOAD_TYPES:
        raise HTTPException(400, 'Choose a JPG or PNG profile picture.')
    contents = await image.read(MAX_FILE_SIZE + 1)
    if len(contents) > MAX_FILE_SIZE:
        raise HTTPException(413, 'Profile pictures must be 5 MB or smaller.')
    return await asyncio.to_thread(_square_thumbnail, contents, 'profile picture', 'PNG')


def _square_thumbnail(contents: bytes, label: str, output_format: str) -> bytes:
    try:
        with Image.open(BytesIO(contents)) as image:
            if image.format not in UPLOAD_FORMATS:
                raise HTTPException(400, f'Choose a JPG or PNG {label}.')
            if image.width * image.height > 25_000_000:
                raise HTTPException(413, f'This {label} is too large in pixels.')
            oriented = ImageOps.exif_transpose(image)
            mode = 'RGBA' if oriented.has_transparency_data else 'RGB'
            thumbnail = ImageOps.fit(oriented.convert(mode), (384, 384), Image.Resampling.LANCZOS)
            thumbnail.info.clear()
            output = BytesIO()
            thumbnail.save(output, output_format, quality=83)
            return output.getvalue()
    except Image.DecompressionBombError:
        raise HTTPException(413, f'This {label} is too large in pixels.') from None
    except (UnidentifiedImageError, OSError, ValueError):
        raise HTTPException(400, f'This {label} could not be opened. Try another JPG or PNG.') from None


async def normalize_image(image: UploadFile) -> bytes:
    # 1. Check the declared content type.
    if image.content_type not in UPLOAD_TYPES:
        raise HTTPException(
            status_code=400,
            detail="Please upload a JPG or PNG image.",
        )

    # 2. Read one byte past the limit to detect oversized uploads.
    contents = await image.read(MAX_FILE_SIZE + 1)

    if not contents:
        raise HTTPException(status_code=400, detail="Image is empty.")

    if len(contents) > MAX_FILE_SIZE:
        raise HTTPException(
            status_code=413,
            detail="Image exceeds 5 MB.",
        )

    return await asyncio.to_thread(normalize_image_bytes, contents)


def normalize_image_bytes(contents: bytes) -> bytes:
    # 3. Verify that the uploaded bytes contain a valid image.
    try:
        with Image.open(BytesIO(contents)) as img:
            if img.format not in UPLOAD_FORMATS:
                raise HTTPException(status_code=400, detail="Please upload a JPG or PNG image.")
            img.verify()

        # Reopen after verify(), then normalize to PNG.
        with Image.open(BytesIO(contents)) as img:
            if img.width * img.height > 25_000_000:
                raise HTTPException(
                    status_code=413,
                    detail="Image dimensions are too large.",
                )

            img.load()
            # Phone photos often store pixels sideways with an EXIF rotation flag.
            # PNG drops that flag, so apply it now or the photo is stored and generated sideways.
            img = ImageOps.exif_transpose(img)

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
