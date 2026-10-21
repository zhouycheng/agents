import io
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from unittest import mock

import sync


def make_skill(root: Path, relative: str) -> Path:
    path = root / relative
    path.mkdir(parents=True)
    (path / "SKILL.md").write_text("---\nname: example\ndescription: Example\n---\n")
    return path


class SyncTests(unittest.TestCase):
    def test_recurses_categories_and_retains_skill_package_boundaries(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            alpha = make_skill(root, "coding/deep/alpha")
            omega = make_skill(root, "writing/omega")
            make_skill(root, "writing/omega/claude-code")
            make_skill(root, ".hidden/hidden-skill")
            make_skill(root, "coding/.hidden/another-hidden-skill")
            (root / "loop").symlink_to(root, target_is_directory=True)
            (root / "alias").symlink_to(alpha, target_is_directory=True)
            (root / "missing").symlink_to(root / "absent", target_is_directory=True)
            self.assertEqual(sync.discover_skills(root), [alpha, omega])

    def test_rejects_duplicate_names_with_both_source_paths(self) -> None:
        for other_name in ("shared", "SHARED"):
            with self.subTest(other_name=other_name), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                first = make_skill(root, "coding/shared")
                second = make_skill(root, f"writing/{other_name}")
                with self.assertRaises(ValueError) as error:
                    sync.discover_skills(root)
                self.assertIn(str(first), str(error.exception))
                self.assertIn(str(second), str(error.exception))

    def test_duplicate_sources_leave_target_uncreated(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            sources = [make_skill(root, "a/shared"), make_skill(root, "b/shared")]
            target = sync.AgentTarget("Codex", root / "host", root / "host/skills")
            summary = sync.SyncSummary()
            sync.sync_target(root, target, sources, summary)
            self.assertFalse(target.skills.exists())
            self.assertEqual(len(summary.failures), 1)
            self.assertIn("Duplicate", summary.failures[0][1])

    def test_main_reports_discovery_conflict_before_selection(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            make_skill(root, "a/shared")
            make_skill(root, "b/shared")
            target = sync.AgentTarget("Codex", root / "host", root / "host/skills")
            stderr = io.StringIO()
            with mock.patch.object(sync, "discover_targets", return_value=([target], [])), \
                    mock.patch.object(sync, "select_targets") as select, redirect_stderr(stderr):
                result = sync.main(["--repo", str(root)])
            self.assertEqual(result, 1)
            select.assert_not_called()
            self.assertIn("Duplicate", stderr.getvalue())
            self.assertFalse(target.skills.exists())

    def test_main_reports_unreadable_source_before_selection(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            target = sync.AgentTarget("Codex", root / "host", root / "host/skills")
            stderr = io.StringIO()
            with mock.patch.object(sync, "discover_targets", return_value=([target], [])), \
                    mock.patch.object(Path, "iterdir", side_effect=PermissionError("unreadable")), \
                    mock.patch.object(sync, "select_targets") as select, redirect_stderr(stderr):
                result = sync.main(["--repo", str(root)])
            self.assertEqual(result, 1)
            select.assert_not_called()
            self.assertIn("unreadable", stderr.getvalue())

    def test_redirects_moved_repository_link_and_is_idempotent(self) -> None:
        for relative in (False, True):
            with self.subTest(relative=relative), tempfile.TemporaryDirectory() as directory:
                base = Path(directory)
                repo = base / "repo"
                source = make_skill(repo, "coding/skill")
                target = base / "host"
                target.mkdir()
                destination = target / "skill"
                old_target = Path("../repo/skill") if relative else repo / "skill"
                destination.symlink_to(old_target, target_is_directory=True)
                summary = sync.SyncSummary()
                sync.sync_skill(source, target, summary, repo_root=repo)
                self.assertEqual(destination.resolve(), source.resolve())
                self.assertEqual(summary.updated, 1)
                self.assertEqual(summary.failures, [])
                sync.sync_skill(source, target, summary, repo_root=repo)
                self.assertEqual(summary.unchanged, 1)
                self.assertEqual(list(target.iterdir()), [destination])

    def test_failed_redirection_preserves_original_link_and_cleans_temporary(self) -> None:
        for operation in ("symlink", "replace"):
            with self.subTest(operation=operation), tempfile.TemporaryDirectory() as directory:
                base = Path(directory)
                repo = base / "repo"
                source = make_skill(repo, "coding/skill")
                target = base / "host"
                target.mkdir()
                destination = target / "skill"
                old_target = repo / "skill"
                destination.symlink_to(old_target, target_is_directory=True)
                summary = sync.SyncSummary()
                with mock.patch.object(sync.os, operation, side_effect=OSError("not permitted")):
                    sync.sync_skill(source, target, summary, repo_root=repo)
                self.assertEqual(destination.readlink(), old_target)
                self.assertEqual(summary.updated, 0)
                self.assertEqual(len(summary.failures), 1)
                self.assertEqual(list(target.iterdir()), [destination])

    def test_preserves_external_and_differently_named_repository_links(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            repo = base / "repo"
            source = make_skill(repo, "coding/skill")
            target = base / "host"
            target.mkdir()
            destination = target / "skill"
            outside = make_skill(base, "outside/skill")
            (repo / "external").symlink_to(outside.parent, target_is_directory=True)
            for original in (outside, base / "missing/skill", repo / "other", repo / "external/skill"):
                destination.symlink_to(original, target_is_directory=True)
                summary = sync.SyncSummary()
                sync.sync_skill(source, target, summary, repo_root=repo)
                self.assertEqual(destination.readlink(), original)
                self.assertEqual(summary.ignored, [destination])
                destination.unlink()

    def test_preserves_real_destinations_during_repository_migration(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            repo = base / "repo"
            source = make_skill(repo, "coding/skill")
            target = base / "host"
            target.mkdir()
            destination = target / "skill"
            destination.write_text("user content")
            summary = sync.SyncSummary()
            sync.sync_skill(source, target, summary, repo_root=repo)
            self.assertEqual(destination.read_text(), "user content")
            destination.unlink()
            destination.mkdir()
            (destination / "user.txt").write_text("keep")
            sync.sync_skill(source, target, summary, repo_root=repo)
            self.assertEqual((destination / "user.txt").read_text(), "keep")
            self.assertEqual(summary.ignored, [destination, destination])

    def test_summary_reports_updated_links(self) -> None:
        output = io.StringIO()
        sync._print_summary(sync.SyncSummary(updated=2), [], output)
        self.assertIn("Updated: 2", output.getvalue())

    def test_discovers_existing_agent_roots_and_missing_skills_directory(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            (home / ".codex").mkdir()
            targets, warnings = sync.discover_targets(home=home, system="Darwin")
            self.assertEqual(warnings, [])
            self.assertEqual([target.name for target in targets], ["Codex"])
            self.assertEqual(targets[0].skills, home / ".codex" / "skills")
            self.assertFalse(targets[0].skills.exists())

    def test_builds_all_supported_agent_skill_paths(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            for _, hidden_name in sync.AGENT_NAMES:
                (home / hidden_name).mkdir()
            targets, warnings = sync.discover_targets(home=home, system="Windows")
            self.assertEqual(warnings, [])
            self.assertEqual(
                [target.skills for target in targets],
                [home / hidden_name / "skills" for _, hidden_name in sync.AGENT_NAMES],
            )

    def test_discovers_workbuddy_and_preserves_local_skill_directories(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            root = home / ".workbuddy"
            target_skills = root / "skills"
            local_skill = target_skills / "new-tool"
            local_skill.mkdir(parents=True)
            (local_skill / "notes.md").write_text("keep")
            source = make_skill(home, "repo/coding/new-tool")
            another_source = make_skill(home, "repo/writing/another-tool")

            targets, warnings = sync.discover_targets(home=home)
            target = next(target for target in targets if target.name == "WorkBuddy")
            summary = sync.SyncSummary()
            sync.sync_target(home / "repo", target, [source, another_source], summary)

            self.assertEqual(warnings, [])
            self.assertEqual((local_skill / "notes.md").read_text(), "keep")
            self.assertFalse(local_skill.is_symlink())
            self.assertEqual((target_skills / "another-tool").resolve(), another_source.resolve())
            self.assertEqual(summary.ignored, [local_skill])
            self.assertEqual(summary.created, 1)
            self.assertEqual(summary.failures, [])

    def test_skips_agent_root_files(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            (home / ".claude").write_text("file")
            targets, warnings = sync.discover_targets(home=home)
            self.assertEqual(targets, [])
            self.assertIn("not a directory", warnings[0])

    def test_discovers_direct_skill_directories(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "z-skill").mkdir()
            (root / "z-skill" / "SKILL.md").write_text("# Z")
            (root / "empty").mkdir()
            (root / ".hidden").mkdir()
            self.assertEqual([path.name for path in sync.discover_skills(root)], ["z-skill"])

    def test_empty_discovery_results_are_supported(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.assertEqual(sync.discover_skills(root), [])
            self.assertEqual(sync.discover_targets(home=root)[0], [])

    def test_creates_links_and_preserves_existing_entries(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "skill"
            source.mkdir()
            target = root / "target"
            target.mkdir()
            summary = sync.SyncSummary()

            sync.sync_skill(source, target, summary)
            self.assertTrue((target / "skill").is_symlink())
            self.assertEqual(summary.created, 1)

            sync.sync_skill(source, target, summary)
            self.assertEqual(summary.unchanged, 1)

            entity = target / "entity-source"
            entity.mkdir()
            sync.sync_skill(root / "entity-source", target, summary)
            self.assertEqual(len(summary.ignored), 1)

            (target / "skill").unlink()
            (target / "skill").mkdir()
            sync.sync_skill(source, target, summary)
            self.assertEqual(len(summary.ignored), 2)

            (target / "skill").rmdir()
            (target / "skill").write_text("keep")
            sync.sync_skill(source, target, summary)
            self.assertEqual(len(summary.ignored), 3)

    def test_preserves_unrelated_broken_link(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "skill"
            source.mkdir()
            target = root / "target"
            target.mkdir()
            destination = target / "skill"
            destination.symlink_to(root / "missing", target_is_directory=True)
            summary = sync.SyncSummary()
            sync.sync_skill(source, target, summary)
            self.assertTrue(destination.is_symlink())
            self.assertEqual(destination.readlink(), root / "missing")
            self.assertEqual(summary.ignored, [destination])

    def test_preserves_existing_links_when_creation_is_unavailable(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "skill"
            source.mkdir()
            target = root / "target"
            target.mkdir()
            destination = target / "skill"
            for original in (source, root / "other"):
                destination.symlink_to(original, target_is_directory=True)
                summary = sync.SyncSummary()
                with mock.patch.object(sync.os, "symlink", side_effect=OSError("not permitted")) as create:
                    sync.sync_skill(source, target, summary)
                create.assert_not_called()
                self.assertEqual(destination.readlink(), original)
                destination.unlink()

    def test_reports_link_creation_failure(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "skill"
            source.mkdir()
            target = root / "target"
            target.mkdir()
            summary = sync.SyncSummary()
            with mock.patch.object(sync.os, "symlink", side_effect=OSError("not permitted")):
                sync.sync_skill(source, target, summary)
            self.assertEqual(len(summary.failures), 1)
            self.assertIn("not permitted", summary.failures[0][1])

    def test_sync_target_creates_missing_skills_directory(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "skill"
            source.mkdir()
            target = sync.AgentTarget("Codex", root / ".codex", root / ".codex" / "skills")
            summary = sync.SyncSummary()
            sync.sync_target(root, target, [source], summary)
            self.assertTrue((target.skills / "skill").is_symlink())


if __name__ == "__main__":
    unittest.main()
