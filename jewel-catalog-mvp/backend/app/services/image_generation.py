import base64
import os
from io import BytesIO
from PIL import Image
from app.services.preferences import EXPORT_SIZES
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI

from app.services.prompt_builder import build_catalog_prompt


# Load the API key from backend/.env
BACKEND_DIR = Path(__file__).resolve().parents[2]
load_dotenv(BACKEND_DIR / ".env")

## client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))




def generate_catalog_image(
    input_path: str | Path,
    output_path: str | Path,
    preferences: dict,
) -> None:


    api_key = os.getenv("OPENAI_API_KEY")

    if not api_key:
        raise RuntimeError(
            "Image generation is disabled: OPENAI_API_KEY is not configured."
        )

    client = OpenAI(api_key=api_key, timeout=90, max_retries=0)
    
    """Edit a jewelry image into a product-catalog image."""

    input_path = Path(input_path)
    output_path = Path(output_path)

    prompt = build_catalog_prompt(preferences)

    output_path.parent.mkdir(parents=True, exist_ok=True)

    canvas, target = EXPORT_SIZES.get(preferences.get('export_preset'), ((1024, 1024), (1024, 1024)))
    with input_path.open("rb") as image_file:
        result = client.images.edit(
            model=os.getenv("IMAGE_MODEL", "gpt-image-2.5-sunburst"),
            image=image_file,
            prompt=prompt,
            quality="high",
            output_format="png",
            size=f"{canvas[0]}x{canvas[1]}",
        )

    image_base64 = result.data[0].b64_json

    if not image_base64:
        raise RuntimeError("The image API returned no image data.")

    image_bytes = base64.b64decode(image_base64)
    if not preferences.get('export_preset'):
        output_path.write_bytes(image_bytes)
        return
    with Image.open(BytesIO(image_bytes)) as image:
        if image.width * target[1] != image.height * target[0]:
            raise ValueError('Unexpected image aspect ratio.')
        image.resize(target, Image.Resampling.LANCZOS).save(output_path, 'PNG')
