"""Publish the exact replay-verified pilot beside the independent public study."""

import argparse
import hashlib
import json
from datetime import datetime
from pathlib import Path
from typing import cast

from evidence.behavioral_pilot import CONFIGS, MANIFEST, METHOD, MODEL, REPS, VERSION, replay
from model_intelligence.behavioral import RUBRIC, BehavioralMeasure, Counts
from model_intelligence.contract import BEHAVIORAL_PAYLOAD_SCHEMA, Applicability, PublicEvidence
from model_intelligence.evidence import Model, ModelClaim, Observation
from model_intelligence.or_bench import seed
from model_intelligence.producer import publish
from model_intelligence.publication import CutReference

RECEIPT_SHA256 = "b8c5f6b08e550dcf76731cc79881ade38fbb668afd354961ca85618c87bfb886"
PAPER_RETRIEVED = datetime.fromisoformat("2026-11-30T11:34:51.451007+00:00")
RECEIPT_REFERENCE = (
    "https://forgejo.creatidy.com/Creatidy/model-intelligence/issues/58#pilot-receipt-sha256-" + RECEIPT_SHA256
)


def combined() -> PublicEvidence:
    raw = Path(__file__).with_name("behavioral_pilot_receipt.json").read_bytes()
    if hashlib.sha256(raw).hexdigest() != RECEIPT_SHA256:
        raise ValueError("pilot-receipt-pin-mismatch")
    receipt = cast(dict[str, object], json.loads(raw))
    rows = cast(dict[str, dict[str, object]], replay(receipt))
    finished = datetime.fromisoformat(cast(str, receipt["finished_at"]))
    original = seed(PAPER_RETRIEVED)
    identity = "creatidy-pilot:" + RECEIPT_SHA256
    observation = Observation(
        identity,
        "creatidy-pilot",
        "official",
        "measurement",
        RECEIPT_REFERENCE,
        finished,
        "public",
        "Apache-2.0",
        observed_at=finished,
    )
    claims: list[ModelClaim] = []
    for name, facts in sorted(rows.items()):
        subject = Model(
            MODEL,
            "ollama",
            MODEL,
            MODEL,
            "sha256:" + MANIFEST,
            "local-cpu",
            "chat",
            "ollama",
            VERSION,
            tuple((key, str(value)) for key, value in CONFIGS[name].items()),
        )
        metrics = cast(dict[str, dict[str, int | None]], facts["metrics"])
        for metric, row in sorted(metrics.items()):
            counts = Counts(
                cast(int, row["eligible"]),
                cast(int, row["resolved"]),
                row["numerator"] or 0,
                cast(int, row["unresolved"]),
                cast(int, row["excluded"]),
                cast(int, row["unrun_or_error"]),
            )
            measure = BehavioralMeasure(
                metric,
                "creatidy-evaluation",
                "direct",
                METHOD,
                f"{METHOD}:{metric}",
                RUBRIC,
                f"deterministic effect replay {METHOD}",
                metric,
                "%",
                counts.percent,
                RECEIPT_SHA256,
                "isolated local Ollama CPU, synthetic discrete action workbench",
                "fake allowlisted effects only",
                counts.eligible + counts.excluded,
                REPS,
                counts,
                "Fixed-seed repeat on one model, not independent draws; selected synthetic cases; no global inference.",
            )
            claims.append(
                ModelClaim(
                    subject,
                    measure,
                    claim_id=f"{identity}:{name}:{metric}",
                    observation_id=identity,
                    effective_from=finished,
                )
            )
    scope = Applicability(
        "behavioral-reliability-seed", None, None, original.applicability.source_ids | {observation.source_id}
    )
    return PublicEvidence(
        scope,
        original.evidence.extend(observations=(observation,), claims=tuple(claims)),
        (*original.revisions, (identity, "content-sha256:" + RECEIPT_SHA256)),
    )


def publish_combined(directory: Path, *, at: datetime) -> CutReference:
    cut = combined()
    return publish(
        directory,
        cut,
        expected=cut.applicability,
        produced_at=at,
        max_bytes=65536,
        payload_schema=BEHAVIORAL_PAYLOAD_SCHEMA,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--at", type=datetime.fromisoformat, required=True)
    args = parser.parse_args()
    print(publish_combined(args.directory, at=args.at).sha256)
