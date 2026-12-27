import contextlib
import io
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import install


ROOTS = (".agents/skills", ".claude/skills", ".gemini/config/skills")
LEGACY_ROOTS = (".codex/skills", ".cursor/skills", ".gemini/antigravity-cli/skills")


class InstallerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.home = self.root / "home"
        self.skills = self.root / "checkout" / "skills"
        (self.skills / "alpha/references").mkdir(parents=True)
        (self.skills / "beta").mkdir()
        subprocess.run(["git", "init", "-q", str(self.skills.parent)], check=True)
        self.upstream = self.skills.parent / "upstream/mattpocock-skills"
        upstream_skill = self.upstream / "skills/engineering/gamma"
        upstream_skill.mkdir(parents=True)
        (upstream_skill / "SKILL.md").write_text(
            "---\nname: gamma\ndescription: Upstream fixture skill.\n---\n"
        )
        (upstream_skill / "REFERENCE.md").write_text(
            "[Illustrative path](./src/example/DOES-NOT-EXIST.md)\n"
        )
        (self.skills.parent / "skills-manifest.json").write_text(json.dumps({
            "schema_version": 1,
            "upstream": {
                "name": "fixture/upstream",
                "path": "upstream/mattpocock-skills",
                "repository": "https://example.invalid/upstream.git",
                "skills": ["skills/engineering/gamma"],
            },
        }))
        for name in ("alpha", "beta"):
            agents = self.skills / name / "agents"
            agents.mkdir()
            (agents / "openai.yaml").write_text(
                'interface:\n'
                f'  display_name: "{name.title()}"\n'
                '  short_description: "Fixture skill"\n'
                '  default_prompt: "Use the fixture skill."\n'
                'policy:\n'
                '  allow_implicit_invocation: false\n'
            )
        (self.skills / "alpha/SKILL.md").write_text(
            "---\nname: alpha\ndescription: First fixture skill.\ndisable-model-invocation: true\n---\n"
            "[Guide](references/planning.md)\n[Sibling](../beta/SKILL.md)\n"
        )
        (self.skills / "alpha/references/planning.md").write_text("A supporting guide.\n")
        (self.skills / "beta/SKILL.md").write_text(
            "---\nname: beta\ndescription: Second fixture skill.\ndisable-model-invocation: true\n---\n"
            "[Sibling](../alpha/SKILL.md)\n"
        )
        self.common = self.skills.parent / "instructions/common.md"
        self.common.parent.mkdir()
        self.common.write_text(
            "# Engineering Rules\n\n- Inspect relevant code.\n\n"
            "# Code Navigation\n\n- Use native search.\n"
        )

    def actions(self, adopt=False, adopt_instructions=False):
        return install.plan_install_sources(
            install.validate_skills(self.skills),
            self.home,
            adopt,
            adopt_instructions,
            managed_skill_roots=[self.skills],
            repository_root=self.skills.parent,
        )

    def catalog_actions(self):
        skills, roots = install.load_install_skills(self.skills.parent)
        return install.plan_install_sources(
            skills,
            self.home,
            adopt_identical=False,
            managed_skill_roots=roots,
            repository_root=self.skills.parent,
        )

    def catalog_destinations(self):
        return [self.home / root / name for root in ROOTS
                for name in ("alpha", "beta", "gamma")] + self.instruction_destinations()

    def destinations(self):
        return [self.home / root / name for root in ROOTS
                for name in ("alpha", "beta")] + self.instruction_destinations()

    def instruction_destinations(self):
        return [self.home / target for target in install.INSTRUCTION_TARGETS]

    def assert_installed(self):
        for destination in self.destinations():
            self.assertTrue(destination.is_symlink())
            if destination in self.instruction_destinations():
                self.assertEqual(destination.resolve(), self.common)
                self.assertEqual(destination.read_bytes(), self.common.read_bytes())
            else:
                self.assertEqual(destination.resolve(), self.skills / destination.name)
        for root in ROOTS:
            alpha = self.home / root / "alpha"
            self.assertTrue((alpha / "references/planning.md").is_file())
            self.assertTrue((alpha / "../beta/SKILL.md").is_file())

    def test_real_checkout_installs_every_local_and_manifest_skill(self):
        root = Path(install.__file__).resolve().parent
        skills, _ = install.load_install_skills(root)
        manifest = json.loads((root / install.MANIFEST_NAME).read_text(encoding="utf-8"))
        expected = {path.parent.name for path in (root / "skills").glob("*/SKILL.md")}
        expected |= {Path(relative).name for relative in manifest["upstream"]["skills"]}
        self.assertEqual({skill.name for skill in skills}, expected)

    def test_load_install_skills_combines_local_and_upstream(self):
        skills, roots = install.load_install_skills(self.skills.parent)
        self.assertEqual([skill.name for skill in skills], ["alpha", "beta", "gamma"])
        self.assertEqual(roots, [self.skills, self.upstream])

    def test_removed_skill_directory_holding_only_ignored_files_is_not_a_skill(self):
        (self.skills.parent / ".gitignore").write_text(".DS_Store\n__pycache__/\n")
        retired = self.skills / "retired"
        (retired / "__pycache__").mkdir(parents=True)
        (retired / ".DS_Store").write_bytes(b"\0")
        (retired / "__pycache__/tool.cpython-313.pyc").write_bytes(b"\0")
        self.assertEqual([skill.name for skill in install.validate_skills(self.skills)], ["alpha", "beta"])

    def test_skill_directory_with_unignored_files_but_no_skill_md_is_rejected(self):
        (self.skills.parent / ".gitignore").write_text(".DS_Store\n")
        draft = self.skills / "draft"
        draft.mkdir()
        (draft / ".DS_Store").write_bytes(b"\0")
        (draft / "notes.md").write_text("Not a skill yet.\n")
        with self.assertRaisesRegex(install.InstallError, "Missing SKILL.md"):
            install.validate_skills(self.skills)

    def test_local_skills_outside_a_git_checkout_are_rejected(self):
        plain = self.root / "plain/skills"
        shutil.copytree(self.skills, plain)
        with patch.dict(os.environ, {"GIT_CEILING_DIRECTORIES": str(self.root)}):
            with self.assertRaisesRegex(install.InstallError, "git"):
                install.validate_skills(plain)

    def test_upstream_skill_does_not_require_local_openai_metadata(self):
        skills, _ = install.load_install_skills(self.skills.parent)
        gamma = next(skill for skill in skills if skill.name == "gamma")
        self.assertFalse((gamma / "agents/openai.yaml").exists())
        self.assertTrue((gamma / "REFERENCE.md").is_file())

    def test_missing_openai_metadata_is_rejected(self):
        (self.skills / "beta/agents/openai.yaml").unlink()
        with self.assertRaisesRegex(install.InstallError, "Missing OpenAI skill metadata"):
            self.actions()
        self.assertFalse(self.home.exists())

    def test_antigravity_cli_skills_are_installed_and_verified(self):
        actions = self.actions()
        install.apply_install(actions, self.home)
        for name in ("alpha", "beta"):
            destination = self.home / ".gemini/config/skills" / name
            self.assertTrue(destination.is_symlink())
            self.assertEqual(destination.resolve(), self.skills / name)
        install.verify_install(actions)

    def test_antigravity_global_conflict_stops_before_any_changes(self):
        existing = self.home / ".gemini/config/skills/alpha"
        existing.mkdir(parents=True)
        (existing / "keep.txt").write_text("Do not overwrite")
        with self.assertRaises(install.InstallError):
            self.actions()
        self.assertEqual((existing / "keep.txt").read_text(), "Do not overwrite")
        self.assertFalse((self.home / ".agents").exists())
        self.assertFalse((self.home / ".claude").exists())

    def test_retired_antigravity_cli_link_is_cleaned(self):
        destination = self.home / ".gemini/antigravity-cli/skills/retired"
        destination.parent.mkdir(parents=True)
        destination.symlink_to(self.skills / "retired", target_is_directory=True)
        stale = install.find_stale_managed_skill_links(
            self.home, self.skills, {"alpha", "beta"}
        )
        self.assertEqual(stale, [destination])
        install.apply_install(self.actions(), self.home, stale)
        self.assertFalse(destination.is_symlink())
        self.assert_installed()

    def test_retired_antigravity_cli_current_name_is_removed(self):
        retired = self.home / ".gemini/antigravity-cli/skills/alpha"
        retired.parent.mkdir(parents=True)
        retired.symlink_to(self.skills / "alpha", target_is_directory=True)
        stale = install.find_stale_managed_skill_links(
            self.home, self.skills, {"alpha", "beta"}
        )
        self.assertEqual(stale, [retired])
        install.apply_install(self.actions(), self.home, stale)
        self.assertFalse(retired.is_symlink())
        self.assert_installed()

    def test_retired_antigravity_cli_unmanaged_entries_are_preserved(self):
        retired = self.home / ".gemini/antigravity-cli/skills"
        retired.mkdir(parents=True)
        unrelated = retired / "unrelated"
        unrelated.mkdir()
        (unrelated / "SKILL.md").write_text("Unmanaged skill")
        external = self.root / "external-skill"
        external.mkdir()
        external_link = retired / "external"
        external_link.symlink_to(external, target_is_directory=True)
        stale = install.find_stale_managed_skill_links(
            self.home, self.skills, {"alpha", "beta"}
        )
        self.assertEqual(stale, [])
        install.apply_install(self.actions(), self.home, stale)
        self.assertTrue(unrelated.is_dir())
        self.assertEqual((unrelated / "SKILL.md").read_text(), "Unmanaged skill")
        self.assertEqual(external_link.resolve(), external)

    def test_antigravity_verify_does_not_repair_missing_link(self):
        install.apply_install(self.catalog_actions(), self.home)
        destination = self.home / ".gemini/config/skills/alpha"
        destination.unlink()
        self.assertEqual(self.run_verify_cli(), 1)
        self.assertFalse(destination.exists())

    def test_fresh_install_preserves_references(self):
        self.assertIsNone(install.apply_install(self.actions(), self.home))
        self.assert_installed()
        self.assertFalse((self.home / ".local/share/agent-skills/backups").exists())

    def test_repeat_install_does_not_replace_existing_links(self):
        install.apply_install(self.actions(), self.home)
        before = [p.lstat().st_ino for p in self.destinations()]
        actions = self.actions()
        self.assertTrue(all(action.kind == "unchanged" for action in actions))
        install.apply_install(actions, self.home)
        self.assertEqual(before, [p.lstat().st_ino for p in self.destinations()])

    def test_source_update_is_visible_without_reinstall(self):
        install.apply_install(self.actions(), self.home)
        document = self.skills / "alpha/SKILL.md"
        updated = document.read_text() + "\nAn updated instruction.\n"
        document.write_text(updated)
        for root in ROOTS:
            self.assertEqual((self.home / root / "alpha/SKILL.md").read_text(), updated)
        self.common.write_text(self.common.read_text() + "\n- Verify side effects.\n")
        for destination in self.instruction_destinations():
            self.assertEqual(destination.read_bytes(), self.common.read_bytes())

    def test_migration_removes_current_names_from_retired_roots(self):
        install.apply_install(self.actions(), self.home)
        old_links = []
        for root in LEGACY_ROOTS:
            for name in ("alpha", "beta"):
                path = self.home / root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.symlink_to(self.skills / name, target_is_directory=True)
                old_links.append(path)
        stale = install.find_stale_managed_skill_links(
            self.home, self.skills, {"alpha", "beta"}
        )
        self.assertEqual(sorted(stale), sorted(old_links))
        install.apply_install(self.actions(), self.home, stale)
        self.assertTrue(all(not path.is_symlink() for path in old_links))
        self.assert_installed()
        self.assertEqual(install.find_stale_managed_skill_links(
            self.home, self.skills, {"alpha", "beta"}), [])

    def test_migration_preserves_unmanaged_links_in_retired_roots(self):
        other = self.root / "other"
        other.mkdir()
        path = self.home / ".codex/skills/alpha"
        path.parent.mkdir(parents=True)
        path.symlink_to(other, target_is_directory=True)
        stale = install.find_stale_managed_skill_links(
            self.home, self.skills, {"alpha", "beta"}
        )
        self.assertNotIn(path, stale)
        install.apply_install(self.actions(), self.home, stale)
        self.assertEqual(path.resolve(), other)

    def test_migration_failure_restores_removed_links(self):
        install.apply_install(self.actions(), self.home)
        old = []
        for root in LEGACY_ROOTS:
            path = self.home / root / "alpha"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.symlink_to(self.skills / "alpha", target_is_directory=True)
            old.append(path)
        stale = install.find_stale_managed_skill_links(
            self.home, self.skills, {"alpha", "beta"}
        )
        real_unlink = Path.unlink
        def fail_second(path, *args, **kwargs):
            if path == old[1]:
                raise OSError("simulated migration cleanup failure")
            return real_unlink(path, *args, **kwargs)
        with patch.object(Path, "unlink", fail_second):
            with self.assertRaisesRegex(OSError, "simulated migration cleanup failure"):
                install.apply_install(self.actions(), self.home, stale)
        self.assertTrue(all(path.is_symlink() for path in old))
        self.assert_installed()

    def test_stale_managed_skill_links_are_detected_and_removed(self):
        managed = self.home / ".codex/skills/retired"
        managed.parent.mkdir(parents=True, exist_ok=True)
        managed.symlink_to(self.skills / "retired", target_is_directory=True)

        unrelated_target = self.root / "other-skills" / "retired"
        unrelated_target.parent.mkdir(parents=True)
        unrelated_target.mkdir()
        unrelated = self.home / ".claude/skills/retired"
        unrelated.parent.mkdir(parents=True, exist_ok=True)
        unrelated.symlink_to(unrelated_target, target_is_directory=True)

        regular = self.home / ".cursor/skills/retired"
        regular.mkdir(parents=True)
        (regular / "keep.txt").write_text("keep")

        stale = install.find_stale_managed_skill_links(
            self.home, self.skills, {"alpha", "beta"}
        )

        self.assertEqual(stale, [managed])
        install.apply_install([], self.home, stale)
        self.assertFalse(managed.is_symlink())
        self.assertTrue(unrelated.is_symlink())
        self.assertTrue(regular.is_dir())
        self.assertEqual((regular / "keep.txt").read_text(), "keep")

    def test_symlinked_retired_root_is_not_followed_into_a_live_root(self):
        live = self.home / ".agents/skills"
        live.mkdir(parents=True)
        (live / "alpha").symlink_to(self.skills / "alpha", target_is_directory=True)
        retired = self.home / ".codex/skills"
        retired.parent.mkdir(parents=True)
        retired.symlink_to(live, target_is_directory=True)

        stale = install.find_stale_managed_skill_links(self.home, self.skills, {"alpha", "beta"})

        self.assertEqual(stale, [])

    def test_stale_removal_that_breaks_a_planned_link_rolls_back(self):
        actions = self.actions()
        install.apply_install(actions, self.home)
        planned = self.home / ".claude/skills/alpha"

        with self.assertRaises(install.InstallError):
            install.apply_install(self.actions(), self.home, [planned])

        self.assertEqual(planned.resolve(), self.skills / "alpha")

    def test_managed_skill_source_move_is_retargeted(self):
        destination = self.home / ".claude/skills/alpha"
        destination.parent.mkdir(parents=True, exist_ok=True)
        old_source = self.skills / "alpha"
        destination.symlink_to(old_source, target_is_directory=True)

        new_root = self.skills.parent / "upstream/mattpocock-skills"
        new_source = new_root / "skills/engineering/alpha"
        new_source.mkdir(parents=True)
        (new_source / "SKILL.md").write_text(
            "---\nname: alpha\ndescription: Moved fixture skill.\n---\n"
        )

        action = install.plan_action(
            new_source,
            destination,
            adopt_identical=False,
            managed_skill_roots=[self.skills, new_root],
        )
        self.assertEqual(action.kind, "retarget")
        install.apply_install([action], self.home)
        self.assertEqual(destination.resolve(), new_source)

    def test_current_managed_skill_link_is_not_stale(self):
        managed = self.home / ".agents/skills/alpha"
        managed.parent.mkdir(parents=True, exist_ok=True)
        managed.symlink_to(self.skills / "alpha", target_is_directory=True)

        stale = install.find_stale_managed_skill_links(
            self.home, self.skills, {"alpha", "beta"}
        )

        self.assertEqual(stale, [])

    def test_conflict_is_found_before_any_link_is_created(self):
        conflict = self.home / ".claude/skills/beta"
        conflict.mkdir(parents=True)
        original = conflict / "keep.txt"
        original.write_text("unrelated skill")
        with self.assertRaises(install.InstallError):
            self.actions()
        self.assertEqual(original.read_text(), "unrelated skill")
        for destination in self.destinations():
            self.assertFalse(destination.is_symlink())

    def test_identical_existing_directory_requires_explicit_adoption(self):
        existing = self.home / ".claude/skills/alpha"
        shutil.copytree(self.skills / "alpha", existing)
        with self.assertRaises(install.InstallError):
            self.actions()
        self.assertFalse(existing.is_symlink())

    def test_adoption_preserves_originals_and_retargets_old_aliases(self):
        originals = {}
        for name in ("alpha", "beta"):
            old = self.home / ".claude/skills" / name
            shutil.copytree(self.skills / name, old)
            originals[name] = install.tree_signature(old)
            for root in (".agents/skills",):
                alias = self.home / root / name
                alias.parent.mkdir(parents=True, exist_ok=True)
                alias.symlink_to(old, target_is_directory=True)
        backup = install.apply_install(self.actions(adopt=True), self.home)
        self.assert_installed()
        for name, signature in originals.items():
            saved = backup / ".claude/skills" / name
            self.assertFalse(saved.is_symlink())
            self.assertEqual(install.tree_signature(saved), signature)
            self.assertTrue((backup / ".agents/skills" / name).is_symlink())
        (self.skills / "alpha/SKILL.md").write_text("updated source")
        self.assertEqual(install.tree_signature(backup / ".claude/skills/alpha"), originals["alpha"])

    def test_adoption_rejects_changed_contents(self):
        existing = self.home / ".claude/skills/alpha"
        shutil.copytree(self.skills / "alpha", existing)
        document = existing / "SKILL.md"
        document.write_text(document.read_text() + "\nLocal edits.\n")
        with self.assertRaises(install.InstallError):
            self.actions(adopt=True)
        self.assertTrue(document.read_text().endswith("Local edits.\n"))
        self.assertFalse((self.home / ".agents").exists())

    def test_dangling_symlink_is_never_adopted(self):
        existing = self.home / ".claude/skills/beta"
        existing.parent.mkdir(parents=True)
        existing.symlink_to(self.root / "missing", target_is_directory=True)
        with self.assertRaises(install.InstallError):
            self.actions(adopt=True)
        self.assertTrue(existing.is_symlink())
        self.assertFalse((self.home / ".agents").exists())

    def test_broken_reference_stops_before_home_is_created(self):
        (self.skills / "alpha/references/planning.md").unlink()
        with self.assertRaises(install.InstallError):
            self.actions()
        self.assertFalse(self.home.exists())

    def test_nested_source_symlinks_are_rejected(self):
        external = self.root / "outside.txt"
        external.write_text("external")
        (self.skills / "alpha/linked.txt").symlink_to(external)
        with self.assertRaises(install.InstallError):
            self.actions()
        self.assertFalse(self.home.exists())

    def test_dry_run_makes_no_changes(self):
        script = self.skills.parent / "install.py"
        shutil.copyfile(install.__file__, script)
        with patch.object(install, "__file__", str(script)), \
                patch("sys.argv", ["install.py", "--home", str(self.home), "--tools", "all", "--dry-run"]), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(install.main(), 0)
        self.assertFalse(self.home.exists())

    def test_failed_creation_restores_adopted_directory_and_removes_new_links(self):
        existing = self.home / ".claude/skills/alpha"
        shutil.copytree(self.skills / "alpha", existing)
        signature = install.tree_signature(existing)
        real_symlink_to = Path.symlink_to

        def fail_at_adoption(path, target, target_is_directory=False):
            if path == existing:
                raise OSError("simulated symlink failure")
            return real_symlink_to(path, target, target_is_directory=target_is_directory)

        with patch.object(Path, "symlink_to", fail_at_adoption):
            with self.assertRaisesRegex(OSError, "simulated symlink failure"):
                install.apply_install(self.actions(adopt=True), self.home)
        self.assertFalse(existing.is_symlink())
        self.assertEqual(install.tree_signature(existing), signature)
        self.assertTrue(all(not destination.is_symlink() for destination in self.destinations()))

    def test_parent_file_is_detected_before_writes(self):
        self.home.mkdir()
        (self.home / ".claude").write_text("keep")
        with self.assertRaises(install.InstallError):
            self.actions()
        self.assertFalse((self.home / ".agents").exists())
        self.assertEqual((self.home / ".claude").read_text(), "keep")

    def test_dangling_parent_symlink_is_detected_before_writes(self):
        self.home.mkdir()
        parent = self.home / ".claude"
        parent.symlink_to(self.root / "missing", target_is_directory=True)
        with self.assertRaises(install.InstallError):
            self.actions()
        self.assertFalse((self.home / ".agents").exists())
        self.assertTrue(parent.is_symlink())

    def write_existing_instruction(self, text, target=".claude/CLAUDE.md"):
        destination = self.home / target
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(text)
        return destination

    def test_instruction_conflict_stops_before_skill_links_are_created(self):
        existing = self.write_existing_instruction("- Preserve my local rule.\n")
        with self.assertRaises(install.InstallError):
            self.actions()
        self.assertEqual(existing.read_text(), "- Preserve my local rule.\n")
        self.assertFalse((self.home / ".agents").exists())

    def test_identical_instruction_requires_explicit_adoption(self):
        existing = self.write_existing_instruction(self.common.read_text())
        with self.assertRaises(install.InstallError):
            self.actions()
        backup = install.apply_install(self.actions(adopt=True), self.home)
        self.assert_installed()
        saved = backup / existing.relative_to(self.home)
        self.assertFalse(saved.is_symlink())
        self.assertEqual(saved.read_bytes(), self.common.read_bytes())

    def test_contained_instruction_is_backed_up_before_adoption(self):
        old_text = "# Code Navigation\n\n- Use native search.\n"
        existing = self.write_existing_instruction(old_text)
        with self.assertRaises(install.InstallError):
            self.actions(adopt=True)
        backup = install.apply_install(self.actions(adopt_instructions=True), self.home)
        self.assert_installed()
        self.assertEqual((backup / existing.relative_to(self.home)).read_text(), old_text)
        self.common.write_text(self.common.read_text() + "\n- Verify side effects.\n")
        self.assertEqual((backup / existing.relative_to(self.home)).read_text(), old_text)

    def test_instruction_adoption_preserves_file_alias_in_backup(self):
        original = self.root / "old-common.md"
        original.write_text(self.common.read_text())
        alias = self.home / ".claude/CLAUDE.md"
        alias.parent.mkdir(parents=True)
        alias.symlink_to(original)
        backup = install.apply_install(self.actions(adopt_instructions=True), self.home)
        self.assert_installed()
        self.assertTrue((backup / ".claude/CLAUDE.md").is_symlink())
        self.assertEqual(original.read_bytes(), self.common.read_bytes())

    def test_unrepresented_instruction_cannot_be_adopted(self):
        existing = self.write_existing_instruction("- Use native search.\n- Keep another rule.\n")
        with self.assertRaises(install.InstallError):
            self.actions(adopt_instructions=True)
        self.assertTrue(existing.read_text().endswith("- Keep another rule.\n"))
        self.assertFalse((self.home / ".agents").exists())

    def test_instruction_adoption_requires_a_whole_text_block(self):
        self.common.write_text("- Never remove local rules.\n")
        existing = self.write_existing_instruction("remove local rules.")
        with self.assertRaises(install.InstallError):
            self.actions(adopt_instructions=True)
        self.assertEqual(existing.read_text(), "remove local rules.")

    def test_empty_instruction_is_not_silently_adopted(self):
        existing = self.write_existing_instruction("\n")
        with self.assertRaises(install.InstallError):
            self.actions(adopt_instructions=True)
        self.assertEqual(existing.read_text(), "\n")

    def test_instruction_flag_does_not_adopt_existing_skills(self):
        existing = self.home / ".claude/skills/alpha"
        shutil.copytree(self.skills / "alpha", existing)
        with self.assertRaises(install.InstallError):
            self.actions(adopt_instructions=True)
        self.assertFalse(existing.is_symlink())

    def test_missing_or_invalid_common_instructions_stop_before_writes(self):
        self.common.unlink()
        with self.assertRaises(install.InstallError):
            self.actions()
        self.common.write_text("\n")
        with self.assertRaises(install.InstallError):
            self.actions()
        self.common.unlink()
        external = self.root / "external.md"
        external.write_text("- External instruction.\n")
        self.common.symlink_to(external)
        with self.assertRaises(install.InstallError):
            self.actions()
        self.assertFalse(self.home.exists())

    def test_dangling_instruction_symlink_cannot_be_adopted(self):
        existing = self.home / ".claude/CLAUDE.md"
        existing.parent.mkdir(parents=True)
        existing.symlink_to(self.root / "missing.md")
        with self.assertRaises(install.InstallError):
            self.actions(adopt=True, adopt_instructions=True)
        self.assertTrue(existing.is_symlink())
        self.assertFalse((self.home / ".agents").exists())

    def test_adoption_dry_run_preserves_original_instruction(self):
        old_text = "# Code Navigation\n\n- Use native search.\n"
        existing = self.write_existing_instruction(old_text)
        script = self.skills.parent / "install.py"
        shutil.copyfile(install.__file__, script)
        with patch.object(install, "__file__", str(script)), \
                patch("sys.argv", ["install.py", "--home", str(self.home), "--tools", "all",
                                   "--adopt-instructions", "--dry-run"]), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(install.main(), 0)
        self.assertFalse(existing.is_symlink())
        self.assertEqual(existing.read_text(), old_text)
        self.assertFalse((self.home / ".agents").exists())
        self.assertFalse((self.home / ".local").exists())

    def test_failed_instruction_install_restores_both_global_files_and_skills(self):
        originals = {}
        for target in install.INSTRUCTION_TARGETS:
            old_text = "# Code Navigation\n\n- Use native search.\n"
            originals[self.write_existing_instruction(old_text, target)] = old_text
        real_symlink_to = Path.symlink_to

        def fail_at_last_instruction(path, target, target_is_directory=False):
            if path == self.home / ".claude/CLAUDE.md":
                raise OSError("simulated global instruction failure")
            return real_symlink_to(path, target, target_is_directory=target_is_directory)

        with patch.object(Path, "symlink_to", fail_at_last_instruction):
            with self.assertRaisesRegex(OSError, "simulated global instruction failure"):
                install.apply_install(self.actions(adopt_instructions=True), self.home)
        for destination, old_text in originals.items():
            self.assertFalse(destination.is_symlink())
            self.assertEqual(destination.read_text(), old_text)
        self.assertTrue(all(not destination.is_symlink() for destination in self.destinations()))

    def test_instruction_edited_after_preflight_is_preserved(self):
        existing = self.write_existing_instruction(self.common.read_text())
        actions = self.actions(adopt=True)
        changed = self.common.read_text() + "\n- New local rule.\n"
        existing.write_text(changed)
        with self.assertRaisesRegex(install.InstallError, "changed after preflight"):
            install.apply_install(actions, self.home)
        self.assertFalse(existing.is_symlink())
        self.assertEqual(existing.read_text(), changed)
        self.assertTrue(all(not destination.is_symlink() for destination in self.destinations()))

    def run_verify_cli(self):
        script = self.skills.parent / "install.py"
        shutil.copyfile(install.__file__, script)
        with patch.object(install, "__file__", str(script)), \
                patch("sys.argv", ["install.py", "--home", str(self.home), "--tools", "all", "--verify"]), \
                contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(io.StringIO()):
            return install.main()

    def test_verify_is_read_only_and_preserves_existing_links(self):
        install.apply_install(self.catalog_actions(), self.home)
        before = [p.lstat().st_ino for p in self.catalog_destinations()]
        self.assertEqual(self.run_verify_cli(), 0)
        self.assertEqual(before, [p.lstat().st_ino for p in self.catalog_destinations()])
        self.assertFalse((self.home / ".local/share/agent-skills/backups").exists())

    def test_verify_does_not_install_missing_entries(self):
        self.assertEqual(self.run_verify_cli(), 1)
        self.assertFalse(self.home.exists())

    def test_verify_rejects_circular_symlinks_without_changing_them(self):
        install.apply_install(self.actions(), self.home)
        destination = self.home / ".claude/skills/alpha"
        destination.unlink()
        destination.symlink_to(destination, target_is_directory=True)
        self.assertEqual(self.run_verify_cli(), 1)
        self.assertEqual(destination.readlink(), destination)
        self.assertFalse((self.home / ".local/share/agent-skills/backups").exists())

    def test_circular_link_in_retired_root_is_preserved(self):
        destination = self.home / ".codex/skills/alpha"
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.symlink_to(destination, target_is_directory=True)
        stale = install.find_stale_managed_skill_links(
            self.home, self.skills, {"alpha", "beta"}
        )
        self.assertNotIn(destination, stale)
        self.assertEqual(destination.readlink(), destination)

    def test_verify_rejects_skill_copies_even_when_contents_match(self):
        install.apply_install(self.actions(), self.home)
        copied = self.home / ".claude/skills/alpha"
        copied.unlink()
        shutil.copytree(self.skills / "alpha", copied)
        self.assertEqual(self.run_verify_cli(), 1)
        self.assertFalse(copied.is_symlink())
        self.assertEqual(install.tree_signature(copied), install.tree_signature(self.skills / "alpha"))
        self.assertFalse((self.home / ".local/share/agent-skills/backups").exists())

    def test_verify_rejects_global_instruction_copies_even_when_contents_match(self):
        install.apply_install(self.actions(), self.home)
        copied = self.home / ".codex/AGENTS.md"
        copied.unlink()
        shutil.copyfile(self.common, copied)
        self.assertEqual(self.run_verify_cli(), 1)
        self.assertFalse(copied.is_symlink())
        self.assertEqual(copied.read_bytes(), self.common.read_bytes())
        self.assertFalse((self.home / ".local/share/agent-skills/backups").exists())

    def test_verifier_detects_wrong_and_dangling_symlink_targets(self):
        actions = self.actions()
        install.apply_install(actions, self.home)
        destination = self.home / ".claude/skills/alpha"
        for target in (self.skills / "beta", self.root / "missing"):
            with self.subTest(target=target):
                destination.unlink()
                destination.symlink_to(target, target_is_directory=True)
                with self.assertRaises(install.InstallError):
                    install.verify_install(actions)
                self.assertEqual(destination.readlink(), target)

    def test_install_verification_rejects_repository_source_removed_after_preflight(self):
        actions = self.actions()
        install.apply_install(actions, self.home)
        self.common.unlink()
        with self.assertRaisesRegex(install.InstallError, "cannot be resolved"):
            install.verify_install(actions)

    def test_failed_final_verification_rolls_back_new_links_and_adopted_files(self):
        existing = self.write_existing_instruction(self.common.read_text())
        original = existing.read_bytes()
        with patch.object(install, "verify_install", side_effect=install.InstallError("verification failure")):
            with self.assertRaisesRegex(install.InstallError, "verification failure"):
                install.apply_install(self.actions(adopt=True), self.home)
        self.assertFalse(existing.is_symlink())
        self.assertEqual(existing.read_bytes(), original)
        self.assertTrue(all(not destination.is_symlink() for destination in self.destinations()))

    # ---- tool detection / selection -------------------------------------------------

    def names(self, tools):
        return [tool.name for tool in tools]

    def test_antigravity_gets_global_instructions(self):
        self.assertIn(".gemini/GEMINI.md", install.INSTRUCTION_TARGETS)
        actions = self.catalog_actions()
        gemini = [a for a in actions if a.destination == self.home / ".gemini/GEMINI.md"]
        self.assertEqual(len(gemini), 1)
        self.assertEqual(gemini[0].source, self.common)

    def test_detect_nothing_on_empty_home(self):
        self.home.mkdir()
        self.assertEqual(install.detect_tools(self.home, which=lambda _c: None), [])

    def test_detect_by_marker_directory(self):
        (self.home / ".claude").mkdir(parents=True)
        (self.home / ".codex").mkdir()
        self.assertEqual(self.names(install.detect_tools(self.home, which=lambda _c: None)),
                         ["codex", "claude"])

    def test_antigravity_is_not_detected_from_gemini_directory_alone(self):
        # ~/.gemini may be left over from the legacy Gemini CLI; only `agy` counts.
        (self.home / ".gemini").mkdir(parents=True)
        self.assertEqual(install.detect_tools(self.home, which=lambda _c: None), [])

    def test_detect_by_command_only_for_real_home(self):
        # A --home override must not pick up tools from the real PATH.
        self.home.mkdir()
        self.assertEqual(install.detect_tools(self.home, which=lambda _c: "/usr/bin/x"), [])
        real = Path.home().resolve()
        found = install.detect_tools(real, which=lambda c: "/usr/bin/x" if c == "agy" else None)
        self.assertIn("antigravity", self.names(found))

    def test_select_tools_modes(self):
        self.home.mkdir()
        self.assertEqual(self.names(install.select_tools("all", self.home)), list(install.TOOL_NAMES))
        self.assertEqual(self.names(install.select_tools("claude, codex", self.home)), ["codex", "claude"])
        with self.assertRaises(install.InstallError):
            install.select_tools("claude,bogus", self.home)
        with self.assertRaises(install.InstallError):
            install.select_tools("", self.home)

    def test_plan_only_touches_selected_tools(self):
        skills, roots = install.load_install_skills(self.skills.parent)
        tools = install.select_tools("claude", self.home)
        actions = install.plan_install_sources(
            skills, self.home, adopt_identical=False, managed_skill_roots=roots, tools=tools,
            repository_root=self.skills.parent)
        destinations = {a.destination for a in actions}
        self.assertIn(self.home / ".claude/skills/alpha", destinations)
        self.assertIn(self.home / ".claude/CLAUDE.md", destinations)
        self.assertFalse(any(".agents" in str(d) or ".gemini" in str(d) for d in destinations))

    def test_shared_agents_root_is_not_duplicated_for_codex_and_cursor(self):
        roots, _ = install.tool_targets(install.select_tools("codex,cursor", self.home))
        self.assertEqual(roots.count(".agents/skills"), 1)

    def test_cursor_alone_installs_skills_but_no_instructions(self):
        roots, instructions = install.tool_targets(install.select_tools("cursor", self.home))
        self.assertEqual(roots, (".agents/skills",))
        self.assertEqual(instructions, ())

    def run_cli(self, *args):
        script = self.skills.parent / "install.py"
        shutil.copyfile(install.__file__, script)
        with patch.object(install, "__file__", str(script)), \
                patch("sys.argv", ["install.py", "--home", str(self.home), *args]), \
                contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(io.StringIO()):
            return install.main()

    def test_auto_installs_only_detected_tools(self):
        (self.home / ".claude").mkdir(parents=True)
        self.assertEqual(self.run_cli(), 0)
        self.assertTrue((self.home / ".claude/skills/alpha").is_symlink())
        self.assertTrue((self.home / ".claude/CLAUDE.md").is_symlink())
        self.assertFalse((self.home / ".agents").exists())
        self.assertFalse((self.home / ".gemini").exists())
        self.assertFalse((self.home / ".codex").exists())

    def test_auto_with_no_tools_installs_nothing(self):
        self.home.mkdir()
        self.assertEqual(self.run_cli(), 0)
        self.assertEqual(list(self.home.iterdir()), [])

    def test_undetected_tool_links_are_left_alone(self):
        # Install everything, then simulate Antigravity being removed: auto mode must
        # neither recreate nor delete its existing (current) links.
        self.assertEqual(self.run_cli("--tools", "all"), 0)
        gemini_link = self.home / ".gemini/config/skills/alpha"
        self.assertTrue(gemini_link.is_symlink())
        (self.home / ".claude").mkdir(exist_ok=True)
        self.assertEqual(self.run_cli("--tools", "claude"), 0)
        self.assertTrue(gemini_link.is_symlink())

    def test_removed_skill_link_is_cleaned_even_for_inactive_tool(self):
        self.assertEqual(self.run_cli("--tools", "all"), 0)
        (self.skills / "beta").rename(self.root / "beta-gone")
        stale = install.find_stale_managed_skill_links(
            self.home, [self.skills, self.upstream], {"alpha", "gamma"})
        self.assertIn(self.home / ".gemini/config/skills/beta", stale)

    # ---- invocation policy consistency ----------------------------------------------

    def test_policy_mismatch_between_codex_and_claude_is_rejected(self):
        skill = self.skills / "alpha/SKILL.md"
        skill.write_text(skill.read_text().replace("disable-model-invocation: true\n", ""))
        with self.assertRaisesRegex(install.InstallError, "Invocation policy mismatch"):
            install.validate_skills(self.skills)

    def test_packaged_manual_only_skills_are_manual_in_both_tools(self):
        root = Path(install.__file__).resolve().parent / "skills"
        for name in ("cleanup", "design", "report"):
            text = (root / name / "SKILL.md").read_text()
            self.assertRegex(text, r"(?m)^disable-model-invocation:\s*true\s*$", name)

    def test_tree_signature_ignores_regular_ds_store_but_rejects_symlinked_ds_store(self):
        existing = self.home / ".claude/skills/alpha"
        shutil.copytree(self.skills / "alpha", existing)
        (existing / ".DS_Store").write_bytes(b"\0\1")
        actions = self.actions(adopt=True)
        alpha_claude = next(a for a in actions if a.destination == existing)
        self.assertEqual(alpha_claude.kind, "adopt")

        (existing / ".DS_Store").unlink()
        outside = self.root / "outside-ds-store"
        outside.write_bytes(b"\0")
        (existing / ".DS_Store").symlink_to(outside)
        with self.assertRaisesRegex(install.InstallError, "Nested symlinks are not supported"):
            install.tree_signature(existing)

    def test_reference_validation_skips_code_blocks_and_inline_code_only(self):
        skill = self.skills / "alpha/SKILL.md"
        base_text = skill.read_text()
        skill.write_text(
            base_text
            + "\n```markdown\n[Example](missing-in-fence.md)\n```\n"
            + "\n~~~md\n[Example](missing-in-tilde-fence.md)\n~~~\n"
            + "\nInline `[Example](missing-inline.md)` and a lone ` backtick.\n"
        )
        self.assertEqual([s.name for s in install.validate_skills(self.skills)], ["alpha", "beta"])

        skill.write_text(skill.read_text() + "\nReal [Broken](missing-real.md) link.\n")
        with self.assertRaisesRegex(install.InstallError, "Broken or external local reference"):
            install.validate_skills(self.skills)


if __name__ == "__main__":
    unittest.main()
