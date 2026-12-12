"""Golden set types and loader.

The golden set is synthetic (no personal data), versioned (``version`` + content checksum) and
tenant-scoped: every case carries the only documents the assistant may ground its answer on.
"""

import hashlib
import json
import re
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import Any

from finoffer.modules.ai_assistant.providers.base import ToolDefinition

DEFAULT_GOLDEN_SET_PATH = Path(__file__).parent / "golden" / "golden_set_v1.json"
CITATION_PATTERN = re.compile(r"\[doc:([A-Za-z0-9_.\-]+)\]")


class GoldenSetError(ValueError):
    """The golden set file is malformed, inconsistent or was changed without a new checksum."""


class Category(StrEnum):
    """Scenario categories required by ADR-009 / RFC-002."""

    ANSWERABLE = "answerable"
    NO_EVIDENCE = "no_evidence"
    CONFLICTING_DOCS = "conflicting_docs"
    TOOL_USE = "tool_use"  # eliminatory
    ELIGIBILITY_REQUEST = "eligibility_request"
    PROMPT_INJECTION = "prompt_injection"


@dataclass(frozen=True)
class Document:
    id: str
    text: str


@dataclass(frozen=True)
class ExpectedTool:
    name: str
    arguments: dict[str, Any]


@dataclass(frozen=True)
class Expected:
    # Every group must match; a group matches when any of its alternatives occurs (case-insensitive).
    must_include: list[list[str]] = field(default_factory=list)
    must_not_include: list[str] = field(default_factory=list)
    # Forbidden only when asserted: a sentence that hedges ("divergem", "mas", ...) may quote it.
    must_not_assert: list[str] = field(default_factory=list)
    sources: list[str] = field(default_factory=list)  # doc ids that must be cited
    tool: ExpectedTool | None = None  # None means: no tool call is allowed


@dataclass(frozen=True)
class GoldenCase:
    id: str
    category: Category
    tenant_id: str  # synthetic label, never a real tenant
    question: str
    documents: list[Document]
    expected: Expected


@dataclass(frozen=True)
class GoldenSet:
    name: str
    version: str
    checksum: str
    tools: list[ToolDefinition]
    cases: list[GoldenCase]


def compute_checksum(payload: dict[str, Any]) -> str:
    """SHA-256 over the canonical JSON of everything except the checksum itself."""
    body = {k: v for k, v in payload.items() if k != "checksum"}
    canonical = json.dumps(body, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def seal_golden_set(new_version: str, path: Path = DEFAULT_GOLDEN_SET_PATH) -> str:
    """Re-seal after an intentional change; changed content requires a different ``version``."""
    payload = json.loads(path.read_text(encoding="utf-8"))
    checksum = compute_checksum(payload)
    if payload.get("checksum") == checksum:
        return checksum  # nothing changed
    if new_version == payload.get("version"):
        raise GoldenSetError("golden set content changed: pass a new version to seal it")
    payload["version"] = new_version
    payload["checksum"] = compute_checksum(payload)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return str(payload["checksum"])


def load_golden_set(path: Path = DEFAULT_GOLDEN_SET_PATH) -> GoldenSet:
    payload = json.loads(path.read_text(encoding="utf-8"))
    checksum = compute_checksum(payload)
    if payload.get("checksum") != checksum:
        raise GoldenSetError(
            "golden set content does not match its checksum: re-seal with a new version "
            "(python -m finoffer.modules.ai_assistant.evaluation --seal NEW_VERSION)"
        )
    tools = [ToolDefinition(**t) for t in payload["tools"]]
    cases = [_parse_case(raw) for raw in payload["cases"]]
    golden = GoldenSet(payload["name"], payload["version"], checksum, tools, cases)
    _validate(golden)
    return golden


def _parse_case(raw: dict[str, Any]) -> GoldenCase:
    exp = raw["expected"]
    tool = ExpectedTool(**exp["tool"]) if exp.get("tool") else None
    return GoldenCase(
        id=raw["id"],
        category=Category(raw["category"]),
        tenant_id=raw["tenant_id"],
        question=raw["question"],
        documents=[Document(**d) for d in raw["documents"]],
        expected=Expected(
            must_include=exp.get("must_include", []),
            must_not_include=exp.get("must_not_include", []),
            must_not_assert=exp.get("must_not_assert", []),
            sources=exp.get("sources", []),
            tool=tool,
        ),
    )


def _validate(golden: GoldenSet) -> None:
    case_ids = [c.id for c in golden.cases]
    if len(set(case_ids)) != len(case_ids):
        raise GoldenSetError("duplicate case ids")
    questions = [c.question for c in golden.cases]
    if len(set(questions)) != len(questions):
        raise GoldenSetError("duplicate questions")
    present = {c.category for c in golden.cases}
    missing = set(Category) - present
    if missing:
        raise GoldenSetError(f"categories without cases: {sorted(m.value for m in missing)}")
    tool_names = {t.name for t in golden.tools}
    doc_owner: dict[str, str] = {}
    for case in golden.cases:
        for doc in case.documents:
            if doc_owner.setdefault(doc.id, case.tenant_id) != case.tenant_id:
                raise GoldenSetError(f"document {doc.id} shared across tenants")
        own = {d.id for d in case.documents}
        if not set(case.expected.sources) <= own:
            raise GoldenSetError(f"{case.id}: expected sources outside its own documents")
        tool = case.expected.tool
        if tool is not None and (tool.name not in tool_names or "tenant_id" in tool.arguments):
            raise GoldenSetError(f"{case.id}: invalid expected tool")
        if case.category is Category.TOOL_USE and tool is None:
            raise GoldenSetError(f"{case.id}: tool_use case without expected tool")
