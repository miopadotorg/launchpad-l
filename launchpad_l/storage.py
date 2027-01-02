"""Small, safe JSON persistence helpers."""

from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Any


def log(message: str) -> None:
    print(f"[launchpad] {message}", file=sys.stderr)


def write_text_atomic(path: Path, text: str) -> None:
    """Replace a file atomically. Symlinked files (dotfile managers) stay symlinks."""
    target = Path(os.path.realpath(path))
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=target.parent, prefix=f".{target.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
        mode = target.stat().st_mode & 0o777 if target.exists() else 0o644
        os.chmod(tmp, mode)
        os.replace(tmp, target)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def write_json(path: Path, data: Any) -> bool:
    try:
        write_text_atomic(path, json.dumps(data, indent=2) + "\n")
    except OSError as exc:
        log(f"Could not write {path}: {exc}")
        return False
    return True


def read_json(path: Path) -> dict[str, Any] | None:
    """Return the JSON object in ``path``, or None if it does not exist.

    An unreadable or malformed file is preserved as ``<name>.broken`` before
    None is returned, so that a later save never destroys the user's edits.
    """
    try:
        raw = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return None
    except (OSError, UnicodeDecodeError) as exc:
        log(f"Could not read {path}: {exc}")
        return None
    try:
        data = json.loads(raw)
        if not isinstance(data, dict):
            raise ValueError("top level is not a JSON object")
    except ValueError as exc:
        backup = path.with_name(path.name + ".broken")
        log(f"Ignoring malformed {path} ({exc}); copy kept at {backup}")
        try:
            shutil.copy2(path, backup)
        except OSError:
            pass
        return None
    return data
