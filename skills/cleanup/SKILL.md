---
name: cleanup
description: Inspect the current repository's .scratch working state and propose a dry-run cleanup plan that preserves unfinished work and durable knowledge.
disable-model-invocation: true
---

# Cleanup Working Artifacts

A manual maintenance pass over `.scratch/` that ends at a dry-run report. `$cleanup` itself approves nothing: the only side effects are the deletions, transfers and writes the user approves item by item in §6.

## 1. Scope

- Work only within the current repository's `.scratch/`, or a narrower user-given path inside it. Resolve real paths and symlinks, and stay inside that scope.
- Take the configured tracker from the project's `docs/agents/issue-tracker.md` when present; without it, the tracker is unknown (Git remotes and `.scratch/` layout do not settle it). Inspect GitHub/GitLab or local tracker state with existing tracker operations, assuming no Matt-specific internal APIs, filenames, skill names or ticket schemas.
- Read project instructions, current Spec/Map/Tickets/Design, code/tests and dependency references as needed.
- Out of scope: Wiki, branches/worktrees, OS temp, `.gitignore`, upstream skills, and edits to Specs or other working documents.

## 2. Classify by work unit

Identify related Spec, Tickets, Design, research notes, handoff and other artifacts. Files under `.scratch/` may belong to different work items: check whether sibling or other active efforts reference each item, and inspect artifacts inside each directory rather than assuming the whole directory shares one retention need.

- **Completed**: all in-scope deliverables are implemented, required verification and acceptance are evidenced, and no open requirements or active dependencies remain. Candidate: the entire related working directory, including local Spec, Map, Tickets and Design, regardless of tracker type. A closed ticket alone is insufficient.
- **In progress**: keep the latest effective Spec, Tickets, Map, Design and the inputs needed to continue, including completed ticket records of the still-active unit. Obsolete outputs can be deletion candidates.
- **Superseded**: keep the currently effective version; older drafts are candidates once significant rationale is retained elsewhere and no remaining work depends on them. Where authority is unclear, names and timestamps do not pick the effective version.
- **Unknown**: the whole unit stays out of the deletion proposal; report which evidence is missing.

Remote-backed work: read the relevant issues/PRs/MRs for status and dependencies. Local-only work: use the effective local tracker records. Tracker choice changes evidence discovery, not retention policy.

## 3. Decide what each artifact is worth

Decide value before location. For each artifact or meaningful group:

1. Name a **specific future consumer or obligation**: an open investigation, rollback or reproducibility need, crash symbolication, audit/regulatory/contractual retention, or a durable decision or constraint not already captured in code, tests, ADRs or maintained docs. "Might be useful someday" does not count.
2. Check whether **trusted sources already cover it** (Git history, tests, ADRs, issue/PR outcome summaries, Xcode archives, distribution records, established backups). Keep only the smallest missing subset.
3. Apply **proportionality**: keep it only if it materially helps a likely future task, enough to justify storage, disclosure and upkeep. Uniqueness, irreproducibility, size, a convenient destination, and earlier retention labels (`RETAINED.md`, a prepared ZIP, an approved destination) are evidence to re-check against current issues, code, tests and release state, never a reason on their own.

Then choose one disposition, at file or meaningful-subgroup granularity:

- **KEEP ACTIVE**: active or imminent work needs direct local access. Name the ticket, verification gate or consumer and a revisit condition, and keep only the files it needs.
- **PRESERVE ELSEWHERE**: passed the value check but is not needed locally; see §4.
- **DELETE CANDIDATE**: finished, obsolete, recoverable, reproducible or low-value, with no active dependency or retention duty. Non-reproducible data qualifies once the dry-run states its loss.
- **BLOCKED / UNKNOWN**: a decision, verification requirement, owner or destination is unresolved. Name the exact missing fact instead of defaulting the file to KEEP ACTIVE.

Release artifacts: an old signed IPA, per-file hash manifest, dirty-worktree patch or full build log is not worth keeping by default, even when unique. Keep it only while that exact release is still supported, investigated, needed for rollback/forensics or under a retention rule; a later release plus an adequate tracker summary often settles this. Treat dSYMs separately: keep them while crashes from a still-relevant shipped version need symbolicating, unless Xcode archives or symbol storage already hold them. A successful upload alone does not prove crash or recovery artifacts are disposable.

Durable knowledge goes to the project's canonical docs, usually `docs/adr/` or an existing convention, never `.scratch/`. This skill never deletes ADRs or other canonical documents; writing one is a maintained-document write that needs approval in §6.

## 4. Preservation proposals

Each PRESERVE ELSEWHERE proposal states:

- **Source**: exact local files, with checksum/size when useful.
- **Destination**: a specific existing Issue/PR/Release/artifact location or documentation path; no invented archive.
- **Minimum content**: the decision, evidence or recovery asset actually needed, not the whole old work directory.
- **Verification**: how to retrieve and check it, including integrity or version linkage for unique binaries and patches.
- **Local dependency**: named active work that still needs the local copy, or `none`.
- **Exit condition**: once preservation is verified and dependencies resolve, the local source becomes a DELETE CANDIDATE.

Re-run the §3 value check before proposing a transfer. When no concrete need survives, withdraw the proposal and recommend deletion instead. While information awaits promotion, local deletion stays blocked until the approved save is verified.

## 5. Finder metadata

Untracked, ignored files named exactly `.DS_Store` are not work artifacts: Finder rewrites them at will. Leave them out of hashing, classification, deletion proposals, counts and blockers; at most note how many were excluded. Every other hidden or tool file gets normal treatment.

If the user explicitly wants specific `.DS_Store` files deleted, list their exact paths for normal approval. At execution, confirm each is still an untracked, ignored, regular (non-symlink) file in scope. Content or hash changes alone need no reapproval for these files; path, type, scope, tracking or authorization changes do.

## 6. Dry-run, approval and execution

1. Check `git status`, `git check-ignore` and `git ls-files` for each candidate: ignored and untracked files may be unrecoverable.
2. Report each item's exact path, work-unit status, disposition, rationale, evidence, dependencies and tracked/ignored/untracked state, plus the §4 fields for preservation proposals. Propose a whole completed work unit only when every file in it was checked.
3. **Stop at the dry-run.** Ask for separate explicit approval of (a) each upload, issue/comment change or maintained-document write, with exact targets and content, and (b) the exact local paths to delete. Approval of one operation is not approval of another, and wildcard-expanded or newly created paths are not approved. One invocation may move through these checkpoints, never autonomously.
4. Perform an approved transfer, then verify its existence and integrity before proposing removal of the originals. Without the tooling or permission, report the exact manual step, leave the files intact, and promise no later background cleanup.
5. Before deleting, recheck paths, contents, tracker completion, active dependencies, working-tree changes and preservation blockers. If anything material changed, stop and issue a revised plan; the §5 `.DS_Store` hash rule is the only exception.
6. Delete only approved files inside scope, one path at a time rather than an unchecked recursive wipe. A tracked file with pending modifications needs that loss disclosed and approved.
7. Verify what remains and report deleted, retained, skipped and failed items. Leave the `.scratch/` root in place. With no safe candidates, report that and change nothing.
