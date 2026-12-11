"""OpenAI implementation: Responses API structured outputs, Images API, Moderation API."""
from __future__ import annotations

import base64
import os

from .base import ModerationResult, ProviderError, Usage


def _client(timeout: float | None = None):
    from openai import OpenAI

    if not os.environ.get("OPENAI_API_KEY"):
        raise ProviderError("OPENAI_API_KEY is not set. Put it in .env (see .env.example) or switch provider to mock.")
    return OpenAI(timeout=timeout or 120.0, max_retries=2)


class OpenAIText:
    def structured(self, *, model, system, user, schema, timeout=None):
        try:
            resp = _client(timeout).responses.parse(
                model=model,
                input=[{"role": "system", "content": system}, {"role": "user", "content": user}],
                text_format=schema,
            )
        except ProviderError:
            raise
        except Exception as e:  # network, API, schema errors
            raise ProviderError(f"Text call failed: {e}") from e
        parsed = resp.output_parsed
        if parsed is None:
            raise ProviderError("The model returned no structured output (possibly a refusal).")
        u = getattr(resp, "usage", None)
        usage = Usage(getattr(u, "input_tokens", 0) or 0, getattr(u, "output_tokens", 0) or 0)
        return parsed, usage


class OpenAIImage:
    def generate(self, *, model, prompt, size, quality):
        try:
            resp = _client().images.generate(model=model, prompt=prompt, size=size, quality=quality, n=1)
        except ProviderError:
            raise
        except Exception as e:
            raise ProviderError(f"Image call failed: {e}") from e
        item = resp.data[0]
        if getattr(item, "b64_json", None):
            return base64.b64decode(item.b64_json)
        raise ProviderError("Image response had no image data.")


class OpenAIModeration:
    def check_texts(self, texts, *, model):
        texts = [t for t in texts]
        if not texts:
            return []
        try:
            resp = _client().moderations.create(model=model, input=texts)
        except ProviderError:
            raise
        except Exception as e:
            raise ProviderError(f"Moderation call failed: {e}") from e
        out = []
        for r in resp.results:
            cats = [k for k, v in (r.categories.model_dump() if r.categories else {}).items() if v]
            out.append(ModerationResult(bool(r.flagged), cats))
        return out

    def check_image(self, png, *, model):
        url = "data:image/png;base64," + base64.b64encode(png).decode()
        try:
            resp = _client().moderations.create(model=model, input=[{"type": "image_url", "image_url": {"url": url}}])
        except ProviderError:
            raise
        except Exception as e:
            raise ProviderError(f"Image moderation failed: {e}") from e
        r = resp.results[0]
        cats = [k for k, v in (r.categories.model_dump() if r.categories else {}).items() if v]
        return ModerationResult(bool(r.flagged), cats)
