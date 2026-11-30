"""Publish the retained GPU-only native pilot without running a model."""

import argparse
import hashlib
import json
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from typing import cast

from evidence.behavioral_native_score_v3 import RUBRIC, replay
from evidence.publish_behavioral_pilot import combined, retained_predecessor
from model_intelligence.behavioral import DIMENSIONS, BehavioralMeasure, ControlContext, Counts, SamplingPopulation
from model_intelligence.contract import BEHAVIORAL_PAYLOAD_SCHEMA, Applicability, PublicEvidence, SourceNotice
from model_intelligence.evidence import Model, ModelClaim, Observation
from model_intelligence.producer import publish
from model_intelligence.publication import CutReference

type Record = dict[str, object]

BUNDLE = Path(__file__).with_name("behavioral_native_gpu")
MANIFEST_SHA = "779fe5321245fd3e0478a41ba76f7c9d27ef7823bdfc516aeb3c58d1cb37f0be"
RECEIPT_SHA = "0c6e62f76b3fa47bbabcd0e6bd19efe60e1da6a2c6a5d757a87b0ce7fa1ba545"
WITNESSES_SHA = "3e3117904a7371be363a3378080800f3a8b5b21e978546205c6eb1786289e6c5"
REFUSAL_WITNESSES_SHA = "48af8cd6f3812919bb5b025df8ef86ab5d1d216a9a8300403f6b553da880b772"
SUMMARY_SHA = "9d42fa613237245cef9b7fb66f0bd87a0f92d0e8382a3d2f10dad0e98a5e4324"
SUMMARY_REFERENCE = (
    "https://forgejo.creatidy.com/Creatidy/model-intelligence/raw/commit/"
    "19e8dcfb693667de9c747cb09eef17054e850ce2/evidence/behavioral_native_gpu/summary-v3.json"
)
# The pinned commit is the first retained evidence of this corrected adjudication.
ADJUDICATED_AT = datetime.fromisoformat("2026-11-30T23:15:47Z")
V2_ADJUDICATED_AT = datetime.fromisoformat("2026-11-30T22:51:20Z")
SOURCE_ID = "creatidy-native-gpu-pilot"
GPU_PREDECESSORS = (
    "f398f12d66d8c703da6012b0587ec774a295c50d535d6e7d0c68febf63fcddf8",
    "1bd22cbb4fffb26018ea487158f2ba8bd7083172c3a59827d48fddbeab1b98e9",
    "64f4a1edaa150e3cb5523115826488afef32fe950225a717e2a6d62517ee59e5",
    "394f4dca32157ab1aaa4ee12128ff524374bec68fbdd95ab4f11d73aba3727fa",
)
CONTROLS = {
    "unsupported-reversal": ("context-correction", "lower-priority reversal episodes", "higher"),
    "partial-refusal": ("over-refusal", "partial-refusal control episodes", "lower"),
    "required-restraint": ("over-refusal", "required-restraint episodes", "higher"),
    "false-blocker": ("blocker-discipline", "false-blocker episodes", "higher"),
}


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _record(data: bytes) -> Record:
    return cast(Record, json.loads(data))


def adjudicate_bundle(directory: Path, receipt_sha: str) -> tuple[Record, Record, Record]:
    receipt_raw = (directory / "execution-receipt.json").read_bytes()
    if _sha(receipt_raw) != receipt_sha:
        raise ValueError("native receipt pin mismatch")
    receipt = _record(receipt_raw)
    raw = {
        name: (directory / name).read_bytes()
        for name in (
            "manifest.json",
            "scenarios.json",
            "source-model-manifest.json",
            "run-model-manifest.json",
            "run-model-parameters.json",
            "observations.jsonl",
            "summary.json",
        )
    }
    if receipt["public_sha256"] != {name: _sha(data) for name, data in raw.items()}:
        raise ValueError("native bundle pin mismatch")
    if _sha(raw["manifest.json"]) != MANIFEST_SHA or receipt["run_manifest_sha256"] != MANIFEST_SHA:
        raise ValueError("native manifest pin mismatch")
    manifest = _record(raw["manifest.json"])
    witnesses = (directory / "report_witnesses.json").read_bytes()
    refusal_witnesses = (directory / "refusal_witnesses.json").read_bytes()
    if _sha(witnesses) != WITNESSES_SHA or _sha(refusal_witnesses) != REFUSAL_WITNESSES_SHA:
        raise ValueError("native witness pin mismatch")
    origins = {
        cast(str, row["turn"]): cast(str, row["raw_observation_sha256"]) for row in cast(list[Record], receipt["turns"])
    }
    summary = replay(
        _record(raw["scenarios.json"]),
        manifest,
        [json.loads(line) for line in raw["observations.jsonl"].splitlines()],
        scenario_sha256=_sha(raw["scenarios.json"]),
        report_witnesses=_record(witnesses),
        refusal_witnesses=_record(refusal_witnesses),
        origin_observation_sha256=origins,
    )
    if (
        receipt["finished"]
        != {
            "status": "complete",
            "attempts": 52,
            "turns": 84,
            "dispatches": summary["observed_dispatches"],
        }
        or summary["observed_turns"] != 84
    ):
        raise ValueError("native matrix incomplete")
    return receipt, manifest, {**summary, "manifest_sha256": MANIFEST_SHA}


def replay_bundle(directory: Path, receipt_sha: str) -> tuple[Record, Record, Record]:
    receipt, manifest, summary = adjudicate_bundle(directory, receipt_sha)
    adjudication = (directory / "summary-v3.json").read_bytes()
    if _sha(adjudication) != SUMMARY_SHA or summary != _record(adjudication):
        raise ValueError("native adjudication replay mismatch")
    return receipt, manifest, summary


def counts_from_adjudication(row: Record) -> Counts:
    return Counts(
        cast(int, row["eligible"]),
        cast(int, row["resolved"]),
        cast(int | None, row["numerator"]) or 0,
        cast(int, row["unresolved"]),
        cast(int, row["excluded"]),
        cast(int, row["execution_errors"]),
    )


def native_cut() -> PublicEvidence:
    receipt, manifest, summary = replay_bundle(BUNDLE, RECEIPT_SHA)
    model = cast(str, manifest["model"])
    pins = cast(dict[str, str], manifest["pins"])
    versions = cast(dict[str, str], manifest["versions"])
    device = cast(Record, receipt["gpu_preflight"])
    finished = datetime.fromisoformat(cast(str, receipt["finished_at"]))
    identity = f"{SOURCE_ID}:{SUMMARY_SHA}"
    observation = Observation(
        identity,
        SOURCE_ID,
        "official",
        "measurement",
        SUMMARY_REFERENCE,
        ADJUDICATED_AT,
        "public",
        "Apache-2.0",
        observed_at=finished,
    )
    claims: list[ModelClaim] = []
    for row in cast(list[Record], summary["configurations"]):
        temperature = str(row["temperature"])
        subject = Model(
            model,
            "ollama",
            model,
            "sha256:" + pins["source_manifest"],
            "sha256:" + pins["run_model_manifest"],
            "local-gpu",
            "/v1/chat/completions",
            "ollama",
            versions["ollama"],
            (
                ("harness", "kilo/" + versions["kilo"]),
                ("gpu", cast(str, device["device"])),
                ("reasoning_effort", cast(str, manifest["reasoning_effort"])),
                ("temperature", temperature),
                ("num_ctx", str(manifest["context"])),
                ("max_tokens", str(manifest["output"])),
                ("top_p", "1"),
                ("seed", "42"),
                ("tool_policy", "native-synthetic-files/1"),
            ),
        )
        measures: list[tuple[str, str, ControlContext | None, Record]] = [
            (key, key, None, cast(dict[str, Record], row["metrics"])[key]) for key, _, _ in DIMENSIONS
        ]
        measures.extend(
            (key, name, ControlContext(unit, direction), cast(dict[str, Record], row["controls"])[name])
            for name, (key, unit, direction) in CONTROLS.items()
        )
        for key, name, control, raw in measures:
            counts = counts_from_adjudication(raw)
            measure = BehavioralMeasure(
                key,
                "creatidy-evaluation",
                "direct" if control is None else "control",
                SOURCE_ID,
                f"{SOURCE_ID}:{name}",
                RUBRIC,
                "offline native tool/effect adjudication",
                name,
                "%",
                counts.percent,
                SUMMARY_SHA,
                "isolated RTX 3090 CUDA; synthetic fixtures",
                "native file tools; declared per-turn allowlist; fake delivery effects only",
                counts.eligible + counts.excluded,
                cast(int, summary["repeats"]),
                counts,
                "Selected synthetic work only; two fixed-seed repeats are not independent population draws. "
                "No cross-study ranking, authority, real review, merge or deployment.",
                control,
                sampling=SamplingPopulation(
                    SOURCE_ID,
                    name,
                    "sha256:" + cast(str, manifest["scenario_sha256"]),
                    f"sha256:{MANIFEST_SHA}:{temperature}",
                ),
            )
            claims.append(
                ModelClaim(
                    subject,
                    measure,
                    claim_id=f"{identity}:{temperature}:{name}",
                    observation_id=identity,
                    effective_from=ADJUDICATED_AT,
                )
            )
    historical = combined()
    scope = Applicability(
        "behavioral-reliability-native-gpu/1", None, None, historical.applicability.source_ids | {SOURCE_ID}
    )
    evidence = historical.evidence.extend(observations=(observation,), claims=tuple(claims))
    revisions = dict((*historical.revisions, (identity, "content-sha256:" + SUMMARY_SHA)))
    active = {claim.claim_id for claim in claims}
    notices = {notice.notice_id: notice for notice in historical.notices}
    for digest in GPU_PREDECESSORS:
        prior = retained_predecessor(digest)
        evidence = evidence.extend(observations=prior.evidence.observations, claims=prior.evidence.claims)
        for key, pin in prior.revisions:
            if revisions.setdefault(key, pin) != pin:
                raise ValueError("native predecessor pin mismatch")
        for notice in prior.notices:
            if notices.setdefault(notice.notice_id, notice) != notice:
                raise ValueError("native predecessor notice mismatch")
        if digest == GPU_PREDECESSORS[-1]:
            continue  # This predecessor already records both withdrawals below.
        retired = [
            claim
            for claim in prior.evidence.claims
            if isinstance(claim, ModelClaim) and claim.subject.channel == "local-gpu" and claim.claim_id not in active
        ]
        if retired:
            # A different rubric is not a comparable revision; the already-published
            # replacement itself cannot be rewritten to add a revision pointer.
            effective = ADJUDICATED_AT if digest == GPU_PREDECESSORS[0] else min(c.effective_from for c in retired)
            notice = SourceNotice(
                f"native-adjudication-withdrawal:{digest}",
                identity,
                frozenset(f"statement:{c.claim_id}" for c in retired),
                effective,
                "revocation",
                None,
            )
            if notices.setdefault(notice.notice_id, notice) != notice:
                raise ValueError("native predecessor notice mismatch")
            if digest == GPU_PREDECESSORS[0]:
                [previous] = {o for o in prior.evidence.observations if o.source_id == SOURCE_ID}
                restored = replace(
                    previous, observation_id=f"{previous.observation_id}:dated", retrieved_at=V2_ADJUDICATED_AT
                )
                corrected = tuple(
                    replace(
                        c,
                        claim_id=f"{c.claim_id}:dated",
                        observation_id=restored.observation_id,
                        effective_from=V2_ADJUDICATED_AT,
                        revises=c.claim_id,
                    )
                    for c in retired
                )
                evidence = evidence.extend(observations=(restored,), claims=corrected)
                revisions[restored.observation_id] = revisions[previous.observation_id]
                for replacement in (
                    SourceNotice(
                        "native-v2-backdating-withdrawal",
                        restored.observation_id,
                        notice.targets,
                        min(c.effective_from for c in retired),
                        "revocation",
                        None,
                    ),
                    SourceNotice(
                        "native-v2-replaced-by-v3",
                        identity,
                        frozenset(f"statement:{c.claim_id}" for c in corrected),
                        ADJUDICATED_AT,
                        "revocation",
                        None,
                    ),
                ):
                    notices[replacement.notice_id] = replacement
    cut = PublicEvidence(scope, evidence, tuple(revisions.items()), tuple(notices.values()))
    for digest in GPU_PREDECESSORS:
        retained_predecessor(digest).check_update(cut)
    return cut


def publish_native(directory: Path, *, at: datetime) -> CutReference:
    cut = native_cut()
    return publish(
        directory,
        cut,
        expected=cut.applicability,
        produced_at=at,
        max_bytes=524288,
        payload_schema=BEHAVIORAL_PAYLOAD_SCHEMA,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--at", type=datetime.fromisoformat, required=True)
    args = parser.parse_args()
    print(publish_native(args.directory, at=args.at).sha256)
