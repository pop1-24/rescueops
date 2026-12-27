"""Provider boundary accepts only local, allowlisted features."""
import json
import os
import time
from typing import Literal, Protocol

import httpx
from pydantic import BaseModel, ConfigDict

from .policy import LANGS, PATTERNS


class Intent(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    prompt: Literal["retry", "address", "pay", "return", "redirect", "ops"]
    confidence: Literal["low", "high"]


class Provider(Protocol):
    def classify(self, lang: str, flags: list[str]) -> tuple[Intent | None, dict]: ...


class OpenAI:
    def __init__(self, key, transport=None, timeout=6):
        self.key = key
        self.transport = transport
        self.timeout = timeout
        self.error = None

    def classify(self, lang, flags):
        self.error = None
        if lang not in LANGS or not all(f in PATTERNS for f in flags):
            raise ValueError("unapproved features")
        model = "gpt-4.1-mini"
        data = {
            "model": model, "store": False, "temperature": 0,
            "messages": [
                {"role": "system", "content": "Select a clarification prompt for delivery support from detected cues. Never approve changes. Conflicting cues need ops. Unrelated requests need redirect."},
                {"role": "user", "content": json.dumps({"language": lang, "cues": flags})}],
            "response_format": {"type": "json_schema", "json_schema": {
                "name": "clarification", "strict": True, "schema": Intent.model_json_schema()}},
        }
        started = time.monotonic()
        usage = dict(model=model, tokens_in=None, tokens_out=None, usd=None)
        result = None
        try:
            with httpx.Client(timeout=self.timeout, transport=self.transport, trust_env=False) as client:
                response = client.post("https://api.openai.com/v1/chat/completions", json=data,
                                       headers={"Authorization": "Bearer " + self.key})
                response.raise_for_status()
                raw = response.json()
                tokens = raw["usage"]
                i, o = int(tokens["prompt_tokens"]), int(tokens["completion_tokens"])
                cost = (i * float(os.getenv("INPUT_USD_M", "0.40")) +
                        o * float(os.getenv("OUTPUT_USD_M", "1.60"))) / 1e6
                usage.update(tokens_in=i, tokens_out=o, usd=cost)
                result = Intent.model_validate_json(raw["choices"][0]["message"]["content"])
        except httpx.TimeoutException:
            self.error = "timeout"
        except httpx.HTTPStatusError as exc:
            self.error = "http_" + str(exc.response.status_code)
        except httpx.HTTPError:
            self.error = "network"
        except (ValueError, TypeError, KeyError, IndexError):
            self.error = "invalid_output"
        usage.update(ms=round(1000 * (time.monotonic() - started)), valid=result is not None)
        return result, usage
