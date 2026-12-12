#!/usr/bin/env python3
import sys

sys.dont_write_bytecode = True
import filecmp
import shutil
import tempfile
from pathlib import Path

from .change_report import log_change
from .default import FILE_MODE_MASK
from .process import die


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def write_text_output(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)

    if path.exists() and path.read_text(encoding="utf-8") == text:
        return

    old_mode = path.stat().st_mode if path.exists() else None

    with tempfile.NamedTemporaryFile(
        "w", encoding="utf-8", dir=str(path.parent), delete=False
    ) as tmp:
        tmp.write(text)
        tmp_path = Path(tmp.name)

    if old_mode is not None:
        tmp_path.chmod(old_mode & FILE_MODE_MASK)

    tmp_path.replace(path)


def has_any_owmb_marker(text: str) -> bool:
    return "OWMB_" in text


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and path.read_text(encoding="utf-8") == text:
        return

    log_change(f"Updating {path}")
    old_mode = path.stat().st_mode if path.exists() else None

    with tempfile.NamedTemporaryFile(
        "w", encoding="utf-8", dir=str(path.parent), delete=False
    ) as tmp:
        tmp.write(text)
        tmp_path = Path(tmp.name)

    if old_mode is not None:
        tmp_path.chmod(old_mode)

    tmp_path.replace(path)


def rm(path: Path) -> None:
    if not path.exists():
        return
    log_change(f"Removing {path}")
    if path.is_dir():
        shutil.rmtree(path)
    else:
        path.unlink()


def remove_path(path: Path) -> None:
    rm(path)


def copy_file_if_changed(src: Path, dst: Path) -> None:
    if not src.exists() or not src.is_file():
        die(f"source file does not exist: {src}")

    dst.parent.mkdir(parents=True, exist_ok=True)

    if dst.exists() and dst.is_file() and filecmp.cmp(src, dst, shallow=False):
        return

    log_change(f"Updating {dst}")
    shutil.copy2(src, dst)
