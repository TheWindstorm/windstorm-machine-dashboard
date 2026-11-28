#!/usr/bin/env python3
"""Windstorm Machine Dashboard: see what your machine has, what is running on it, and what it costs you.

Read only (INV1). Standard library only (INV11). Python 3.9 or newer.
This file is being built gene by gene; see DNA-STRAND-MASTER-PLAN.md.
"""
import json
import os
import sys
import time

sys.dont_write_bytecode = True

VERSION = "0.0.0"

VALUE, NOT_PRESENT, UNREADABLE = "value", "not present", "could not be read"


class Answer:
    """One read's answer: exactly one of three (G1.1). `why` holds only the tool's own words (INV8)."""

    __slots__ = ("kind", "value", "why", "at")

    def __init__(self, kind, value=None, why="", at=None):
        if kind not in (VALUE, NOT_PRESENT, UNREADABLE):
            raise ValueError("an answer is a value, not present, or could not be read")
        self.kind, self.value, self.why = kind, value, why
        self.at = time.time() if at is None else at

    def as_dict(self):
        return {"answer": self.kind, "value": self.value, "why": self.why, "at": round(self.at, 3)}


def read_text(root, path, empty_ok=False):
    """Read one file under the machine's root (G1.6), in three answers (G1.1, G1.2).

    Missing: not present. There but refused, a folder, not text, or empty where empty_ok is False: could not be
    read. The reason names the path's kind of failure, never the file's content.
    """
    full = os.path.join(root, path.lstrip("/"))
    try:
        with open(full, "rb") as f:
            raw = f.read(1 << 20)
    except FileNotFoundError:
        return Answer(NOT_PRESENT, why=f"no {path}")
    except NotADirectoryError:
        return Answer(NOT_PRESENT, why=f"no {path}")
    except PermissionError:
        return Answer(UNREADABLE, why=f"{path}: permission refused")
    except IsADirectoryError:
        return Answer(UNREADABLE, why=f"{path}: a folder where a file was expected")
    except OSError as e:
        return Answer(UNREADABLE, why=f"{path}: the system refused the read ({e.errno})")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        return Answer(UNREADABLE, why=f"{path}: not text")
    if not text.strip() and not empty_ok:
        return Answer(UNREADABLE, why=f"{path}: empty")
    return Answer(VALUE, text)


def write_whole(path, data):
    """Write a file whole: a temporary name beside it, then a rename (G2.1). A cut run leaves the old file or the new
    one, and a temporary file that `clear_litter` removes on the next run."""
    folder = os.path.dirname(path) or "."
    tmp = os.path.join(folder, f".{os.path.basename(path)}.{os.getpid()}.tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def clear_litter(path):
    """Remove temporary files a cut run of ours left beside `path`: only names of our own exact form (G2.1)."""
    folder = os.path.dirname(path) or "."
    prefix, n = f".{os.path.basename(path)}.", 0
    try:
        names = os.listdir(folder)
    except OSError:
        return 0
    for name in names:
        mid = name[len(prefix):-len(".tmp")] if name.startswith(prefix) and name.endswith(".tmp") else ""
        if mid.isdigit():
            try:
                os.unlink(os.path.join(folder, name))
                n += 1
            except OSError:
                pass
    return n


def main(argv):
    if argv[1:2] == ["--version"]:
        print(f"windstorm-machine-dashboard {VERSION}")
        return 0
    print("windstorm-machine-dashboard: not built yet; see DNA-STRAND-MASTER-PLAN.md")
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
