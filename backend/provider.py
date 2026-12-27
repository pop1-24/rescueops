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


class Gemini:
    model = "gemini-3.1-flash-lite"

    def __init__(self, key, transport=None):
        self.key, self.transport = key, transport

    def classify(self, lang, flags):
        if lang not in LANGS or not all(f in PATTERNS for f in flags):
            raise ValueError("unapproved features")
        schema = Intent.model_json_schema()
        schema.pop("additionalProperties", None)
        prompt = ("Select a delivery support clarification prompt. Never authorize actions. "
                  "Conflicting cues need ops. Unrelated requests need redirect. "
                  + json.dumps({"language": lang, "cues": flags}))
        payload = {"contents": [{"parts": [{"text": prompt}]}],
                   "generationConfig": {"temperature": 0, "maxOutputTokens": 128,
                                        "responseMimeType": "application/json", "responseSchema": schema}}
        start = time.monotonic()
        usage = dict(model=self.model, tokens_in=None, tokens_out=None, usd=None)
        result = None
        self.error = None
        try:
            with httpx.Client(timeout=8, transport=self.transport, trust_env=False) as client:
                response = client.post("https://generativelanguage.googleapis.com/v1beta/models/"
                                       + self.model + ":generateContent",
                                       headers={"x-goog-api-key": self.key}, json=payload)
                response.raise_for_status()
                raw = response.json()
                tokens = raw["usageMetadata"]
                i = int(tokens["promptTokenCount"])
                o = int(tokens["candidatesTokenCount"]) + int(tokens.get("thoughtsTokenCount", 0))
                usage.update(tokens_in=i, tokens_out=o)
                result = Intent.model_validate_json(raw["candidates"][0]["content"]["parts"][0]["text"])
                usage["usd"] = (i*float(os.getenv("GEMINI_INPUT_USD_M") or "0.25") +
                                o*float(os.getenv("GEMINI_OUTPUT_USD_M") or "1.50"))/1e6
        except httpx.HTTPStatusError as exc:
            self.error = "http_" + str(exc.response.status_code)
        except (httpx.HTTPError, ValueError, TypeError, KeyError, IndexError):
            self.error = "provider_or_schema"
        usage.update(ms=round(1000*(time.monotonic()-start)), valid=result is not None)
        return result, usage


def configured():
    name = os.getenv("LLM_PROVIDER", "openai").lower()
    if name == "gemini" and os.getenv("GEMINI_API_KEY"):
        return Gemini(os.environ["GEMINI_API_KEY"])
    if name == "openai" and os.getenv("OPENAI_API_KEY"):
        return OpenAI(os.environ["OPENAI_API_KEY"])
    return None

