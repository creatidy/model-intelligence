# Repository Guidance

Model Intelligence is a public/shared AI ecosystem evidence project with an
integrated synthetic A/B/C architecture proof, not a live intelligence service.
Read README.md, ARCHITECTURE.md (ownership/decision authority), ROADMAP.md
(evidence and registered gaps), and the following rules before work; do not rely on
automatic discovery of nested rule files:

- `.kilo/rules/10-task-system.md`: owner selection, branch and delivery gates.
- `.kilo/rules/20-forgejo-mcp.md`: repository authority and tool boundaries.
- `.kilo/rules/30-implementation-discipline.md`: product, reuse and scope limits.
- `.kilo/rules/40-local-search.md`: evidence and local working context.
- `.kilo/rules/validation.md`: repository-owned checks and handoff evidence.
- `.kilo/rules/50-technical-remediation.md`: blocker classification, bounded
  self-remediation, secret-safe environments and independent reviewer failover.

Commands: `/implement-issue <number|URL|unambiguous title>`,
`/finish-pr <Forgejo PR number|URL>`, `/review-pr <Forgejo PR number|URL>` and `/loop`.
A plain `Implement issue #N` follows the implementation workflow. `/finish-pr`
authorizes bounded in-scope remediation on the selected PR, not additional issues
or merging. It consumes native `task` results directly, with at most 10 whole-PR
review invocations per issue delivery, including initial/COMMENT/retries; its
excluded progress ledger preserves the count across finish/phase/session reentry.
`/review-pr` is standalone read-only review using the same
`.kilo/agents/pr-reviewer.md` agent under the conversational-independence policy
below; implementation self-review and resumed reviewers do not satisfy it.
Every changed HEAD/base requires a fresh whole-PR review. Forgejo review
publication is optional, never orchestration state. No external controller exists.

Only an explicit owner `/loop` invocation delegates autonomous selection and
approved PR merge to develop/completed-issue closure. Its primary context is the
sole orchestrator, reusing implement-issue/finish-pr and the shared reviewer contract.
Read `.kilo/command/loop.md`: refresh all canonical open issues each cycle, exclude
exact invalid/wontfix/duplicate labels case-insensitively, verify explicit gates,
then order by explicit priority, required ordering and oldest registration.
Issues, not open PRs, are planning authority. Stop the entire invocation for
STOP_AND_ASK, STOP_REVISE or BLOCKED; no eligible issues yields QUEUE_EMPTY.
This does not authorize product GO, cross-repository mutation, Scarcity Router
operation, main, releases or deployments. Standalone implementation remains
owner-selected and unmerged; standalone review remains read-only.

An explicit owner documentation/planning mandate may authorize issue registration;
it does not select those functional issues for implementation. Preserve the frozen
A/B/C value gate and historical STOP_REVISE decisions. Documentation approval is
not product GO, verified consumer integration or READY_FOR_LIVE_TASK.

Default to one normal checkout and ordinary issue branches. An explicitly authorized
isolated delivery worktree or bounded temporary review checkout is permitted under
the technical-remediation rule; it is not another controller. Only one context may
mutate each delivery checkout. Review the exact frozen Git objects/current clean PR
branch read-only; the parent must not edit or switch that candidate while review runs.
Never stash/reset unrelated changes to make branch switching possible.

`.kilo/command/*` and `.kilo/agents/*` are loaded by the Kilo workspace runtime;
availability is not dynamically guaranteed when files appear. After adding
or changing commands, a VS Code/Kilo workspace reload may be required. The current
repository checkout supplies its local commands/agents/rules. A missing native
agent/task is an engineering blocker requiring bounded authorized remediation, not
permission to substitute parent self-review or external orchestration.

## Testing Policy

This policy applies to human contributors and coding agents. Write the minimum
sufficient set of reliable, maintainable tests. Every test must protect against a
plausible defect, regression or violation of an established contract.

- Verify externally observable behavior, requirements, invariants, state
  transitions and meaningful failure modes, not incidental or private
  implementation details merely because they are accessible.
- Do not test static documentation, Markdown formatting, configuration literals,
  cron expressions, dependency behavior or framework functionality unless they
  represent an explicit and meaningful system contract.
- Do not reproduce production logic in assertions. Limit mocks to where they are
  needed; a test that primarily checks mock setup or invocation order offers weak
  evidence of system correctness.
- Choose the strongest relevant evidence at a reasonable maintenance cost. Use
  unit, integration or end-to-end testing, schema validation, static analysis or
  another existing verification mechanism as appropriate. Extend or reuse existing
  tests before adding new ones; do not add infrastructure, dependencies, fixtures or
  abstractions without a demonstrated need.
- Do not test hypothetical requirements or unsupported use cases. Requirements and
  approved contracts take precedence over incidental behavior in tests; tests do
  not establish new product requirements.
- Review necessity, independence, reliability and maintenance cost, not just
  whether tests pass. Coverage percentages and counts of tests, assertions or passes
  are not evidence of correctness by themselves. Removing redundant or low-value
  tests is a legitimate improvement; preserve distinct failure paths, known
  regressions and accepted verification gates under `.kilo/rules/validation.md`.

Before introducing a new test, answer:

1. What plausible defect would this test detect?
2. Why would that defect matter?
3. Is the defect already detected by an existing verification mechanism?
4. Is this the simplest reliable way to detect it?

If there is no satisfactory answer, do not introduce the test.

## Independent Review — Conversational Independence

An independent review MUST use a fresh, separate reviewer session without the
implementation agent's prior conversational context.

Reviewer independence means independent reasoning and conversational state. It
does NOT require an isolated filesystem, separate worktree, separate checkout,
container, sandbox, duplicated Git repository, custom permission profile, or
independent runtime infrastructure.

The reviewer may use the same repository, working directory, Git objects, tools,
and existing execution environment as the implementation agent.

The reviewer receives the minimum sufficient context: the task, scope, acceptance
criteria, exact source/PR references, and necessary source-access instructions.

Do not transmit the implementation conversation, implementation rationale, private
deliberations, or a desired review verdict.

The reviewer evaluates the actual implementation independently and reports material
findings, limitations, and a clear verdict.

Read-only reviewer behavior, exact source identification, and source stability
during review remain mandatory.

A separate execution environment may be used only when justified by a concrete
technical necessity, not merely to establish reviewer independence.

For owner-authorized autonomous development workflows, use supported native
agent/session-management facilities to create the ordinary reviewer session and
deliver its result automatically.

Do not require the owner to manually copy reviewer prompts, transfer answers, or
approve ordinary technical operations between agents.

Prefer the existing agent framework's native session functionality. Do not build a
second orchestrator, shell-based model launcher, HTTP inference wrapper, or custom
security infrastructure.

A separate model family may improve review quality but is not a prerequisite for
independence.

Existing finite review budgets, genuine owner decisions, acceptance gates, and
explicitly mandatory manual security reviews remain binding.
