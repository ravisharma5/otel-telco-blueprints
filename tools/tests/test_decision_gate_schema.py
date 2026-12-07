"""Decision gate schema tests: payload fixtures, ceiling rules, and no defaults.

Valid payloads must pass. Each invalid payload breaks exactly one rule and
must fail. Thresholds are operator-set and referenced by policy version, so
the schema carries no `default` keyword and no threshold fields.

A gate decision records whether the Decision model ran. When a rule decides
the outcome without it (`decision_call: skipped`), the decision names the rule
in `skip_rule` and carries no model label, probabilities, or revision. Every
gate decision example on the architecture, platform, and catalog pages must
validate against the schema.
"""

from __future__ import annotations

import json
import pathlib
import re

import pytest
from jsonschema import Draft202012Validator
from referencing import Registry, Resource

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
SCHEMAS = REPO_ROOT / "schemas"
GATE_SCHEMA = SCHEMAS / "decision-gate.schema.json"
GATE_FIXTURES = pathlib.Path(__file__).resolve().parent / "fixtures" / "decision-gate"
VALID = sorted((GATE_FIXTURES / "valid").glob("*.json"))
INVALID = sorted((GATE_FIXTURES / "invalid").glob("*.json"))
LABELS = ["LOOK", "NOTIFY", "REVIEW", "ACT", "STOP"]


def _registry() -> Registry:
    reg = Registry()
    for p in SCHEMAS.glob("*.schema.json"):
        s = json.loads(p.read_text())
        reg = reg.with_resource(s["$id"], Resource.from_contents(s))
    return reg


@pytest.fixture(scope="module")
def schema() -> dict:
    return json.loads(GATE_SCHEMA.read_text())


@pytest.fixture(scope="module")
def gate_validator(schema) -> Draft202012Validator:
    return Draft202012Validator(
        schema,
        registry=_registry(),
        format_checker=Draft202012Validator.FORMAT_CHECKER,
    )


def _load(p: pathlib.Path):
    return json.loads(p.read_text())


def _keys(node):
    if isinstance(node, dict):
        for k, v in node.items():
            yield k
            yield from _keys(v)
    elif isinstance(node, list):
        for v in node:
            yield from _keys(v)


def test_fixture_counts():
    assert len(VALID) == 6
    assert len(INVALID) == 17


def test_schema_is_valid_draft_2020_12(schema):
    Draft202012Validator.check_schema(schema)
    assert schema["$id"].endswith(".invalid/schemas/decision-gate.schema.json")


@pytest.mark.parametrize("path", VALID, ids=lambda p: p.name)
def test_valid_payload_passes(gate_validator, path):
    errors = [e.message for e in gate_validator.iter_errors(_load(path))]
    assert errors == []


@pytest.mark.parametrize("path", INVALID, ids=lambda p: p.name)
def test_invalid_payload_fails(gate_validator, path):
    assert not gate_validator.is_valid(_load(path))


# The one rule each invalid fixture breaks: (instance path, keyword, rule key).
# The rule key names the field an allOf `if` keys on (None outside allOf), so a
# ceiling fixture cannot pass by tripping the model-label rule instead.
EXPECTED_FAILURE = {
    "act-above-ceiling.json": (("outcome",), "enum", "policy_ceiling"),
    "bad-timestamp.json": (("decided_at",), "pattern", None),
    "extra-key.json": ((), "additionalProperties", None),
    "id-trailing-newline.json": (("decision_id",), "not", None),
    "impossible-timestamp.json": (("decided_at",), "pattern", None),
    "missing-decision-call.json": ((), "required", None),
    "missing-probability.json": (("label_probabilities",), "required", None),
    "ran-with-skip-rule.json": ((), "not", "decision_call"),
    "ran-without-model-label.json": ((), "required", "decision_call"),
    "request-without-evidence.json": (("evidence_bundle", "observed"), "minItems", None),
    "tool-result-bad-hash.json": (("evidence_bundle", "tool_results", 0, "sha256"), "pattern", None),
    "review-without-approver.json": (("required_approver",), "type", "outcome"),
    "skipped-act.json": (("outcome",), "enum", "decision_call"),
    "skipped-with-model-label.json": ((), "not", "decision_call"),
    "skipped-without-skip-rule.json": ((), "required", "decision_call"),
    "unknown-label.json": (("model_label",), "enum", None),
    "unknown-risk-class.json": (("risk_class",), "enum", None),
}


def _branch_validator(schema, kind) -> Draft202012Validator:
    """Validator for one message kind, so errors are not hidden by the root oneOf."""
    return Draft202012Validator(
        {"$defs": schema["$defs"], **schema["$defs"][kind]},
        format_checker=Draft202012Validator.FORMAT_CHECKER,
    )


def _rule_key(schema, kind, error):
    path = list(error.absolute_schema_path)
    if path[:1] != ["allOf"]:
        return None
    condition = schema["$defs"][kind]["allOf"][path[1]]["if"]["properties"]
    return next(iter(condition))


def test_every_invalid_fixture_names_its_rule():
    assert {p.name for p in INVALID} == set(EXPECTED_FAILURE)


@pytest.mark.parametrize("path", INVALID, ids=lambda p: p.name)
def test_invalid_payload_breaks_only_its_rule(schema, path):
    payload = _load(path)
    errors = list(_branch_validator(schema, payload["kind"]).iter_errors(payload))
    got = [(tuple(e.absolute_path), e.validator, _rule_key(schema, payload["kind"], e)) for e in errors]
    assert got == [EXPECTED_FAILURE[path.name]], [e.message for e in errors]


def test_no_default_keyword(schema):
    assert "default" not in set(_keys(schema))


def test_no_threshold_fields(schema):
    assert not any("threshold" in k.lower() for k in _keys(schema))


def test_probabilities_sum_to_one():
    decisions = [d for d in map(_load, VALID) if d["kind"] == "gate_decision" and d["decision_call"] == "ran"]
    assert decisions
    for d in decisions:
        assert abs(sum(d["label_probabilities"].values()) - 1) <= 0.01, d["decision_id"]


def test_labels_match_policy_order(schema):
    assert schema["$defs"]["label"]["enum"] == LABELS


def test_stop_is_allowed_under_every_ceiling(gate_validator):
    base = _load(GATE_FIXTURES / "valid" / "gate-decision-stop.json")
    for ceiling in LABELS:
        assert gate_validator.is_valid({**base, "policy_ceiling": ceiling}), ceiling


def _allowed_under_ceiling(ceiling: str, outcome: str) -> bool:
    if outcome == "STOP":
        return True
    if ceiling == "STOP":
        return False
    return LABELS.index(outcome) <= LABELS.index(ceiling)


def test_outcome_above_ceiling_is_rejected(gate_validator):
    base = _load(GATE_FIXTURES / "valid" / "gate-decision-act.json")
    for ceiling in LABELS:
        for outcome in LABELS:
            approver = "approver" if outcome == "REVIEW" else None
            payload = {**base, "policy_ceiling": ceiling, "outcome": outcome, "required_approver": approver}
            assert gate_validator.is_valid(payload) == _allowed_under_ceiling(ceiling, outcome), (ceiling, outcome)


def test_stop_ceiling_rejects_act(gate_validator):
    base = _load(GATE_FIXTURES / "valid" / "gate-decision-act.json")
    assert not gate_validator.is_valid({**base, "policy_ceiling": "STOP", "outcome": "ACT"})


@pytest.mark.parametrize(
    "stamp",
    [
        "2026-11-09T10:15:01Z\n",
        "2026-13-09T10:15:01Z",
        "2026-11-32T10:15:01Z",
        "2026-11-09T24:00:00Z",
        "2026-11-09T10:61:00Z",
        "2026-11-09T10:15:01+25:00",
        "\u0662\u0660\u0662\u0666-11-09T10:15:01Z",
    ],
)
def test_timestamp_rejects_malformed_values(gate_validator, stamp):
    base = _load(GATE_FIXTURES / "valid" / "gate-decision-review.json")
    assert not gate_validator.is_valid({**base, "decided_at": stamp}), repr(stamp)


@pytest.mark.parametrize(
    "stamp",
    ["2026-11-09T10:15:01Z", "2026-11-09T23:59:59.250+05:30", "2026-02-28T00:00:00-08:00"],
)
def test_timestamp_accepts_rfc3339_values(gate_validator, stamp):
    base = _load(GATE_FIXTURES / "valid" / "gate-decision-review.json")
    assert gate_validator.is_valid({**base, "decided_at": stamp}), stamp


@pytest.mark.parametrize("field", ["decision_id", "request_id", "correlation_id"])
def test_ids_reject_a_trailing_newline(gate_validator, field):
    base = _load(GATE_FIXTURES / "valid" / "gate-decision-review.json")
    assert not gate_validator.is_valid({**base, field: base[field] + "\n"}), field


def _request():
    return _load(GATE_FIXTURES / "valid" / "action-request-restart-interface.json")


@pytest.mark.parametrize(
    "part, extra",
    [("proposed_step", {"override_gate": True}), ("evidence_bundle", {"x": 1})],
)
def test_request_nested_objects_reject_unknown_keys(gate_validator, part, extra):
    req = _request()
    req[part] = {**req[part], **extra}
    assert not gate_validator.is_valid(req), part


def test_requested_by_is_optional(gate_validator, schema):
    """The intake stamps the requester from the session so a page can block
    self-approval; requests without it stay valid."""
    req = _request()
    assert "requested_by" not in req and gate_validator.is_valid(req)
    assert "requested_by" not in schema["$defs"]["action_request"]["required"]
    assert gate_validator.is_valid({**req, "requested_by": "care-agent-3317"})


@pytest.mark.parametrize("value", ["", 7, None, "x" * 257])
def test_requested_by_rejects_bad_values(gate_validator, value):
    assert not gate_validator.is_valid({**_request(), "requested_by": value})


def test_request_parameters_stay_open(gate_validator):
    req = _request()
    req["proposed_step"]["parameters"] = {"device": "r2", "interface": "eth1", "dry_run": True}
    assert gate_validator.is_valid(req)


def _allowed_for_label(label: str, outcome: str) -> bool:
    if outcome == "STOP":
        return True
    if label == "STOP":
        return False
    return LABELS.index(outcome) <= LABELS.index(label)


def test_outcome_above_model_label_is_rejected(gate_validator):
    base = _load(GATE_FIXTURES / "valid" / "gate-decision-act.json")
    for label in LABELS:
        for outcome in LABELS:
            approver = "approver" if outcome == "REVIEW" else None
            payload = {**base, "model_label": label, "outcome": outcome, "required_approver": approver}
            assert gate_validator.is_valid(payload) == _allowed_for_label(label, outcome), (label, outcome)


def test_policy_cannot_raise_look_to_act(gate_validator):
    base = _load(GATE_FIXTURES / "valid" / "gate-decision-act.json")
    assert not gate_validator.is_valid({**base, "model_label": "LOOK", "outcome": "ACT"})


@pytest.mark.parametrize("approver", [" ", "\t", "\n", ""])
def test_review_rejects_blank_approver(gate_validator, approver):
    base = _load(GATE_FIXTURES / "valid" / "gate-decision-review.json")
    assert not gate_validator.is_valid({**base, "required_approver": approver}), repr(approver)


# ---------- decision_call: ran or skipped ----------

MODEL_FIELDS = ("model_label", "label_probabilities", "model_revision")


def _skipped():
    return _load(GATE_FIXTURES / "valid" / "gate-decision-skipped.json")


def test_schema_records_decision_call(schema):
    gate = schema["$defs"]["gate_decision"]
    assert gate["properties"]["decision_call"]["enum"] == ["ran", "skipped"]
    assert "decision_call" in gate["required"]
    assert not set(MODEL_FIELDS) & set(gate["required"])


def test_skipped_branch_forbids_model_fields(schema):
    branch = next(
        rule["then"]
        for rule in schema["$defs"]["gate_decision"]["allOf"]
        if rule["if"]["properties"].get("decision_call", {}).get("const") == "skipped"
    )
    assert branch["required"] == ["skip_rule"]
    assert [next(iter(r["required"])) for r in branch["not"]["anyOf"]] == list(MODEL_FIELDS)


def test_skipped_decision_validates_without_model_fields(gate_validator):
    payload = _skipped()
    assert not set(MODEL_FIELDS) & set(payload)
    assert gate_validator.is_valid(payload)


@pytest.mark.parametrize("field", MODEL_FIELDS)
def test_skipped_decision_rejects_each_model_field(gate_validator, field):
    review = _load(GATE_FIXTURES / "valid" / "gate-decision-review.json")
    assert not gate_validator.is_valid({**_skipped(), field: review[field]}), field


@pytest.mark.parametrize("field", MODEL_FIELDS)
def test_ran_decision_requires_each_model_field(gate_validator, field):
    review = _load(GATE_FIXTURES / "valid" / "gate-decision-review.json")
    assert not gate_validator.is_valid({k: v for k, v in review.items() if k != field}), field


def test_ran_decision_rejects_skip_rule(gate_validator):
    """A decision names either the rule or the model output, never both."""
    review = _load(GATE_FIXTURES / "valid" / "gate-decision-review.json")
    assert not gate_validator.is_valid({**review, "skip_rule": "write_high capped at REVIEW"})


def test_skipped_decision_keeps_the_ceiling_rules(gate_validator):
    """A rule-decided outcome still never exceeds the policy ceiling."""
    assert not gate_validator.is_valid({**_skipped(), "outcome": "ACT"})
    assert gate_validator.is_valid({**_skipped(), "outcome": "STOP", "required_approver": None})


@pytest.mark.parametrize("outcome", LABELS)
def test_skipped_decision_never_acts(gate_validator, outcome):
    """ACT needs a Decision run: a skipped call caps the outcome below ACT even at an ACT ceiling."""
    payload = {**_skipped(), "policy_ceiling": "ACT", "outcome": outcome, "required_approver": None}
    if outcome == "REVIEW":
        payload["required_approver"] = "approver"
    assert gate_validator.is_valid(payload) == (outcome != "ACT"), outcome


# ---------- every gate decision example on the pages ----------

JSON_FENCE = re.compile(r"^[ \t]*```json[ \t]*\n(.*?)^[ \t]*```[ \t]*$", re.M | re.S)
GATE_DECISION_KIND = re.compile(r'"kind"\s*:\s*"gate_decision"')


def _page_gate_decisions() -> list[tuple[str, str]]:
    pages = sorted(
        [*(REPO_ROOT / "architecture").glob("*.md"), *(REPO_ROOT / "platform").glob("*/README.md"),
         *(REPO_ROOT / "catalog").glob("**/README.md")]
    )
    return [
        (str(p.relative_to(REPO_ROOT)), fence)
        for p in pages
        for fence in JSON_FENCE.findall(p.read_text(encoding="utf-8"))
        if GATE_DECISION_KIND.search(fence)
    ]


def test_gate_decision_fences_found():
    assert "architecture/decision-gate.md" in {page for page, _ in PAGE_GATE_DECISIONS}


PAGE_GATE_DECISIONS = _page_gate_decisions()


@pytest.mark.parametrize(
    "page, fence", PAGE_GATE_DECISIONS, ids=[f"{page}#{i}" for i, (page, _) in enumerate(PAGE_GATE_DECISIONS, 1)]
)
def test_gate_decision_fences_validate(gate_validator, page, fence):
    payload = json.loads(fence)
    errors = [e.message for e in gate_validator.iter_errors(payload)]
    assert errors == [], (page, errors)
