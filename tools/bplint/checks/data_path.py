"""DA001, DA002, DA003: the Data path and build section on use-case pages.

The check runs only when a use-case page carries the section; a missing section
is SC001's job (section order in budgets.yaml).

DA001: the section's H3s are exactly SUBHEADINGS, in order.
DA002: Model call names the endpoint of every slot in otel_slots and holds a
       ```json example.
DA003: the section names a call, flag, or image tag the blueprints never use,
       or the section (or one of its H3s) is a stub.
"""

from __future__ import annotations

import re

from ..markdown import _MD
from ..report import Finding
from . import structure_type

SECTION = "Data path and build"
SUBHEADINGS = (
    "Source and feed",
    "Preparation",
    "Model call",
    "Output and destination",
    "Safety valves",
    "Components and what you build",
)
MODEL_CALL = "Model call"

# Slot -> (label, pattern) pairs that must all match inside Model call.
# "/v1/completions" must not match the tail of "/v1/chat/completions".
_CHAT = ("/v1/chat/completions", re.compile(r"/v1/chat/completions\b"))
SLOT_ENDPOINTS = {
    "embedding": [("/v1/embeddings", re.compile(r"/v1/embeddings\b"))],
    "reranker": [("/rerank", re.compile(r"/rerank\b"))],
    "classification": [("/classify", re.compile(r"/classify\b"))],
    "decision": [_CHAT, ("top_logprobs", re.compile(r"\btop_logprobs\b"))],
    "llm": [_CHAT],
    "safety": [("/v1/completions", re.compile(r"(?<!/chat)/v1/completions\b"))],
}

# Token shown in the message -> pattern searched in the whole section.
FORBIDDEN = {
    "/v1/systemone": re.compile(r"/v1/systemone\b"),
    "/v1/score": re.compile(r"/v1/score\b"),
    ":latest": re.compile(r":latest\b"),
    "VLLM_ALLOW_RUNTIME_LORA_UPDATING": re.compile(r"VLLM_ALLOW_RUNTIME_LORA_UPDATING"),
}

_JSON_FENCE = re.compile(r"^\s*(```|~~~)\s*json\b", re.M)


def _subsections(sec) -> list[tuple[str, int, str]]:
    """(title, file line, body) for each H3 in the section, in page order."""
    lines = sec.body_text.splitlines()
    tokens = _MD.parse(sec.body_text)
    heads = [
        (t.map[0], tokens[i + 1].content.strip())
        for i, t in enumerate(tokens)
        if t.type == "heading_open" and t.tag == "h3" and t.map
    ]
    out = []
    for n, (start, title) in enumerate(heads):
        end = heads[n + 1][0] if n + 1 < len(heads) else len(lines)
        body = "\n".join(lines[start + 1 : end]).strip()
        out.append((title, sec.body_line + start, body))
    return out


def _subheading_findings(doc, sec, subs) -> list[Finding]:
    titles = tuple(t for t, _, _ in subs)
    if titles == SUBHEADINGS:
        return []
    found = ", ".join(titles) if titles else "none"
    return [
        Finding(
            doc.path, sec.line, 1, "error", "DA001",
            f"'{SECTION}' needs these subheadings in this order: {', '.join(SUBHEADINGS)}; found {found}",
        )
    ]


def _endpoint_findings(doc, subs) -> list[Finding]:
    call = next(((line, body) for t, line, body in subs if t == MODEL_CALL), None)
    if call is None:
        return []  # DA001 reports the missing subheading
    line, body = call
    out = []
    slots = doc.front_matter.get("otel_slots") or []
    for slot in slots:
        for label, pat in SLOT_ENDPOINTS.get(slot, []):
            if not pat.search(body):
                out.append(
                    Finding(
                        doc.path, line, 1, "error", "DA002",
                        f"Model call names no endpoint for slot '{slot}'; expected {label}",
                    )
                )
    if not _JSON_FENCE.search(body):
        out.append(
            Finding(
                doc.path, line, 1, "error", "DA002",
                "Model call holds no ```json example request and response",
            )
        )
    return out


def _forbidden_findings(doc, sec, marker, subs) -> list[Finding]:
    out = []
    text = sec.body_text
    for token, pat in FORBIDDEN.items():
        m = pat.search(text)
        if m:
            line = sec.body_line + text.count("\n", 0, m.start())
            out.append(
                Finding(
                    doc.path, line, 1, "error", "DA003",
                    f"'{SECTION}' names '{token}', which the blueprints never use; remove it",
                )
            )
    if marker:
        stub_msg = "the data path section cannot be a stub; fill it"
        if text.strip().startswith(marker):
            out.append(Finding(doc.path, sec.line, 1, "error", "DA003", stub_msg))
        for title, line, body in subs:
            if body.startswith(marker):
                out.append(
                    Finding(doc.path, line, 1, "error", "DA003", f"'{title}': {stub_msg}")
                )
    return out


def check(doc, ctx) -> list[Finding]:
    if structure_type(doc, ctx) != "use-case":
        return []
    sec = next((s for s in doc.sections if s.level == 2 and s.title == SECTION), None)
    if sec is None:
        return []
    subs = _subsections(sec)
    marker = ctx.budgets.get("stub_marker")
    return (
        _subheading_findings(doc, sec, subs)
        + _endpoint_findings(doc, subs)
        + _forbidden_findings(doc, sec, marker, subs)
    )
