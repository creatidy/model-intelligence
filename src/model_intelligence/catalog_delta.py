"""Offline endpoint comparison, not a deletion from accumulated evidence.

anomalyco/models.dev (MIT), checked 2026-12-13 UTC. The launch commit
https://github.com/anomalyco/models.dev/commit/0ace32995e9ef016522bb02f5d7dd1b4b3b6232f
adds BOTH selected files relative to its sole parent BEFORE. LAUNCH to
CORRECTION changes provider pricing (audio write and threshold removed).

Stage original files outside the checkout at ROOT/<commit>/<path> from
https://raw.githubusercontent.com/anomalyco/models.dev/<commit>/<path>.
Use the two paths and SHA-256 pairs below. No files needed for BEFORE.
Run python -m model_intelligence.catalog_delta ROOT <from-sha> <to-sha>.
The printed endpoints are catalog assertions, not effective billing dates.
"""

import argparse
import json
import tomllib
from datetime import UTC, datetime
from pathlib import Path

from model_intelligence.acquisition import Capture, Source

BEFORE = "ef70b863e92afedcb94d9625b0c41b3ad8f30494"
LAUNCH = "0ace32995e9ef016522bb02f5d7dd1b4b3b6232f"
CORRECTION = "b73d94632480f2819a9c61cf9e62751a1480e369"
MODEL = "models/openai/gpt-6.3-astra.toml"
PROVIDER = "providers/openai/models/gpt-6.3-astra.toml"
_PINS: dict[str, dict[str, str | None]] = {
    BEFORE: {MODEL: None, PROVIDER: None},
    LAUNCH: {
        MODEL: "0144f8fb9d6981b11753e7a36217b028b41c21a5a16775f366916fad349a537a",
        PROVIDER: "6aa25afd41f22d5ea01ca47f714a32deebbfe5f5d68d560231168a08783ec893",
    },
    CORRECTION: {
        MODEL: "2e4e1c0b3a4ec8d2b8ce3bd25ae4345e80038e29d95943bf4271e6b6396f0677",
        PROVIDER: "2faa681a347b523e788027a5c5dbb86ddfa37c4533771332b085a0b01fb5fd11",
    },
}


def _snapshot(root: Path, pin: str) -> dict[str, dict[str, object]]:
    manifest = _PINS.get(pin)
    if not manifest or set(manifest) != {MODEL, PROVIDER}:
        raise ValueError("unsupported or incomplete catalog pin")
    records: dict[str, dict[str, object]] = {}
    for path, digest in manifest.items():
        file = root / pin / path
        if digest is None:
            if file.exists():
                raise ValueError("unexpected file for verified absence")
            continue
        source = Source(path, f"https://raw.githubusercontent.com/anomalyco/models.dev/{pin}/{path}", 65536, "MIT")
        with file.open("rb") as stream:
            capture = Capture(source, stream.read(source.max_bytes + 1), datetime.now(UTC))
        if capture.revision != f"content-sha256:{digest}":
            raise ValueError("catalog digest mismatch")
        # Exact byte pins constrain nested schemas to the reviewed records.
        data: dict[str, object] = tomllib.loads(capture.data.decode())
        required = ("limit", "modalities") if path == MODEL else ("api", "cost")
        if data.get("schema") != 2 or not all(isinstance(data.get(k), dict) for k in (*required, "capabilities")):
            raise ValueError("unsupported catalog schema")
        records[path] = data
    return records


def compare(root: Path, before: str, after: str) -> dict[str, object]:
    old, new = _snapshot(root, before), _snapshot(root, after)
    changes: list[dict[str, object]] = []
    for path in sorted(old.keys() & new.keys()):
        for field in sorted(old[path].keys() | new[path].keys()):
            left, right = old[path].get(field), new[path].get(field)
            if left == right:
                continue
            category = {
                "limit": "limits",
                "cost": "pricing",
                "modalities": "capabilities",
                "capabilities": "capabilities",
            }.get(field, "provider" if path == PROVIDER else "metadata")
            changes.append({"path": path, "category": category, "field": field, "before": left, "after": right})
    return {
        "before": before,
        "after": after,
        "added": sorted(new.keys() - old.keys()),
        "removed": sorted(old.keys() - new.keys()),
        "changed": changes,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    _ = parser.add_argument("root", type=Path)
    _ = parser.add_argument("before", choices=_PINS)
    _ = parser.add_argument("after", choices=_PINS)
    args = parser.parse_args()
    print(json.dumps(compare(args.root, args.before, args.after), sort_keys=True, indent=2))
