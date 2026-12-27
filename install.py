#!/usr/bin/env python3
"""Install local workflow skills plus a pinned upstream skill set using protected symlinks."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path


@dataclass(frozen=True)
class Tool:
    """One AI tool: how to detect it and where its global entries live (under $HOME)."""

    name: str
    markers: tuple[str, ...]  # directories under $HOME that indicate the tool is set up
    commands: tuple[str, ...]  # executables on PATH that indicate the tool is installed
    skill_roots: tuple[str, ...]
    instruction_target: str | None = None


# Codex and Cursor share ~/.agents/skills; Claude Code and Antigravity use their own
# global roots. Cursor has no file-based global instructions, so it only contributes
# the shared skill root.
TOOLS = (
    Tool("codex", (".codex",), ("codex",), (".agents/skills",), ".codex/AGENTS.md"),
    Tool("claude", (".claude",), ("claude",), (".claude/skills",), ".claude/CLAUDE.md"),
    Tool("antigravity", (), ("agy",), (".gemini/config/skills",), ".gemini/GEMINI.md"),
    Tool("cursor", (".cursor",), ("cursor",), (".agents/skills",), None),
)
TOOL_NAMES = tuple(tool.name for tool in TOOLS)


def _unique(items):
    return tuple(dict.fromkeys(items))


# Union of every known tool; used when no tool selection is given (all tools).
TARGET_ROOTS = _unique(root for tool in TOOLS for root in tool.skill_roots)
INSTRUCTION_TARGETS = tuple(tool.instruction_target for tool in TOOLS if tool.instruction_target)

# Retired roots: repository-owned symlinks here are always cleaned up, even when the
# skill name still exists. Unrelated entries remain untouched.
RETIRED_ROOTS = (".codex/skills", ".cursor/skills", ".gemini/antigravity-cli/skills")
MANAGED_ROOTS = (*TARGET_ROOTS, *RETIRED_ROOTS)
MANIFEST_NAME = "skills-manifest.json"


def detect_tools(home: Path, which=shutil.which) -> list[Tool]:
    """Return tools that look installed for this home directory.

    A tool counts as present if one of its marker directories exists under ``home`` or,
    when ``home`` is the real home directory, one of its commands is on PATH.
    """
    check_path = home == Path.home().resolve()
    found = []
    for tool in TOOLS:
        has_marker = any((home / marker).is_dir() for marker in tool.markers)
        has_command = check_path and any(which(command) for command in tool.commands)
        if has_marker or has_command:
            found.append(tool)
    return found


def select_tools(spec: str, home: Path, which=shutil.which) -> list[Tool]:
    """Resolve --tools: ``auto`` (detect), ``all``, or a comma-separated list of names."""
    spec = spec.strip().lower()
    if spec == "auto":
        return detect_tools(home, which)
    if spec == "all":
        return list(TOOLS)
    names = [name.strip() for name in spec.split(",") if name.strip()]
    unknown = [name for name in names if name not in TOOL_NAMES]
    if not names or unknown:
        raise InstallError(
            f"Unknown --tools value: {spec!r}. Use auto, all, or any of: {', '.join(TOOL_NAMES)}"
        )
    return [tool for tool in TOOLS if tool.name in names]


def tool_targets(tools: list[Tool] | None) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """Skill roots and instruction targets for the selected tools (None means all)."""
    selected = TOOLS if tools is None else tools
    roots = _unique(root for tool in selected for root in tool.skill_roots)
    instructions = _unique(tool.instruction_target for tool in selected if tool.instruction_target)
    return roots, instructions


class InstallError(Exception):
    pass


@dataclass(frozen=True)
class Action:
    source: Path
    destination: Path
    kind: str
    expected_bytes: bytes | None = None
    previous_link: Path | None = None


def tree_signature(root: Path) -> dict[str, tuple[str, str]]:
    """Compare every file and directory; never adopt nested symlinks."""
    if not root.is_dir():
        raise InstallError(f"Not a skill directory: {root}")
    signature = {}
    for entry in sorted(root.rglob("*")):
        name = entry.relative_to(root).as_posix()
        if entry.is_symlink():
            raise InstallError(f"Nested symlinks are not supported: {entry}")
        if entry.name == ".DS_Store" and entry.is_file():
            continue
        if entry.is_dir():
            signature[name] = ("directory", "")
        elif entry.is_file():
            signature[name] = ("file", hashlib.sha256(entry.read_bytes()).hexdigest())
        else:
            raise InstallError(f"Unsupported entry: {entry}")
    return signature


_INLINE_CODE_OR_LINK = re.compile(r"(`+)(?!`)(?:(?!\1)[^\n])+\1(?!`)|\[[^\]]*\]\(([^\s)]+)\)")


def _markdown_links(text: str) -> list[str]:
    visible_lines = []
    fence_char = ""
    fence_len = 0
    for line in text.splitlines():
        if fence_char:
            if re.match(rf"^[ \t]*{re.escape(fence_char)}{{{fence_len},}}[ \t]*$", line):
                fence_char = ""
                fence_len = 0
            continue
        fence_open = re.match(r"^[ \t]*(`{3,}|~{3,})(.*)$", line)
        if fence_open and (fence_open.group(1)[0] != "`" or "`" not in fence_open.group(2)):
            fence_char = fence_open.group(1)[0]
            fence_len = len(fence_open.group(1))
            continue
        visible_lines.append(line)
    # Match inline code per line so a lone unclosed backtick cannot swallow later links.
    return [href for _, href in _INLINE_CODE_OR_LINK.findall("\n".join(visible_lines)) if href]


def _validate_skill(
    skill: Path,
    reference_root: Path,
    require_metadata: bool,
    validate_references: bool = True,
) -> Path:
    if skill.is_symlink() or not skill.is_dir():
        raise InstallError(f"Invalid skill directory: {skill}")
    if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", skill.name):
        raise InstallError(f"Invalid skill directory name: {skill}")
    tree_signature(skill)

    entry = skill / "SKILL.md"
    if not entry.is_file():
        raise InstallError(f"Missing SKILL.md: {skill}")
    text = entry.read_text(encoding="utf-8")
    frontmatter = re.match(r"\A---\r?\n(.*?)\r?\n---(?:\r?\n|\Z)", text, re.S)
    if not frontmatter:
        raise InstallError(f"Missing frontmatter: {entry}")
    fields = frontmatter.group(1)
    if not re.search(rf"^name:\s*{re.escape(skill.name)}\s*$", fields, re.M):
        raise InstallError(f"Skill name must match directory: {entry}")
    if not re.search(r"^description:\s*\S.+$", fields, re.M):
        raise InstallError(f"Missing description: {entry}")

    if require_metadata:
        metadata = skill / "agents/openai.yaml"
        if not metadata.is_file():
            raise InstallError(f"Missing OpenAI skill metadata: {metadata}")
        metadata_text = metadata.read_text(encoding="utf-8")
        required_metadata = (
            (r"^\s*display_name:\s*.+$", "display_name"),
            (r"^\s*short_description:\s*.+$", "short_description"),
            (r"^\s*default_prompt:\s*.+$", "default_prompt"),
            (r"^\s*allow_implicit_invocation:\s*(?:true|false)\s*$", "allow_implicit_invocation"),
        )
        for pattern, field in required_metadata:
            if not re.search(pattern, metadata_text, re.M):
                raise InstallError(f"Missing or invalid {field} in {metadata}")
        # Manual-only must hold in every tool: Codex reads allow_implicit_invocation,
        # Claude Code reads disable-model-invocation. Keep the two in agreement.
        manual_codex = bool(re.search(r"^\s*allow_implicit_invocation:\s*false\s*$", metadata_text, re.M))
        manual_claude = bool(re.search(r"^disable-model-invocation:\s*true\s*$", fields, re.M))
        if manual_codex != manual_claude:
            raise InstallError(
                f"Invocation policy mismatch in {skill.name}: agents/openai.yaml "
                f"allow_implicit_invocation:false and SKILL.md disable-model-invocation:true "
                f"must be set together"
            )

    if validate_references:
        root = reference_root.resolve()
        for document in sorted(skill.rglob("*.md")):
            for href in _markdown_links(document.read_text(encoding="utf-8")):
                if href.startswith("#") or re.match(r"[a-zA-Z][a-zA-Z0-9+.-]*:", href):
                    continue
                target = (document.parent / href.split("#", 1)[0]).resolve()
                if not target.is_relative_to(root) or not target.is_file():
                    raise InstallError(f"Broken or external local reference in {document}: {href}")
    return skill


def _checkout_entry_names(root: Path) -> set[str]:
    command = ["git", "-C", str(root), "ls-files", "--cached", "--others", "--exclude-standard", "-z"]
    try:
        listing = subprocess.run(command, check=True, capture_output=True).stdout
    except OSError as error:
        raise InstallError(f"git is required to list local skills: {error}") from error
    except subprocess.CalledProcessError as error:
        detail = error.stderr.decode(errors="replace").strip()
        raise InstallError(f"Local skills must be in a git checkout: {root}\n{detail}") from error
    return {path.split("/", 1)[0] for path in listing.decode().split("\0") if path}


def validate_skills(skills_root: Path) -> list[Path]:
    """Validate locally-owned skills. Kept as a public helper for tests and tooling."""
    if not skills_root.is_dir():
        raise InstallError(f"Missing skills directory: {skills_root}")
    # Pulling a skill's deletion leaves its directory behind while it still holds ignored files
    # such as .DS_Store, so a directory counts only when git keeps something in it.
    checkout_names = _checkout_entry_names(skills_root)
    skills = sorted(
        path for path in skills_root.iterdir()
        if (path.is_dir() or path.is_symlink()) and path.name in checkout_names
    )
    if not skills:
        raise InstallError("No local skills found.")
    return [_validate_skill(skill, skills_root, require_metadata=True) for skill in skills]


def load_upstream_skills(repository_root: Path) -> tuple[list[Path], Path]:
    manifest_path = repository_root / MANIFEST_NAME
    if not manifest_path.is_file():
        raise InstallError(f"Missing skill manifest: {manifest_path}")
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        upstream = manifest["upstream"]
        upstream_root = repository_root / upstream["path"]
        relative_skills = upstream["skills"]
    except (KeyError, TypeError, json.JSONDecodeError) as error:
        raise InstallError(f"Invalid skill manifest: {manifest_path}") from error

    if not isinstance(relative_skills, list) or not relative_skills:
        raise InstallError(f"No upstream skills selected in {manifest_path}")
    if not upstream_root.is_dir():
        raise InstallError(
            f"Pinned upstream checkout is not initialized: {upstream_root}\n"
            "Run: git submodule update --init --recursive"
        )

    selected = []
    seen = set()
    for relative in relative_skills:
        if not isinstance(relative, str) or not relative:
            raise InstallError(f"Invalid upstream skill path in {manifest_path}: {relative!r}")
        skill = (upstream_root / relative).resolve()
        if not skill.is_relative_to(upstream_root.resolve()):
            raise InstallError(f"Upstream skill escapes checkout: {relative}")
        validated = _validate_skill(
            skill,
            upstream_root,
            require_metadata=False,
            validate_references=False,
        )
        if validated.name in seen:
            raise InstallError(f"Duplicate upstream skill name: {validated.name}")
        seen.add(validated.name)
        selected.append(validated)
    return sorted(selected, key=lambda path: path.name), upstream_root


def load_install_skills(repository_root: Path) -> tuple[list[Path], list[Path]]:
    local_root = repository_root / "skills"
    local = validate_skills(local_root)
    upstream, upstream_root = load_upstream_skills(repository_root)

    by_name = {}
    for skill in [*local, *upstream]:
        previous = by_name.get(skill.name)
        if previous is not None:
            raise InstallError(
                f"Skill name collision: {skill.name}\n"
                f"Local/upstream composition must choose exactly one source.\n"
                f"{previous}\n{skill}"
            )
        by_name[skill.name] = skill

    return [by_name[name] for name in sorted(by_name)], [local_root, upstream_root]


def _resolved_link_target(destination: Path) -> Path | None:
    if not destination.is_symlink():
        return None
    raw = destination.readlink()
    target = raw if raw.is_absolute() else destination.parent / raw
    try:
        return target.resolve(strict=False)
    except (OSError, RuntimeError):
        # A symlink loop or other unresolvable link is not managed by us.
        # Leave it intact so preflight can report a conflict.
        return None


def _is_managed_skill_link(destination: Path, managed_roots: list[Path]) -> bool:
    target = _resolved_link_target(destination)
    if target is None:
        return False
    for root in managed_roots:
        resolved_root = root.resolve(strict=False)
        if target == resolved_root or target.is_relative_to(resolved_root):
            return True
    return False


def plan_action(
    source: Path,
    destination: Path,
    adopt_identical: bool,
    adopt_instructions: bool = False,
    managed_skill_roots: list[Path] | None = None,
) -> Action:
    for parent in destination.parents:
        if (parent.exists() or parent.is_symlink()) and not parent.is_dir():
            raise InstallError(f"Parent path is not a directory: {parent}")

    if destination.is_symlink():
        try:
            if destination.resolve() == source:
                return Action(source, destination, "unchanged")
        except (OSError, RuntimeError):
            pass

        if managed_skill_roots and _is_managed_skill_link(destination, managed_skill_roots):
            return Action(
                source,
                destination,
                "retarget",
                previous_link=destination.readlink(),
            )

    if not destination.exists() and not destination.is_symlink():
        return Action(source, destination, "create")

    if source.is_dir() and adopt_identical and destination.is_dir():
        if tree_signature(destination) == tree_signature(source):
            return Action(source, destination, "adopt")
    elif source.is_file() and destination.is_file():
        existing = destination.read_bytes()
        common = source.read_bytes()
        if adopt_identical and existing == common:
            return Action(source, destination, "adopt", existing)
        if adopt_instructions:
            old_text = existing.decode("utf-8").strip()
            common_text = common.decode("utf-8").strip()
            if old_text and f"\n{old_text}\n" in f"\n{common_text}\n":
                return Action(source, destination, "adopt", existing)

    raise InstallError(
        f"Existing entry blocks installation: {destination}\n"
        "--adopt-identical accepts only complete content matches.\n"
        "--adopt-instructions accepts only global instruction files whose entire "
        "non-empty text is already contained in instructions/common.md."
    )


def plan_install_sources(
    skills: list[Path],
    home: Path,
    adopt_identical: bool,
    adopt_instructions: bool = False,
    managed_skill_roots: list[Path] | None = None,
    tools: list[Tool] | None = None,
    *,
    repository_root: Path,
) -> list[Action]:
    common = repository_root / "instructions/common.md"
    if common.is_symlink() or not common.is_file() or not common.read_text(encoding="utf-8").strip():
        raise InstallError(f"Missing, empty, or symlinked common instructions: {common}")

    target_roots, instruction_targets = tool_targets(tools)
    actions = []
    for target_root in target_roots:
        for skill in skills:
            destination = home / target_root / skill.name
            actions.append(
                plan_action(
                    skill,
                    destination,
                    adopt_identical,
                    managed_skill_roots=managed_skill_roots,
                )
            )
    for target in instruction_targets:
        actions.append(plan_action(common, home / target, adopt_identical, adopt_instructions))
    return actions


def verify_install(actions: list[Action]) -> None:
    """Every managed entry must be a live symlink to its selected source."""
    for action in actions:
        destination = action.destination
        if not destination.is_symlink():
            raise InstallError(f"Installed entry is not a symlink: {destination}")
        try:
            target = destination.resolve(strict=True)
        except (OSError, RuntimeError) as error:
            raise InstallError(f"Installed symlink cannot be resolved: {destination}") from error
        if target != action.source:
            raise InstallError(
                f"Installed symlink points to the wrong source: {destination}\n"
                f"Expected: {action.source}\nActual: {target}"
            )


def apply_install(actions: list[Action], home: Path, stale_links: list[Path] | None = None) -> Path | None:
    backup_root = None
    if any(action.kind == "adopt" for action in actions):
        backup_parent = home / ".local/share/agent-skills/backups"
        backup_parent.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ-")
        backup_root = Path(tempfile.mkdtemp(prefix=stamp, dir=backup_parent))

    changes: list[tuple[Path, Path | None, Path | None]] = []
    removed_links: list[tuple[Path, Path]] = []
    # Capture links before any write. Never remove a link if it changes during migration.
    stale_targets = {}
    for path in stale_links or []:
        if not path.is_symlink():
            raise InstallError(f"Stale link changed before migration: {path}")
        stale_targets[path] = path.readlink()
    try:
        for action in actions:
            if action.kind == "unchanged":
                continue

            destination = action.destination
            destination.parent.mkdir(parents=True, exist_ok=True)
            backup = None
            previous_link = action.previous_link

            if action.kind == "adopt":
                if action.expected_bytes is not None and destination.read_bytes() != action.expected_bytes:
                    raise InstallError(f"Instruction file changed after preflight: {destination}")
                backup = backup_root / destination.relative_to(home)
                backup.parent.mkdir(parents=True, exist_ok=True)
                destination.rename(backup)
            elif action.kind == "retarget":
                destination.unlink()

            changes.append((destination, backup, previous_link))
            destination.symlink_to(action.source, target_is_directory=action.source.is_dir())

        verify_install(actions)
        for path, target in stale_targets.items():
            if not path.is_symlink() or path.readlink() != target:
                raise InstallError(f"Stale link changed during migration: {path}")
            path.unlink()
            removed_links.append((path, target))
        # Again after stale removal: a stale path can alias a planned link, and the wrapper
        # no longer re-verifies after install.
        verify_install(actions)
    except BaseException as error:
        rollback_errors = []
        for path, target in reversed(removed_links):
            try:
                path.symlink_to(target, target_is_directory=True)
            except OSError as rollback_error:
                rollback_errors.append(str(rollback_error))
        for destination, backup, previous_link in reversed(changes):
            try:
                if destination.exists() or destination.is_symlink():
                    destination.unlink()
                if backup is not None:
                    backup.rename(destination)
                elif previous_link is not None:
                    destination.symlink_to(previous_link, target_is_directory=True)
            except OSError as rollback_error:
                rollback_errors.append(str(rollback_error))
        if rollback_errors:
            raise InstallError(
                f"Installation failed: {error}\n"
                f"Recovery errors: {rollback_errors}\nBackups: {backup_root}"
            ) from error
        raise
    return backup_root


def find_stale_managed_skill_links(
    home: Path,
    managed_roots: Path | list[Path],
    current_skill_names: set[str],
) -> list[Path]:
    """Find obsolete skill symlinks owned by this repository."""
    roots = [managed_roots] if isinstance(managed_roots, Path) else managed_roots
    resolved_roots = [root.resolve(strict=False) for root in roots]
    stale = []

    for target_root in MANAGED_ROOTS:
        installed_root = home / target_root
        if not installed_root.is_dir():
            continue
        # A retired root symlinked to a live root (e.g. ~/.codex/skills -> ~/.agents/skills)
        # would make every live link look stale; the alias is the user's, so skip it.
        if target_root in RETIRED_ROOTS and installed_root.is_symlink():
            continue
        for destination in installed_root.iterdir():
            if not destination.is_symlink():
                continue
            if target_root not in RETIRED_ROOTS and destination.name in current_skill_names:
                continue
            target = _resolved_link_target(destination)
            if target is None:
                continue
            if any(target == root or target.is_relative_to(root) for root in resolved_roots):
                stale.append(destination)
    return sorted(stale)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--home", type=Path, default=Path.home(), help="Install for this home directory.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="Validate and show the plan without writing.")
    mode.add_argument(
        "--verify",
        action="store_true",
        help="Check installed symlinks against the local+upstream manifest; do not write.",
    )
    parser.add_argument(
        "--adopt-identical",
        action="store_true",
        help="Back up and replace existing entries only when all contents are identical.",
    )
    parser.add_argument(
        "--adopt-instructions",
        action="store_true",
        help="Back up and adopt global instruction files only when their entire non-empty "
             "text is already contained in instructions/common.md.",
    )
    parser.add_argument(
        "--tools",
        default="auto",
        help="Which tools to install for: auto (detect, default), all, or a comma-separated "
             f"list of {', '.join(TOOL_NAMES)}.",
    )
    args = parser.parse_args()

    if args.verify and (args.adopt_identical or args.adopt_instructions):
        parser.error("--verify cannot be combined with adoption options.")

    home = args.home.expanduser().resolve()
    repository_root = Path(__file__).resolve().parent

    try:
        skills, managed_roots = load_install_skills(repository_root)
        tools = select_tools(args.tools, home)
        skipped = [name for name in TOOL_NAMES if name not in {tool.name for tool in tools}]
        print("Tools:    " + (", ".join(tool.name for tool in tools) or "(none detected)"))
        if skipped:
            print("Skipped:  " + ", ".join(skipped) + "  (not detected; use --tools all to force)")
        actions = plan_install_sources(
            skills,
            home,
            args.adopt_identical,
            args.adopt_instructions,
            managed_skill_roots=managed_roots,
            tools=tools,
            repository_root=repository_root,
        )
        current_skill_names = {skill.name for skill in skills}
        stale_links = find_stale_managed_skill_links(home, managed_roots, current_skill_names)

        if args.verify:
            verify_install(actions)
            if stale_links:
                raise InstallError(
                    "Stale managed skill symlinks remain: " + ", ".join(map(str, stale_links))
                )
            print(f"Verified {len(actions)} symlinks; upstream manifest is consistent.")
            return 0

        for action in actions:
            print(f"{action.kind:9} {action.destination} -> {action.source}")
        for destination in stale_links:
            print(f"{'remove':9} {destination}")

        if args.dry_run:
            print("Dry run complete; no symlink changes made.")
            return 0

        backup_root = apply_install(actions, home, stale_links)

        if backup_root is not None:
            print(f"Previous entries backed up to: {backup_root}")
        print(f"Verified {len(actions)} symlinks (local + pinned upstream skills + global instructions).")
        return 0
    except (InstallError, OSError, ValueError, subprocess.SubprocessError) as error:
        print(f"Installation stopped: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
