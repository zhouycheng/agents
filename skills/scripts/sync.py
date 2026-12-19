#!/usr/bin/env python3
"""Interactively synchronize repository skills into installed agent homes."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import shutil
import stat
import sys
import tempfile
from dataclasses import dataclass
from dataclasses import field
from pathlib import Path
from typing import Sequence, TextIO
from uuid import uuid4


AGENT_NAMES = (
    ("TRAE CN", ".trae-cn"),
    ("Codex", ".codex"),
    ("Claude", ".claude"),
    ("Gemini", ".gemini"),
    ("WorkBuddy", ".workbuddy"),
    ("CodeBuddy", ".codebuddy"),
    ("Kimi Code", ".kimi-code"),
)
MACOS_COPY_ROOTS = (
    ("Doubao CLI", "Doubao"),
    ("Kimi Work", "Library/Application Support/kimi-desktop/daimon-share/daimon"),
)
COPY_STATE = Path(".local/state/agent-skill-sync")
COPY_EXCLUDES = {".DS_Store", "__pycache__", ".git"}


@dataclass(frozen=True)
class AgentTarget:
    """An agent's data root, skill directory and installation mode."""

    name: str
    root: Path
    skills: Path
    mode: str = "link"


@dataclass
class SyncSummary:
    created: int = 0
    updated: int = 0
    unchanged: int = 0
    ignored: list[Path] = field(default_factory=list)
    failures: list[tuple[Path, str]] = field(default_factory=list)


def _home_directory(home: Path | None = None) -> Path:
    return Path(home).expanduser() if home is not None else Path.home()


def agent_targets(
    home: Path | None = None,
    system: str | None = None,
) -> list[AgentTarget]:
    """Resolve supported user skill locations for synchronization and inventory."""
    user_home = _home_directory(home)
    targets: list[AgentTarget] = []
    kimi_home = os.environ.get("KIMI_CODE_HOME")
    for name, directory in AGENT_NAMES:
        root = user_home / directory
        if name == "Kimi Code" and kimi_home:
            root = Path(os.path.expanduser(kimi_home)).absolute()
        targets.append(AgentTarget(name, root, root / "skills"))
    if (system or platform.system()) == "Darwin":
        for name, directory in MACOS_COPY_ROOTS:
            root = user_home / directory
            targets.append(AgentTarget(name, root, root / "skills", mode="copy"))
    return targets


def discover_targets(
    home: Path | None = None,
    system: str | None = None,
) -> tuple[list[AgentTarget], list[str]]:
    """Select host locations present on disk without initializing an app store."""
    targets: list[AgentTarget] = []
    warnings: list[str] = []
    for target in agent_targets(home, system):
        required = target.skills if target.mode == "copy" else target.root
        if not os.path.lexists(required):
            continue
        if not required.is_dir():
            warnings.append(f"Skipping {target.name}: path is not a directory: {required}")
            continue
        targets.append(target)
    return targets, warnings


def discover_skills(repo_root: Path) -> list[Path]:
    """Find skill packages recursively, retaining each package's boundaries."""

    skills: list[Path] = []
    pending = [repo_root]
    while pending:
        for child in pending.pop().iterdir():
            if child.name.startswith(".") or child.is_symlink() or not child.is_dir():
                continue
            if (child / "SKILL.md").is_file():
                skills.append(child)
            else:
                pending.append(child)
    _validate_source_names(skills)
    return sorted(skills, key=lambda path: path.name.casefold())


def _validate_source_names(sources: Sequence[Path]) -> None:
    by_name: dict[str, list[Path]] = {}
    for source in sources:
        by_name.setdefault(source.name.casefold(), []).append(source)
    conflicts = [paths for paths in by_name.values() if len(paths) > 1]
    if conflicts:
        details = "\n".join(
            "  " + ", ".join(str(path) for path in sorted(paths))
            for paths in sorted(conflicts, key=lambda paths: paths[0].name.casefold())
        )
        raise ValueError(f"Duplicate skill directory names:\n{details}")


def _same_directory(left: Path, right: Path) -> bool:
    try:
        return left.resolve() == right.resolve()
    except (OSError, RuntimeError):
        return left.absolute() == right.absolute()


def _ensure_skills_directory(path: Path) -> None:
    """Create a target skills directory, failing if a file occupies its path."""

    if os.path.lexists(path) and not path.is_dir():
        raise NotADirectoryError(f"target path is not a directory: {path}")
    path.mkdir(parents=True, exist_ok=True)


def sync_skill(
    source: Path,
    target_skills: Path,
    summary: SyncSummary,
    *,
    repo_root: Path | None = None,
) -> None:
    """Create skill links and atomically redirect this repository's moved links."""

    destination = target_skills / source.name
    try:
        if os.path.lexists(destination):
            if destination.is_symlink() and _same_directory(destination, source):
                summary.unchanged += 1
            elif repo_root is not None and _owned_skill_link(destination, source, repo_root):
                temporary = target_skills / f".{source.name}.sync-{uuid4().hex}"
                try:
                    os.symlink(str(source.resolve()), str(temporary), target_is_directory=True)
                    os.replace(temporary, destination)
                finally:
                    if temporary.is_symlink():
                        temporary.unlink()
                summary.updated += 1
            else:
                summary.ignored.append(destination)
            return

        os.symlink(str(source.resolve()), str(destination), target_is_directory=True)
        summary.created += 1
    except (OSError, ValueError) as error:
        summary.failures.append((destination, str(error)))


def _owned_skill_link(destination: Path, source: Path, repo_root: Path) -> bool:
    if not destination.is_symlink():
        return False
    old_target = destination.readlink()
    if not old_target.is_absolute():
        old_target = destination.parent / old_target
    try:
        return (
            old_target.name.casefold() == source.name.casefold()
            and old_target.resolve().is_relative_to(repo_root.resolve())
        )
    except (OSError, RuntimeError):
        return False


def _copy_registry_path(skills: Path, state_dir: Path) -> Path:
    key = hashlib.sha256(os.fsencode(skills.resolve())).hexdigest()
    return state_dir / f"{key}.json"


def read_copy_records(skills: Path, state_dir: Path) -> dict[str, dict[str, str]]:
    """Read the copy ownership records for this physical target directory."""
    path = _copy_registry_path(skills, state_dir)
    if not os.path.lexists(path):
        return {}
    if path.is_symlink() or not path.is_file():
        raise ValueError("Skill copy records must be a regular file")
    records = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(records, dict) or any(
        not isinstance(entry, dict)
        or not isinstance(entry.get("repo"), str)
        or not isinstance(entry.get("digest"), str)
        for entry in records.values()
    ):
        raise ValueError("Invalid skill copy records")
    return records


def _write_copy_records(path: Path, records: dict[str, dict[str, str]]) -> None:
    descriptor, filename = tempfile.mkstemp(prefix=".copies-", dir=path.parent)
    pending = Path(filename)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            json.dump(records, stream, sort_keys=True)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        pending.replace(path)
    finally:
        pending.unlink(missing_ok=True)


def _skill_digest(root: Path) -> str:
    """Fingerprint the copy's paths, permissions, file bytes and relative links."""
    digest = hashlib.sha256()
    pending = [root]
    while pending:
        path = pending.pop()
        info = path.lstat()
        attributes = [path.relative_to(root).as_posix(), info.st_mode]
        if stat.S_ISDIR(info.st_mode):
            pending.extend(sorted(
                (child for child in path.iterdir() if child.name not in COPY_EXCLUDES),
                reverse=True,
            ))
        elif stat.S_ISREG(info.st_mode):
            attributes.append(info.st_size)
        elif stat.S_ISLNK(info.st_mode):
            link = path.readlink()
            if link.is_absolute() or not path.resolve(strict=True).is_relative_to(root):
                raise ValueError(f"Skill link leaves its package: {path.relative_to(root)}")
            attributes.append(str(link))
        else:
            raise ValueError(f"Unsupported skill entry: {path.relative_to(root)}")
        digest.update(json.dumps(attributes).encode("ascii") + b"\n")
        if stat.S_ISREG(info.st_mode):
            with path.open("rb") as stream:
                for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                    digest.update(chunk)
    return digest.hexdigest()


def _copy_matches(path: Path, digest: str) -> bool:
    if path.is_symlink() or not path.is_dir():
        return False
    try:
        return _skill_digest(path) == digest
    except (FileNotFoundError, RuntimeError, ValueError):
        return False


def _sync_copy(
    source: Path,
    destination: Path,
    repo: str,
    registry: Path,
    records: dict[str, dict[str, str]],
    summary: SyncSummary,
) -> None:
    previous = None
    if os.path.lexists(destination):
        entry = records.get(destination.name)
        if not entry or entry["repo"] != repo or not _copy_matches(destination, entry["digest"]):
            summary.ignored.append(destination)
            return
        previous = entry["digest"]

    package = source.resolve()
    if destination.is_relative_to(package) or package.is_relative_to(destination):
        raise ValueError("Source skill overlaps the copy destination")
    digest = _skill_digest(package)
    if digest == previous:
        summary.unchanged += 1
        return

    entry = {"repo": repo, "digest": digest}
    temporary = Path(tempfile.mkdtemp(prefix=".skill-sync-", dir=destination.parent))
    pending, backup = temporary / "new", temporary / "previous"
    keep_temporary = reserved = published = False
    try:
        shutil.copytree(package, pending, symlinks=True, ignore=shutil.ignore_patterns(*COPY_EXCLUDES))
        if _skill_digest(pending) != digest:
            raise OSError("Source skill changed while it was being copied")
        if previous is not None:
            if not _copy_matches(destination, previous):
                summary.ignored.append(destination)
                return
        elif os.path.lexists(destination):
            summary.ignored.append(destination)
            return

        try:
            if previous is not None:
                destination.rename(backup)
            destination.mkdir()
            reserved = True
            pending.replace(destination)
            published = True
            _write_copy_records(registry, {**records, destination.name: entry})
        except BaseException:
            try:
                if published:
                    if not _copy_matches(destination, digest):
                        raise OSError("Destination changed during rollback")
                    destination.rename(pending)
                elif reserved:
                    destination.rmdir()
                if backup.exists():
                    if os.path.lexists(destination):
                        raise FileExistsError("Destination was recreated during rollback")
                    backup.rename(destination)
            except OSError as rollback_error:
                keep_temporary = True
                raise OSError(f"Rollback failed. Recovery files: {temporary}") from rollback_error
            raise

        records[destination.name] = entry
        if previous is None:
            summary.created += 1
        else:
            summary.updated += 1
    finally:
        if not keep_temporary:
            shutil.rmtree(temporary)


def _sync_copies(repo_root: Path, skills: Path, sources: Sequence[Path],
                 summary: SyncSummary, state_dir: Path) -> None:
    import fcntl

    destination_dir = skills.resolve(strict=True)
    if not destination_dir.is_dir():
        raise NotADirectoryError("Copy target must be an existing skill directory")
    state_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    registry = _copy_registry_path(destination_dir, state_dir)
    lock = os.open(registry.with_suffix(".lock"), os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    with os.fdopen(lock, "rb") as stream:
        fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        records = read_copy_records(destination_dir, state_dir)
        repo = str(repo_root.resolve())
        for source in sources:
            destination = destination_dir / source.name
            try:
                _sync_copy(source, destination, repo, registry, records, summary)
            except (OSError, RuntimeError, ValueError) as error:
                summary.failures.append((destination, str(error)))


def sync_target(
    repo_root: Path,
    target: AgentTarget,
    sources: Sequence[Path],
    summary: SyncSummary,
    *,
    state_dir: Path | None = None,
) -> None:
    """Synchronize all sources to one target, recording per-target failures."""

    if _same_directory(repo_root, target.skills):
        summary.failures.append((target.skills, "target is the repository itself"))
        return
    try:
        _validate_source_names(sources)
        if target.mode == "copy":
            _sync_copies(repo_root, target.skills, sources, summary, state_dir or Path.home() / COPY_STATE)
            return
        _ensure_skills_directory(target.skills)
    except (OSError, RuntimeError, ValueError) as error:
        summary.failures.append((target.skills, str(error)))
        return
    for source in sources:
        sync_skill(source, target.skills, summary, repo_root=repo_root)


def _read_key_unix() -> str:
    import sys as _sys

    character = _sys.stdin.read(1)
    if character != "\x1b":
        return character
    next_character = _sys.stdin.read(1)
    if next_character != "[":
        return "esc"
    code = _sys.stdin.read(1)
    return {"A": "up", "B": "down", "C": "right", "D": "left"}.get(code, "unknown")


def _read_key_windows() -> str:
    import msvcrt

    character = msvcrt.getwch()
    if character in ("\x00", "\xe0"):
        return {"H": "up", "P": "down", "K": "left", "M": "right"}.get(
            msvcrt.getwch(), "unknown"
        )
    return character


def _render_targets(
    targets: Sequence[AgentTarget], selected: Sequence[bool], focused: int, output: TextIO
) -> None:
    output.write("\x1b[2J\x1b[H")
    output.write("Select agent skill directories (Space=toggle, Enter=sync, q=cancel)\n\n")
    home = Path.home()
    for index, (target, is_selected) in enumerate(zip(targets, selected)):
        marker = "x" if is_selected else " "
        cursor = ">" if index == focused else " "
        mode = "copy" if target.mode == "copy" else "symlink"
        output.write(f"{cursor} [{marker}] {target.name} ({mode})\n")
        path = Path("~") / target.skills.relative_to(home) if target.skills.is_relative_to(home) else target.skills
        output.write(f"      {path}\n")
    output.flush()


def select_targets(targets: Sequence[AgentTarget], output: TextIO = sys.stdout) -> list[AgentTarget] | None:
    """Run the raw-terminal selector; return None when the user cancels."""

    if not sys.stdin.isatty() or not output.isatty():
        raise RuntimeError("interactive selection requires a terminal")

    selected = [False] * len(targets)
    focused = 0
    is_windows = os.name == "nt"
    old_settings = None
    if not is_windows:
        import termios
        import tty

        old_settings = termios.tcgetattr(sys.stdin.fileno())
        tty.setcbreak(sys.stdin.fileno())

    try:
        while True:
            _render_targets(targets, selected, focused, output)
            key = _read_key_windows() if is_windows else _read_key_unix()
            if key in ("up", "k"):
                focused = (focused - 1) % len(targets)
            elif key in ("down", "j"):
                focused = (focused + 1) % len(targets)
            elif key == " ":
                selected[focused] = not selected[focused]
            elif key in ("\r", "\n"):
                return [target for target, marked in zip(targets, selected) if marked]
            elif key in ("q", "Q", "esc"):
                return None
    finally:
        if old_settings is not None:
            import termios

            termios.tcsetattr(sys.stdin.fileno(), termios.TCSADRAIN, old_settings)
        output.write("\x1b[0m\n")
        output.flush()


def _print_summary(summary: SyncSummary, targets: Sequence[AgentTarget], output: TextIO) -> None:
    output.write("\nSync complete.\n")
    output.write(f"  Created: {summary.created}\n")
    output.write(f"  Updated: {summary.updated}\n")
    output.write(f"  Unchanged: {summary.unchanged}\n")
    output.write(f"  Ignored: {len(summary.ignored)}\n")
    if summary.ignored:
        for path in summary.ignored:
            output.write(f"    ignored: {path}\n")
    output.write(f"  Failed: {len(summary.failures)}\n")
    for path, error in summary.failures:
        output.write(f"    failed: {path} ({error})\n")
    output.write(f"  Targets: {', '.join(target.name for target in targets)}\n")


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--repo",
        type=Path,
        default=None,
        help="repository root to synchronize (defaults to the parent of scripts/)",
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    repo_root = (args.repo or Path(__file__).resolve().parent.parent).resolve()
    if not repo_root.is_dir():
        print(f"Repository root does not exist: {repo_root}", file=sys.stderr)
        return 1

    targets, warnings = discover_targets()
    for warning in warnings:
        print(f"Warning: {warning}", file=sys.stderr)
    if not targets:
        print("No supported agent installations were found.")
        return 0

    try:
        sources = discover_skills(repo_root)
    except (OSError, ValueError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    if not sources:
        print(f"No skill directories found in {repo_root}.")
        return 0

    print(f"Found {len(sources)} skills in {repo_root}.")
    try:
        chosen = select_targets(targets)
    except RuntimeError as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    if chosen is None:
        print("Cancelled.")
        return 130
    if not chosen:
        print("No targets selected; nothing was changed.")
        return 0

    summary = SyncSummary()
    for target in chosen:
        sync_target(repo_root, target, sources, summary)
    _print_summary(summary, chosen, sys.stdout)
    return 1 if summary.failures else 0


if __name__ == "__main__":
    raise SystemExit("Use agentctl targets <hosts...> or agentctl sync")
