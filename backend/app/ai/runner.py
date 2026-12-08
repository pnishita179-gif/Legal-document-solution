"""Structured AI execution: prompt templating, JSON validation, grounding checks and execution logs.

Modes recorded on every result:
  watsonx       — answer produced by IBM watsonx.ai and validated
  demo          — watsonx.ai not configured; a deterministic, explicitly labelled demo implementation ran
  fallback      — watsonx.ai is configured but the call failed; deterministic output shown with that label
  deterministic — the service is rule-based by design (no LLM involved)
"""
from __future__ import annotations

import json
import logging
import re
import time
import uuid
from collections.abc import Callable
from typing import TypeVar

from pydantic import BaseModel, ValidationError
from sqlalchemy.orm import Session

from app.ai.prompts import SYSTEM_GUARD, TEMPLATES
from app.ai.watsonx_client import WatsonxError, watsonx
from app.core.config import settings
from app.models import AIProcessingRun, SystemSetting

log = logging.getLogger(__name__)
T = TypeVar("T", bound=BaseModel)


class AIResult:
    def __init__(self, data, mode: str, run_id: uuid.UUID | None, error: str | None = None):
        self.data, self.mode, self.run_id, self.error = data, mode, run_id, error


def ai_mode() -> str:
    if settings.watsonx_configured:
        return "watsonx"
    return "demo" if settings.AI_DEMO_MODE else "disabled"


def get_template(db: Session, name: str) -> str:
    row = db.get(SystemSetting, f"prompt.{name}")
    if row and isinstance(row.value, str) and row.value.strip():
        return row.value
    return TEMPLATES[name]


def _extract_json(text: str):
    text = text.strip()
    text = re.sub(r"^```(?:json)?|```$", "", text, flags=re.M).strip()
    start = min([i for i in (text.find("{"), text.find("[")) if i >= 0], default=-1)
    if start < 0:
        raise ValueError("No JSON object in model output")
    depth, end, opener = 0, -1, text[start]
    closer = "}" if opener == "{" else "]"
    in_str = esc = False
    for i in range(start, len(text)):
        ch = text[i]
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch == opener:
            depth += 1
        elif ch == closer:
            depth -= 1
            if depth == 0:
                end = i
                break
    return json.loads(text[start:end + 1])


def grounded(quote: str | None, source: str) -> bool:
    """True when the quote appears (whitespace/case-insensitively) in the source document."""
    if not quote:
        return False
    norm = lambda s: re.sub(r"\s+", " ", s.lower().replace("’", "'")).strip()  # noqa: E731
    q = norm(quote)
    return len(q) >= 3 and q[:400] in norm(source)


def _log_run(db: Session, service: str, mode: str, status: str, started: float, version_id=None, template=None,
             attempts=1, in_chars=0, out_chars=0, error=None) -> uuid.UUID:
    run = AIProcessingRun(service=service, version_id=version_id, mode=mode,
                          model_id=settings.WATSONX_MODEL_ID if mode == "watsonx" else None, prompt_template=template,
                          status=status, duration_ms=int((time.time() - started) * 1000), attempts=attempts,
                          input_chars=in_chars, output_chars=out_chars, error=(error or "")[:500] or None)
    db.add(run)
    db.flush()
    return run.id


def run_structured(db: Session, *, service: str, template: str, variables: dict, schema: type[T],
                   demo: Callable[[], T], version_id=None, max_tokens: int = 2000) -> AIResult:
    """Run an LLM task with schema validation; otherwise run the labelled deterministic implementation."""
    started = time.time()
    if not settings.watsonx_configured:
        data = demo()
        rid = _log_run(db, service, "demo", "success", started, version_id, template)
        return AIResult(data, "demo", rid)
    prompt = get_template(db, template).format(**variables)
    messages = [{"role": "system", "content": SYSTEM_GUARD}, {"role": "user", "content": prompt}]
    attempts, err = 0, None
    for attempts in range(1, 3):
        try:
            out = watsonx.chat(messages, max_tokens=max_tokens)
            data = schema.model_validate(_extract_json(out))
            rid = _log_run(db, service, "watsonx", "success", started, version_id, template, attempts, len(prompt), len(out))
            return AIResult(data, "watsonx", rid)
        except (ValidationError, ValueError) as exc:
            err = f"invalid structured output: {type(exc).__name__}"
            messages.append({"role": "user", "content": "Your previous reply was not valid JSON for the schema. Reply with JSON only."})
        except WatsonxError as exc:
            err = str(exc)
            break
    log.warning("AI service %s failed: %s", service, err)
    data = demo()
    rid = _log_run(db, service, "fallback", "fallback", started, version_id, template, attempts, len(prompt), 0, err)
    return AIResult(data, "fallback", rid, err)
