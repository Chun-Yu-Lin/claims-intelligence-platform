import time
from collections.abc import Callable
from dataclasses import dataclass, replace
from decimal import Decimal
from pathlib import PurePosixPath
from urllib.parse import urlparse

from pydantic import BaseModel, ValidationError

from claims_core.domain.models import Document, ExtractionRun
from claims_core.ports import LLMClient, LLMRequest, LLMResponse
from claims_core.settings import ModelPlan
from claims_core.trust.prompts import PROMPT_VERSION, PROMPTS, REPAIR_SUFFIX
from claims_core.trust.schemas import EXTRACTION_SCHEMAS, json_schema

MIME_BY_SUFFIX = {
    ".pdf": "application/pdf",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
}


def mime_type_for(uri: str) -> str:
    suffix = PurePosixPath(urlparse(uri).path).suffix.lower()
    return MIME_BY_SUFFIX.get(suffix, "application/pdf")


@dataclass(frozen=True)
class Pricing:
    input_usd_per_mtok: float
    output_usd_per_mtok: float

    def cost(self, input_tokens: int, output_tokens: int) -> Decimal:
        usd = (
            input_tokens * self.input_usd_per_mtok + output_tokens * self.output_usd_per_mtok
        ) / 1_000_000
        return Decimal(str(round(usd, 6)))


@dataclass(frozen=True)
class ExtractionConfig:
    model: str
    temperature: float | None
    pricing: Pricing
    max_attempts: int = 3
    backoff_seconds: float = 1.0

    @classmethod
    def from_plan(cls, plan: ModelPlan) -> "ExtractionConfig":
        return cls(
            model=plan.model,
            temperature=plan.temperature,
            pricing=Pricing(plan.input_usd_per_mtok, plan.output_usd_per_mtok),
        )


class LLMCallFailed(RuntimeError):
    pass


def _call_with_retry(
    llm: LLMClient, request: LLMRequest, config: ExtractionConfig, sleep: Callable[[float], None]
) -> LLMResponse:
    for attempt in range(1, config.max_attempts + 1):
        try:
            return llm.generate_json(request)
        except Exception as exc:
            if attempt == config.max_attempts:
                raise LLMCallFailed(
                    f"LLM call failed after {config.max_attempts} attempts: {exc!r}"
                ) from exc
            sleep(config.backoff_seconds * 2 ** (attempt - 1))
    raise AssertionError("unreachable")


def _parse(schema: type[BaseModel], text: str) -> tuple[dict | None, str | None]:
    try:
        return schema.model_validate_json(text).model_dump(mode="json"), None
    except ValidationError as exc:
        return None, str(exc)


def extract_document(
    llm: LLMClient,
    document: Document,
    data: bytes,
    *,
    run_index: int,
    config: ExtractionConfig,
    sleep: Callable[[float], None] = time.sleep,
) -> ExtractionRun:
    schema = EXTRACTION_SCHEMAS[document.doc_type]
    request = LLMRequest(
        model=config.model,
        prompt=PROMPTS[document.doc_type],
        document=data,
        mime_type=mime_type_for(document.uri),
        json_schema=json_schema(schema),
        temperature=config.temperature,
        run_index=run_index,
    )
    responses = [_call_with_retry(llm, request, config, sleep)]
    output, error = _parse(schema, responses[0].text)
    if output is None:
        repair = replace(request, prompt=request.prompt + REPAIR_SUFFIX.format(error=error[:500]))
        responses.append(_call_with_retry(llm, repair, config, sleep))
        output, error = _parse(schema, responses[-1].text)

    input_tokens = sum(r.input_tokens for r in responses)
    output_tokens = sum(r.output_tokens for r in responses)
    return ExtractionRun(
        document_id=document.document_id,
        model=config.model,
        prompt_version=PROMPT_VERSION,
        run_index=run_index,
        output=output,
        error=None if output is not None else f"invalid output after repair: {error[:500]}",
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        cost_usd=config.pricing.cost(input_tokens, output_tokens),
        latency_ms=sum(r.latency_ms for r in responses),
    )
