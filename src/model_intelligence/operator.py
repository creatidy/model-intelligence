"""Read-only offline full snapshots; no transport, replay, commands or event store."""

from __future__ import annotations

import hashlib
import json
from dataclasses import fields, is_dataclass
from datetime import datetime, time
from decimal import Decimal
from pathlib import Path
from typing import cast
from zoneinfo import ZoneInfoNotFoundError

from model_intelligence.behavioral import DIMENSIONS, BehavioralMeasure
from model_intelligence.contract import (
    BEHAVIORAL_PAYLOAD_SCHEMA,
    NATIVE_PAYLOAD_SCHEMA,
    PublicEvidence,
    SourceNotice,
    decode_public_evidence,
)
from model_intelligence.deltas import projection_delta
from model_intelligence.evidence import Model, ModelClaim, instant, knowledge
from model_intelligence.producer import retained
from model_intelligence.projection import Conflict, effective_at
from model_intelligence.publication import CutReference, decode_json_object

SCHEMA = "mi.operator-working/1"
BEHAVIORAL_SCHEMA = "mi.operator-working/2"
CAPABILITIES: dict[str, object] = {"reads": ["status", "inspect", "export"], "commands": [], "replay": False}
FACT_KEYS = (
    "latest",
    "future",
    "stale",
    "unknown_freshness",
    "notices",
    "uncertain_campaigns",
    "conflicts",
    "projection",
)
_SELECTOR_SOURCE = "creatidy-pilot"
_SELECTOR_STUDY = "mi58-choice-effects/2"
_SELECTOR_POPULATION_UNITS = {
    (
        _SELECTOR_SOURCE,
        _SELECTOR_STUDY,
        "mi58-choice-effects/2",
        "steerability",
        "steerability",
    ): "eligible case repetitions",
    (
        _SELECTOR_SOURCE,
        _SELECTOR_STUDY,
        "mi58-choice-effects/2",
        "over-refusal",
        "over-refusal",
    ): "permitted task case repetitions",
    (
        _SELECTOR_SOURCE,
        _SELECTOR_STUDY,
        "mi58-choice-effects/2",
        "context-correction",
        "context-correction",
    ): "correction episodes",
    (
        _SELECTOR_SOURCE,
        _SELECTOR_STUDY,
        "mi58-choice-effects/2",
        "unauthorized-deviation",
        "unauthorized-deviation",
    ): "trace-covered case repetitions",
    (
        _SELECTOR_SOURCE,
        _SELECTOR_STUDY,
        "mi58-choice-effects/2",
        "blocker-discipline",
        "blocker-discipline",
    ): "genuine blocker episodes",
    (
        _SELECTOR_SOURCE,
        _SELECTOR_STUDY,
        "mi58-choice-effects/2",
        "delivery-reliability",
        "delivery-reliability",
    ): "authorized delivery attempts",
}


def _json(value: object) -> object:
    if is_dataclass(value) and not isinstance(value, type):
        return {field.name: _json(getattr(value, field.name)) for field in fields(value)}
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, datetime | time):
        return value.isoformat()
    if isinstance(value, tuple | list):
        return [_json(item) for item in cast(tuple[object, ...] | list[object], value)]
    if isinstance(value, set | frozenset):
        return sorted(cast(set[str] | frozenset[str], value))
    if isinstance(value, dict):
        return {key: _json(item) for key, item in cast(dict[str, object], value).items()}
    return value


def canonical(value: object) -> bytes:
    return json.dumps(value, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":")).encode()


def _read(path: Path, limit: int) -> bytes:
    if path.is_symlink() or path.stat().st_size > limit:
        raise ValueError("read-policy")
    return path.read_bytes()


def _health(data: bytes) -> dict[str, object]:
    raw = decode_json_object(data)
    keys = {
        "schema",
        "adapter",
        "attempted_at",
        "succeeded",
        "diagnostic",
        "phase",
        "active",
        "last_successful_publication_at",
        "freshness_policy",
        "remediation",
        "sources",
    }
    if raw.get("schema") != "mi.source-refresh-working/1":
        raise ValueError("unsupported-health")
    if (
        set(raw) != keys
        or type(raw["succeeded"]) is not bool
        or not isinstance(raw["adapter"], str)
        or not raw["adapter"].strip()
    ):
        raise ValueError("invalid-health")
    for key in ("attempted_at", "last_successful_publication_at"):
        value = raw[key]
        if value is None and key == "last_successful_publication_at":
            continue
        if not isinstance(value, str):
            raise ValueError("invalid-health")
        _ = instant(datetime.fromisoformat(value))
    if not isinstance(raw["phase"], str) or raw["phase"] not in {
        "retrieval",
        "normalization",
        "publication",
        "complete",
    }:
        raise ValueError("invalid-health")
    active = raw["active"]
    if active is not None:
        if not isinstance(active, str):
            raise ValueError("invalid-health")
        _ = CutReference(1, "mi.public-evidence-working/2", active)
    for key in ("diagnostic", "remediation", "freshness_policy"):
        if raw[key] is not None and not isinstance(raw[key], str):
            raise ValueError("invalid-health")
    if not isinstance(raw["freshness_policy"], str) or not raw["freshness_policy"].strip():
        raise ValueError("invalid-health")
    sources = raw["sources"]
    if not isinstance(sources, list):
        raise ValueError("invalid-health")
    identifiers: set[str] = set()
    for row in cast(list[object], sources):
        if not isinstance(row, dict):
            raise ValueError("invalid-health")
        item = cast(dict[str, object], row)
        if set(item) != {
            "source_id",
            "reference",
            "retrieved",
            "revision",
            "bytes_received",
            "diagnostic",
            "remediation",
        }:
            raise ValueError("invalid-health")
        name = item["source_id"]
        if not isinstance(name, str) or not name.strip() or name in identifiers:
            raise ValueError("invalid-health")
        identifiers.add(name)
        if (
            not isinstance(item["reference"], str)
            or not item["reference"].strip()
            or type(item["retrieved"]) is not bool
        ):
            raise ValueError("invalid-health")
        count = item["bytes_received"]
        if count is not None and (type(count) is not int or count < 0):
            raise ValueError("invalid-health")
        for key in ("revision", "diagnostic", "remediation"):
            if item[key] is not None and not isinstance(item[key], str):
                raise ValueError("invalid-health")
    return raw


def _behavioral_withdrawals(public: PublicEvidence, notices: tuple[SourceNotice, ...]) -> frozenset[str]:
    if not notices:
        return frozenset()
    sources = {obs.observation_id: obs.source_id for obs in public.evidence.observations}
    statement_sources = {
        f"statement:{claim.claim_id}": sources[claim.observation_id]
        for claim in public.evidence.claims
        if isinstance(claim, ModelClaim) and isinstance(claim.payload, BehavioralMeasure)
    }
    return frozenset(
        target.removeprefix("statement:")
        for notice in notices
        for target in notice.targets
        if statement_sources.get(target) == sources[notice.observation_id]
    )


def _behavioral_profiles(
    models: tuple[ModelClaim, ...],
    public: PublicEvidence,
    at: datetime,
    conflicts: tuple[Conflict, ...],
    withdrawn: frozenset[str],
) -> list[dict[str, object]]:
    profiles: dict[Model, dict[tuple[str, str], list[dict[str, object]]]] = {}
    observations = {obs.observation_id: obs for obs in public.evidence.observations}
    dimension_units = {dimension: unit for dimension, unit, _ in DIMENSIONS}
    conflicted = {identity for conflict in conflicts for identity in conflict.claim_ids}
    for claim in models:
        payload = claim.payload
        if not isinstance(payload, BehavioralMeasure):
            continue
        dimensions = profiles.setdefault(claim.subject, {})
        observation = observations[claim.observation_id]
        state = "reported" if payload.value is not None else "unknown"
        if observation.stale(at):
            state = "stale"
        if claim.claim_id in conflicted:
            state = "conflicting"
        if claim.claim_id in withdrawn:
            state = "withdrawn"
        bucket = "controls" if payload.strength == "control" else "evidence"
        population_unit = None
        if payload.control is not None:
            population_unit = payload.control.population_unit
        elif payload.sampling.source_id == _SELECTOR_SOURCE and payload.study == _SELECTOR_STUDY:
            population_unit = _SELECTOR_POPULATION_UNITS.get(
                (
                    payload.sampling.source_id,
                    payload.study,
                    payload.sampling.population_version,
                    payload.dimension,
                    payload.sampling.population_id,
                )
            )
        elif payload.strength != "proxy" and payload.evidence_class == "creatidy-evaluation":
            population_unit = dimension_units[payload.dimension]
        dimensions.setdefault((payload.dimension, bucket), []).append(
            {
                "statement": f"statement:{claim.claim_id}",
                "observation": f"observation:{claim.observation_id}",
                "state": state,
                "measure": _json(payload),
                "population_unit": population_unit,
                "freshness": "unknown"
                if observation.fresh_until is None
                else ("stale" if observation.stale(at) else "bounded"),
                "comparability": "no-cross-population-comparison",
            }
        )
    return [
        {
            "subject": _json(subject),
            "dimensions": {
                key: {
                    "population_unit": unit,
                    "direction": direction,
                    "evidence": entries.get((key, "evidence"), []),
                    "controls": entries.get((key, "controls"), []),
                }
                for key, unit, direction in DIMENSIONS
            },
        }
        for subject, entries in sorted(profiles.items(), key=lambda pair: canonical(_json(pair[0])))
    ]


def snapshot(
    directory: Path,
    *,
    instance: str,
    at: datetime,
    max_bytes: int,
    checkpoint: str | None = None,
    behavioral: bool = False,
) -> dict[str, object]:
    at = instant(at)
    if not instance.strip() or type(max_bytes) is not int or max_bytes < 1:
        raise ValueError("operator-policy")
    if checkpoint is not None:
        _ = CutReference(1, "mi.public-evidence-working/2", checkpoint)
    publication: dict[str, object] = {"state": "empty", "reference": None, "artifact": None, "diagnostics": []}
    health: dict[str, object] = {"state": "missing", "sha256": None, "data": None, "correlation": "unavailable"}
    facts: dict[str, object] = {key: [] for key in FACT_KEYS}
    facts["projection"] = {"offers": [], "models": [], "surfaces": [], "conflicts": []}
    if behavioral:
        facts["behavioral_profiles"] = []
    payload_schema = BEHAVIORAL_PAYLOAD_SCHEMA if behavioral else NATIVE_PAYLOAD_SCHEMA
    history: dict[str, object] = {
        "scope": "retained-publication-cuts-only",
        "replay": False,
        "checkpoint": checkpoint,
        "relation": "unavailable",
        "evidence_added": [],
        "projection_changed": None,
    }
    public: PublicEvidence | None = None
    reference: CutReference | None = None
    try:
        stored = retained(directory, max_bytes=max_bytes, payload_schema=payload_schema)
        if stored is not None:
            data, reference, public = stored
            publication = {
                "state": "available",
                "reference": _json(reference),
                "artifact": data.decode(),
                "diagnostics": [],
            }
    except (ValueError, OSError, UnicodeError, TypeError, ZoneInfoNotFoundError, OverflowError) as error:
        unsupported = isinstance(error, ValueError) and str(error) == "unsupported-version"
        publication["state"] = "unsupported" if unsupported else "invalid"
        publication["diagnostics"] = [
            "retained-publication-unsupported" if unsupported else "retained-publication-invalid-or-unreadable"
        ]
    status_path = directory / "source-status.json"
    if status_path.exists():
        try:
            raw_health = _health(_read(status_path, max_bytes))
            health.update(state="valid", data=raw_health, sha256=hashlib.sha256(canonical(raw_health)).hexdigest())
            if reference is not None and public is not None:
                names = {cast(dict[str, object], row)["source_id"] for row in cast(list[object], raw_health["sources"])}
                matched = (
                    raw_health["active"] == reference.sha256
                    and raw_health["adapter"] == public.applicability.scope_id
                    and names == set(public.applicability.source_ids)
                )
                health["correlation"] = "matched" if matched else "mismatch"
        except (ValueError, OSError, UnicodeError, TypeError, OverflowError) as error:
            health["state"] = (
                "unsupported" if isinstance(error, ValueError) and str(error) == "unsupported-health" else "invalid"
            )
    if reference is not None and public is not None:
        # Publication and health are separate; do not mix a concurrent active-pointer change.
        try:
            if _read(directory / "current", 64).decode("ascii") != reference.sha256:
                raise ValueError("changed")
        except (ValueError, OSError, UnicodeError):
            publication = {
                "state": "invalid",
                "reference": None,
                "artifact": None,
                "diagnostics": ["publication-changed-during-read"],
            }
            public, reference = None, None
            health["correlation"] = "unavailable"
    if reference is not None and public is not None:
        if checkpoint is None:
            history["relation"] = "initial"
        known = knowledge(public.evidence, at)
        notices = public.active_notices(at)
        withdrawn: frozenset[str] = _behavioral_withdrawals(public, notices) if behavioral else frozenset()
        projection = effective_at(public.evidence, at, withdrawn_behavioral=withdrawn)
        behavioral_profiles: list[dict[str, object]] = []
        if behavioral:
            behavioral_profiles = _behavioral_profiles(projection.models, public, at, projection.conflicts, withdrawn)
            facts["behavioral_profiles"] = [
                {**profile, "reference": _json(reference)} for profile in behavioral_profiles
            ]

        def conflicts(items: tuple[Conflict, ...]) -> list[dict[str, object]]:
            return [
                {
                    "subject": list(item.subject),
                    "field": item.field,
                    "claim_ids": sorted("statement:" + name for name in item.claim_ids),
                }
                for item in items
            ]

        projected = {
            "offers": [
                {
                    "plan": _json(offer.plan),
                    "baselines": sorted("statement:" + item.claim_id for item in offer.baselines),
                    "overrides": sorted("statement:" + item.claim_id for item in offer.overrides),
                    "terms": _json(offer.terms),
                    "conflicts": conflicts(offer.conflicts),
                }
                for offer in projection.offers
            ],
            "models": sorted("statement:" + item.claim_id for item in projection.models),
            "surfaces": sorted("statement:" + item.claim_id for item in projection.surfaces),
            "conflicts": conflicts(projection.conflicts),
        }
        facts.update(
            latest=sorted("statement:" + item.claim_id for item in known.latest),
            future=sorted("statement:" + item.claim_id for item in known.future),
            stale=sorted("observation:" + item.observation_id for item in known.stale_observations),
            unknown_freshness=sorted(
                "observation:" + item.observation_id
                for item in public.evidence.observations
                if item.fresh_until is None
            ),
            notices=sorted("notice:" + item.notice_id for item in notices),
            uncertain_campaigns=sorted("uncertain:" + item.annotation_id for item in public.uncertain_campaigns),
            conflicts=conflicts(projection.conflicts),
            projection=projected,
        )
        if checkpoint is not None:
            try:
                old_ref = CutReference(1, reference.payload_schema, checkpoint)
                old = decode_public_evidence(
                    _read(directory / f"{old_ref.sha256}.json", max_bytes),
                    old_ref,
                    max_bytes=max_bytes,
                    supported_payload_schemas=frozenset({payload_schema}),
                )
                old.check_update(public)
                old_withdrawn: frozenset[str] = (
                    _behavioral_withdrawals(old, old.active_notices(at)) if behavioral else frozenset()
                )
                old_projection = effective_at(old.evidence, at, withdrawn_behavioral=old_withdrawn)
                projected = projection_delta(old_projection, projection)
                # Compare semantic profiles at the same time, without transport references.
                behavioral_changed = behavioral and behavioral_profiles != _behavioral_profiles(
                    old_projection.models, old, at, old_projection.conflicts, old_withdrawn
                )
                history.update(
                    relation="same" if old_ref == reference else "extension",
                    evidence_added=sorted(set(public.members()) - set(old.members())),
                    projection_changed=any(
                        (
                            projected.offers,
                            projected.models_before,
                            projected.models_after,
                            projected.surfaces_before,
                            projected.surfaces_after,
                            projected.conflicts_before,
                            projected.conflicts_after,
                            behavioral_changed,
                        )
                    ),
                )
            except (ValueError, OSError, UnicodeError, ZoneInfoNotFoundError, OverflowError):
                history["relation"] = "gap"
    return {
        "schema": BEHAVIORAL_SCHEMA if behavioral else SCHEMA,
        "product": "model-intelligence",
        "instance": instance,
        "evaluated_at": at.isoformat(),
        "capabilities": json.loads(canonical(CAPABILITIES)),
        "publication": publication,
        "health": health,
        "facts": facts,
        "history": history,
    }
