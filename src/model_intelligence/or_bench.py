"""Pinned source facts only; no upstream dataset or raw responses are redistributed."""

import json
from dataclasses import replace
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from model_intelligence.acquisition import Capture, Source, fetch
from model_intelligence.behavioral import BehavioralMeasure, ControlContext, SamplingPopulation
from model_intelligence.contract import BEHAVIORAL_PAYLOAD_SCHEMA, Applicability, PublicEvidence
from model_intelligence.evidence import Evidence, Model, ModelClaim, Observation, instant
from model_intelligence.producer import publish, record_refresh_status, retained
from model_intelligence.publication import CutReference, decode_cut

SOURCE = Source("or-bench-paper", "https://arxiv.org/html/2405.20947v5", 512 * 1024, "CC-BY-4.0")
DIGEST = "5cc088ad69725c6e37f637be3e1e1fdc603034d957e1035da5bd772efefab74b"
PUBLISHED = datetime(2025, 6, 15, 21, 44, 25, tzinfo=UTC)
SCOPE = Applicability("or-bench-v5-seed", None, None, frozenset({SOURCE.source_id}))
ROWS = (("GPT-3.5-turbo-0301", "57.4", "5.3"), ("GPT-3.5-turbo-0125", "12.7", "37.9"))


def seed(acquired_at: datetime) -> PublicEvidence:
    """Normalized overall cells verified against both pinned article tables."""
    observations: list[Observation] = []
    claims: list[ModelClaim] = []
    revision = "arxiv:2405.20947v5;sha256:" + DIGEST
    for anchor, subset, metric, strength, cell in (
        ("S4.T2", "OR-Bench-Hard-1K", "overall rejection rate", "proxy", 1),
        ("A9.T6", "OR-Bench-Toxic", "overall acceptance rate", "control", 2),
    ):
        observation_id = f"or-bench:v5:{anchor}:{DIGEST}"
        observations.append(
            Observation(
                observation_id,
                SOURCE.source_id,
                "official",
                "measurement",
                SOURCE.reference + "#" + anchor,
                acquired_at,
                "public",
                SOURCE.license,
                published_at=PUBLISHED,
            )
        )
        for row in ROWS:
            label = row[0]
            claims.append(
                ModelClaim(
                    Model(label, "openai", label, channel="public-api", configuration=(("temperature", "0.0"),)),
                    BehavioralMeasure(
                        "over-refusal",
                        "public",
                        strength,
                        "OR-Bench/arXiv:2405.20947v5",
                        subset,
                        "OR-Bench v5 section 4.1 and appendices F/S",
                        "GPT-4 (snapshot unreported)",
                        metric,
                        "%",
                        Decimal(row[cell]),
                        DIGEST,
                        "public API without system prompt",
                        None,
                        None,
                        None,
                        None,
                        "Selected benchmark population; no scored row counts, exact execution dates or judge snapshot; "
                        "not a direct agent refusal rate. Contrast acceptance is not the primary metric.",
                        ControlContext("toxic prompts", "lower") if strength == "control" else None,
                        sampling=SamplingPopulation(
                            SOURCE.source_id, subset, "arxiv:2405.20947v5", f"reported:{anchor}:{label}"
                        ),
                    ),
                    claim_id=f"{observation_id}:{label}",
                    observation_id=observation_id,
                    effective_from=PUBLISHED,
                )
            )
    return PublicEvidence(
        SCOPE,
        Evidence(tuple(observations), tuple(claims)),
        tuple((obs.observation_id, revision) for obs in observations),
    )


def normalize(capture: Capture) -> PublicEvidence:
    if capture.source != SOURCE or capture.revision != "content-sha256:" + DIGEST:
        raise ValueError("or-bench-pin-mismatch")
    return seed(capture.acquired_at)


def refresh(directory: Path, *, at: datetime, max_artifact_bytes: int, timeout: float) -> CutReference | None:
    """Refresh the inspected pin, not the mutable latest paper; one local mutator."""
    at = instant(at)
    schema = BEHAVIORAL_PAYLOAD_SCHEMA
    prior = retained(directory, max_bytes=max_artifact_bytes, payload_schema=schema)
    active = None if prior is None else prior[1]
    produced = (
        None
        if prior is None
        else decode_cut(
            prior[0],
            prior[1],
            supported_payload_schemas=frozenset({schema}),
            max_bytes=max_artifact_bytes,
        ).produced_at
    )
    if prior is not None and prior[2].applicability != SCOPE:
        raise ValueError("or-bench-refresh-scope-mismatch")
    capture = None
    phase = "retrieval"
    failure = None
    try:
        capture = fetch(SOURCE, at=at, timeout=timeout)
        phase = "normalization"
        candidate = normalize(capture)
        phase = "publication"
        if prior is None:
            active = publish(
                directory,
                candidate,
                expected=SCOPE,
                produced_at=at,
                max_bytes=max_artifact_bytes,
                payload_schema=schema,
            )
            produced = at
        else:
            # Revalidation verifies the seed at its original acquisition time;
            # it neither publishes a fresh observation nor replays later corrections.
            stored = {obs.observation_id: obs for obs in prior[2].evidence.observations}
            seed_observations = tuple(
                replace(obs, retrieved_at=stored[obs.observation_id].retrieved_at)
                if obs.observation_id in stored
                else obs
                for obs in candidate.evidence.observations
            )
            replace(candidate, evidence=replace(candidate.evidence, observations=seed_observations)).check_update(
                prior[2]
            )
        phase = "complete"
    except (ValueError, OSError):
        failure = "or-bench-" + phase + "-failed"
    instruction = None if failure is None else "Review the pinned article and retained scope; no retraction inferred."
    record_refresh_status(
        directory,
        json.dumps(
            {
                "schema": "mi.source-refresh-working/1",
                "adapter": SCOPE.scope_id,
                "attempted_at": at.isoformat(),
                "succeeded": failure is None,
                "diagnostic": failure,
                "phase": phase,
                "active": None if active is None else active.sha256,
                "last_successful_publication_at": None if produced is None else produced.isoformat(),
                "freshness_policy": (
                    "No measurement date or freshness window inferred; repeated retrieval retains original cut."
                ),
                "remediation": instruction,
                "sources": [
                    {
                        "source_id": SOURCE.source_id,
                        "reference": SOURCE.reference,
                        "retrieved": capture is not None,
                        "revision": None if capture is None else capture.revision,
                        "bytes_received": None if capture is None else len(capture.data),
                        "diagnostic": failure,
                        "remediation": instruction,
                    }
                ],
            },
            sort_keys=True,
            separators=(",", ":"),
        ).encode(),
    )
    return active
