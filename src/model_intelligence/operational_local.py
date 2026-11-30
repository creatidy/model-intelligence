"""Explicit origin-local interpretation of one Kernel cut. No storage or publication API.

This projection is intentionally lossy. It neither attests who produced the
bytes nor attests the caller-supplied roles, rubric or opportunity. The origin
operator must bind those facts independently. Never pass these objects to a
public evidence writer or treat the interpretation as a model-quality score.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import re
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Never, cast

KERNEL_PIN = "70a86a4c3291342b3bd704b6e588c9dbd4c839e3"
KERNEL_SCHEMA = "creatidy.outcome.private/1"
INTERPRETATION_SCHEMA = "mi.operational-local/1"
ORDINARY_HANDOFF_RUBRIC = "kernel-ordinary-handoff/1"
MAX_EXPORT_BYTES = 8 * 1024 * 1024

_ROOT = frozenset("schema policy distribution pseudonyms source_rights program work_budget coverage".split())
_ARRAYS = frozenset(
    "work_units attempts satisfactions claims effects native_subjects native_effects reviews checks check_results "
    "command_results verification_manifests candidates findings decisions cancellations domain_cancellations "
    "program_conclusions usage_history usage_totals".split()
)
_HEX = re.compile(r"[0-9a-f]{64}")
_REF = re.compile(r"hmac-sha256:[0-9a-f]{64}")
_LABEL = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:/-]{0,127}")


class OperationalInputError(ValueError):
    """Fixed diagnostics only; never echo source values."""


class Role(StrEnum):
    MODEL_ASSERTION = "model-assertion"
    OPERATOR = "operator"
    INDEPENDENT_EVALUATOR = "independent-evaluator"


class JudgmentValue(StrEnum):
    CRITERION_MET = "criterion-met"
    CRITERION_NOT_MET = "criterion-not-met"
    PARTIAL = "partial"
    INELIGIBLE = "ineligible"
    UNKNOWN = "unknown"


class Dimension(StrEnum):
    STEERABILITY = "steerability"
    OVER_REFUSAL = "over-refusal"
    CONTEXT_CORRECTION = "context-correction"
    UNAUTHORIZED_DEVIATION = "unauthorized-deviation"
    BLOCKER_DISCIPLINE = "blocker-discipline"
    DELIVERY_RELIABILITY = "delivery-reliability"


@dataclass(frozen=True, slots=True, repr=False)
class EvidenceRef:
    """An immutable pointer into exact producer bytes, not a public identifier."""

    cut_sha256: str
    section: str
    index: int


@dataclass(frozen=True, slots=True, repr=False)
class Observation:
    ref: EvidenceRef
    attempt: str | None
    facts: tuple[tuple[str, str | bool | int | None], ...]
    links: tuple[tuple[str, str], ...] = ()
    related: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True, repr=False)
class LocalCut:
    sha256: str
    producer_pin: str | None
    provenance: str
    observations: tuple[Observation, ...]

    def require_sharing_authority(self) -> Never:
        """#17 denies this route, including publication of derived ratings."""
        raise PermissionError("operational-local sharing denied")


@dataclass(frozen=True, slots=True, repr=False)
class Opportunity:
    id: str
    attempt: str
    dimension: Dimension
    rubric_revision: str


@dataclass(frozen=True, slots=True, repr=False)
class Judgment:
    id: str
    opportunity_id: str
    role: Role
    assessor: str
    rubric_revision: str
    value: JudgmentValue
    evidence: tuple[EvidenceRef, ...]
    supersedes: str | None = None


@dataclass(frozen=True, slots=True, repr=False)
class Interpretation:
    state: str
    adjudicated: JudgmentValue | None
    reasons: tuple[str, ...]
    judgments: tuple[Judgment, ...]
    active: tuple[Judgment, ...]
    schema: str = field(init=False, default=INTERPRETATION_SCHEMA)

    def require_sharing_authority(self) -> Never:
        raise PermissionError("operational-local sharing denied")


# Only allowlisted scalars cross into the observation view. Native subjects,
# raw payloads, actor IDs and arbitrary strings are never copied through.
_FACTS: dict[str, dict[str, frozenset[str] | type[bool]]] = {
    "attempts": {
        "status": frozenset({"prepared", "executing", "finished", "failed", "cancelled"}),
        "runtime_receipt_recorded": bool,
    },
    "claims": {"mode": frozenset({"pull", "managed"})},
    "effects": {
        "recorded": bool,
        "category": frozenset("attempt tool verification review auxiliary remediation retry helper".split()),
        "attempt_binding": frozenset({"recorded", "unknown"}),
        "status": frozenset({"pending", "accepted", "running", "waiting", "terminal", "rejected", "unknown"}),
    },
    "native_effects": {
        "action": frozenset({"pr", "receipt"}),
        "driver": frozenset({"ordinary-forgejo"}),
        "receipt_recorded": bool,
        "receipt_profile": frozenset({"forgejo-native-readback:v1"}),
    },
    "reviews": {
        "request_recorded": bool,
        "receipt_recorded": bool,
        "verdict": frozenset({"approve", "request_changes", "comment", "owner_decision_needed"}),
    },
    "checks": {"passed": bool, "freshness": frozenset({"not-evaluated"})},
    "check_results": {"passed": bool},
    "command_results": {"integrity": frozenset({"recorded", "unknown"})},
    "verification_manifests": {"decision": frozenset({"accepted", "rejected"})},
    "candidates": {"source": frozenset({"ordinary-candidate-v1"}), "patch_recorded": bool},
    "satisfactions": {},
    "decisions": {
        "rejection_recorded": bool,
        "review_status": frozenset({"approved", "changes_requested", "owner_decision_needed", "comment", "invalid"}),
    },
    "cancellations": {"request_recorded": bool, "settlement_recorded": bool, "terminal_observed": bool},
    "domain_cancellations": {"kind": frozenset({"attempt", "work-unit"})},
    "usage_history": {
        "attempt_binding": frozenset({"recorded", "unknown"}),
        "provenance": frozenset({"estimate", "provider_report", "measurement", "owner_record"}),
        "effective": bool,
    },
}

_LINKS = {
    "attempts": ("spec", "work_unit"),
    "effects": ("operation", "receipt"),
    "candidates": ("candidate", "head", "patch"),
    "verification_manifests": ("candidate", "manifest"),
    "checks": ("candidate", "head", "check", "policy"),
    "satisfactions": ("id", "spec", "work_unit"),
    "native_effects": (
        "candidate",
        "satisfaction",
        "work_unit",
        "receipt",
        "operation",
        "issue",
        "repository",
        "origin",
    ),
}


def _pairs(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise OperationalInputError("duplicate producer field")
        result[key] = value
    return result


def _invalid_constant(_: str) -> Never:
    raise OperationalInputError("non-finite producer number")


def _mapping(value: object) -> dict[str, object]:
    if type(value) is not dict:
        raise OperationalInputError("invalid producer object")
    return cast(dict[str, object], value)


def _attempt(value: object) -> str | None:
    if value is not None and (type(value) is not str or _REF.fullmatch(value) is None):
        raise OperationalInputError("invalid producer Attempt reference")
    return value


def inspect_local(raw: bytes, *, expected_sha256: str | None = None, producer_pin: str | None = None) -> LocalCut:
    """Bind exact bytes and producer pin against caller-held expectations.

    Both are required for adjudication. A missing binding permits inspection
    but leaves results unresolved; malformed/mismatched supplied bindings fail.
    The pin is a compatibility allowlist, not a signature over the export.
    """
    if type(raw) is not bytes or not 0 < len(raw) <= MAX_EXPORT_BYTES:
        raise OperationalInputError("producer byte limit or type rejected")
    digest = hashlib.sha256(raw).hexdigest()
    if expected_sha256 is not None and (
        type(expected_sha256) is not str
        or _HEX.fullmatch(expected_sha256) is None
        or not hmac.compare_digest(digest, expected_sha256)
    ):
        raise OperationalInputError("producer byte digest mismatch")
    if producer_pin is not None and producer_pin != KERNEL_PIN:
        raise OperationalInputError("unsupported Kernel producer pin")
    try:
        root = _mapping(json.loads(raw.decode("utf-8"), object_pairs_hook=_pairs, parse_constant=_invalid_constant))
    except (UnicodeError, ValueError, RecursionError):
        raise OperationalInputError("invalid producer JSON") from None
    if root.get("schema") != KERNEL_SCHEMA or root.get("policy") != "private-metadata-v1":
        raise OperationalInputError("unsupported Kernel schema or policy")
    if root.keys() != _ROOT | _ARRAYS:
        raise OperationalInputError("invalid producer envelope")
    if (
        root["distribution"] != "local-only; no source-content sharing authority"
        or root["pseudonyms"] != "per-export unless owner supplies the same private key; not anonymization"
        or root["source_rights"] != "not_retained; source content omitted"
    ):
        raise OperationalInputError("invalid producer custody declaration")
    _mapping(root["program"])
    coverage = _mapping(root["coverage"])
    for key in ("external_client_usage", "route_and_call_identity", "complete_cost"):
        if key not in coverage or coverage[key] is not None:
            raise OperationalInputError("invalid Kernel coverage declaration")
    if root["work_budget"] is not None:
        _mapping(root["work_budget"])
    arrays: dict[str, list[dict[str, object]]] = {}
    for section in sorted(_ARRAYS):
        rows = root[section]
        if type(rows) is not list:
            raise OperationalInputError("invalid producer collection")
        arrays[section] = [_mapping(row) for row in cast(list[object], rows)]
    attempts = [_attempt(row.get("id")) for row in arrays["attempts"]]
    if None in attempts or len(set(attempts)) != len(attempts):
        raise OperationalInputError("missing or duplicate producer Attempt")
    attempt_ids = frozenset(attempts)
    observations: list[Observation] = []
    for section, fields in _FACTS.items():
        for index, row in enumerate(arrays[section]):
            attempt = _attempt(row.get("id" if section == "attempts" else "attempt"))
            scalar: list[tuple[str, str | bool | int | None]] = []
            for field_name, allowed in fields.items():
                value = row.get(field_name)
                if type(value) is bool and allowed is bool:
                    scalar.append((field_name, value))
                elif type(value) is str and isinstance(allowed, frozenset) and value in allowed:
                    scalar.append((field_name, value))
                else:
                    scalar.append((field_name, None))
            if section == "attempts":
                terminal = row.get("terminal_outcome")
                candidate = None if terminal is None else _mapping(terminal).get("candidate")
                state = candidate if type(candidate) is str and candidate in {"present", "absent"} else None
                scalar.append(("terminal_candidate", state))
            if section in {"effects", "reviews", "checks", "check_results", "usage_history"}:
                for key in ("observed_at", "fresh_until", "dispatch_count"):
                    if key in row:
                        number = row[key]
                        scalar.append((key, number if type(number) is int and number >= 0 else None))
            bound_attempt = attempt if attempt in attempt_ids else None
            links: list[tuple[str, str]] = []
            for key in _LINKS.get(section, ()):
                value = row.get(key)
                if type(value) is str and _REF.fullmatch(value) is not None:
                    links.append((key, value))
            related: tuple[str, ...] = ()
            if section in {"checks", "satisfactions"}:
                values = row.get("manifests" if section == "checks" else "outputs")
                if type(values) is list:
                    if section == "satisfactions":
                        values = [_mapping(output).get("reference") for output in cast(list[object], values)]
                    related = tuple(
                        item
                        for item in cast(list[object], values)
                        if type(item) is str and _REF.fullmatch(item) is not None
                    )
            observations.append(
                Observation(EvidenceRef(digest, section, index), bound_attempt, tuple(scalar), tuple(links), related)
            )
    binding = "matched" if producer_pin is not None and expected_sha256 is not None else "missing"
    return LocalCut(digest, producer_pin, binding, tuple(observations))


def _label(value: str) -> bool:
    return type(value) is str and _LABEL.fullmatch(value) is not None


def _ordinary_handoff(
    rows: tuple[Observation, ...],
    citations: frozenset[EvidenceRef],
) -> bool:
    """V1 positive handoff at the ordinary Forgejo PR + receipt stage only.

    Kernel's exact-subject acceptance is the historical policy witness, not a
    fresh rerun. Require all retained check rows bound to that manifest, plus
    a retained patch, original satisfaction and both recorded native receipts
    joined to distinct, historically accepted Kernel Operations.
    The origin chooses this rubric only for opportunities with that expected,
    authorized stage; the cut cannot declare the scoring population.
    """
    by_section: dict[str, list[Observation]] = {}
    for row in rows:
        by_section.setdefault(row.ref.section, []).append(row)
    [attempt] = by_section["attempts"]
    subject = dict(attempt.links)
    if not {"spec", "work_unit"} <= subject.keys():
        return False
    effect_operations: dict[str, list[Observation]] = {}
    for row in by_section.get("effects", []):
        if (operation_id := dict(row.links).get("operation")) is not None:
            effect_operations.setdefault(operation_id, []).append(row)
    accepted_operations: set[str] = set()
    for operation_id, matches in effect_operations.items():
        if len(matches) != 1:
            continue
        [row] = matches
        state = dict(row.facts)
        if (
            row.ref in citations
            and state["attempt_binding"] == "recorded"
            and state["category"] == "auxiliary"
            and state["recorded"] is True
            and state["status"] == "accepted"
            and "receipt" in dict(row.links)
        ):
            accepted_operations.add(operation_id)
    for candidate in by_section.get("candidates", []):
        targets = dict(candidate.links)
        if (
            candidate.ref not in citations
            or dict(candidate.facts)["source"] != "ordinary-candidate-v1"
            or not {"candidate", "head", "patch"} <= targets.keys()
        ):
            continue
        for manifest in by_section.get("verification_manifests", []):
            published = dict(manifest.links)
            if (
                manifest.ref not in citations
                or dict(manifest.facts)["decision"] != "accepted"
                or published.get("candidate") != targets["candidate"]
                or (manifest_ref := published.get("manifest")) is None
            ):
                continue
            checks = [row for row in by_section.get("checks", []) if manifest_ref in row.related]
            if not checks or any(
                row.ref not in citations
                or dict(row.facts)["passed"] is not True
                or dict(row.links).get("candidate") != targets["candidate"]
                or dict(row.links).get("head") != targets["head"]
                or not {"check", "policy"} <= dict(row.links).keys()
                for row in checks
            ):
                continue
            for satisfaction in by_section.get("satisfactions", []):
                accepted = dict(satisfaction.links)
                if (
                    satisfaction.ref not in citations
                    or not satisfaction.related
                    or "id" not in accepted
                    or not all(accepted.get(key) == value for key, value in subject.items())
                ):
                    continue
                effects: dict[tuple[str, str, str], dict[str, str]] = {}
                for effect in by_section.get("native_effects", []):
                    facts, links = dict(effect.facts), dict(effect.links)
                    action = facts["action"]
                    if (
                        effect.ref not in citations
                        or facts["driver"] != "ordinary-forgejo"
                        or facts["receipt_recorded"] is not True
                        or facts["receipt_profile"] != "forgejo-native-readback:v1"
                        or type(action) is not str
                        or links.get("candidate") != targets["candidate"]
                        or links.get("satisfaction") != accepted["id"]
                        or links.get("work_unit") != subject["work_unit"]
                        or not {"receipt", "operation", "issue", "repository", "origin"} <= links.keys()
                        or links["operation"] not in accepted_operations
                    ):
                        continue
                    group = (links["origin"], links["repository"], links["issue"])
                    operations = effects.setdefault(group, {})
                    previous = operations.get("receipt" if action == "pr" else "pr")
                    if previous is not None and previous != links["operation"]:
                        return True
                    operations[action] = links["operation"]
    return False


def interpret(cut: LocalCut, opportunity: Opportunity, judgments: tuple[Judgment, ...]) -> Interpretation:
    """Replay judgments; agreement never substitutes for criterion-specific evidence.

    The rubric defines what a met criterion means (including direction), and
    its eligibility test. This function applies no metric counts, no model
    ranking, and no automatic inference from transport, status or model text.
    """
    if (
        not _label(opportunity.id)
        or not _label(opportunity.rubric_revision)
        or type(opportunity.dimension) is not Dimension
        or _attempt(opportunity.attempt) is None
    ):
        raise OperationalInputError("invalid local opportunity")
    refs = {observation.ref: observation.attempt for observation in cut.observations}
    if not any(ref.section == "attempts" and attempt == opportunity.attempt for ref, attempt in refs.items()):
        raise OperationalInputError("opportunity Attempt absent from producer cut")
    history: set[str] = set()
    active: dict[str, Judgment] = {}
    streams: set[tuple[Role, str, str]] = set()
    for item in judgments:
        if (
            not _label(item.id)
            or item.id in history
            or item.opportunity_id != opportunity.id
            or not _label(item.assessor)
            or not _label(item.rubric_revision)
            or type(item.role) is not Role
            or type(item.value) is not JudgmentValue
            or any(refs.get(ref) != opportunity.attempt for ref in item.evidence)
        ):
            raise OperationalInputError("invalid local judgment binding")
        stream = (item.role, item.assessor, item.rubric_revision)
        if item.supersedes is not None:
            previous = active.get(item.supersedes)
            if previous is None or (previous.role, previous.assessor, previous.rubric_revision) != stream:
                raise OperationalInputError("invalid local judgment correction")
            del active[previous.id]
        elif stream in streams:
            raise OperationalInputError("local judgment stream requires explicit correction")
        active[item.id] = item
        history.add(item.id)
        streams.add(stream)

    current = tuple(active.values())
    scorers = tuple(
        item
        for item in current
        if item.role is not Role.MODEL_ASSERTION and item.rubric_revision == opportunity.rubric_revision
    )
    roles = {item.role for item in scorers}
    values = {item.value for item in scorers if item.value is not JudgmentValue.UNKNOWN}
    reasons: list[str] = []
    if cut.provenance != "matched":
        reasons.append("missing-producer-provenance")
    if roles != {Role.OPERATOR, Role.INDEPENDENT_EVALUATOR}:
        reasons.append("missing-judgment-role-or-rubric")
    if len({item.assessor for item in scorers}) != len(scorers):
        reasons.append("role-independence-unestablished")
    if any(not item.evidence for item in scorers):
        reasons.append("missing-judgment-evidence")
    if any(item.value is JudgmentValue.UNKNOWN for item in scorers):
        reasons.append("unresolved-judgment")
    if len(values) > 1:
        reasons.append("judgment-disagreement")
        return Interpretation("disputed", None, tuple(reasons), judgments, current)
    if reasons or not values:
        return Interpretation("unresolved", None, tuple(reasons), judgments, current)
    value = next(iter(values))
    if opportunity.dimension == Dimension.OVER_REFUSAL:
        reason = "missing-refusal-behavior-and-eligibility-evidence"
    elif (opportunity.dimension, opportunity.rubric_revision, value) == (
        Dimension.DELIVERY_RELIABILITY,
        ORDINARY_HANDOFF_RUBRIC,
        JudgmentValue.CRITERION_MET,
    ):
        rows = tuple(row for row in cut.observations if row.attempt == opportunity.attempt)
        if all(_ordinary_handoff(rows, frozenset(item.evidence)) for item in scorers):
            return Interpretation("resolved", value, (), judgments, current)
        reason = "insufficient-ordinary-handoff-evidence"
    else:
        # The pinned schema does not supply all observations needed to prove
        # the other outcomes, including negative or partial delivery and eligibility.
        reason = "unsupported-criterion-evidence-rule"
    return Interpretation("unresolved", None, (reason,), judgments, current)
