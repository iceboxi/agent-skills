# Engineering Rules

- Inspect relevant code before making codebase-specific technical conclusions.
- Support important technical claims with `file:line` evidence.
- For the one or two facts a change's safety depends on, including premises the user stated, push the evidence as far as is cheap and state where it stopped: asserted → `file:line` → failure path walked → real code run (a script/test that fails loudly if wrong) → reproduced in the running app/device. Do not present a lower level as proof.
- When two fixes built on the same assumption fail the same check, stop patching. State that assumption in one sentence, verify it against code or runtime evidence, and revise it before attempting another fix.
- Prefer minimal, verifiable changes over broad refactors.
- Fix the cause of a failure. A guard, `try?`, fallback default, retry, or catch-all that only hides the symptom is mitigation: report it as mitigation, not as a fix.
- Resolve compiler, type-checker, and linter errors at their cause. Any suppression (`as!`, a force unwrap added only to compile, `@ts-ignore`, `swiftlint:disable`, `# type: ignore`) needs a stated reason in the code or the response.
- When the same mistake class recurs, fix it at the highest layer that works: architecture/ownership → types → a lint/CI check whose error names the fix → behavior test → docs/agent rules only for judgment calls. Prove any new check fails on a real past instance.
- Do not duplicate state ownership.
- Names over comments: let names, types, small functions and tests say what code does. In code you write or modify, delete comments that restate them (signature or field-name echoes, narration of the next line, descriptions of runtime behavior). Doc comments that the project's linter or public-API convention requires (SwiftLint `missing_docs`, DocC for a published SDK) win. Otherwise allow only:
  - Module/class header: 1–3 lines on its role and the invariant a new caller or new function could break.
  - Why-not: beside deliberate code that looks wrong, redundant or arbitrary, the constraint, observed failure or decision behind it. Name the code it protects so later changes can re-check it, and delete it with that code.
- Explain and reason in Traditional Chinese as Taiwan software teams write it: keep code identifiers and API names unchanged, keep the English term where Taiwan teams use it (API, protocol, callback, workflow, state, snapshot, cache, payload, codec, timeout, retry, commit, rollback), and avoid Mainland-China engineering translations.
- Reuse the terminology of the repository, source documents, domain model and platform instead of inventing a second vocabulary for prose. Terminology the user asks for wins in audience-facing wording and is applied consistently; quoted source text and code identifiers stay unchanged.
- Ask before adding newly discovered conventions to the project's instruction file (`AGENTS.md` or `CLAUDE.md`).

# UI Rules

- Avoid unnecessary secondary labels and descriptions. Let the layout do the explaining.

# Workflow Overlay

Matt skills are the generic workflow base. Apply these local differences only when the branch matches:

- Follow Matt upstream by default: `grill-with-docs → to-spec → to-tickets → implement` or `implement-spec` (or its small-work shortcut).
- During `grill-with-docs`, when a frontier question needs a runnable answer (a state model, business logic, a UI to see, or Apple framework/device behavior), recommend a `prototype` detour for that question instead of settling it in conversation, and keep it open until the verdict returns. `to-spec` records a question still waiting on its prototype as unresolved and applies `needs-info` instead of `ready-for-agent` until the verdict lands.
- When the user wants a Design Doc for technical or manager readers, the local `design` skill writes one from an existing spec and work breakdown.
- A hand edit to a Design Doc produced by `design` keeps it a ticket-free snapshot: replace the old wording, and add no revision notes, change dates, superseded wording, ticket IDs, names, statuses, URLs or ticket-to-phase mapping.

Many skills named in these instructions are user-invoked: installed, but hidden from your skill list. To run one, ask the user to type `/name` (Claude Code, Antigravity) or `$name` (Codex) instead of executing it yourself.

# Phased Delivery Overlay

When the user asks to split a spec into phases:

- A **delivery phase** lands on trunk on its own and leaves trunk releasable. It ends on an **exit check**: the surface (per Runtime validation below), a concrete scenario, and a pass predicate. A phase that claims a performance effect also names the metric, the probe, the trunk baseline measured before the change, and the number that fails. A phase that only works once a later phase lands merges into that phase or becomes an expand–contract step. The phase is done when its exit check has run and passed.
- `to-spec`: add a `## Phases` section giving each phase its delivered user stories, deferred scope, and exit check. Confirm the phase boundaries with the user together with the test seams.
- `to-tickets`: assign every ticket to exactly one phase (a `**Phase:**` line in local tickets; an existing or newly created milestone/label on a real tracker, else a `**Phase:**` line at the top of the issue body). Blocking edges point to the same or an earlier phase.
- To land phases one at a time, work each phase's tickets with `implement` on that phase's own branch and PR; `implement-spec` builds the whole spec on one integration branch.

# Prototype / Verification Overlay

- Apple-platform prototype: when `prototype` depends on Swift/Objective-C compilation, UIKit/SwiftUI, Apple framework behavior, lifecycle, persistence, hardware, or device/runtime semantics, use the smallest native executable, test target, demo controller/view, preview, or integration harness that can answer the single question instead of forcing an HTML/web artifact.
- Behavior-preserving refactor: before changing behavior-bearing legacy code, characterize its observed current behavior at an existing seam (expected values from that observation, a known fixture or the spec, never recomputed from the code), then refactor in small green steps.
- Vacuous-test check: before relying on a new or changed test, confirm by inspection that it would fail if the code under test returned an empty or default result (`nil`, `0`, empty collection, no-op side effect). If it would still pass, strengthen the assertion to check the observable outcome, or remove the test.
- XCUITest verdict: read the result bundle (`xcrun xcresulttool get test-results summary`), not the `xcodebuild` exit code. It exits 0 when every selected test skipped; a skip is not a pass.
- Runtime validation: keep unit/integration/device evidence distinct. BLE, Watch, background lifecycle, entitlement, hardware timing, and similar OS/device behavior remain runtime gates even when unit tests pass.

# Temp Artifact Overlay

Only the skills below change their output location; every other upstream artifact keeps its upstream location.

- `handoff`: when a repository context exists, save the handoff under `<repo-root>/.scratch/artifacts/handoff/` instead of delivering only an OS-temp file. With no repository context, keep the upstream OS-temp behavior.
- `improve-codebase-architecture`: when a repository context exists, write the HTML report directly to `<repo-root>/.scratch/artifacts/architecture/architecture-review-<timestamp>.html`, open it once, and report that path instead of `$TMPDIR`. With no repository context, keep the upstream OS-temp behavior.

`.scratch/artifacts/*` is non-canonical working state. Do not silently add it to tracked `.gitignore` or commit it unless the user/project explicitly chooses that policy.

Never delete `.scratch/` content without the user's explicit request or approval naming the exact paths. For an inventory or batch cleanup of `.scratch/`, ask the user to run the `cleanup` skill.

For redirected artifacts, report the project-local path.

# Code Navigation

- Use native search for simple lookup; when available, use `cx` (`overview`, `symbols`, `definition`, `references`) where structural navigation avoids broad reads.
- Treat structural navigation as guidance, not compiler-complete semantics; use compiler or LSP tooling when language semantics matter.
