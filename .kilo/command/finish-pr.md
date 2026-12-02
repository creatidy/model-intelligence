---
description: Finish an existing PR through bounded native review and in-scope remediation
---

Finish the owner-selected Forgejo PR: $ARGUMENTS

Operate in the primary implementation context. Read AGENTS.md and its rules.
This invocation authorizes only the selected PR's linked issue scope and normal
remediation commits/pushes; no additional issue, replacement PR or merge.
An explicit owner `/loop` may reuse this procedure in its sole primary context;
selection/merge/closure authority lives only in loop.md, never in `/finish-pr`.
Apply `.kilo/rules/50-technical-remediation.md` throughout: classify obstacles,
record bounded technical attempts and reserve owner attention for class-B decisions.

Delivery budget: at most 10 whole-PR review invocations per issue delivery,
INCLUDING the initial review, COMMENT, invalidated reviews and corrected retries.
Before the first review verify `.task_progress.md` is Git-locally excluded, then
append a delivery ledger keyed by issue/PR (and `/loop` invocation ID if applicable).
Before EVERY task dispatch reserve/persist the next review ordinal, frozen SHAs
and pending result. Record returned verdict, remediation commits and checks.
Reinvoking `/finish-pr`, changing phase, reviewer task, model or session MUST reuse
the same delivery counter, not initialize zero. If prior dispatch/count recovery
is ambiguous or unavailable, attempt safe recovery under rule 50, then BLOCKED.
Do not erase history or reset a stopped
delivery; STOP_REVISE still requires an explicit owner decision, not a new PR/name.

1. Fetch actual PR metadata and linked issue via `forgejo-mcp`. Require an open,
   unmerged canonical Creatidy/model-intelligence PR targeting `develop`. Verify
   canonical remote, fetch current base/head and inspect status/branches. Use ONE
   delivery checkout by default; safely switch to the existing PR branch, or create its local
   tracking branch at the fetched PR HEAD if absent. Never create a replacement
   implementation branch. Rule 50 permits authorized isolation at the same frozen
   candidate, not rewriting divergence. Never stash/reset or overwrite others'
   work. Diagnose unsuitable checkout state and attempt safe isolation first.
2. Require the current PR branch to be clean and match MCP HEAD. Freeze exact
   HEAD, base and merge base; run required `make check`, prepare its offline locked
   environment and inspect
   reviewer permissions. Review frozen objects/current clean branch in this SAME
   checkout. The parent must not edit/switch branches while the reviewer is active.
   The reviewer uses read-only Forgejo MCP for canonical repository identity and
   current PR refs/SHAs; anonymous `git ls-remote` is optional corroboration, never
   an approval prerequisite.
   Missing native task/agent requires bounded environment repair or another
   available authorized independent native path under rule 50, never self-review
   or an external service. Do not silently broaden reviewer permissions.
3. Spawn a fresh foreground native `task` with `subagent_type: pr-reviewer`,
   `background: false`, no `task_id` by default; an available authorized equivalent
   independent native path under rule 50 must preserve this result contract.
   Supply only PR URL/number, exact expected
   HEAD/base and whole-PR review instructions with the prepared checkout/environment
   and source pins/paths when needed. Neutral execution instructions are allowed;
   implementer research conclusions are not independent source verification.
   Do not supply past findings, implementation reasoning or a requested outcome.
   The agent owns the result contract/model. Parse its JSON and require the exact
   frozen SHAs and valid field types/verdict. Consume returned findings directly.
   Recheck local HEAD/clean status; a changed or dirty checkout invalidates review.
4. Re-fetch PR metadata and canonical develop. APPROVE with empty findings,
   matching current HEAD/base SHAs, clean checkout, successful required validation
   and still open/unmerged develop target yields READY_TO_MERGE / APPROVE. Never merge.
   Changed HEAD/base invalidates approval. Diagnose stale/malformed/infrastructure
   failures and apply rule 50: change a relevant condition/strategy before the next
   counted fresh whole-PR review. Re-freeze current authorized objects; unexplained
   concurrent changes must not be raced or overwritten. Preserve all ordinals.
5. REQUEST_CHANGES: independently check each finding against the reviewer contract's
   blocking threshold and accepted scope and authority. Record a brief evidence-based
   reason for disputing a finding; do not patch advisory, speculative or out-of-scope
   items. Prefer one small correction for a shared root cause, not one patch per report.
   Genuine incompatible acceptance, architecture or material scope decisions
   yield OWNER_DECISION_NEEDED with concrete alternatives. Confirm actionable
   findings from source or a focused check; do not require a separate reproduction
   when source establishes the defect. If only disputed findings remain, do not
   convert the verdict to APPROVE or repeat review unchanged to seek approval.
   Record the disagreement and stop as STOP_REVISE unless a concrete evidence gap
   can be resolved within the existing budget. Advisory notes on APPROVE never
   trigger another round. Before patching check the remaining delivery budget;
   at 10 return STOP_REVISE without patches that cannot receive a fresh review.
   Remediate confirmed in-scope blockers and add proportionate regression coverage.
   Classify each as direct incomplete remediation or genuinely new semantic/
   architectural defect; record that distinction and the reviewed HEAD/verdict.
6. Run focused validation and full `make check`; inspect status, intended diff,
   full base delta, whitespace and recent commit style. Verify configured and
   effective author/committer are Adrian Tkacz <adrian.tkacz@creatidy.com>.
   Stage only intended files, commit normally and push the SAME PR branch through
   canonical Git. Never amend, squash, force-push or rewrite published history.
   Recheck remote/MCP head and return to step 2 with a NEW reviewer task.
7. Never dispatch review 11. At the 10-review bound an exact valid APPROVE may
   yield READY_TO_MERGE; genuine decisions yield OWNER_DECISION_NEEDED and finite
   infrastructure failures BLOCKED. Remaining actionable findings yield STOP_REVISE;
   summarize recurring patterns,
   especially substantial new semantic/architectural defects in M0 proofs. Never
   reset the issue delivery's review count or patch indefinitely. The ceiling is
   not a target: stop as soon as an owner decision is clearly required.
8. COMMENT: distinguish delivered defects, review infrastructure failure and
   evidence-based disagreement/uncertainty. Repair class-A execution or use another
   available authorized independent native path automatically within rule 50's
   technical bound and the same 10-review ceiling. Resolve judgment through accepted
   criteria/evidence; OWNER_DECISION_NEEDED requires the five recorded escalation
   elements and an actual owner commitment. BLOCKED requires exhausted authorized
   paths or an external condition with no workaround.

Return one final report: issue/PR URLs, every reviewed HEAD/base/verdict,
review ordinals, remediation commits, final exact HEAD, validation/limitations and exactly one
terminal status READY_TO_MERGE, STOP_REVISE, OWNER_DECISION_NEEDED or BLOCKED.
Optional concise final issue/PR comments are reporting only; reviewer task results
are the handoff. Do not require owner relaying, Forgejo review publication,
external orchestration, release, deployment or main promotion.
When reused by `/loop`, READY_TO_MERGE is internal; map OWNER_DECISION_NEEDED to
STOP_AND_ASK and stop the entire invocation. Other blockers/bounds terminate the
loop too, never skip to another issue. Merge/completion remain loop.md's procedure.
