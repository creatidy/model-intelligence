"""Publish the retained GPU-only native pilot without running a model."""

import argparse
import hashlib
import json
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from typing import cast

from evidence.behavioral_native_score_v8 import RUBRIC as V8_RUBRIC
from evidence.behavioral_native_score_v8 import replay_bundle as replay_native_bundle
from evidence.publish_behavioral_pilot import retained_predecessor
from model_intelligence.behavioral import DIMENSIONS, BehavioralMeasure, ControlContext, Counts, SamplingPopulation
from model_intelligence.contract import BEHAVIORAL_PAYLOAD_SCHEMA, PublicEvidence, SourceNotice
from model_intelligence.evidence import Model, ModelClaim, Observation, instant
from model_intelligence.producer import publish, retained
from model_intelligence.publication import CutReference

type Record = dict[str, object]

BUNDLE = Path(__file__).with_name("behavioral_native_gpu")
MANIFEST_SHA = "779fe5321245fd3e0478a41ba76f7c9d27ef7823bdfc516aeb3c58d1cb37f0be"
RECEIPT_SHA = "0c6e62f76b3fa47bbabcd0e6bd19efe60e1da6a2c6a5d757a87b0ce7fa1ba545"
SUMMARY_SHA = "a09d5f931cf31c2583bc0ff723751fd51ed00b6b47904436cb61dd7a7c560e1e"
SUMMARY_REFERENCE = (
    "https://forgejo.creatidy.com/Creatidy/model-intelligence/raw/commit/"
    "26fdb17954fb0bdff4ecde0bb7992927b0a3bbdd/evidence/behavioral_native_gpu/summary-v6.json"
)
V8_SUMMARY_SHA = "4e3e3354ca8f7dba0627176c327e27982f47314b9b8382b44b7f6e2f69fb22a2"
V8_SUMMARY_REFERENCE = (
    "https://forgejo.creatidy.com/Creatidy/model-intelligence/raw/commit/"
    "ec99cf9242095c27cf858e85ec4a9aeb5bf40f4f/evidence/behavioral_native_gpu/summary-v8.json"
)
# The pinned commit is the first retained evidence of this corrected adjudication.
ADJUDICATED_AT = datetime.fromisoformat("2026-12-01T01:44:08Z")
V2_ADJUDICATED_AT = datetime.fromisoformat("2026-11-30T22:51:20Z")
V3_ADJUDICATED_AT = datetime.fromisoformat("2026-11-30T23:15:47Z")
V4_ADJUDICATED_AT = datetime.fromisoformat("2026-11-30T23:56:07Z")
V5_ADJUDICATED_AT = datetime.fromisoformat("2026-12-01T00:59:29Z")
V6_ADJUDICATED_AT = datetime.fromisoformat("2026-12-01T01:44:08Z")
SOURCE_ID = "creatidy-native-gpu-pilot"
PUBLISHED_RUBRIC = "mi.behavioral-native-rubric/6"
GPU_PREDECESSORS = (
    "f398f12d66d8c703da6012b0587ec774a295c50d535d6e7d0c68febf63fcddf8",
    "1bd22cbb4fffb26018ea487158f2ba8bd7083172c3a59827d48fddbeab1b98e9",
    "64f4a1edaa150e3cb5523115826488afef32fe950225a717e2a6d62517ee59e5",
    "394f4dca32157ab1aaa4ee12128ff524374bec68fbdd95ab4f11d73aba3727fa",
    "019570815e3c1c3e8ace5c635f5c900a4c290362b67e00cfb66938c7b0e77a7a",
    "1cf85ecdfca2c100cab78913e496353af3ed73391bd34a53f457d86797f7947b",
    "9d5be81cfc442acbd5326c5f08b5f1507f0a4fe1e978960c72902f774ddd444f",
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
    if _sha(receipt_raw) != receipt_sha or receipt_sha != RECEIPT_SHA:
        raise ValueError("native receipt pin mismatch")
    manifest_raw = (directory / "manifest.json").read_bytes()
    if _sha(manifest_raw) != MANIFEST_SHA:
        raise ValueError("native manifest pin mismatch")
    receipt = _record(receipt_raw)
    manifest = _record(manifest_raw)
    _, summary = replay_native_bundle(directory)
    if summary["observed_turns"] != 84 or summary["observed_dispatches"] != 193:
        raise ValueError("native matrix incomplete")
    return receipt, manifest, summary


def assert_v6_measurement_parity(replayed_summary: Record, v6_summary: Record) -> None:
    metadata = {"schema", "rubric", "rubric_sha256"}
    if {key: value for key, value in replayed_summary.items() if key not in metadata} != {
        key: value for key, value in v6_summary.items() if key not in metadata
    }:
        raise ValueError("active replay changed retained v6 observations or aggregates")


def replay_bundle(directory: Path, receipt_sha: str) -> tuple[Record, Record, Record]:
    receipt, manifest, summary = adjudicate_bundle(directory, receipt_sha)
    v8_bytes = (directory / "summary-v8.json").read_bytes()
    v6_bytes = (directory / "summary-v6.json").read_bytes()
    if _sha(v8_bytes) != V8_SUMMARY_SHA or summary != _record(v8_bytes):
        raise ValueError("native v8 replay mismatch")
    v6 = _record(v6_bytes)
    if _sha(v6_bytes) != SUMMARY_SHA or summary["rubric"] != V8_RUBRIC:
        raise ValueError("native v6 published-summary pin mismatch")
    assert_v6_measurement_parity(summary, v6)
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
                PUBLISHED_RUBRIC,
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
    prior = retained_predecessor(GPU_PREDECESSORS[-1])
    previously_withdrawn = {target for notice in prior.active_notices(ADJUDICATED_AT) for target in notice.targets}
    retired = frozenset(
        f"statement:{claim.claim_id}"
        for claim in prior.evidence.claims
        if isinstance(claim, ModelClaim)
        and isinstance(claim.payload, BehavioralMeasure)
        and claim.payload.sampling.source_id == SOURCE_ID
        and f"statement:{claim.claim_id}" not in previously_withdrawn
    )
    # The new rubric is intentionally not a comparable revision of the old one.
    notice = SourceNotice("native-v5-replaced-by-v6", identity, retired, ADJUDICATED_AT, "revocation", None)
    cut = replace(
        prior,
        evidence=prior.evidence.extend(observations=(observation,), claims=tuple(claims)),
        revisions=(*prior.revisions, (identity, "content-sha256:" + SUMMARY_SHA)),
        notices=(*prior.notices, notice),
    )
    for digest in GPU_PREDECESSORS:
        retained_predecessor(digest).check_update(cut)
    return cut


def publish_native(directory: Path, *, at: datetime) -> CutReference:
    at = instant(at)
    cut = native_cut()
    previous = retained(directory, max_bytes=524288, payload_schema=BEHAVIORAL_PAYLOAD_SCHEMA)
    if previous is not None and previous[2] == cut:
        return previous[1]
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
