import base64
import logging
import os
from io import BytesIO
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI
from PIL import Image

from app.services.preferences import EXPORT_SIZES
from app.services.prompt_builder import build_catalog_prompt


# Load the API key from backend/.env
BACKEND_DIR = Path(__file__).resolve().parents[2]
load_dotenv(BACKEND_DIR / ".env")

QUALITIES = ('low', 'medium', 'high', 'xhigh', 'max', 'auto')
# Seconds to wait for one image. Higher quality takes longer; the worker renews its job lease meanwhile.
TIMEOUTS = {'xhigh': 240, 'max': 300}
# Listed US dollar prices per million tokens (text input, image input, image output), for the usage log
# only. Exact model names: any other model, including a cheaper variant, logs tokens without an estimate.
GPT_IMAGE_2_5_PRICES = (5.0, 8.0, 30.0)
LISTED_PRICES = {
    'gpt-image-2.5-sunburst': GPT_IMAGE_2_5_PRICES,
    'gpt-image-2.5-sunburst-2026-09-08': GPT_IMAGE_2_5_PRICES,
    'gpt-image-2.5-flare': GPT_IMAGE_2_5_PRICES,
}

# Token counts only: never the prompt, the photo or anything about the seller.
usage_log = logging.getLogger('jewel.image_usage')
if not usage_log.handlers:
    _handler = logging.StreamHandler()
    _handler.setFormatter(logging.Formatter('%(asctime)s %(name)s %(message)s'))
    usage_log.addHandler(_handler)
    usage_log.setLevel(logging.INFO)
    usage_log.propagate = False


def image_quality() -> str:
    """IMAGE_QUALITY from the backend settings; high when unset. Startup rejects anything else."""
    quality = os.getenv('IMAGE_QUALITY', '').strip().lower() or 'high'
    if quality not in QUALITIES:
        raise ValueError('IMAGE_QUALITY must be one of: ' + ', '.join(QUALITIES) + '.')
    return quality


def log_usage(job_id, model: str, quality: str, size: str, usage) -> None:
    """One line per real image, so the owner can see what each image actually cost."""
    if usage is None:
        return

    def count(source, name):
        value = getattr(source, name, None)
        return value if isinstance(value, int) else None

    details = getattr(usage, 'input_tokens_details', None)
    text, image, output = count(details, 'text_tokens'), count(details, 'image_tokens'), count(usage, 'output_tokens')
    estimate = ''
    prices = LISTED_PRICES.get(model)
    if prices and None not in (text, image, output):
        dollars = (text * prices[0] + image * prices[1] + output * prices[2]) / 1_000_000
        estimate = f' estimated_usd={dollars:.4f}'
    usage_log.info('job=%s model=%s quality=%s size=%s input_text=%s input_image=%s output=%s total=%s%s',
                   job_id, model, quality, size, text, image, output, count(usage, 'total_tokens'), estimate)


def generate_catalog_image(
    input_path: str | Path,
    output_path: str | Path,
    preferences: dict,
) -> None:
    """Edit a jewellery photo into a catalogue image."""
    api_key = os.getenv("OPENAI_API_KEY")

    if not api_key:
        raise RuntimeError(
            "Image generation is disabled: OPENAI_API_KEY is not configured."
        )

    quality = image_quality()
    model = os.getenv("IMAGE_MODEL", "gpt-image-2.5-sunburst")
    client = OpenAI(api_key=api_key, timeout=TIMEOUTS.get(quality, 150), max_retries=0)

    input_path = Path(input_path)
    output_path = Path(output_path)

    prompt = build_catalog_prompt(preferences)

    output_path.parent.mkdir(parents=True, exist_ok=True)

    canvas, target = EXPORT_SIZES.get(preferences.get('export_preset'), ((1024, 1024), (1024, 1024)))
    size = f"{canvas[0]}x{canvas[1]}"
    with input_path.open("rb") as image_file:
        result = client.images.edit(
            model=model,
            image=image_file,
            prompt=prompt,
            quality=quality,
            output_format="png",
            size=size,
        )
    log_usage(preferences.get('variation_seed'), model, quality, size, getattr(result, 'usage', None))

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
        # Canvases are never smaller than the export, so this only ever shrinks.
        image.resize(target, Image.Resampling.LANCZOS).save(output_path, 'PNG')
