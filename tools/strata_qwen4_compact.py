"""Reconstruct MI #60's evidence and display advice offline; never run inference."""

import argparse
import json
from dataclasses import asdict
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from model_intelligence.contract import Applicability, PublicEvidence
from model_intelligence.evidence import Benchmark, Capability, Evidence, Model, ModelClaim, Observation
from model_intelligence.producer import publish
from model_intelligence.publication import CutReference

MODEL = "qwen4-35b-a3b-custom-qwen4-35b-a3b-compact"
REVISION = "351f55eaa07218d7d43b9d68cfcc56e3bd1b7af8"
SR_REVISION = "3d9f5888c8595a48c6b7741ef7dc1ddd0408fd6f"
INTERFACE = "/v1/chat/completions"
STRATA_VERSION = "0.1.75.2"
OBSERVED = datetime(2026, 12, 6, 21, 34, 40, tzinfo=UTC)
RETRIEVED = datetime(2026, 12, 6, 21, 34, 43, tzinfo=UTC)
SR_RECORDED = datetime(2026, 12, 6, 18, 21, 42, tzinfo=UTC)
MI_SOURCE = "mi60-direct-strata-probe"
SR_SOURCE = "sr281-qualification-summary"
MI_URL = "https://forgejo.creatidy.com/Creatidy/model-intelligence/issues/60"
SR_URL = "https://forgejo.creatidy.com/Creatidy/scarcity-router/issues/281#issuecomment-25293"
RECEIPT_SHA256 = "79cbebddf34a631a5c8fc30900fdf7e29aac6839f3eebeb8f85339da9c5b347e"
SCOPE = Applicability("mi.strata.compact.task-fit/1", None, None, frozenset({MI_SOURCE, SR_SOURCE}))
MAX_BYTES = 16_384
PROMPT_TOKENS = 4425
COMPLETION_TOKENS = 14
OUTPUT_BUDGET = 64
DIRECT_CONFIG = (
    ("engine", "q4_lite/0.1.75.1-linux-x86_64-cuda-cuda13"),
    ("accelerator", "RTX 3090"),
    ("model_artifact", "Qwen4-35B-A3B-Compact-abliterated.strata"),
    ("ple_artifact", "Qwen4-35B-A3B-PLE-Q8_0.gguf"),
    ("configured_max_ctx", "262144"),
    ("kv", "int8"),
    ("vram_reserve_mib", "6144"),
    ("conversation_cache_mib", "0"),
    ("enable_thinking", "false"),
    ("max_completion_tokens", str(OUTPUT_BUDGET)),
    ("stream", "false"),
    ("temperature", "0"),
)


def probe_request() -> dict[str, object]:
    """The synthetic request body used in the one-shot observation, not an HTTP client."""
    rows = "\n".join(f"{i:04d} | module_{i:04d} | nominal record passes validation" for i in range(256))
    text = (
        "Read this synthetic inventory. Return the first and last sentinel values in that order, "
        f"separated by one space, with nothing else.\nFIRST SENTINEL: MAPLE-472\n{rows}\nLAST SENTINEL: COBALT-839"
    )
    return {
        "model": MODEL,
        "messages": [{"role": "user", "content": text}],
        "stream": False,
        "temperature": 0,
        "max_completion_tokens": OUTPUT_BUDGET,
        "chat_template_kwargs": {"enable_thinking": False},
    }


def frozen_cut() -> PublicEvidence:
    direct = Observation(
        MI_SOURCE,
        MI_SOURCE,
        "community",
        "measurement",
        MI_URL,
        RETRIEVED,
        "public",
        "Apache-2.0 (original MI synthetic measurement summary)",
        observed_at=OBSERVED,
    )
    routed = Observation(
        SR_SOURCE,
        SR_SOURCE,
        "community",
        "measurement",
        SR_URL,
        SR_RECORDED,
        "public",
        "Attributed original MI summary of public observations; no source text or dataset copied",
    )
    direct_model = Model(
        f"strata/{MODEL}",
        "strata",
        MODEL,
        "Qwen4-35B-A3B-Compact-abliterated.strata",
        REVISION,
        "direct-local-strata",
        INTERFACE,
        "strata",
        STRATA_VERSION,
        DIRECT_CONFIG,
    )
    # The Router receipt identifies a route and upstream model ID, not loaded weights.
    routed_model = Model(
        f"strata/{MODEL}",
        "strata",
        MODEL,
        channel="server_direct_http",
        interface_id=INTERFACE,
        interface_provider_id="strata",
        interface_version=STRATA_VERSION,
        configuration=(
            ("router_revision", SR_REVISION),
            ("router_version", "0.1.0"),
            ("resource", "strata-compact"),
            ("preset", "strata-local"),
            ("client", "Kilo CLI 7.8.40"),
            ("transport", "Kilo TLS to SR; SR HTTP to Strata loopback"),
        ),
    )
    claims = (
        ModelClaim(
            direct_model,
            Benchmark(
                "synthetic-inventory-sentinels",
                "1",
                "One cold 256-row synthetic chat fixture; both endpoint sentinels returned exactly, "
                "HTTP 200 and stop; engine reported 4425 prefilled input tokens, zero cached, "
                f"{COMPLETION_TOKENS} output tokens and zero reasoning tokens. Not a boundary search or allowance.",
                "Direct local Strata text chat, 64 requested output tokens, no tools",
                Decimal(PROMPT_TOKENS),
                "prompt_tokens",
            ),
            claim_id="mi60-direct-context-sample",
            observation_id=MI_SOURCE,
            effective_from=OBSERVED,
        ),
        *(
            ModelClaim(
                routed_model,
                Capability(name, True),
                claim_id=f"sr281-{name}",
                observation_id=SR_SOURCE,
                effective_from=SR_RECORDED,
            )
            for name in ("streaming-observed-once", "tool-result-round-trip-observed-once")
        ),
    )
    return PublicEvidence(
        SCOPE,
        Evidence((direct, routed), claims),
        ((MI_SOURCE, f"sha256:{RECEIPT_SHA256}"), (SR_SOURCE, SR_REVISION)),
    )


def task_fit(reference: CutReference) -> dict[str, object]:
    """One fixed display result, not a local inventory lookup or route decision."""
    return {
        "evidence": asdict(reference),
        "model": MODEL,
        "task": "Small supervised text coding task with one read-only tool round trip",
        "advice": "worth-a-supervised-trial",
        "routing_authority": False,
        "router_consumption": (
            "SR's Strata preset has its own streaming and tool compatibility evidence. This cut provides no SR "
            "admission claim: the context sample is a benchmark, and the no-effort attested limit "
            "binding is Ollama-only."
        ),
        "reasons": [
            "SR qualification: one streaming text reply and one approved file-read/result round trip.",
            f"Direct Strata at revision {REVISION}: one successful {PROMPT_TOKENS}-token sentinel retrieval.",
        ],
        "confidence_limits": [
            "Historical, single samples; live route availability, coding quality, edits and multi-turn "
            "reliability unknown.",
            "SR proved the executed target ID, not the loaded weight revision. The direct probe did not traverse SR.",
            "262144 is configured/advertised, not a verified ceiling; no input/output allowance was measured.",
        ],
        "next_test": "For a larger or tool-heavy task, qualify its actual prompt size and tool history on the exact SR "
        "route with a fresh runtime/revision receipt and explicit output budget before relying on it.",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    _ = parser.add_argument("directory", nargs="?", type=Path, help="existing dedicated publication directory")
    _ = parser.add_argument("--probe-request", action="store_true", help="print the synthetic request; do not send it")
    args = parser.parse_args()
    directory: Path | None = args.directory
    if args.probe_request and directory is None:
        print(json.dumps(probe_request(), sort_keys=True))
        return
    if directory is None or args.probe_request:
        parser.error("supply either a publication directory or --probe-request")
    reference = publish(directory, frozen_cut(), expected=SCOPE, produced_at=RETRIEVED, max_bytes=MAX_BYTES)
    print(json.dumps(task_fit(reference), sort_keys=True))


if __name__ == "__main__":
    main()
