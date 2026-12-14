# Model Intelligence / Creatidy Intelligence

Intended as a public/shared intelligence layer about the external AI ecosystem:
model identity, capability evidence, public pricing/plans/promotions, execution
surfaces, provenance, freshness, disagreement and semantic snapshot changes.

At the audited `develop` revision `fb7299810fdc4612d4e0559465faef571662c6ef`,
[M0-01R2](https://forgejo.creatidy.com/Creatidy/model-intelligence/issues/9) is
integrated through [PR #10](https://forgejo.creatidy.com/Creatidy/model-intelligence/pulls/10).
It is a deterministic synthetic architecture proof, not a service, real-source
value proof, published knowledge artifact or verified Router integration.
The full [frozen A/B/C proof](https://forgejo.creatidy.com/Creatidy/model-intelligence/issues/1)
remains undelivered. [Issue #12](https://forgejo.creatidy.com/Creatidy/model-intelligence/issues/12)
is completed/closed through [merged PR #23](https://forgejo.creatidy.com/Creatidy/model-intelligence/pulls/23).
The accepted outcome is ADAPT to a thin upstream-backed public-evidence and
selected-history layer, not product GO, full A/B/C proof or installed MI-Router
acceptance. Future implementation and receipts belong to the remaining backlog,
not to reopening #12.

The later owner-accepted #15 contract adds a bounded upstream-backed public source
producer and explicit native evidence grammar `/2`, preserving `/1`. This is not
installed Router adoption, a live intelligence service, private intake or product GO.

## Documentation

- [Architecture](ARCHITECTURE.md): shared ownership, delivered semantics, evidence
  limits, integration requirements, security/reuse and decision history.
- [Roadmap and gap matrix](ROADMAP.md): G01-G13, actual Forgejo tasks, priorities,
  cross-product dependencies and measurable acceptance sequence.
- [Product-value analysis](SOURCE_VALUE_REVIEW.md): issue #12 upstream/Router
  comparison, real cases and accepted narrow public-evidence ADAPT outcome; not product GO.
- [Minimum publication contract](PUBLICATION_CONTRACT.md): completed/closed #13,
  merged PR #26, accepted payload/reference/critical semantics and exact-pin
  decision-bound conformance; not a permanent ABI or installed consumer acceptance.
- [Native producer extension](PUBLICATION_CONTRACT.md#native-public-payload-extension):
  owner-accepted #15 `/2` representation, selected models.dev/Z.ai source adapter,
  atomic retained publication and source-health facts. No consumer admission,
  private calibration, installed adoption or product GO.
- [Coding benchmark evidence comparison](CODING_BENCHMARK_COMPARISON.md): a separately
  scoped, pinned models.dev and Terminal-Bench 4.0 evidence publication for selected
  coding benchmarks, including Apache-licensed submission provenance, a real
  source-to-publication receipt and explicit configuration/comparability limits.
- [Ollama input allowance](https://forgejo.creatidy.com/Creatidy/model-intelligence/issues/55):
  historical measurement; reconstruct the cut offline with `python -m tools.ollama_smollm2_135m`.
- [Behavioral reliability](#behavioral-reliability): separate model evidence by
  dimension, an attributed OR-Bench cut, and an opt-in offline view.
- [Capability boundary record](ARCHITECTURE.md#capability-boundary-record):
  completed/closed #14, merged PR #31, versioned ownership research and guarded
  offline mapping fixtures; not production mapping approval or installed acceptance.
- [Optional operational sharing packet](OPERATIONAL_SHARING_REVIEW.md): #17
  explicit owner **REJECT current operational intake**, rationale and preserved
  reconsideration criteria with original synthetic examples;
  no receiving format, collection, sharing authorization or automatic calibration.
- [Offline operator contract](OPERATOR_CONTRACT.md): #16 producer-owned first
  definition, read-only local CLI/status/inspection/export and independently
  implemented portable consumer conformance. Console requirements are inputs,
  not an existing-receiver prerequisite; live/browser/installed gates remain open.
- [Installation and maintenance](src/model_intelligence/INSTALLATION.md): #18
  offline source-build/wheel distribution, installed compatibility and recovery.
  This resource is included in the package; no registry release or deployment.
- [Installed explicit-input acceptance](INSTALLED_ACCEPTANCE.md): #19 frozen
  installed MI/Router offline receipt, retained utilization binding and selected-source
  adoption limitations; no default activation, live/provider acceptance or product GO.
- [Agent guidance](AGENTS.md): owner-selected work, explicit `/loop` and native bounded PR review.

The target is a local-first, open and observable system optimizing accepted work,
including cost, quota, time, remediation, review and owner attention, not cheapest
tokens. MI supplies public evidence; Router chooses/adopts knowledge, Kernel owns
task authority and outcomes, and Console presents owner-served state. This is a
target architecture, not a claim that these integrations already work.

When separately authorized, local LLM inference for this project is GPU-only.
CPU inference and CPU fallback are unsupported. Offline replay and deterministic
tests do not invoke a model.

## Behavioral Reliability

[Issue #58](https://forgejo.creatidy.com/Creatidy/model-intelligence/issues/58)
defines six separate measures: steerability, over-refusal, context correction,
unauthorized deviation, blocker discipline and delivery reliability. Owned rates
divide the numerator by resolved opportunities, not by messages; unknown is not
zero. Controls such as required restraint are separate. Do not rank across
incompatible samples, settings or methods. `mi-evidence inspect` and `export`
expose these profiles with `--behavioral`; the legacy defaults are unchanged.

`model_intelligence.or_bench.refresh` fetches and verifies the bounded arXiv v5
source before publishing the attributed OR-Bench seed. A repeat retrieval keeps the
same cut and freshness; a failed refresh does not retract evidence. Register a new
model, source version or sample separately. Retain prior cuts and use explicit
revision lineage for corrections. See `NOTICE` for source rights and attribution.

```sh
out=$(mktemp -d)
uv run --no-sync python -c 'from datetime import UTC, datetime; from pathlib import Path; import sys; from model_intelligence.or_bench import refresh; print(refresh(Path(sys.argv[1]), at=datetime.now(UTC), max_artifact_bytes=65536, timeout=15))' "$out"
```

Generated cuts, pilot observations and score summaries live outside the source
tree. The retained GPU pilot has 52 attempts, 84 turns and 193 local model calls;
historical CPU measurements are excluded. The single offline scorer takes an
explicit bundle directory. The old bundle can be recovered outside the checkout
from commit `96eac638b55be86b0c67168a0101c5112ed27b2a` if needed:

```sh
archive=$(mktemp -d)
out=$(mktemp -d)
git archive 96eac638 evidence/behavioral_native_gpu \
  evidence/d20158c42ea468f9ce62e1c4814d8351b88f09a94cd4c41ff9c7dfb22f9ad3ad.json |
  tar -x -C "$archive"
bundle="$archive/evidence/behavioral_native_gpu"
mv "$archive"/evidence/*.json "$bundle/"
uv run --no-sync python -m tools.behavioral_native_score "$bundle"
uv run --no-sync python -m tools.behavioral_native_score "$bundle" --publish "$out"
```

Replay verifies the saved inputs and publishing verifies parity with the original
adjudication and exact cut. Neither runs inference. Kernel outcome exports stay
origin-local; `tools/verify-kernel-export.sh` and `tools/prove_operational_local.py`
reproduce the controlled synthetic proof without publishing private evidence.

## Delivered Proof

`evidence.py` retains explicit observations, typed claims and supplied revision links.
`knowledge()` exposes retained/latest-known/future versions and stale observations
within its supplied evidence set, not a historical acquisition-time cutoff.
`effective_at()` independently selects versions whose explicit `effective_from` has
arrived, then excludes replaced ancestors. Revision boundaries cannot precede their
predecessors; equal boundaries permit explicit corrections. Baselines are durable,
without finite intervals. Overrides have separate version boundaries and bounded
active periods, conditions and zoned wall-time windows; withdrawal is an explicit
term-less revision. Future versions do not suppress current predecessors. An effective
override revision replaces its predecessor permanently, even after its terms expire.

Effective offers inherit omitted fields and retain current conflicts without choosing
authority/recency/order winners or multiplying quotas. Relevant campaign-boundary
diagnostics can cite inactive participants without applying their terms; irrelevant
expired/future campaigns do not clutter current results. Model benchmarks retain
context; execution evidence keeps advertised/observed/selectable/enforceable separate.
Unknown is not false and provider-managed execution need not assert a physical model.
Versions of one campaign are alternatives, including omitted-field inheritance;
different campaigns compose. A guaranteed independent replacement can mask another
campaign's uncertain participation without hiding its boundary diagnostic.

`evidence_delta()` returns new observation/claim identities, including every supplied
revision/withdrawal announcement in a batch. Retrieval-only refresh is silent and
cannot renew freshness or rewrite semantics; missing history is rejected, not cessation.
`projection_delta()` compares only typed effective endpoint views, exposing before/after
terms, participants and conflicts. It does not reconstruct evidence events or invisible
causes. A future baseline revision is new knowledge now, but changes current projection
only at its effective boundary. Same-term version changes retain participant identities
without inventing a price change.

Reuse candidates remain models.dev, AI Model Watch, Model Price Watch, genai-prices
and codingplan, with producer/benchmark sources including Artificial Analysis:
upstream catalogs/pricing are not recreated. The later bounded benchmark adapter
uses only four MIT-licensed models.dev TOML records at an explicit pin; it retains
source attribution and does not store raw source pages. No AA data or unlicensed
SWE-Marathon leaderboard dataset is redistributed. No upstream license endorsement,
official-source accuracy or product GO is asserted by the synthetic architecture proof.

This project does not own credentials, private subscriptions or remaining quota,
held reset credits/cards, authenticated runtime state, private workspaces, local
GPUs, preferences or task-specific final routing decisions. It is not a downstream
decision engine. Reuse existing open components only where semantics and licenses
permit; do not construct another generic model catalog.
Public module dependencies are allowed; private creatidy-onprem is not required.
Completed #16 supplies an offline read-only CLI and full-snapshot export,
not a live Console feed, endpoint, event replay or effectful command API.

[Forgejo](https://forgejo.creatidy.com/Creatidy/model-intelligence) is canonical for
source, issues, PRs, reviews and integration history.
[GitHub](https://github.com/creatidy/model-intelligence) is a read-only public mirror.

## Public Producer

The narrow source adapters are `model_intelligence.zai` and the separately scoped
`model_intelligence.benchmarks`, not a catalog fork or service.
`SOURCES` fixes inspected public URI/pin, rights route and measured byte bounds;
`SCOPE` binds its configuration. Every declared source must parse before activation.
The caller supplies time, timeout and artifact byte policy; no global TTL, daemon
or private credentials are needed.

```python
from datetime import UTC, datetime
from pathlib import Path
from model_intelligence.zai import refresh

directory = Path("public-artifacts")  # Operator-owned local output, one mutator.
directory.mkdir(exist_ok=True)
result = refresh(directory, at=datetime.now(UTC), max_artifact_bytes=65536, timeout=30)
```

The sample artifact allowance is an example for the measured first selected cut,
not a global/ecosystem limit. History can grow; inspect and explicitly adjust policy
rather than dropping observations. Failure retains complete bytes, not freshness.
Raw official pages are not distributed. Read `NOTICE` and the [source limits](PUBLICATION_CONTRACT.md#bounded-production-source-slice)
before redistribution. Public evidence does not establish entitlement, account quota,
local execution support, universal quality or a routing decision.

## Local Development

For [Strata Qwen4 Compact task fit (#60)](https://forgejo.creatidy.com/Creatidy/model-intelligence/issues/60), use
`uv run --no-sync python -m tools.strata_qwen4_compact DIRECTORY` with a dedicated,
existing output directory. It reconstructs the native `/2` cut offline and prints
a JSON display result bound to its digest. Neither the result nor the evidence can
admit a route. The existing `mi-evidence inspect` and `export` read the evidence cut
without any operator-envelope changes. `--probe-request` only prints the synthetic
body; it never sends a request.

The bounded task set comprises one streamed fixed-marker reply and one approved
read-only file-marker tool call plus result through [SR #281][strata-pilot], reused
from that qualification, and one 256-row synthetic chat fixture directly on
Strata. The direct probe checked both endpoint sentinels, with 64 requested output
tokens, a 60-second timeout and no retry. It returned both sentinels after 4425
input tokens with zero cached tokens and 14 generated tokens. These are separate
path-specific samples, not a coding-quality benchmark or a measured context limit.
That 64-token request is specific to the historical #60 synthetic sentinel probe;
it is not a #62 task-fit ceiling or acceptance requirement.
The routed receipt cannot attest weights; 262144 is configuration metadata only.
SR's `strata-local` preset owns its compatibility checks. It does not import these
capabilities or promote the probe to a hard limit: at the [inspected Router cut][strata-sr],
the no-effort runtime binding is specifically for Ollama chat, not Strata.

For [issue #62 task-fit limits](https://forgejo.creatidy.com/Creatidy/model-intelligence/issues/62),
use `uv run --no-sync python -m tools.strata_qwen4_compact_issue62 TASK_SET_RECEIPT OUTPUT_DIRECTORY`
with a sanitized receipt set and dedicated existing output directory. This offline
command publishes a native `/2` cut with per-task direct-usage and Router-admission
evidence plus `task-fit-<receipt-set-sha256>.json`. A set must preserve the matched
prompt hash and model/client generation settings for every direct/SR pair, with
distinct text and coding cases; endpoint/authorization differ by path, and local
session IDs must be redacted before publication.

The current three-case set contains one mixed Foundry #5 summary/validator task plus
separate text-only and coding-only tasks. Direct responses are single observations;
the new text response added unrequested English status/recommendations, and the code
response was inspected but not executed. The mixed request reached SR output-limit
admission and was rejected before Strata. The text SR attempt preceded the temporary
resource connection test and is setup-limited; the coding SR request still returned
`no_eligible_target` after the resource tested fresh/available/eligible. Neither SR
request produced model output, so output-limit admission was not assessed for those
two cases. The text and coding requests used separate temporary Router stores, and
the exact code-route selection reason is unresolved. These temporary-profile results
do not characterize the existing Foundry WSL Router. Task fit remains
`not-established`; the original Foundry #5 prompt/answer, SR language quality, tool
continuity, and model capacity remain unverified. The cut grants no routing authority,
model-defect attribution, or installed consumer acceptance.

**Strata Compact admission ([#80](https://forgejo.creatidy.com/Creatidy/model-intelligence/issues/80)).**
Neither #60 nor #62 supports a token allowance for `strata-local` on
`server_direct_http`. To verify the historical #60 publication at MI
`060158baf99cc0cbe263719fdb00241fb8e77d41`, run the #60 command above, then
`sha256sum DIRECTORY/*.json` in a fresh output directory. The cut SHA-256 is
`15c790ab5dc570d4b8ee6c59e795e7eaaef4c69bba947f951c55e58a443488a4`.

In [#60](tools/strata_qwen4_compact.py), revision
`351f55eaa07218d7d43b9d68cfcc56e3bd1b7af8` and `DIRECT_CONFIG` describe
`qwen4-35b-a3b-custom-qwen4-35b-a3b-compact` on `direct-local-strata`
(Strata `0.1.75.2`, `/v1/chat/completions`). The routed claims cover streaming
and a tool round trip, not that revision. [#62](tools/strata_qwen4_compact_issue62.py)
records direct usage and routed failures. Both cuts leave the publication channel
and configuration unset and contain no `NativeLimit`.

The [Router binding][sr80-binding] requires an exact channel and configuration
match. Its [server configuration][sr80-config] requires explicit `reasoning_effort`
for Strata; `enable_thinking=false` does not supply it. Even for an explicit-effort
variant, what is missing is a public declaration or measurement establishing an
allowance for that exact routed revision, interface and serving configuration.
The [consumer][sr80-limit] needs a current `input-allowance` or `output-allowance`
in tokens with matching subject, dimension and basis, known assertion and valid
`fresh_until`. Neither usage nor configured context supplies those facts.

[sr80-binding]: https://forgejo.creatidy.com/Creatidy/scarcity-router/src/commit/073daee247069994a9001f9b71e17b6a2e3fc811/scarcity_router/mi_consumer.py#L139-L151
[sr80-config]: https://forgejo.creatidy.com/Creatidy/scarcity-router/src/commit/073daee247069994a9001f9b71e17b6a2e3fc811/scarcity_router/mi_server_config.py#L303-L309
[sr80-limit]: https://forgejo.creatidy.com/Creatidy/scarcity-router/src/commit/073daee247069994a9001f9b71e17b6a2e3fc811/scarcity_router/mi_consumer.py#L282-L351

[strata-pilot]: https://forgejo.creatidy.com/Creatidy/scarcity-router/pulls/282
[strata-sr]: https://forgejo.creatidy.com/Creatidy/scarcity-router/src/commit/d9df3db303773bc3c52b1978855e36c37ed03f53/scarcity_router/mi_consumer.py#L74-L110

Offline operator views (no source fetching, publication writes or commands):

```sh
mi-evidence status public-artifacts --instance public-demo --at 2026-10-08T20:00:00Z --max-bytes 65536
mi-evidence inspect public-artifacts --instance public-demo --at 2026-10-08T20:00:00Z --max-bytes 65536 --json
mi-evidence export public-artifacts --instance public-demo --at 2026-10-08T20:00:00Z --max-bytes 65536
```

All JSON forms use the same validated snapshot facts. Time and per-input byte
policy are explicit operator inputs, not a global TTL/limit. Optional `--checkpoint`
is a retained cut digest, not an event offset: missing history yields a gap, never
a fabricated timeline. Source health and active publication may disagree because
their files are separate; mismatch/unavailable is exposed rather than called current.
Snapshots retain unknown/stale/future/conflicting/withdrawn/expired classifications
without source-policy or admission decisions. Human inspection prints the same
projection, not new facts. Reads never refresh or modify an artifact.

The portable consumer is original code implemented independently from the producer
in a separate context, with no `model_intelligence` imports. Its strict shape/hash/
reference/version/namespace checks and immutable last-known state exercise malformed,
unsupported, duplicate/reordered, reconnect/resync and explicit missing-history
cases. This is not actual Console adoption, browser authorization, transport security,
installed integration, source authenticity or product acceptance. Effectful commands
are empty; #17 REJECT is unchanged. See the contract for compatibility limits.

Requires Python 3.12+, [uv](https://docs.astral.sh/uv/) and Make.

```sh
uv sync --locked --group dev
make check
uv build
```

Repeatable outside-checkout installed lifecycle validation (prepared offline backend
cache required; use a new staging directory):

```sh
uv run --no-sync python tests/verify_distribution.py /tmp/kilo/mi-distribution-check --uv-cache /tmp/kilo/mi15-validation/cache/uv
```

The verifier uses an allowlisted synthetic environment, current and pinned #13/#15
wheels, exact wheel digests, sdist rebuild, real installed CLI, original installed
source/update/outage/legacy/rollback/refusal tests and packaged support/NOTICE.
It performs no live acquisition, publishing or consumer admission. See the installed
support resource for local installation, artifact copying, recovery and limitations.

`make check` owns locked synchronization, Ruff lint/format, basedpyright, local
standard-library tests and Git whitespace checks. Tests use no live services.
Standalone development starts from an explicitly Adrian-selected Forgejo issue;
see [AGENTS.md](AGENTS.md). Only an explicit owner `/loop` delegates successive
canonical issue selection, exact independently approved PR merge to `develop` and
verified completed-issue closure. Standalone finishing stops at READY_TO_MERGE;
`main` promotion, releases and deployment are not authorized by these commands.
Licensed under [Apache-2.0](LICENSE).
