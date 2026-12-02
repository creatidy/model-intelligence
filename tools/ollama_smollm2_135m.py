"""Reconstruct the frozen issue #55 publication without re-running inference."""

import argparse
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

from model_intelligence.contract import Applicability, PublicEvidence
from model_intelligence.evidence import Evidence, Model, ModelClaim, NativeLimit, Observation
from model_intelligence.producer import publish

MODEL = "smollm2:135m"
MANIFEST = "sha256:9077fe9d2ae1a4a41a868836b56b8163731a8fe16621397028c2c76f838c6907"
GGUF = "sha256:f535f83ec568d040f88ddc04a199fa6da90923bbb41d4dcaed02caa924d6ef57"
VERSION = "0.33.1"
SOURCE = "mi-local-ollama-measurement"
OBSERVATION = "ollama-smollm2-135m:20261129T230057Z"
OBSERVED = datetime(2026, 11, 29, 23, 0, 57, tzinfo=UTC)
FRESH_UNTIL = OBSERVED + timedelta(days=30)
MAX_BYTES = 8192

CONFIG = (
    ("raw", "true"),
    ("stream", "false"),
    ("truncate", "false"),
    ("shift", "false"),
    ("num_ctx", "1024"),
    ("num_predict", "32"),
    ("num_gpu", "0"),
    ("num_thread", "2"),
    ("temperature", "0"),
    ("seed", "42"),
    ("repeat_penalty", "1.0"),
    ("num_parallel", "1"),
)
SCOPE = Applicability("mi.ollama.smollm2-135m.raw-generate/1", "local-ollama", CONFIG, frozenset({SOURCE}))


def frozen_cut() -> PublicEvidence:
    observation = Observation(
        OBSERVATION,
        SOURCE,
        "community",
        "measurement",
        "https://forgejo.creatidy.com/Creatidy/model-intelligence/issues/55",
        OBSERVED,
        "public",
        "Apache-2.0 (original MI measurement; no upstream material redistributed)",
        observed_at=OBSERVED,
        fresh_until=FRESH_UNTIL,
    )
    claim = ModelClaim(
        Model(
            f"ollama/{MODEL}",
            "ollama",
            MODEL,
            GGUF,
            MANIFEST,
            SCOPE.channel,
            "/api/generate",
            "ollama",
            VERSION,
            CONFIG,
        ),
        NativeLimit(
            "ollama.generate.input",
            "input-allowance",
            Decimal(992),
            "tokens",
            "Full raw prompt evaluated with room for 32 generated tokens in a 1024-token context; "
            "truncation and shifting disabled; cold 992/32 versus 993/31 boundary",
            "source-observed",
        ),
        claim_id=f"{OBSERVATION}:input-allowance",
        observation_id=OBSERVATION,
        effective_from=OBSERVED,
    )
    return PublicEvidence(SCOPE, Evidence((observation,), (claim,)), ((OBSERVATION, "mi55-cold-probe/1"),))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    _ = parser.add_argument("directory", type=Path, help="existing caller-owned publication directory")
    directory = Path(parser.parse_args().directory)
    print(publish(directory, frozen_cut(), expected=SCOPE, produced_at=OBSERVED, max_bytes=MAX_BYTES))
