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
Before EVERY whole-PR review dispatch reserve/persist the next review ordinal, frozen SHAs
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
   frozen SHAs and valid field types/verdict under the reviewer contract.
   Recheck local HEAD/clean status; a changed or dirty checkout invalidates review.
4. Re-fetch PR metadata and canonical develop. APPROVE with empty findings,
   matching current HEAD/base SHAs, clean checkout, successful required validation
   and still open/unmerged develop target yields READY_TO_MERGE / APPROVE. Never merge.
   Changed HEAD/base invalidates approval. For absent, invalid or superseded
   results, diagnose the failure under rule 50: change a relevant condition or
   strategy before the next counted whole-PR review. Re-freeze current authorized objects; unexplained
   concurrent changes must not be raced or overwritten. Preserve all ordinals.

   **Response gate.** Only a valid, still-current `REQUEST_CHANGES` or `COMMENT`
   enters this gate. Return an exact `APPROVE` without consulting an architect.
   Absent, invalid or superseded reviews take the recovery path above. If an
   invocation resumes with a pending response to a current review, finish this
   gate for that review before requesting another whole-PR review.
   A valid current `COMMENT` reporting an infrastructure limitation still enters
   the gate; handle the infrastructure issue under step 8 after assessment.

   Build a concern list from the original JSON without changing it: use `F1`,
   `F2`, etc. for findings in array order. For both `REQUEST_CHANGES` and
   `COMMENT`, enumerate each distinct material concern within each limitation in
   text order: for example `L1.1` and `L1.2` are two concerns in the first
   limitation. If `REQUEST_CHANGES` has a local blocker and a separate owner
   decision in its first limitation, include both `F1` and `L1.1`. Do not assign
   IDs to merely advisory or informational notes. Include the relevant original
   text for each ID. Materiality here is a reason to assess a concern,
   not a decision that it is a supported blocker. Retain the list with the
   review record and check it against the original on reentry.

   Obtain advice with a foreground `task`, `subagent_type: review-architect`,
   unless that review already has complete advice. Send the unchanged review,
   ordinal, concern list, reviewer mandate, issue criteria, PR identity and
   HEAD/base/merge-base, and relevant candidate diff and contract pointers.
   Before dispatch, record the canonical issue ID and the exact acceptance
   evidence supplied (issue title/body and any binding decision comments with
   their IDs and contents) with the concern list in the excluded ledger. This
   record binds advice to its inputs; it is not acceptance authority.
   Keep the checkout frozen while the task is active. Do not steer its answer.

   To use either a fresh or a saved answer, first inspect local branch, HEAD
   and worktree status; all three must match the clean PR checkout frozen in
   step 2. Independently refresh Forgejo PR and canonical develop evidence and
   confirm the same open, unmerged PR, branches and commit range. Fetch the
   linked issue and binding decisions afresh from Forgejo and compare with the
   acceptance evidence recorded at dispatch. Missing evidence is unverified,
   not a match; never reconstruct it from the current issue alone. Do not use
   stale advice or silently proceed on changed acceptance. The agent's echoed
   commit IDs cannot establish currentness. On drift, discard the advice for action and resolve currentness
   before proceeding. Reject duplicate JSON keys before interpreting the answer.
   Check the answer against the role's output contract and
   the original review's identity. Require one decision for every concern ID,
   without missing, duplicate or unlisted IDs. A multi-concern limitation is
   complete only when each of its IDs is answered; a blocked or partial answer
   cannot authorize a response even when it parses.

   Store the answer and any recovery attempts next to that review in the
   existing excluded ledger. For unavailable, malformed or incomplete advice,
   use the class-A bounds in rule 50 on the same review (for example diagnose
   native role discovery after a permitted workspace reload). Stop `BLOCKED`
   if no authorized route remains. Do not replace advice with self-assessment
   or request a new whole-PR review to skip the gate. This is not a review slot.

   Check the advice against source evidence; the primary owns the response.
   Apply these routes, also when FINISH is called by `/loop`:

   - `IN_SCOPE_FIX`: apply step 5 only for a verified defect in accepted scope.
   - `NO_MATERIAL_FINDING`: explain the rejection; do not patch that concern.
   - `NEEDS_EVIDENCE`: pursue the concrete authorized check before deciding;
     do not patch on an unresolved hypothesis. Follow step 8 for uncertainty.
   - `OWNER_DECISION_NEEDED`: use rule 50's class-B gate for a genuine owner
     commitment; present options and consequences, not a unilateral scope change.

   Resolve any material evidence gaps and ownership decisions before editing
   for other concerns in the same review. None of these routes substitutes for a
   verdict or grants approval or new authority. Standalone `/review-pr` does not
   use this gate.
5. REQUEST_CHANGES (or a verified defect from COMMENT): independently check each
   finding against the reviewer contract's blocking threshold, accepted scope and
   authority. Record a brief evidence-based reason for disputing a finding;
   do not patch advisory, speculative or out-of-scope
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
8. COMMENT: after architecture assessment, distinguish delivered defects, review
   infrastructure failure and evidence-based disagreement/uncertainty. Repair
   class-A execution or use another available authorized independent native path automatically within rule 50's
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
