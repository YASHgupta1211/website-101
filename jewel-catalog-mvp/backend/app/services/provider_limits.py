"""Provider admission settings and safe retries for explicitly rejected requests."""
import math
import os
import random
import time
from dataclasses import dataclass
from email.utils import parsedate_to_datetime

from openai import RateLimitError


@dataclass(frozen=True)
class ProviderLimits:
    concurrency: int = 1
    interval: int = 6

    @classmethod
    def from_env(cls):
        concurrency = int(os.getenv('IMAGE_PROVIDER_CONCURRENCY', '1'))
        interval = int(os.getenv('IMAGE_PROVIDER_INTERVAL_SECONDS', '6'))
        if not 1 <= concurrency <= 20 or not 0 <= interval <= 3600:
            raise ValueError('Invalid image provider queue settings.')
        return cls(concurrency, interval)


def rate_limit_delay(error, attempt):
    # A timeout/connection failure/5xx may follow a billed attempt. Only an
    # explicit temporary rate rejection qualifies for automatic provider retry.
    if not isinstance(error, RateLimitError):
        return None
    body = error.body if isinstance(error.body, dict) else {}
    body = body.get('error', body)
    if not isinstance(body, dict):
        return None
    code, kind = body.get('code'), body.get('type')
    if code not in ('rate_limit_exceeded', 'slow_down') and not (kind == 'rate_limit_error' and not code):
        return None
    delay = None
    headers = error.response.headers
    try:
        if headers.get('retry-after-ms'):
            delay = float(headers['retry-after-ms']) / 1000
        elif headers.get('retry-after'):
            try:
                delay = float(headers['retry-after'])
            except ValueError:
                delay = parsedate_to_datetime(headers['retry-after']).timestamp() - time.time()
    except (ValueError, TypeError, OverflowError):
        pass
    if delay is None or not math.isfinite(delay) or delay < 0:
        delay = min(300, 15 * 2 ** (attempt - 1)) + random.uniform(0, 5)
    # Bound total waiting; never shorten a valid long Retry-After and retry early.
    if delay > 3600:
        return None
    return max(1, math.ceil(delay))
