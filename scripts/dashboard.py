#!/usr/bin/env python3
"""Windstorm Machine Dashboard: see what your machine has, what is running on it, and what it costs you.

Read only (INV1). Standard library only (INV11). Python 3.9 or newer.
This file is being built gene by gene; see DNA-STRAND-MASTER-PLAN.md.
"""
import errno
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time

# G13.1: the floor is Python's, and its check is every command's first act. Below it the tool says the version found
# and what it runs on, makes nothing and ends. The whole file is kept readable by Python 3.6's grammar, so an older
# Python reaches these words and not a SyntaxError (tests/test_floor.py).
# G13.5, before it and before any other open: a standard stream closed before the run (`>&-`; Python then starts with
# it None) is a reader already gone. Its descriptor gets a writer on os.devnull, so no file the run opens later (the
# lock, the snapshot, the log) can take its place, and its words are dropped while the line keeps its code.
if None in (sys.stdout, sys.stderr) or (__name__ == "__main__" and tuple(sys.version_info[:2]) < (3, 9)):
    for _fd, _name in ((1, "stdout"), (2, "stderr")):
        if getattr(sys, _name) is None:
            _nul = os.open(os.devnull, os.O_WRONLY)
            if _nul != _fd:
                try:  # a descriptor some earlier open already holds there is left as it is, never written over
                    os.fstat(_fd)
                except OSError:
                    os.dup2(_nul, _fd)
                    os.close(_nul)
                    _nul = _fd
            setattr(sys, _name, os.fdopen(_nul, "w", encoding="utf-8"))
            getattr(sys, _name).closed_before_the_run = True
if __name__ == "__main__" and tuple(sys.version_info[:2]) < (3, 9):
    if os.name == "nt" and hasattr(sys.stdout, "reconfigure"):  # G15.3: the floor's words name a path, in UTF-8
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    try:
        sys.stdout.write("Windstorm Machine Dashboard runs on Python 3.9 or newer, on Linux, macOS and Windows.\n"
                         "The Python running it is %s (%s).\nNothing was made or changed.\n"
                         "Next: nothing to do now; the dashboard stays off here until %s\n"
                         % (".".join(str(x) for x in sys.version_info[:3]), sys.executable or "where it was started from could not be read",
                            # G15.6, D116: on Windows the Python that ran it, by its path (a machine may have py and no python)
                            "the Python that ran it (%s) is 3.9 or newer, or run it with one that is."
                            % (sys.executable or "where it was started from could not be read") if os.name == "nt" else
                            "python3 on this machine is 3.9 or newer. The system's own python3 is never to be replaced for it."))
        sys.stdout.flush()
    except OSError as e:  # G13.5: a reader that has stopped (reader_gone, below): the floor's code still ends the run
        if not (isinstance(e, BrokenPipeError) or getattr(e, "errno", None) in (errno.EPIPE, errno.EINVAL)):
            raise
        try:
            os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        except (OSError, ValueError):
            pass
    sys.exit(7)

# G15.3: on Windows Python writes a pipe in the code page, which has no room for most names; past the floor, what the
# tool prints there is UTF-8 whatever the code page.
if __name__ == "__main__" and os.name == "nt":
    for _stream in (sys.stdout, sys.stderr):
        if _stream is not None:
            _stream.reconfigure(encoding="utf-8", errors="replace")

try:
    import fcntl  # Linux and macOS; on Windows the lock is msvcrt's (G15.2)
except ImportError:  # pragma: no cover
    fcntl = None

IS_WINDOWS = os.name == "nt"   # G15.2: read at each call, so a test sets Windows' world on any machine
ADMINISTRATORS = "S-1-5-32-544"
FILE_ATTRIBUTE_REPARSE_POINT = 0x400
IO_REPARSE_TAG_NAME_SURROGATE = 0x20000000  # D156: a reparse tag with this bit names another place (a link, a junction)
LOCK_AT = 1 << 20              # G15.2: the one byte the lock holds on Windows, past the pid text read while held
O_NOFOLLOW = getattr(os, "O_NOFOLLOW", 0)
O_BINARY = getattr(os, "O_BINARY", 0)
WIN = None                     # G15.2: the Windows layer, made at its first use there; a test sets a stand-in

sys.dont_write_bytecode = True

VERSION = "0.2.0"

VALUE, NOT_PRESENT, UNREADABLE = "value", "not present", "could not be read"
NEXT_READ = "at the next read"  # G1.1: what needs two readings and has one so far; never a value, never a fault
KINDS = (VALUE, NOT_PRESENT, UNREADABLE, NEXT_READ)
NEXT_WHY = "the next read has it"  # the end of every NEXT_READ why
READ_CAP = 1 << 20  # bytes: a longer file is could not be read, never parsed as if the first part were all of it


class Answer:
    """One read's answer: exactly one of four (G1.1). `why` holds only the tool's own words (INV8). For any decision
    the tool makes, NEXT_READ counts as not known, the same as UNREADABLE: nothing is shown, cleared or acted on as if a
    value were there."""

    __slots__ = ("kind", "value", "why", "at")

    def __init__(self, kind, value=None, why="", at=None):
        if kind not in KINDS:
            raise ValueError("an answer is a value, not present, could not be read, or at the next read")
        self.kind, self.value, self.why = kind, value, why
        self.at = time.time() if at is None else at

    def as_dict(self):
        return {"answer": self.kind, "value": self.value, "why": self.why, "at": round(self.at, 3)}


def read_text(root, path, empty_ok=False, cap=None):
    """Read one file under the machine's root (G1.6), in three answers (G1.1, G1.2).

    Missing: not present. There but refused, a folder, not text, or empty where empty_ok is False: could not be
    read. The reason names the path's kind of failure, never the file's content.
    """
    full = os.path.join(root, path.lstrip("/"))
    cap = READ_CAP if cap is None else cap
    try:
        with open(full, "rb") as f:
            raw = f.read(cap + 1)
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
    if len(raw) > cap:
        return Answer(UNREADABLE, why=f"{path}: longer than {cap // 2**20} MiB, so not read as if it were whole")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        return Answer(UNREADABLE, why=f"{path}: not text")
    if not text.strip() and not empty_ok:
        return Answer(UNREADABLE, why=f"{path}: empty")
    return Answer(VALUE, text)


HELD_S, HELD_STEP_S = 0.5, 0.01  # G2.13: how long one refused rename is tried again, and the pause between two tries
HELD_CODES = (5, 32)  # what Windows answers for a file another program holds open: access denied, a sharing violation


class Held(PermissionError):
    """G2.13: Windows refused the rename for the whole of HELD_S; the file that was there stands."""


def _replace(tmp, path):
    """os.replace; on Windows a rename onto a file that any program holds open, also one that only reads it, is
    refused, so there and for those two answers alone it is tried again for a short limit (G2.13)."""
    end = time.monotonic() + HELD_S
    while True:
        try:
            return os.replace(tmp, path)
        except PermissionError as e:
            if not IS_WINDOWS or getattr(e, "winerror", None) not in HELD_CODES:
                raise
            if time.monotonic() >= end:
                raise Held(e.errno, e.strerror, path) from e
        time.sleep(HELD_STEP_S)


def look_at(path):
    """G1.9 (row D150): what stands at a name of the person's, followed as isdir and isfile follow it: (its stat, None),
    (None, None) where nothing is there, or (None, the error's kind) where it could not be looked at. Python's isdir,
    isfile and exists answer False for both of the last two; an error is never an absence."""
    try:
        return os.stat(path), None
    except (FileNotFoundError, NotADirectoryError):
        return None, None
    except OSError as e:
        return None, type(e).__name__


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
        _replace(tmp, path)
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


# ---------------------------------------------------------------- G3 Machine (Linux)
# Each read takes the machine's root (G1.6) and returns one Answer (G1.1). A rate needs two readings: the collector
# hands in the counters it kept from its last run, so no read ever sleeps (G3.4). Values are raw numbers (bytes,
# seconds, percent); the views format them.

def list_dir(root, path):
    """Names in a folder under root, sorted; None when the folder is not there; raises PermissionError through."""
    try:
        return sorted(os.listdir(os.path.join(root, path.lstrip("/"))))
    except (FileNotFoundError, NotADirectoryError):
        return None


def _first_line(root, path):
    a = read_text(root, path)
    return a.value.strip().split("\n")[0].strip() if a.kind == VALUE else None


# The chassis numbers of the SMBIOS standard (DMTF DSP0134, 7.4.1) that name a kind a person would say.
_CHASSIS = {"3": "desktop", "4": "desktop", "5": "desktop", "6": "desktop", "7": "desktop", "13": "desktop",
            "15": "desktop", "16": "desktop", "24": "desktop", "35": "desktop", "36": "desktop",
            "8": "laptop", "9": "laptop", "10": "laptop", "14": "laptop", "31": "laptop", "32": "laptop",
            "11": "handheld", "30": "tablet", "17": "server", "23": "server", "28": "server", "29": "server"}


def read_identity(root):
    """G3.2: what the machine is. Never the serial number, the board's serial or any id of the machine."""
    a = read_text(root, "/etc/os-release")
    if a.kind == NOT_PRESENT:
        a = read_text(root, "/usr/lib/os-release")
    if a.kind != VALUE:
        return a
    rel = {}
    for line in a.value.split("\n"):
        k, eq, v = line.partition("=")
        if eq:
            rel[k.strip()] = v.strip().strip('"').strip("'")
    system = rel.get("PRETTY_NAME") or " ".join(x for x in (rel.get("NAME"), rel.get("VERSION")) if x)
    if not system:
        return Answer(UNREADABLE, why="/etc/os-release: no name in it")
    cpuinfo = read_text(root, "/proc/cpuinfo")
    flags = ""
    if cpuinfo.kind == VALUE:
        for line in cpuinfo.value.split("\n"):
            if line.startswith("flags"):
                flags = line
                break
    kind = _CHASSIS.get(_first_line(root, "/sys/class/dmi/id/chassis_type") or "")
    return Answer(VALUE, {
        "system": system,
        "kernel": _first_line(root, "/proc/sys/kernel/osrelease"),
        "maker": _first_line(root, "/sys/class/dmi/id/sys_vendor"),
        "model": _first_line(root, "/sys/class/dmi/id/product_name"),
        "kind": kind,
        "virtual": (" hypervisor" in f" {flags.partition(':')[2]} ") if flags else None,
    })


def read_uptime(root):
    """G3.2: seconds since the machine started."""
    a = read_text(root, "/proc/uptime")
    if a.kind != VALUE:
        return a
    try:
        return Answer(VALUE, float(a.value.split()[0]))
    except (IndexError, ValueError):
        return Answer(UNREADABLE, why="/proc/uptime: not a number")


def read_cpu(root):
    """G3.3: the CPU's model names and how many logical CPUs the system counts. The split of performance and
    efficiency cores is not guessed (G3.1)."""
    a = read_text(root, "/proc/cpuinfo")
    if a.kind != VALUE:
        return a
    names, logical = [], 0
    for line in a.value.split("\n"):
        k, _, v = line.partition(":")
        k, v = k.strip(), v.strip()
        if k == "processor":
            logical += 1
        elif k in ("model name", "Model", "Hardware") and v and v not in names:
            names.append(v)
    if not logical:
        return Answer(UNREADABLE, why="/proc/cpuinfo: no processor lines")
    return Answer(VALUE, {"models": names, "logical": logical})


def cpu_counters(root):
    """The /proc/stat counters the busy figure is made of: {"cpu": (total, idle), "cpu0": ...}."""
    a = read_text(root, "/proc/stat")
    if a.kind != VALUE:
        return a
    out = {}
    for line in a.value.split("\n"):
        f = line.split()
        if f and f[0].startswith("cpu") and (f[0] == "cpu" or f[0][3:].isdigit()):
            try:
                v = [int(x) for x in f[1:9]]
            except ValueError:
                return Answer(UNREADABLE, why="/proc/stat: a counter is not a number")
            if len(v) < 4:
                return Answer(UNREADABLE, why="/proc/stat: too few counters")
            out[f[0]] = (sum(v), v[3] + (v[4] if len(v) > 4 else 0))  # idle and iowait are not busy
    if "cpu" not in out:
        return Answer(UNREADABLE, why="/proc/stat: no cpu line")
    return Answer(VALUE, out)


def cpu_busy(before, now):
    """G3.4: percent busy, total and per core, from two readings of cpu_counters. With one reading only, or counters
    that went backwards (a restart between them), it is at the next read: never a zero, never could not be read."""
    if now.kind != VALUE:
        return now
    if before is None or before.kind != VALUE:
        return Answer(NEXT_READ, why=FIRST_WHY)

    def pct(k):
        if k not in before.value:
            return None
        dt = now.value[k][0] - before.value[k][0]
        di = now.value[k][1] - before.value[k][1]
        if dt <= 0 or di < 0 or di > dt:
            return None
        return round(100.0 * (dt - di) / dt, 1)
    total = pct("cpu")
    if total is None:
        return Answer(NEXT_READ, why=BACK_WHY)
    cores = sorted((k for k in now.value if k != "cpu"), key=lambda k: int(k[3:]))
    return Answer(VALUE, {"total": total, "cores": [pct(k) for k in cores]})


def read_load(root):
    """G3.4: the load averages over 1, 5 and 15 minutes."""
    a = read_text(root, "/proc/loadavg")
    if a.kind != VALUE:
        return a
    try:
        return Answer(VALUE, [float(x) for x in a.value.split()[:3]])
    except ValueError:
        return Answer(UNREADABLE, why="/proc/loadavg: not numbers")


def read_memory(root):
    """G3.5: memory and swap in bytes. Used memory is total minus what the kernel says is available."""
    a = read_text(root, "/proc/meminfo")
    if a.kind != VALUE:
        return a
    m = {}
    for line in a.value.split("\n"):
        k, _, v = line.partition(":")
        f = v.split()
        if f and f[0].isdigit():
            m[k.strip()] = int(f[0]) * (1024 if f[1:2] == ["kB"] else 1)
    if "MemTotal" not in m or "MemAvailable" not in m:
        return Answer(UNREADABLE, why="/proc/meminfo: no MemTotal or MemAvailable line")
    out = {"total": m["MemTotal"], "used": max(0, m["MemTotal"] - m["MemAvailable"])}
    if "SwapTotal" in m and "SwapFree" in m:
        out["swap_total"], out["swap_used"] = m["SwapTotal"], max(0, m["SwapTotal"] - m["SwapFree"])
    return Answer(VALUE, out)


def read_pressure(root):
    """G3.5: the share of the last 10 seconds some task waited for CPU, memory or I/O (kernel PSI)."""
    out, seen = {}, False
    for k in ("cpu", "memory", "io"):
        a = read_text(root, f"/proc/pressure/{k}")
        if a.kind == NOT_PRESENT:
            continue
        seen = True
        if a.kind != VALUE:
            return a
        for word in a.value.split("\n")[0].split():
            if word.startswith("avg10="):
                try:
                    out[k] = float(word[6:])
                except ValueError:
                    return Answer(UNREADABLE, why=f"/proc/pressure/{k}: not a number")
    if not seen:
        return Answer(NOT_PRESENT, why="no /proc/pressure (the kernel does not report it)")
    return Answer(VALUE, out) if out else Answer(UNREADABLE, why="/proc/pressure: no avg10 figure")


# File systems that hold no person's files: kernel views, memory, images and stacked layers.
_NOT_A_DISK = frozenset(("proc", "sysfs", "tmpfs", "devtmpfs", "cgroup", "cgroup2", "squashfs", "overlay", "devpts",
                         "securityfs", "pstore", "bpf", "debugfs", "tracefs", "mqueue", "hugetlbfs", "configfs",
                         "fusectl", "efivarfs", "autofs", "ramfs", "nsfs", "binfmt_misc", "rpc_pipefs", "selinuxfs",
                         "fuse.portal", "fuse.gvfsd-fuse", "fuse.snapfuse", "fuse.lxcfs", "nfsd", "devfs"))


# The tool's list of network types: listed and not measured (G3.10), so a server of a listed type that is gone holds
# no run. A type not on this list is measured, and one that stops answering holds the run until it answers.
NETWORK_FS = frozenset(("nfs", "nfs4", "cifs", "smb3", "smbfs", "ncpfs", "afs", "ceph", "glusterfs", "fuse.glusterfs",
                        "davfs", "fuse.davfs2", "9p", "lustre", "gpfs", "beegfs", "ocfs2", "fuse.s3fs", "fuse.gcsfuse"))


def _unescape_mount(s):
    """/proc/mounts writes a space as \\040, a tab as \\011, a newline as \\012 and a backslash as \\134."""
    out, i = [], 0
    while i < len(s):
        if s[i] == "\\" and s[i + 1:i + 4].isdigit() and len(s[i + 1:i + 4]) == 3:
            out.append(chr(int(s[i + 1:i + 4], 8)))
            i += 4
        else:
            out.append(s[i])
            i += 1
    return "".join(out)


def read_filesystems(root):
    """G3.6: each real file system once (the first place it is mounted), with its size and free space in bytes.
    A mount the system refuses to measure is listed as could not be read, never as empty."""
    a = read_text(root, "/proc/mounts")
    if a.kind != VALUE:
        return a
    seen, out = set(), []
    for line in a.value.split("\n"):
        f = line.split()
        if len(f) < 3 or f[2] in _NOT_A_DISK or f[0] in seen:
            continue
        seen.add(f[0])
        where = _unescape_mount(f[1])
        row = {"mount": where, "type": f[2]}
        if f[2] in NETWORK_FS or f[2].startswith("fuse.sshfs") or f[2].startswith("fuse.rclone"):
            row.update(answer=VALUE, network=True, measured=False)  # G3.10: a share whose server is gone can wait for ever
            out.append(row)
            continue
        try:
            s = os.statvfs(os.path.join(root, where.lstrip("/")))
        except OSError:
            row["answer"] = UNREADABLE
        else:
            if not s.f_blocks:
                continue
            row.update(answer=VALUE, size=s.f_blocks * s.f_frsize, free=s.f_bavail * s.f_frsize,
                       used=(s.f_blocks - s.f_bfree) * s.f_frsize)
        out.append(row)
    if not out:
        return Answer(NOT_PRESENT, why="no file system that holds files")
    return Answer(VALUE, out)


def read_drives(root):
    """G3.6: the drives the system sees, with the maker's model name and whether it spins. A drive of a virtual
    machine says so where the system names its maker as one (it reads as spinning there)."""
    names = list_dir(root, "/sys/block")
    if names is None:
        return Answer(NOT_PRESENT, why="no /sys/block")
    out = []
    for n in names:
        if n.startswith(("loop", "ram", "zram", "dm-", "sr", "md", "nbd", "fd")):
            continue
        model = _first_line(root, f"/sys/block/{n}/device/model")
        vendor = _first_line(root, f"/sys/block/{n}/device/vendor")
        rot = _first_line(root, f"/sys/block/{n}/queue/rotational")
        virtual = any(v and v.upper().startswith(("QEMU", "VBOX", "VMWARE", "VIRTUAL", "MSFT"))
                      for v in (model, vendor)) or n.startswith("vd")
        out.append({"name": n, "model": model, "virtual": virtual,
                    "spins": None if virtual or rot not in ("0", "1") else rot == "1"})
    return Answer(VALUE, out) if out else Answer(NOT_PRESENT, why="no drives in /sys/block")


def disk_counters(root):
    """Sectors read and written per drive (/proc/diskstats; a sector there is always 512 bytes)."""
    a = read_text(root, "/proc/diskstats")
    if a.kind != VALUE:
        return a
    out = {}
    for line in a.value.split("\n"):
        f = line.split()
        if len(f) >= 10 and f[5].isdigit() and f[9].isdigit():
            out[f[2]] = (int(f[5]) * 512, int(f[9]) * 512)
    return Answer(VALUE, out)


MIN_WINDOW = 3.0  # seconds between the two readings of a rate (G2.3)
FIRST_WHY = f"one reading so far, {NEXT_WHY}"
BACK_WHY = f"the counters went back (a restart between the readings), {NEXT_WHY}"


def close_why(seconds):
    """G3.4: the why of two readings under MIN_WINDOW apart."""
    return f"the two readings are {seconds:.1f} s apart, {NEXT_WHY}"


def _rates(before, now, seconds, keep):
    """Per-name bytes per second from two counter readings `seconds` apart (at least MIN_WINDOW, G2.3); a name whose
    counters went backwards is left out of the rate (None), never shown as zero."""
    if now.kind != VALUE:
        return now
    if before is None or before.kind != VALUE or seconds is None:
        return Answer(NEXT_READ, why=FIRST_WHY)
    if seconds < MIN_WINDOW:
        return Answer(NEXT_READ, why=close_why(seconds))
    out = {}
    for name in now.value:
        if not keep(name):
            continue
        if name not in before.value:
            out[name] = None
            continue
        d = [n - b for n, b in zip(now.value[name], before.value[name])]
        out[name] = None if min(d) < 0 else [round(x / seconds) for x in d]
    return Answer(VALUE, out)


def disk_rates(before, now, seconds, drives):
    """G3.6: read and write bytes per second for each drive the drives row lists."""
    keep = {d["name"] for d in drives.value} if drives.kind == VALUE else set()
    return _rates(before, now, seconds, keep.__contains__)


_NOT_A_LINK = ("lo", "br-", "veth", "docker", "virbr", "tap", "vnet", "tun", "cni", "flannel", "kube", "lxc", "nbd")


def read_links(root):
    """G3.7: the network links a person would call theirs: up or down, speed in Mb/s where the link reports it,
    and whether it is Wi-Fi. The Wi-Fi network's name is never read (it is location data)."""
    names = list_dir(root, "/sys/class/net")
    if names is None:
        return Answer(NOT_PRESENT, why="no /sys/class/net")
    out = []
    for n in names:
        if n == "lo" or n.startswith(_NOT_A_LINK[1:]):
            continue
        base = f"/sys/class/net/{n}"
        speed = _first_line(root, f"{base}/speed")
        try:
            speed = int(speed) if speed is not None and int(speed) > 0 else None
        except ValueError:
            speed = None
        out.append({"name": n, "state": _first_line(root, f"{base}/operstate"), "speed_mbps": speed,
                    "wifi": list_dir(root, f"{base}/wireless") is not None})
    return Answer(VALUE, out) if out else Answer(NOT_PRESENT, why="only the loopback link")


def net_counters(root):
    """Bytes received and sent per link (/proc/net/dev)."""
    a = read_text(root, "/proc/net/dev")
    if a.kind != VALUE:
        return a
    out = {}
    for line in a.value.split("\n"):
        name, colon, rest = line.partition(":")
        f = rest.split()
        if colon and len(f) >= 9 and f[0].isdigit() and f[8].isdigit():
            out[name.strip()] = (int(f[0]), int(f[8]))
    return Answer(VALUE, out)


def net_rates(before, now, seconds, links):
    """G3.7: received and sent bytes per second for each link the links row lists."""
    keep = {x["name"] for x in links.value} if links.kind == VALUE else set()
    return _rates(before, now, seconds, keep.__contains__)


def read_power(root):
    """G3.8: batteries (percent, charging or not, health as full charge of design, cycles) and whether mains
    power is on. A desktop with neither has nothing here: not present."""
    names = list_dir(root, "/sys/class/power_supply")
    if names is None:
        return Answer(NOT_PRESENT, why="no /sys/class/power_supply")
    batteries, mains = [], None
    for n in names:
        base = f"/sys/class/power_supply/{n}"
        kind = _first_line(root, f"{base}/type")
        if kind == "Battery" and _first_line(root, f"{base}/scope") != "Device":  # a mouse's battery is not the machine's
            def num(k):
                v = _first_line(root, f"{base}/{k}")
                return int(v) if v is not None and v.lstrip("-").isdigit() else None
            full = num("energy_full") or num("charge_full")
            design = num("energy_full_design") or num("charge_full_design")
            batteries.append({"name": n, "percent": num("capacity"), "status": _first_line(root, f"{base}/status"),
                              "health": round(100.0 * full / design, 1) if full and design else None,
                              "cycles": num("cycle_count") or None})
        elif kind == "Mains":
            on = _first_line(root, f"{base}/online")
            mains = (on == "1") if on in ("0", "1") else mains
    if not batteries and mains is None:
        return Answer(NOT_PRESENT, why="no battery and no mains entry")
    return Answer(VALUE, {"batteries": batteries, "mains": mains})


# ---------------------------------------------------------------- Helpers the person already has (INV11)

HELPER_TIMEOUT_S = 3.0
HELPER_GIVE_UP_S = 1.0  # D88: past the limit, how long an ended helper's output is waited for before it is given up


CRONTAB_ASK = ("-l",)  # the listing of the person's own table, and nothing else
NVIDIA_QUERY = ("--query-gpu=index,name,utilization.gpu,memory.used,memory.total,temperature.gpu,power.draw,fan.speed,"
                "clocks.sm,clocks.max.sm", "--format=csv,noheader,nounits")
NVIDIA_LIMITS_ASK = ("-q", "-d", "TEMPERATURE")
NVIDIA_BUSY_ASK = ("-q", "-d", "UTILIZATION")  # the driver's own average of the last seconds, not one instant
CENSUS_ASK = ("census", "--json")  # G6.1: Tardigrade's census, nothing else (never --save, never another command)
PYTHON_ASK = ("-I", "-c", "import sys; print(sys.executable)")  # D116: the band's own read of a Windows Python
HELPER_LISTS = {"crontab": (CRONTAB_ASK,), "nvidia-smi": (NVIDIA_QUERY, NVIDIA_LIMITS_ASK, NVIDIA_BUSY_ASK),
                "tardigrade": (CENSUS_ASK,), "python": (PYTHON_ASK,)}


WIN_ENDINGS = ".COM;.EXE;.BAT;.CMD"  # G15.10: Windows' own first four, where PATHEXT is not set
CMD_SIGNS = "&|<>^%!()@;,="  # signs cmd.exe acts on in the path of a .cmd or .bat, which Windows hands to it


def windows_find(name, path, endings, there):
    """G15.10: a program on Windows, looked for in the PATH's absolute folders alone, with PATHEXT's endings in their
    order: its full path, or None. An entry that is not absolute (., bin, \\tools, C:rel) names a place that moves
    with the folder a command is typed in, so it is passed over; the current folder itself is never looked in."""
    ends = [e.strip() for e in (endings or "").split(";") if e.strip().startswith(".")] or WIN_ENDINGS.split(";")
    for folder in (path or "").split(";"):
        folder = folder.strip().strip('"')
        if not re.match(r"[A-Za-z]:[\\/]|\\\\|//", folder):
            continue
        for end in ends:
            file = folder.rstrip("\\/") + "\\" + name + end
            if there(file):
                return file
    return None


def on_path(name, path=None):
    """A program by its name on the PATH: its full path, or None. shutil.which on Windows looks in the current folder
    first, with a path given too, so there the lookup is the tool's own (G15.10)."""
    if os.name != "nt":
        return shutil.which(name, path=path)
    return windows_find(name, os.environ.get("PATH") if path is None else path, os.environ.get("PATHEXT"),
                        lambda file: os.path.exists(file) and not os.path.isdir(file))


def cmd_acts_on(exe):
    """G15.10: why a .cmd or .bat is not started: Windows hands it to cmd.exe, which acts on some signs in its path and
    could run something else. None where there is nothing to say."""
    held = [c for c in CMD_SIGNS if c in exe] if exe.lower().endswith((".cmd", ".bat")) else []
    return f"its path holds {' '.join(held)}, which Windows' cmd.exe acts on; it was not started" if held else None


def helper(name, args, path=None, timeout=HELPER_TIMEOUT_S, copy=None, log_to=None):
    """Run an optional helper by its own name on the PATH, with fixed arguments and a time limit: an Answer whose
    value is its standard output. Not on the PATH: not present. A refusal or no answer in time: could not be read,
    with the helper's own first line. G1.7: a helper is started only with one of the argument lists written above
    for it, its standard input closed; any other list starts nothing."""
    if tuple(args) not in HELPER_LISTS.get(name, ()):
        return Answer(UNREADABLE, why=f"{name}: not one of the lists this tool asks; nothing was started")
    if name == "tardigrade":  # G6.1: the copy Tardigrade's own setup installed, run by this same Python, isolated
        st, err = look_at(copy) if copy else (None, None)
        if err:
            return Answer(UNREADABLE, why=f"Tardigrade's copy could not be looked at ({err})")
        if st is None or not os.path.isfile(copy):
            return Answer(NOT_PRESENT, why="Tardigrade's setup has not run here")
        cmd = [sys.executable, "-I", copy]
    else:
        exe = on_path(name, path)
        if not exe:
            return Answer(NOT_PRESENT, why=f"no {name} on this machine")
        if cmd_acts_on(exe):
            return Answer(UNREADABLE, why=f"{name}: {cmd_acts_on(exe)}")
        cmd = [exe]
    env = dict(os.environ, LC_ALL="C.UTF-8")
    env.pop("LANGUAGE", None)
    if IS_WINDOWS:  # G15.10: what it starts itself is not looked for in the current folder either
        env["NoDefaultCurrentDirectoryInExePath"] = "1"
    if name == "python":  # D116: Python's install manager installs a runtime by itself where it has none; "0" is false
        env["PYTHON_MANAGER_AUTOMATIC_INSTALL"] = "0"  # to it: the read never starts an install
    try:
        if IS_WINDOWS:  # D88: a launcher's tree is held, ended at the limit and at the tool's own end
            r = _held(subprocess.Popen(cmd + list(args), env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                       stderr=subprocess.PIPE), name, timeout, log_to)
        else:
            r = subprocess.run(cmd + list(args), env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE, timeout=timeout)
    except subprocess.TimeoutExpired:
        return Answer(UNREADABLE, why=f"{name} did not answer in {timeout:g} s")
    except OSError as e:
        return Answer(UNREADABLE, why=f"{name} could not be started ({e.errno})")
    out = r.stdout.decode("utf-8", "replace")
    if r.returncode != 0:
        said = (out.strip() or r.stderr.decode("utf-8", "replace").strip()).split("\n")[0][:160]
        return Answer(UNREADABLE, why=f"{name} exit {r.returncode}: {said}" if said else f"{name} exit {r.returncode}")
    return Answer(VALUE, out)



def _held(p, name, timeout, log_to):
    """D88: on Windows a helper may be a launcher (a .cmd) that starts a child. Right after the start the layer's
    job takes hold of the tree, so at the limit the whole tree it holds is ended and its output closes, and the
    tool's own end ends it too. A child the launcher starts before that hold is not ended with the tree: its output
    is given up after HELPER_GIVE_UP_S, so the tool still stops waiting and says the same words. Where the hold
    cannot be taken, the start goes on as before, and the log says why."""
    job = None
    try:
        job = _win().job(p)
    except (OSError, AttributeError) as e:
        if log_to:
            log(log_to, f"{name}: its started tree could not be held ({type(e).__name__}, Windows error "
                        f"{getattr(e, 'winerror', None)}), so a child it starts is not ended at the time limit")
    try:
        try:
            out, err = p.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            if job is not None:
                _win().end_job(job)
            p.kill()
            try:
                p.communicate(timeout=HELPER_GIVE_UP_S)
            except subprocess.TimeoutExpired:
                pass  # a child outside the hold still holds the output: given up (its readers are daemon threads)
            raise subprocess.TimeoutExpired(p.args, timeout) from None
    finally:
        if job is not None:
            _win().close(job)
    return subprocess.CompletedProcess(p.args, p.returncode, out, err)

# ---------------------------------------------------------------- G3.11 to G3.17 The Machine panel on a Mac

# G3.11: each program by its fixed path, each list written out; nothing else on a Mac is started for panel 1.
MAC_ASKS = {
    "sysctl": ("/usr/sbin/sysctl", ("hw.model", "hw.memsize", "hw.logicalcpu", "machdep.cpu.brand_string",
                                    "kern.osrelease", "kern.boottime", "kern.hv_vmm_present", "vm.loadavg",
                                    "vm.swapusage", "kern.memorystatus_vm_pressure_level")),
    "perflevels": ("/usr/sbin/sysctl", ("hw.nperflevels", "hw.perflevel0.logicalcpu", "hw.perflevel1.logicalcpu",
                                        "hw.perflevel0.name", "hw.perflevel1.name")),
    "perflevel2": ("/usr/sbin/sysctl", ("hw.perflevel2.logicalcpu", "hw.perflevel2.name")),  # asked only where there are three
    "sw_vers": ("/usr/bin/sw_vers", ()),
    "vm_stat": ("/usr/bin/vm_stat", ()),
    "mount": ("/sbin/mount", ()),
    "netstat": ("/usr/sbin/netstat", ("-ibn",)),  # n: addresses as numbers, so no name server is asked
    "pmset": ("/usr/bin/pmset", ("-g", "batt")),
    "iostat": ("/usr/sbin/iostat", ("-n", "0", "-c", "2", "-w", "1")),
    "therm": ("/usr/bin/pmset", ("-g", "therm")),
    "ps": ("/bin/ps", ("-A", "-o", "pid=,ppid=,uid=,tty=,stat=,time=,etime=,rss=,ucomm=")),
    "lsof": ("/usr/sbin/lsof", ("-nP", "-a", "-u", "{uid}", "-iTCP", "-sTCP:LISTEN", "-F", "n")),  # G5.9: ANDed
    "macmon": ("/opt/homebrew/bin/macmon", ("pipe", "-s", "1", "-i", "1000")),  # G4.8: at any of MACMON_PLACES
}
MAC_QUIET = " and nothing on either stream"
MAC_WARNED = " and nothing but its own warnings of file systems it could not look at"  # G5.12
MAC_UID_SLOT = "{uid}"  # G5.9: the one slot in a list: the account's own number, from the tool's own process
MAC_ERR_COUNTED = ("lsof",)  # G5.9: its error stream's bytes are counted, never kept: exit 1 is two answers
# G5.12: lsof's own warning of a file system it could not stat, and its two continuation lines, as lsof writes them.
LSOF_STAT_WARNING = (r"lsof: WARNING: can't stat\(\) \S+ file system .+", r" {6}Output information may be incomplete\.",
                     r' {6}assuming "dev=[0-9a-f]+" from mount table')
# G4.8: macmon's three fixed places (Homebrew's two prefixes, MacPorts'), never the PATH, never the home.
MACMON_PLACES = ("/opt/homebrew/bin/macmon", "/usr/local/bin/macmon", "/opt/local/bin/macmon")
MAC_BUSY = "iostat"  # G3.17: the one that answered in time on both hosted images


def mac_place(root, path):
    """G3.11: one stat of a fixed place under the root, in three answers: a VALUE (its stat) where a file is there;
    NOT_PRESENT only where the name reads as absent; could not be read, by the error's class, for anything else."""
    try:
        st = os.stat(os.path.join(root, path.lstrip("/")))
    except (FileNotFoundError, NotADirectoryError):
        return Answer(NOT_PRESENT, why=f"no {path} on this Mac")
    except OSError as e:
        return Answer(UNREADABLE, why=f"{path} could not be read ({type(e).__name__})")
    import stat as st_
    if not st_.S_ISREG(st.st_mode):
        return Answer(UNREADABLE, why=f"{path} is not a file")
    return Answer(VALUE, st)

def _lsof_stat_warnings_only(err):
    """G5.12: whether lsof's error stream holds nothing but its own warnings of a file system it could not stat, each
    with exactly its two continuation lines. The bytes are read here for that form alone and dropped: not one is kept,
    named or shown. Any other line, or a warning without its two lines, is not this form."""
    import re
    lines = err.decode("utf-8", "replace").split("\n")
    if lines[-1] == "":
        lines.pop()
    return bool(lines) and len(lines) % 3 == 0 and all(
        re.fullmatch(LSOF_STAT_WARNING[i % 3], x) for i, x in enumerate(lines))


def mac_ask(root, key, place=None):
    """G3.11: one of the lists above, by its fixed path under the root (G1.6), never looked for on the PATH. Its
    standard input is closed and its standard error never kept (lsof's alone is counted, and read only for its form,
    G5.12); LC_ALL=C; a time limit, and output over the cap is not read. Its failure is named by the program and its exit alone: an error's words can carry the account's or
    the Mac's name."""
    if key not in MAC_ASKS or (place is not None and (key != "macmon" or place not in MACMON_PLACES)):
        return Answer(UNREADABLE, why="not one of the lists this tool asks; nothing was started")
    path, args = MAC_ASKS[key]
    path = place or path
    name = os.path.basename(path)
    exe = os.path.join(root, path.lstrip("/"))
    there = mac_place(root, path)
    if there.kind != VALUE:
        return there
    if key == "macmon":  # G4.8: never start, unattended, a program another account can replace
        if there.value.st_uid not in (0, os.getuid()):
            return Answer(UNREADABLE, why=f"macmon at {path} belongs to another account, so it is not started")
        if there.value.st_mode & 0o022:
            return Answer(UNREADABLE, why=f"macmon at {path} can be changed by other accounts, so it is not started")
    env = dict(os.environ, LC_ALL="C")
    env.pop("LANGUAGE", None)
    args = [str(os.getuid()) if x == MAC_UID_SLOT else x for x in args]
    counted = key in MAC_ERR_COUNTED
    try:
        r = subprocess.run([exe] + args, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE if counted else subprocess.DEVNULL, timeout=HELPER_TIMEOUT_S)
    except subprocess.TimeoutExpired:
        return Answer(UNREADABLE, why=f"{name} did not answer in {HELPER_TIMEOUT_S:g} s")
    except OSError as e:
        return Answer(UNREADABLE, why=f"{name} could not be started ({e.errno})")
    if len(r.stdout) > READ_CAP:
        return Answer(UNREADABLE, why=f"{name}: more than 1 MiB of output, not read")
    err_bytes = len(r.stderr) if counted else 0  # only counted: not a byte of it is kept
    if r.returncode != 0:
        quiet = counted and not err_bytes and not r.stdout
        warned = key == "lsof" and r.returncode == 1 and err_bytes and not r.stdout and _lsof_stat_warnings_only(r.stderr)
        return Answer(UNREADABLE, why=f"{name} exit {r.returncode}" + (MAC_QUIET if quiet else MAC_WARNED if warned else ""))

    return Answer(VALUE, r.stdout.decode("utf-8", "replace"))


def _mac_keys(text):
    """`sysctl NAME...` prints "name: value" lines; a value may run over the rest of its line."""
    out = {}
    for line in text.split("\n"):
        k, sep, v = line.partition(": ")
        if sep and k and " " not in k:
            out[k] = v.strip()
    return out


def _mac_int(v):
    return int(v) if v is not None and v.strip().isdigit() else None


def _mac_bytes(v):
    """vm.swapusage's sizes: a number with K, M or G."""
    mult = {"K": 2**10, "M": 2**20, "G": 2**30}
    if not v or v[-1] not in mult:
        return None
    try:
        return int(float(v[:-1]) * mult[v[-1]])
    except ValueError:
        return None


_MAC_KIND = (("MacBook", "laptop"), ("iMac", "desktop"), ("Macmini", "desktop"), ("MacPro", "desktop"))
_MAC_PRESSURE = {"1": "normal", "2": "warning", "4": "critical"}


def mac_machine_rows(root, now):
    """G3.12, G3.13, G3.16: the rows that come from sysctl, sw_vers, vm_stat and pmset."""
    import re
    rows = {}
    a = fenced(mac_ask, root, "sysctl")
    k = fenced(lambda: Answer(VALUE, _mac_keys(a.value)) if a.kind == VALUE else Answer(VALUE, {})).value or {}

    def from_sysctl(fn):
        if a.kind != VALUE:
            return a
        return fn()

    def identity():
        sw = mac_ask(root, "sw_vers")
        if sw.kind != VALUE:
            return sw
        v = {}
        for line in sw.value.split("\n"):
            n, sep, x = line.partition(":")
            if sep:
                v[n.strip()] = x.strip()
        if not v.get("ProductName") or not v.get("ProductVersion"):
            return Answer(UNREADABLE, why="sw_vers: no name or version")
        system = f"{v['ProductName']} {v['ProductVersion']}" + (f" ({v['BuildVersion']})" if v.get("BuildVersion") else "")
        model = k.get("hw.model") or None
        kind = next((w for p, w in _MAC_KIND if model and model.startswith(p)), None)
        vmm = k.get("kern.hv_vmm_present")
        return Answer(VALUE, {"system": system, "kernel": k.get("kern.osrelease") or None, "maker": None,
                              "model": model, "kind": kind, "virtual": (vmm == "1") if vmm in ("0", "1") else None})
    rows["identity"] = fenced(identity)

    def uptime():
        m = re.search(r"sec = (\d+), usec = (\d+)", k.get("kern.boottime", ""))
        if not m:
            return Answer(UNREADABLE, why="sysctl: no kern.boottime")
        return Answer(VALUE, round(now - (int(m.group(1)) + int(m.group(2)) / 1e6), 3))
    rows["uptime"] = fenced(from_sysctl, uptime)

    def cpu():
        logical = _mac_int(k.get("hw.logicalcpu"))
        if not logical:
            return Answer(UNREADABLE, why="sysctl: no hw.logicalcpu")
        split = None
        p = mac_ask(root, "perflevels")
        if p.kind == VALUE:  # G3.1, D165: two kinds or three, each in the system's own name; never by place or count
            pk = _mac_keys(p.value)
            n = {"2": 2, "3": 3}.get(pk.get("hw.nperflevels"), 0)
            if n == 3:
                third = mac_ask(root, "perflevel2")
                pk.update(_mac_keys(third.value) if third.kind == VALUE else {})
            kinds = [[pk.get(f"hw.perflevel{i}.name") or None, _mac_int(pk.get(f"hw.perflevel{i}.logicalcpu"))] for i in range(n)]
            if kinds and all(count for _, count in kinds) and sum(count for _, count in kinds) == logical:
                split = kinds  # a kind not counted, or counts that do not make up the whole: no kinds are said
        brand = k.get("machdep.cpu.brand_string")
        return Answer(VALUE, {"models": [brand] if brand else [], "logical": logical, "split": split})
    rows["cpu"] = fenced(from_sysctl, cpu)

    def load():
        m = re.fullmatch(r"\{ ([\d.]+) ([\d.]+) ([\d.]+) \}", k.get("vm.loadavg", ""))
        if not m:
            return Answer(UNREADABLE, why="sysctl: no vm.loadavg")
        return Answer(VALUE, [float(x) for x in m.groups()])
    rows["load"] = fenced(from_sysctl, load)

    def memory():
        total = _mac_int(k.get("hw.memsize"))
        if not total:
            return Answer(UNREADABLE, why="sysctl: no hw.memsize")
        vm = mac_ask(root, "vm_stat")
        if vm.kind != VALUE:
            return vm
        m = re.search(r"page size of (\d+) bytes", vm.value)
        if not m:
            return Answer(UNREADABLE, why="vm_stat: no page size")
        pages = {}
        for line in vm.value.split("\n"):
            n, sep, x = line.partition(":")
            x = x.strip().rstrip(".")
            if sep and x.isdigit():
                pages[n.strip()] = int(x)
        if not all(w in pages for w in ("Pages free", "Pages inactive", "Pages speculative")):
            return Answer(UNREADABLE, why="vm_stat: no free, inactive or speculative line")
        page = int(m.group(1))
        parts = [pages.get(w) for w in ("Anonymous pages", "Pages wired down", "Pages occupied by compressor", "Pages purgeable")]
        if None not in parts:  # "Memory Used" as Activity Monitor counts it: apps, wired and compressed
            used = (parts[0] + parts[1] + parts[2] - parts[3]) * page
        else:
            used = total - (pages["Pages free"] + pages["Pages inactive"] + pages["Pages speculative"]) * page
        out = {"total": total, "used": min(total, max(0, used))}
        sw = dict(re.findall(r"(total|used) = ([\d.]+[KMG])", k.get("vm.swapusage", "")))
        st, su = _mac_bytes(sw.get("total")), _mac_bytes(sw.get("used"))
        if st is not None and su is not None:
            out["swap_total"], out["swap_used"] = st, su
        return Answer(VALUE, out)
    rows["memory"] = fenced(from_sysctl, memory)

    def pressure():
        n = k.get("kern.memorystatus_vm_pressure_level")
        if n is None:
            return Answer(NOT_PRESENT, why="sysctl: no pressure level")
        if n not in _MAC_PRESSURE:
            return Answer(UNREADABLE, why=f"sysctl: a pressure level of {clean(n)[:8]} is not one of the three")
        return Answer(VALUE, {"level": _MAC_PRESSURE[n]})
    rows["pressure"] = fenced(from_sysctl, pressure)
    rows["power"] = fenced(mac_power, root)
    return rows


def mac_power(root):
    """G3.16: the internal battery's percent and state word, mains from the source line. The battery's id is never
    kept; health and cycles are not read. No battery: no power row."""
    import re
    a = mac_ask(root, "pmset")
    if a.kind != VALUE:
        return a
    lines = a.value.split("\n")
    m = re.search(r"Now drawing from '([^']+)'", lines[0] if lines else "")
    mains = (m.group(1) == "AC Power") if m else None
    batteries = []
    for line in lines[1:]:
        if not re.search(r"-InternalBattery-\d+\b", line):
            continue
        pct = re.search(r"\s(\d{1,3})%", line)  # the percent and the state are read apart (G3.16)
        if not pct:
            return Answer(UNREADABLE, why="pmset: an internal battery is named with no percent")
        state = re.search(r"\d%;\s*([A-Za-z][A-Za-z ]{0,29}?)\s*;", line)
        batteries.append({"name": "battery", "percent": int(pct.group(1)), "status": state.group(1) if state else None,
                          "health": None, "cycles": None})
    if not batteries:  # said only where no line names one
        return Answer(NOT_PRESENT, why="no internal battery")
    return Answer(VALUE, {"batteries": batteries, "mains": mains})


_MAC_SYSTEM_FS = frozenset(("devfs", "autofs"))


def mac_filesystems(root):
    """G3.14: the startup disk, measured; every other mount by its type only, never by its name, never measured."""
    import re
    a = mac_ask(root, "mount")
    if a.kind != VALUE:
        return a
    disk, others = None, []
    for line in a.value.split("\n"):
        m = re.fullmatch(r"(.+?) on (.+) \(([^,()]+)(?:, [^()]*)?\)", line.strip())
        if not m:
            continue
        where, kind = m.group(2), m.group(3).strip()
        if where == "/":
            try:
                s = os.statvfs(root)
            except OSError:
                disk = {"mount": "/", "type": kind, "answer": UNREADABLE}
            else:
                disk = {"mount": "/", "type": kind, "answer": VALUE, "size": s.f_blocks * s.f_frsize,
                        "free": s.f_bavail * s.f_frsize}
        elif where.startswith("/System/Volumes/") or kind in _MAC_SYSTEM_FS:
            continue
        else:
            row = {"mount": None, "type": kind, "answer": VALUE, "measured": False}
            if kind in NETWORK_FS or kind in ("webdav", "afpfs"):
                row["network"] = True
            others.append(row)
    if disk is None:
        return Answer(UNREADABLE, why="mount: no line for /")
    return Answer(VALUE, [disk] + others)


def _mac_netstat_rows(root, a=None):
    a = a or mac_ask(root, "netstat")
    if a.kind != VALUE:
        return a, None
    out = []
    for line in a.value.split("\n")[1:]:
        f = line.split()
        if len(f) < 10 or not f[2].startswith("<Link#"):
            continue
        name = f[0].rstrip("*")
        if not name.startswith("en") or not name[2:].isdigit():
            continue
        tail = f[-7:]  # Ipkts Ierrs Ibytes Opkts Oerrs Obytes Coll: read from the right, the address never kept
        if not (tail[2].isdigit() and tail[5].isdigit()):
            continue
        out.append((name, "down" if f[0].endswith("*") else None, int(tail[2]), int(tail[5])))
    return a, out


def mac_links(root, said=None):
    """G3.15: the person's `en` links; "down" where netstat marks one, and no state word otherwise (no mark is not a
    sign that a link carries); speed and Wi-Fi are not read."""
    a, rows = _mac_netstat_rows(root, said)
    if rows is None:
        return a
    out = [{"name": n, "state": s, "speed_mbps": None, "wifi": None} for n, s, _, _ in rows]
    return Answer(VALUE, out) if out else Answer(NOT_PRESENT, why="no en link")


def mac_net_counters(root, said=None):
    """G3.15: bytes in and out per `en` link, for the rates (netstat's one answer of the run, where handed it)."""
    a, rows = _mac_netstat_rows(root, said)
    if rows is None:
        return a
    return Answer(VALUE, {n: (i, o) for n, _, i, o in rows})


def mac_busy(root):
    """G3.17: CPU busy, total only, from iostat's second report (it waits about a second). Per core is not read."""
    a = mac_ask(root, MAC_BUSY)
    if a.kind != VALUE:
        return a
    lines = [x.split() for x in a.value.split("\n") if x.strip()]
    head = next((i for i, f in enumerate(lines) if "id" in f and "us" in f), None)
    if head is None or len(lines) < head + 3:
        return Answer(UNREADABLE, why="iostat: no idle column")
    col, last = lines[head].index("id"), lines[-1]
    if col >= len(last) or not last[col].isdigit():
        return Answer(UNREADABLE, why="iostat: no idle column")
    return Answer(VALUE, {"total": round(100.0 - int(last[col]), 1), "cores": []})


def mac_thermal(root):
    """G4.5: the system's own thermal state, from `pmset -g therm`: the thermal and performance warning levels it
    recorded (None where it says it recorded none) and the CPU speed limit in percent where it gives one."""
    import re
    a = mac_ask(root, "therm")
    if a.kind != VALUE:
        return a
    out, seen = {"thermal_level": None, "performance_level": None, "speed_limit": None}, False
    for key, word in (("thermal_level", "thermal"), ("performance_level", "performance")):
        if re.search(rf"No {word} warning level has been recorded", a.value, re.I):
            seen = True
            continue
        m = re.search(rf"{word} warning level set to (\S+?)\.?\s*$", a.value, re.I | re.M)
        if m:
            if not m.group(1).isdigit():
                return Answer(UNREADABLE, why="pmset: no thermal state in its words")
            out[key], seen = int(m.group(1)), True
    m = re.search(r"CPU_Speed_Limit\s*=\s*(\d+)", a.value)
    if m:
        out["speed_limit"], seen = int(m.group(1)), True
    return Answer(VALUE, out) if seen else Answer(UNREADABLE, why="pmset: no thermal state in its words")


MACMON_ITEMS = ("temperatures come from macmon, your own choice to have", "its own page says it needs no admin rights")
MACMON_SAID = " · ".join(MACMON_ITEMS)  # G4.5: a choice named, never a command


MACMON_EVERY_S = 120.0  # G4.8: each start waits about a second for its one sample


def _apple_silicon(rows):
    """G4.8: by the CPU model the Machine panel read (machdep.cpu.brand_string); None where it could not be read."""
    cpu = rows.get("cpu") if isinstance(rows, dict) else None
    models = cpu.value.get("models") if cpu is not None and cpu.kind == VALUE and isinstance(cpu.value, dict) else None
    if not models or not isinstance(models[0], str):
        return None
    return models[0].startswith("Apple ")


def _macmon_temps(text):
    """G4.8: one JSON line; of it only temp.cpu_temp_avg and temp.gpu_temp_avg, every other key dropped here."""
    lines = [x for x in text.split("\n") if x.strip()]
    try:
        if len(lines) != 1:
            raise ValueError
        d = json.loads(lines[0])
    except ValueError:
        return Answer(UNREADABLE, why="macmon: not one JSON line")
    temp = d.get("temp") if isinstance(d, dict) else None
    if not isinstance(temp, dict) or not ({"cpu_temp_avg", "gpu_temp_avg"} & set(temp)):
        return Answer(UNREADABLE, why="macmon: no temperatures in the form this version reads")
    out = []
    for key, label in (("cpu_temp_avg", "CPU average"), ("gpu_temp_avg", "GPU average")):
        c = temp.get(key)
        if isinstance(c, (int, float)) and not isinstance(c, bool) and -50 < c < 200:
            out.append({"chip": "macmon", "label": label, "answer": VALUE, "c": round(float(c), 1)})
        else:  # null, or a form not known: could not be read, never a guess
            out.append({"chip": "macmon", "label": label, "answer": UNREADABLE, "c": None})
    return Answer(VALUE, out)


def mac_macmon(root, folder, now, place):
    """G4.8: macmon's two temperatures, at most every two minutes (the saved read answers inside them, with its time)."""
    cache = os.path.join(folder, "macmon.json") if folder else None
    saved = read_json(cache) if cache else None
    if isinstance(saved, dict) and isinstance(saved.get("at"), (int, float)) and now is not None and \
            0 <= now - saved["at"] < MACMON_EVERY_S and isinstance(saved.get("answer"), dict):
        a = saved["answer"]
        return Answer(a.get("answer", UNREADABLE), a.get("value"), a.get("why", ""), at=saved["at"])
    r = mac_ask(root, "macmon", place)
    a = _macmon_temps(r.value) if r.kind == VALUE else Answer(UNREADABLE, why=r.why)
    a.at = now if now is not None else a.at
    if cache and now is not None:
        write_whole(cache, json.dumps({"at": now, "answer": a.as_dict()}))
    return a


def collect_heat(root, folder, now, rows, platform=None, path=None):
    """G4: the Heat panel's rows. On a Mac (G4.5): the thermal state, and whether macmon is at one of its fixed
    places under the root (looked at, never started); the rest is not present there."""
    if (platform or sys.platform) == "darwin":
        heat = {"thermal": fenced(mac_thermal, root)}
        apple = _apple_silicon(rows)
        if not apple:  # G4.8: macmon is for Apple silicon; on an Intel Mac, or one whose CPU was not read, nothing of it
            heat["temperatures"] = Answer(NOT_PRESENT, why="not read on an Intel Mac" if apple is False
                                          else "not read: the CPU's kind could not be read")
        else:
            looks = [(p, mac_place(root, p)) for p in MACMON_PLACES]
            found = [p for p, a in looks if a.kind == VALUE]
            failed = [a for _, a in looks if a.kind == UNREADABLE]
            if found:
                heat["macmon"] = Answer(VALUE, {"here": True})
                heat["temperatures"] = fenced(mac_macmon, root, folder, now, found[0])
            elif failed:  # a place that could not be read is never said to be empty
                heat["macmon"], heat["temperatures"] = failed[0], Answer(UNREADABLE, why=failed[0].why)
            else:
                heat["macmon"] = Answer(VALUE, {"here": False})
                heat["temperatures"] = Answer(NOT_PRESENT, why="no macmon on this Mac")
        for k in ("drives", "zones", "fans", "throttling"):
            heat[k] = Answer(NOT_PRESENT, why="not read on a Mac")
        heat["left_out"] = Answer(VALUE, MAC_INTEL_HEAT_LEFT_OUT if apple is False else MAC_HEAT_LEFT_OUT)
        rows.pop("throttling", None)
        return heat
    if IS_WINDOWS and platform is None:  # G15.1: Windows' own reads only; no read of Linux's runs there
        return {"temperatures": fenced(win_heat),
                "zones": Answer(NOT_PRESENT, why="on Windows the thermal zones are the temperatures"),
                "drives": Answer(NOT_PRESENT, why="drive temperatures are not read on Windows"),
                "fans": Answer(NOT_PRESENT, why="fans are not read on Windows"),
                "throttling": rows.pop("throttling")}
    return {"temperatures": fenced(read_temperatures, root), "drives": fenced(read_drive_temperatures, root, folder, now),
            "zones": fenced(read_zones, root), "fans": fenced(read_fans, root), "throttling": rows.pop("throttling")}


# Row D200: what this version does not read on a Mac, said where the rows would stand (the full size and the page).
MAC_MACHINE_LEFT_OUT = "a map of every core, how memory is split, the GPU, drive rates, watts, the size of any other volume"
MAC_HEAT_LEFT_OUT = "drive temperatures, fans, throttling"
MAC_INTEL_HEAT_LEFT_OUT = "temperatures, fans, throttling"


def collect_mac_machine(root, saved, now):
    """G3 on a Mac: the same rows as on Linux, from the programs above; what is not read on a Mac says so."""
    rows = mac_machine_rows(root, now)
    rows["filesystems"] = fenced(mac_filesystems, root)
    said = fenced(mac_ask, root, "netstat")  # once a run, for the links and their counters
    rows["links"] = fenced(mac_links, root, said)
    rows["cpu_busy"] = fenced(mac_busy, root)
    for k, why in (("drives", "drives are not listed on a Mac"),
                   ("disk_rates", "drive rates are not read on a Mac"),
                   ("gpus", "a Mac's GPU is not read"),
                   ("throttling", "throttling is not read on a Mac")):
        rows[k] = Answer(NOT_PRESENT, why=why)
    rows["left_out"] = Answer(VALUE, MAC_MACHINE_LEFT_OUT)
    net = fenced(mac_net_counters, root, said)
    then = (saved or {}).get("at")
    window = (now - then) if isinstance(then, (int, float)) else None
    old = window is not None and window > MAX_WINDOW
    before = None if old else fenced(_kept, saved, "net")
    win = None if old else window
    rows["net_rates"] = fenced(net_rates, before, net, win, rows["links"])
    if saved and not old and window is not None and 0 <= window < MIN_WINDOW:
        keep = saved
    else:
        keep = {"at": now}
        if net.kind == VALUE:
            keep["net"] = {n: list(p) for n, p in net.value.items()}
    return rows, keep, win


# ---------------------------------------------------------------- G15.1 the machine on Windows

_WIN_BIOS = "HARDWARE\\DESCRIPTION\\System\\BIOS"
_WIN_CPU0 = "HARDWARE\\DESCRIPTION\\System\\CentralProcessor\\0"
_WIN_NT = "SOFTWARE\\Microsoft\\Windows NT\\CurrentVersion"


def win_machine_rows(now):
    """G15.1: the machine's own rows on Windows, each from one call of the Windows layer; a part Windows does not
    keep says so, and a read that fails is its own row's answer."""
    def identity():
        major, minor, build = _win().version()
        # A server says so in InstallationType, and its ProductName names it truly ("Windows Server 2025 ..."); a
        # client's ProductName still says "Windows 10" on Windows 11, so a client is named by its build.
        product = _win().reg(_WIN_NT, "ProductName") if _win().reg(_WIN_NT, "InstallationType") == "Server" else None
        if product and product.strip():
            name = clean(product.strip())
        elif (major, minor) == (10, 0):
            name = f"Windows {11 if build >= 22000 else 10}"
        else:
            name = f"Windows {major}.{minor}"
        maker, model = _win().reg(_WIN_BIOS, "SystemManufacturer"), _win().reg(_WIN_BIOS, "SystemProductName")
        return Answer(VALUE, {"system": f"{name} (build {build})", "kernel": f"{major}.{minor}.{build}",
                              "maker": clean(maker.strip()) or None if maker else None,
                              "model": clean(model.strip()) or None if model else None, "kind": None, "virtual": None})

    def uptime():
        return Answer(VALUE, round(_win().uptime_ms() / 1000.0, 3))

    def cpu():
        n = _win().processors()
        if not n:
            return Answer(UNREADABLE, why="Windows counted no processor")
        brand = _win().reg(_WIN_CPU0, "ProcessorNameString")
        return Answer(VALUE, {"models": [clean(brand.strip())] if brand and brand.strip() else [], "logical": n})

    def memory():
        m = _win().memory()
        if not m.get("total"):
            return Answer(UNREADABLE, why="Windows gave no memory size")
        return Answer(VALUE, {"total": m["total"], "used": max(0, m["total"] - m["available"])})

    rows = {"identity": fenced(identity), "uptime": fenced(uptime), "cpu": fenced(cpu), "memory": fenced(memory),
            "load": Answer(NOT_PRESENT, why="Windows keeps no load average"),
            "pressure": Answer(NOT_PRESENT, why="Windows keeps no pressure figures like Linux's"),
            "filesystems": fenced(win_filesystems), "power": fenced(win_power)}
    return rows


def win_filesystems():
    """G15.1: every drive letter once: a drive of this machine measured; a network drive listed and never asked
    anything (a share whose server is gone can wait for ever, as G3.10); a drive with no disc in it not listed; one
    that refuses, said so."""
    out = []
    for root, kind in _win().drives():
        if kind == "remote":
            out.append({"mount": None, "type": None, "answer": VALUE, "network": True, "measured": False})
            continue
        try:
            size, free = _win().space(root)
        except OSError as e:
            if getattr(e, "winerror", None) == 21:  # ERROR_NOT_READY: no disc, so no file system there
                continue
            row = {"mount": root, "type": None, "answer": UNREADABLE}
        else:
            if not size:
                continue
            row = {"mount": root, "type": None, "answer": VALUE, "size": size, "free": free}
        try:
            row["type"] = _win().fs_name(root)
        except OSError:
            pass
        out.append({k: row[k] for k in ("mount", "type", "answer", "size", "free") if k in row})
    if not out:
        return Answer(NOT_PRESENT, why="no drive that holds files")
    return Answer(VALUE, out)


def win_power():
    """G15.1: the battery's percent and state, and whether mains power is on (255 is Windows' "unknown"). No system
    battery: no power row."""
    ac, flag, percent = _win().power()
    if flag == 255 and ac == 255:
        return Answer(UNREADABLE, why="Windows says it does not know the power state")
    if flag & 128:
        return Answer(NOT_PRESENT, why="no system battery")
    pct = None if percent == 255 else percent
    status = "Charging" if flag & 8 else "Discharging" if ac == 0 else "Full" if ac == 1 and pct == 100 else None
    return Answer(VALUE, {"batteries": [{"name": "battery", "percent": pct, "status": status, "health": None,
                                         "cycles": None}], "mains": {0: False, 1: True}.get(ac)})


def win_heat():
    """G15.1: heat on Windows: the firmware's thermal zones (ACPI), from Windows' own counters, each by its zone's
    name and never called the CPU's temperature; tenths of a kelvin where Windows keeps them, else whole kelvins. A
    zone that reads no temperature (0 K, or a reading Windows marks bad) could not be read, never a temperature. No
    zone: not present, in its own words. A logon Windows refuses the counters to: could not be read, saying why."""
    try:
        got = _win().counters([WIN_ZONES_HP, WIN_ZONES_K])
    except PermissionError:
        return Answer(UNREADABLE, why=WIN_COUNTERS_REFUSED)
    except CountersNotGiven:
        return Answer(UNREADABLE, why=WIN_COUNTERS_NOT_GIVEN)
    hp, k = dict(got.get(WIN_ZONES_HP) or []), dict(got.get(WIN_ZONES_K) or [])
    names = sorted(set(hp) | set(k))
    if not names:
        return Answer(NOT_PRESENT, why="Windows lists no thermal zone to this account")
    out = []
    for n in names:
        tenths, whole = hp.get(n), k.get(n)
        kelvin = tenths / 10.0 if tenths else whole if whole else None
        short = n[5:] if n.upper().startswith("\\_TZ.") else n
        row = {"name": f"thermal zone {clean(short)}", "answer": VALUE if kelvin else UNREADABLE,
               "c": round(kelvin - 273.15, 1) if kelvin else None}
        out.append(row)
    return Answer(VALUE, out)


def win_throttling():
    """G15.1, G4.7 on Windows: whether the CPU's speed is limited NOW, from Windows' own % Performance Limit (100 = not
    limited; below it, limited, for heat or for power). Windows keeps no count of throttling events as Linux's CPUs do,
    so this is a reading of the moment, said so, never "since the last run". A logon Windows refuses the counters to
    says why; a Windows that keeps no such counter says so; never 0."""
    try:
        got = _win().counters([WIN_PERF_LIMIT])
    except PermissionError:
        return Answer(UNREADABLE, why=WIN_COUNTERS_REFUSED)
    except CountersNotGiven:
        return Answer(UNREADABLE, why=WIN_COUNTERS_NOT_GIVEN)
    if WIN_PERF_LIMIT not in got:
        return Answer(NOT_PRESENT, why="this Windows keeps no performance limit for its CPU")
    values = [v for _, v in got[WIN_PERF_LIMIT] if v is not None]
    if not values:
        return Answer(UNREADABLE, why="Windows gave no reading of the CPU's performance limit")
    limit = int(round(min(values)))
    return Answer(VALUE, {"limit_now": limit, "throttled": limit < 100})


def win_cpu_counters():
    """G15.1: the busy figure's counters on Windows, in cpu_counters' own shape: {"cpu": (total, idle), "cpu0": ...};
    a core's total is kernel plus user time, kernel time holding idle time."""
    times = _win().core_times()
    if not times:
        return Answer(UNREADABLE, why="Windows gave no processor times")
    out = {f"cpu{i}": (k + u, i_) for i, (i_, k, u) in enumerate(times)}
    out["cpu"] = (sum(t for t, _ in out.values()), sum(x for _, x in out.values()))
    return Answer(VALUE, out)


WIN_OPER = {1: "up", 2: "down", 3: "testing", 4: "unknown", 5: "dormant", 6: "notpresent", 7: "lowerlayerdown"}
WIN_WIFI = 71                # IF_TYPE_IEEE80211
WIN_VIRTUAL_BUS = (14, 15)   # STORAGE_BUS_TYPE: virtual, file-backed virtual
_VM_MAKERS = ("QEMU", "VBOX", "VMWARE", "VIRTUAL", "MSFT")


def win_interfaces():
    return Answer(VALUE, _win().interfaces())


def win_disks():
    return Answer(VALUE, _win().physical_disks())


def _win_own(ifs):
    """The links a person would call theirs: the machine's own network hardware, never a filter Windows lays on it
    (its counters repeat the adapter's), a tunnel, the loopback or a miniport, nor an adapter Windows says is not
    present."""
    return [x for x in ifs if x.get("hardware") and not x.get("filter") and x.get("oper") != 6]


def win_links(ifs):
    """G15.1, G3.7 on Windows: each network adapter of the machine's own, by Windows' own name for it ("Wi-Fi",
    "Ethernet"), up or down in the words Linux uses (both are RFC 2863's), its receive speed in Mb/s where Windows
    knows it, and whether it is Wi-Fi. The Wi-Fi network's name is never read."""
    if ifs.kind != VALUE:
        return ifs
    out = []
    for x in _win_own(ifs.value):
        speed = x.get("rx_speed") or 0
        out.append({"name": x["alias"], "state": WIN_OPER.get(x.get("oper")),
                    "speed_mbps": speed // 1_000_000 if 0 < speed < (1 << 63) else None,
                    "wifi": x.get("type") == WIN_WIFI})
    return Answer(VALUE, out) if out else Answer(NOT_PRESENT, why="Windows lists no network adapter of this machine's own")


def win_net_counters(ifs):
    """Bytes received and sent by each link the links row lists, since Windows started."""
    if ifs.kind != VALUE:
        return ifs
    return Answer(VALUE, {x["alias"]: (int(x["in"]), int(x["out"])) for x in _win_own(ifs.value)})


def win_drives(disks):
    """G15.1, G3.6 on Windows: each physical drive by Windows' own name ("disk 0", as Disk Management names it), its
    maker's product name, whether it is a virtual machine's (by its bus, or a maker naming one), and whether it spins
    (a seek penalty). Its serial number is never read."""
    if disks.kind != VALUE:
        return disks
    out = []
    for x in disks.value:
        vendor, product = (x.get("vendor") or "").strip(), (x.get("product") or "").strip()
        virtual = x.get("bus") in WIN_VIRTUAL_BUS or any(v.upper().startswith(_VM_MAKERS) for v in (vendor, product) if v)
        seek = x.get("seek_penalty")
        out.append({"name": f"disk {x['number']}", "model": clean(product) or None, "virtual": virtual,
                    "spins": None if virtual or seek is None else bool(seek)})
    return Answer(VALUE, out) if out else Answer(NOT_PRESENT, why="Windows lists no physical drive")


def win_disk_counters(disks):
    """Bytes read and written by each drive whose own counters answered, since Windows started."""
    if disks.kind != VALUE:
        return disks
    return Answer(VALUE, {f"disk {x['number']}": (int(x["read"]), int(x["written"])) for x in disks.value
                          if x.get("read") is not None and x.get("written") is not None})


def win_disk_rates(before, now, seconds, drives):
    """G3.6 on Windows: as disk_rates; a listed drive whose counters did not answer is its name alone (no rate),
    never left out and never zero."""
    a = disk_rates(before, now, seconds, drives)
    if a.kind == VALUE and drives.kind == VALUE:
        for x in drives.value:
            a.value.setdefault(x["name"], None)
    return a


def win_adapters():
    return Answer(VALUE, _win().adapters())


def win_gpu_read():
    """Windows' GPU counters, once a run, no wait: the engines' running time and the adapters' memory in use."""
    try:
        return Answer(VALUE, _win().counters([WIN_GPU_RUN, WIN_GPU_DED]))
    except PermissionError:
        return Answer(UNREADABLE, why=WIN_COUNTERS_REFUSED)
    except CountersNotGiven:
        return Answer(UNREADABLE, why=WIN_COUNTERS_NOT_GIVEN)


_GPU_ENGINE = re.compile(r"pid_(\d+)_luid_(0x[0-9a-fA-F]+_0x[0-9a-fA-F]+)_phys_(\d+)_eng_(\d+)")
_GPU_LUID = re.compile(r"luid_(0x[0-9a-fA-F]+_0x[0-9a-fA-F]+)")


def win_gpu_counters(read):
    """Each process's running time on each engine, to keep for the next run: {"pid:luid:phys:eng": (100 ns,)}. An
    adapter with a sample Windows marked not valid is kept as {"bad:luid": (1,)} (D178), so the window that starts at
    this reading is not whole either."""
    if read.kind != VALUE:
        return read
    out = {}
    for inst, v in read.value.get(WIN_GPU_RUN) or []:
        m = _GPU_ENGINE.search(inst or "")
        if m and v is not None:
            out[f"{m.group(1)}:{m.group(2).lower()}:{m.group(3)}:{m.group(4)}"] = (int(v),)
        elif m:
            out[f"bad:{m.group(2).lower()}"] = (1,)
    return Answer(VALUE, out)


def win_gpu_busy(before, now, seconds):
    """G15.1: each adapter's busy share between two runs, as Task Manager's: the running time each engine gained over
    the window (100 ns units; seen on a laptop to equal Windows' own utilization), the busiest engine being the
    adapter's figure, never above 100. A process new or gone between the readings is never this window's figure.
    None where there is no window yet; an adapter with a sample Windows marked not valid at either end is kept as
    None, its share not read (D178)."""
    if now.kind != VALUE or before is None or before.kind != VALUE or seconds is None or seconds < MIN_WINDOW:
        return None
    bad = {k[4:] for v in (before.value, now.value) for k in v if k.startswith("bad:")}
    engines = {}
    for k, (t,) in now.value.items():
        if k.startswith("bad:"):
            continue
        b = before.value.get(k)
        if b is None or t < b[0]:
            continue
        _, luid, phys, e = k.split(":")
        engines[(luid, phys, e)] = engines.get((luid, phys, e), 0) + t - b[0]
    busy = {}
    for (luid, _, _), grew in engines.items():
        busy[luid] = max(busy.get(luid, 0.0), min(100.0, round(100.0 * grew / (seconds * 1e7), 1)))
    busy.update(dict.fromkeys(bad))
    return busy


def win_gpus(adapters, read, busy, smi):
    """G15.1, G3.9 on Windows: each GPU Windows lists (never its software renderer), by name and maker, with its
    dedicated memory, the memory of it in use and how busy it is, from Windows' own counters; NVIDIA's from nvidia-smi
    where it answers, as on Linux. A part not read says why beside the GPUs; a busy share not yet read says it is at
    the next read. A sample Windows marks not valid makes that GPU's busy share or memory in use could not be read,
    never a whole figure of the samples left (D178)."""
    if adapters.kind != VALUE:
        return adapters
    why = [x.why for x in (smi, read) if x.kind == UNREADABLE]
    nvidia = list(smi.value) if smi.kind == VALUE else []
    used, named, bad_run, bad_ded = {}, set(), set(), set()
    if read.kind == VALUE:
        for inst, v in read.value.get(WIN_GPU_DED) or []:
            m = _GPU_LUID.search(inst or "")
            if m and v is not None:
                used[m.group(1).lower()] = used.get(m.group(1).lower(), 0) + int(v)
            elif m:
                bad_ded.add(m.group(1).lower())
        bad_run = {m.group(1).lower() for inst, v in read.value.get(WIN_GPU_RUN) or [] if v is None
                   for m in [_GPU_LUID.search(inst or "")] if m}
        named = {m.group(1).lower() for p in (WIN_GPU_RUN, WIN_GPU_DED) for inst, _ in read.value.get(p) or []
                 for m in [_GPU_LUID.search(inst or "")] if m}

    def twin(a):
        # Seen at a Remote Desktop logon (2026-12-11, one laptop): the one GPU listed again under the remote display's
        # own LUID, which no counter names. The key is the LUID, never the name. That every real adapter is named by
        # the memory counter even when idle was seen ONCE, on that one laptop with one Intel GPU; were it ever false,
        # a real twin the counters skip would be dropped here. To be read again at a second sighting (a pool seat, a
        # machine with two GPUs).
        same = [b for b in adapters.value if b is not a and not b.get("software")
                and (b.get("name"), b.get("vendor_id"), b.get("dedicated")) == (a.get("name"), a.get("vendor_id"),
                                                                                a.get("dedicated"))]
        return named and (a.get("luid") or "").lower() not in named \
            and any((b.get("luid") or "").lower() in named for b in same)
    out = []
    for a in adapters.value:
        vendor = _VENDORS.get(f"0x{a.get('vendor_id', 0):04x}")
        if a.get("software") or (vendor == "NVIDIA" and nvidia) or twin(a):
            continue
        luid = (a.get("luid") or "").lower()
        g = {"source": "windows", "vendor": vendor, "name": clean(a.get("name") or "") or None,
             "busy": busy.get(luid) if busy else None, "vram_total": a.get("dedicated") or None}
        g["vram_used"] = used.get(luid, 0) if read.kind == VALUE and read.value.get(WIN_GPU_DED) else None
        if luid in bad_run or (busy and luid in busy and busy[luid] is None):
            g["busy"], g["busy_unread"] = None, True  # D178: a sample not valid, now or at the window's start
            why.append(WIN_GPU_SAMPLE_BAD)
        elif g["busy"] is None and read.kind == VALUE and busy is None:
            g["busy_next"] = True
        if luid in bad_ded:
            g["vram_used"] = None  # D178: never the sum of the samples left
            why.append(WIN_GPU_SAMPLE_BAD)
        if read.kind != VALUE or luid in bad_ded:
            g["vram_unread"] = True  # memory in use could not be read: said in words, its why beside the GPUs
        out.append(g)
    out = nvidia + out
    if out:
        return Answer(VALUE, out, why="; ".join(dict.fromkeys(why)))
    if why:
        return Answer(UNREADABLE, why="; ".join(why))
    return Answer(NOT_PRESENT, why="Windows lists no GPU of this machine's own")


def collect_win_machine(root, saved, now, state=None, path=None):
    """G15.1 on Windows: the same rows as on Linux, from the Windows layer; busy and the drive and network rates from
    two readings kept between runs as on Linux (never a wait inside a run); what is not read on Windows says so."""
    rows = win_machine_rows(now)
    ifs, disks = fenced(win_interfaces), fenced(win_disks)  # each read once a run, for its row and its counters
    rows["links"], rows["drives"] = fenced(win_links, ifs), fenced(win_drives, disks)
    gpu = fenced(win_gpu_read)
    counters = {"cpu": fenced(win_cpu_counters), "disk": fenced(win_disk_counters, disks),
                "net": fenced(win_net_counters, ifs), "gpu": fenced(win_gpu_counters, gpu)}
    then = (saved or {}).get("at")
    window = (now - then) if isinstance(then, (int, float)) else None
    old = window is not None and window > MAX_WINDOW
    before = {k: (None if old else fenced(_kept, saved, k)) for k in counters}
    win = None if old else window
    close = win is not None and win < MIN_WINDOW  # G3.4: two readings under the window are at the next read

    def held(fn, k, *more):
        if close and counters[k].kind == VALUE and before[k] is not None and before[k].kind == VALUE:
            return Answer(NEXT_READ, why=close_why(win))
        return fenced(fn, before[k], counters[k], *more)
    rows["cpu_busy"] = held(cpu_busy, "cpu")
    rows["disk_rates"] = held(win_disk_rates, "disk", win, rows["drives"])
    rows["net_rates"] = held(net_rates, "net", win, rows["links"])
    busy = None if close else fenced(win_gpu_busy, before["gpu"], counters["gpu"], win)
    adapters = fenced(win_adapters)
    nvidia = adapters.kind == VALUE and any(a.get("vendor_id") == 0x10DE and not a.get("software") for a in adapters.value)
    smi = fenced(read_gpus, root, state, now, path) if nvidia else Answer(NOT_PRESENT, why="Windows lists no NVIDIA GPU")
    rows["gpus"] = fenced(win_gpus, adapters, gpu, busy if isinstance(busy, dict) else None, smi)  # nvidia-smi: only
    # where Windows lists NVIDIA's GPU, so nothing is started on a machine without one
    rows["throttling"] = fenced(win_throttling)
    if saved and not old and window is not None and 0 <= window < MIN_WINDOW:
        keep = saved
    else:
        keep = {"at": now}
        keep.update({k: {n: list(p) for n, p in a.value.items()} for k, a in counters.items() if a.kind == VALUE})
    return rows, keep, win


# ---------------------------------------------------------------- G3.9 GPUs

NVIDIA_FIELDS = ("index", "name", "utilization.gpu", "memory.used", "memory.total", "temperature.gpu", "power.draw",
                 "fan.speed", "clocks.sm", "clocks.max.sm")
NVIDIA_LIMITS = {"GPU Shutdown Temp": "shutdown_c", "GPU Slowdown Temp": "slowdown_c",
                 "GPU Max Operating Temp": "max_operating_c", "GPU T.Limit Temp": "tlimit_c",
                 "GPU Shutdown T.Limit Temp": "shutdown_tlimit_c", "GPU Slowdown T.Limit Temp": "slowdown_tlimit_c",
                 "GPU Max Operating T.Limit Temp": "max_operating_tlimit_c"}
_VENDORS = {"0x10de": "NVIDIA", "0x1002": "AMD", "0x8086": "Intel"}


def _field(v):
    v = v.strip()
    if not v or v.startswith("[") or v in ("N/A", "Unknown Error"):
        return None
    try:
        return float(v)
    except ValueError:
        return v


def nvidia_limits(text):
    """The temperature limits `nvidia-smi -q -d TEMPERATURE` names, per GPU in its order, in ITS OWN terms: absolute
    degrees where the driver gives them, or its T.Limit figures (a newer driver's form), never converted by us."""
    gpus, cur = [], None
    for line in text.split("\n"):
        if line.startswith("GPU ") and ":" in line[4:] and not line.strip().endswith(":"):
            cur = {}
            gpus.append(cur)
            continue
        k, colon, v = line.partition(" : ")
        key = k.strip()
        if cur is not None and colon and key in NVIDIA_LIMITS:
            f = v.strip()
            if f.endswith(" C"):
                try:
                    cur[NVIDIA_LIMITS[key]] = float(f[:-2])
                except ValueError:
                    pass
    return gpus


def nvidia_busy(text):
    """[(the average busy share, over how many seconds)] a GPU, from `nvidia-smi -q -d UTILIZATION`: the driver keeps
    samples of the last seconds itself. utilization.gpu is under one second long: a card at work reads 0% now and
    then. (None, None) where the driver gives no average."""
    out, part, seconds = [], "", None
    for line in text.split("\n"):
        if line.startswith("GPU "):
            out.append((None, None))
        name, sep, x = line.partition(":")
        if not sep:
            part = line.strip()
        elif part == "GPU Utilization Samples" and out:
            word = x.split()
            if name.strip() == "Duration":
                seconds = float(word[0]) if word and word[0].replace(".", "", 1).isdigit() else None
            elif name.strip() == "Avg" and seconds and word and word[0].isdigit():
                out[-1] = (float(word[0]), seconds)
    return out


def read_gpus(root, state=None, now=None, path=None):
    """G3.9: each GPU's busy share, memory, temperature with its own limits, power, fan and clock. NVIDIA's from
    nvidia-smi, the driver's own tool, when it is on the PATH; AMD's and Intel's from the kernel's own files. The
    row names the source that answered. The limits do not change while the machine runs: asked at most hourly."""
    gpus, why, kinds = [], [], []  # kinds: the same, with the tool's own words cut off (G5.11)
    smi = helper("nvidia-smi", NVIDIA_QUERY, path, log_to=state)
    if smi.kind == UNREADABLE:
        why.append(smi.why)
        kinds.append(smi.why.split(": ", 1)[0] if smi.why.startswith("nvidia-smi exit ") else smi.why)
    elif smi.kind == VALUE:
        limits = None
        cache = os.path.join(state, "gpu-limits.json") if state else None
        saved = read_json(cache) if cache else None
        if isinstance(saved, dict) and isinstance(saved.get("at"), (int, float)) and now is not None \
                and 0 <= now - saved["at"] < 3600 and isinstance(saved.get("gpus"), list):
            limits = saved["gpus"]
        else:
            q = helper("nvidia-smi", NVIDIA_LIMITS_ASK, path, log_to=state)
            limits = nvidia_limits(q.value) if q.kind == VALUE else []
            if cache and q.kind == VALUE and now is not None:
                write_whole(cache, json.dumps({"at": now, "gpus": limits}))
        q = helper("nvidia-smi", NVIDIA_BUSY_ASK, path, log_to=state)
        average = nvidia_busy(q.value) if q.kind == VALUE else []
        for line in smi.value.strip().split("\n"):
            f = [x.strip() for x in line.split(",")]
            if len(f) != len(NVIDIA_FIELDS):
                why.append("nvidia-smi: a line not of the asked shape")
                kinds.append(why[-1])
                continue
            v = dict(zip(NVIDIA_FIELDS, (_field(x) for x in f)))
            i = int(v["index"]) if isinstance(v["index"], float) else len(gpus)
            g = {"source": "nvidia-smi", "vendor": "NVIDIA", "name": f[1], "busy": v["utilization.gpu"],
                 "vram_used": v["memory.used"] * 2**20 if isinstance(v["memory.used"], float) else None,
                 "vram_total": v["memory.total"] * 2**20 if isinstance(v["memory.total"], float) else None,
                 "temp_c": v["temperature.gpu"], "power_w": v["power.draw"], "fan": v["fan.speed"],
                 "clock_mhz": v["clocks.sm"], "clock_max_mhz": v["clocks.max.sm"]}
            g.update(limits[i] if i < len(limits) else {})
            if i < len(average) and average[i][0] is not None:
                g["busy"], g["busy_s"] = average[i]
            gpus.append(g)
    cards = list_dir(root, "/sys/class/drm") or []
    for c in cards:
        if not (c.startswith("card") and c[4:].isdigit()):
            continue
        dev = f"/sys/class/drm/{c}/device"
        vendor = _VENDORS.get((_first_line(root, dev + "/vendor") or "").lower())
        if vendor is None or (vendor == "NVIDIA" and smi.kind == VALUE):
            continue
        busy = _num_file(root, dev + "/gpu_busy_percent")
        used = _num_file(root, dev + "/mem_info_vram_used")
        total = _num_file(root, dev + "/mem_info_vram_total")
        if busy[0] == NOT_PRESENT and total[0] == NOT_PRESENT:
            if vendor == "NVIDIA" and smi.kind == NOT_PRESENT:  # where it is there and failed, its own fault says so
                why.append("an NVIDIA GPU, and no nvidia-smi to read it")
                kinds.append(why[-1])
            gpus.append({"source": "kernel", "vendor": vendor, "card": c, "busy": None, "vram_used": None,
                         "vram_total": None, "nothing": True})  # no figure file there: said "no figure" (D65)
            continue
        for name, r in (("gpu_busy_percent", busy), ("mem_info_vram_used", used), ("mem_info_vram_total", total)):
            if r[0] == UNREADABLE:  # there and refused: could not be read, by its file's name (G5.11)
                why.append(f"{c} {name} could not be read")
                kinds.append(why[-1])
        gpus.append({"source": "kernel", "vendor": vendor, "card": c, "busy": busy[1], "vram_used": used[1],
                     "vram_total": total[1], **({"vram_unread": True} if used[0] == UNREADABLE else {})})
    if gpus:
        gpus.sort(key=lambda g: (bool(g.get("nothing")), -(g.get("vram_total") or 0)))  # the strongest first, one with no figure last
        return Answer(VALUE, gpus, why="; ".join(dict.fromkeys(kinds)))  # drawn beside the GPUs (G5.11)
    if why:
        return Answer(UNREADABLE, why="; ".join(why))
    return Answer(NOT_PRESENT, why="no GPU the kernel or nvidia-smi names")


def gpu_band(g):
    """G4.3 for a GPU: against ITS OWN limits as its tool names them, absolute or in T.Limit terms (a T.Limit falls
    as the GPU warms). None where it names neither."""
    if g.get("tlimit_c") is not None and g.get("max_operating_tlimit_c") is not None:
        t, top = g["tlimit_c"], g["max_operating_tlimit_c"]
        if g.get("shutdown_tlimit_c") is not None and t <= g["shutdown_tlimit_c"]:
            return "critical", "its own"
        if t <= top:
            return "hot", "its own"
        return ("warm" if t <= top + 10 else "ok"), "its own"
    if g.get("temp_c") is not None and (g.get("max_operating_c") or g.get("slowdown_c") or g.get("shutdown_c")):
        return heat_band(g["temp_c"], g.get("max_operating_c") or g.get("slowdown_c"), g.get("shutdown_c"))
    return None, None


# ---------------------------------------------------------------- G4 Heat (Linux)

DRIVE_CHIPS = ("nvme", "drivetemp")   # reading these is a command to the drive (G4.4)
DRIVE_CACHE_S = 120.0
# Our own bands, used only where a part reports no limit of its own, and then named as ours (G4.3).
OUR_BANDS_C = (70.0, 85.0)
# G10.19: our own bands for a share (CPU, GPU, memory, swap; the mod's week, 5-hour window and context): green under
# 70%, yellow from 70%, red from 90%. Ours, and said as ours (G8.7); the maintainer's ruling of 2026-12-05.
OUR_PCT_BANDS = (70.0, 90.0)
HEAT_COLOUR = {"ok": "green", "warm": "yellow", "hot": "red", "critical": "red"}


def _num_file(root, path, scale=1.0):
    """A number file: (Answer kind, number or None)."""
    a = read_text(root, path)
    if a.kind != VALUE:
        return a.kind, None
    try:
        return VALUE, int(a.value.strip()) / scale
    except ValueError:
        return UNREADABLE, None


def _hwmon_chips(root):
    names = list_dir(root, "/sys/class/hwmon")
    if names is None:
        return None
    chips = []
    for n in names:
        if n.startswith("hwmon") and n[5:].isdigit():
            chips.append((int(n[5:]), n, _first_line(root, f"/sys/class/hwmon/{n}/name") or n))
    return [c[1:] for c in sorted(chips)]


def _numbered(names, prefix, suffix):
    out = []
    for n in names or ():
        if n.startswith(prefix) and n.endswith(suffix) and n[len(prefix):-len(suffix)].isdigit():
            out.append(int(n[len(prefix):-len(suffix)]))
    return sorted(out)


def _drive_name(root, folder, chip):
    """G4.9: the kernel's name of the drive a drive sensor belongs to, through the sensor's device link (the name the
    Drives rows show), or None. Only folder names are read: never a drive's model or serial number."""
    dev = f"/sys/class/hwmon/{folder}/device"
    if chip == "drivetemp":
        names = list_dir(root, dev + "/block") or []
    else:  # nvme: the controller's folder holds its namespaces, nvme0n1 and so on
        names = [n for n in list_dir(root, dev) or [] if n.startswith("nvme") and "n" in n[4:]
                 and all(x.isdigit() for x in n[4:].split("n", 1)) and n[4:].split("n", 1)[0]]
    return sorted(names)[0] if names else None


def _temps_of(root, folder, chip):
    out = []
    files = list_dir(root, f"/sys/class/hwmon/{folder}") or []
    inputs = _numbered(files, "temp", "_input")
    part = (_drive_name(root, folder, chip) or chip) if chip in DRIVE_CHIPS else chip
    for i in inputs:
        base = f"/sys/class/hwmon/{folder}/temp{i}"
        kind, c = _num_file(root, base + "_input", 1000.0)
        own = _first_line(root, base + "_label")
        row = {"chip": chip, "label": own or f"{chip} {i}", "answer": kind, "c": c,
               "name": f"{part} {own}" if own else part if len(inputs) == 1 else f"{part} {i}",
               "_folder": folder}
        for lim in ("max", "crit", "emergency"):
            if f"temp{i}_{lim}" in files:
                k, v = _num_file(root, f"{base}_{lim}", 1000.0)
                row[lim] = v if k == VALUE and v and v > 0 else None
        out.append(row)
    return out


def _named(rows):
    """G4.9: no two rows read the same: a name that still repeats is told apart by its sensor's folder."""
    seen = {}
    for r in rows:
        seen[r["name"]] = seen.get(r["name"], 0) + 1
    for r in rows:
        folder = r.pop("_folder")
        if seen[r["name"]] > 1:
            r["name"] = f"{r['name']} ({folder})"
    return rows


def read_temperatures(root):
    """G4.1: every temperature the hardware monitors report, each with the limits that part reports of its own.
    Drives are left to read_drive_temperatures (G4.4). A sensor that refuses its read is listed as could not be
    read, never as zero."""
    chips = _hwmon_chips(root)
    if chips is None:
        return Answer(NOT_PRESENT, why="no /sys/class/hwmon")
    out = []
    for folder, chip in chips:
        if chip not in DRIVE_CHIPS:
            out.extend(_temps_of(root, folder, chip))
    return Answer(VALUE, _named(out)) if out else Answer(NOT_PRESENT, why="no temperature in /sys/class/hwmon")


def read_drive_temperatures(root, state, now):
    """G4.4: a drive's temperature is a command to the drive, so one reader at a time and at most every two
    minutes: inside that time the saved answer is handed back with the time it was read. `state` is the folder
    the saved answer lives in (the collector's own, under its lock)."""
    path = os.path.join(state, "drive-temperatures.json")
    saved = read_json(path)
    if isinstance(saved, dict) and isinstance(saved.get("at"), (int, float)) and 0 <= now - saved["at"] < DRIVE_CACHE_S:
        a = saved.get("answer") or {}
        return Answer(a.get("answer", UNREADABLE), a.get("value"), a.get("why", ""), at=saved["at"])
    chips = _hwmon_chips(root)
    if chips is None:
        a = Answer(NOT_PRESENT, why="no /sys/class/hwmon", at=now)
    else:
        out = []
        for folder, chip in chips:
            if chip in DRIVE_CHIPS:
                out.extend(_temps_of(root, folder, chip))
        a = Answer(VALUE, _named(out), at=now) if out else Answer(NOT_PRESENT, why="no drive reports a temperature", at=now)
    write_whole(path, json.dumps({"at": now, "answer": a.as_dict()}))
    return a


def heat_band(c, max_c=None, crit_c=None):
    """G4.3: how near a part is to ITS OWN limit: (band, whose bands). Our fixed bands only where it reports none."""
    if c is None:
        return None, None
    limit = max_c or crit_c
    if limit:
        if crit_c and c >= crit_c:
            return "critical", "its own"
        if c >= limit:
            return "hot", "its own"
        return ("warm" if c >= limit - 10 else "ok"), "its own"
    warm, hot = OUR_BANDS_C
    return ("hot" if c >= hot else "warm" if c >= warm else "ok"), "ours"


def read_zones(root):
    """G4.2: the firmware's thermal zones, each with its temperature and the trip points it names."""
    names = list_dir(root, "/sys/class/thermal")
    if names is None:
        return Answer(NOT_PRESENT, why="no /sys/class/thermal")
    out = []
    for i in _numbered([n + "_" for n in names], "thermal_zone", "_"):
        base = f"/sys/class/thermal/thermal_zone{i}"
        kind, c = _num_file(root, base + "/temp", 1000.0)
        trips = []
        files = list_dir(root, base) or []
        for t in _numbered(files, "trip_point_", "_type"):
            ttype = _first_line(root, f"{base}/trip_point_{t}_type")
            k, tc = _num_file(root, f"{base}/trip_point_{t}_temp", 1000.0)
            if ttype in ("critical", "hot", "passive") and k == VALUE and tc and tc > 0:
                trips.append({"type": ttype, "c": tc})
        out.append({"zone": _first_line(root, base + "/type") or f"zone {i}", "answer": kind, "c": c, "trips": trips})
    return Answer(VALUE, out) if out else Answer(NOT_PRESENT, why="no thermal zones")


def read_fans(root):
    """G4.6: every fan the hardware monitors report, in rpm, and as a share of its own range where it names one.
    Cooling devices that are not fans are not fans."""
    chips = _hwmon_chips(root)
    if chips is None:
        return Answer(NOT_PRESENT, why="no /sys/class/hwmon")
    out = []
    for folder, chip in chips:
        files = list_dir(root, f"/sys/class/hwmon/{folder}") or []
        for i in _numbered(files, "fan", "_input"):
            base = f"/sys/class/hwmon/{folder}/fan{i}"
            kind, rpm = _num_file(root, base + "_input")
            lo = _num_file(root, base + "_min")[1] if f"fan{i}_min" in files else None
            hi = _num_file(root, base + "_max")[1] if f"fan{i}_max" in files else None
            share = round(100.0 * (rpm - (lo or 0)) / (hi - (lo or 0)), 1) if (
                rpm is not None and hi and hi > (lo or 0)) else None
            out.append({"chip": chip, "label": _first_line(root, base + "_label") or f"{chip} fan {i}",
                        "answer": kind, "rpm": rpm, "share": share})
    return Answer(VALUE, out) if out else Answer(NOT_PRESENT, why="no fan reports its speed")


def throttle_counters(root):
    """The CPU's own counts of thermal throttling events, summed over cores: {"all": (core events, package events)}.
    Not present where the CPU keeps none (not every maker, and not in a virtual machine)."""
    names = list_dir(root, "/sys/devices/system/cpu")
    if names is None:
        return Answer(NOT_PRESENT, why="no /sys/devices/system/cpu")
    core = pkg = 0
    seen = False
    for i in _numbered([n + "_" for n in names], "cpu", "_"):
        base = f"/sys/devices/system/cpu/cpu{i}/thermal_throttle"
        for name, add in (("core_throttle_count", "core"), ("package_throttle_count", "pkg")):
            k, v = _num_file(root, f"{base}/{name}")
            if k == NOT_PRESENT:
                continue
            if k != VALUE:
                return Answer(UNREADABLE, why=f"{base}/{name}: could not be read")
            seen = True
            if add == "core":
                core += int(v)
            else:
                pkg += int(v)
    if not seen:
        return Answer(NOT_PRESENT, why="the CPU keeps no throttling counts here")
    return Answer(VALUE, {"all": (core, pkg)})


def throttling(before, now_counts):
    """G4.7: throttling since the last run: the events the CPU counted between the two readings."""
    if now_counts.kind != VALUE:
        return now_counts
    if before is None or before.kind != VALUE or "all" not in before.value:
        return Answer(NEXT_READ, why=FIRST_WHY)
    d = [n - b for n, b in zip(now_counts.value["all"], before.value["all"])]
    if min(d) < 0:
        return Answer(NEXT_READ, why=BACK_WHY)
    return Answer(VALUE, {"core_events": d[0], "package_events": d[1], "throttled": sum(d) > 0})


# ---------------------------------------------------------------- G5 Burning now (Linux)

COMM_LIMIT = 15        # the kernel cuts a program's short name at 15 bytes
TOP_PROGRAMS = 40      # groups kept in the snapshot, the busiest first; the rest are counted
LONG_RUN_S = 86400.0   # "running long" is a day or more: a fact with its number, never a verdict


def started_by(cgroup_text):
    """Who started a process, from its control group: a service, your services, a login session, an app, a
    container or a virtual machine. Read from the unified (v2) line; other on anything else."""
    path = ""
    for line in cgroup_text.split("\n"):
        if line.startswith("0::"):
            path = line[3:].strip()
    if not path:
        return "other"
    low = path.lower()
    if any(k in low for k in ("docker", "containerd", "libpod", "kubepods", "/lxc", "podman")):
        return "container"
    if "machine.slice" in low or "machine-qemu" in low:
        return "virtual machine"
    if low.startswith("/system.slice/"):
        return "service"
    if "/user@" in low and ".service/" in low:
        tail = low.split(".service/", 1)[1]
        if tail.startswith("app.slice/") or tail.startswith("app-"):
            return "app"
        if tail.startswith("session.slice/"):
            return "login session"
        return "your services"
    if "/session-" in low and low.endswith(".scope"):
        return "login session"
    return "other"


ENDED, REFUSED = "ended", "refused"


def _status_text(root, pid):
    """W1: /proc/PID/status as text, or ENDED, or REFUSED. Which is told by the error, never by the read failing: no
    such file, or no such process (ESRCH), is a process that ended between the list and the read; a refusal (EACCES,
    EPERM, as under hidepid=noaccess) or any other error is a process that could not be read, never one that ended."""
    try:
        with open(os.path.join(root, f"proc/{pid}/status"), "rb") as f:
            raw = f.read(READ_CAP + 1)
    except (FileNotFoundError, ProcessLookupError):
        return ENDED
    except OSError:
        return REFUSED
    try:
        return raw.decode("utf-8") if len(raw) <= READ_CAP else REFUSED
    except UnicodeDecodeError:
        return REFUSED


def _status(root, pid):
    """Name and real uid from /proc/PID/status: the two facts read of every process. (None, ENDED) where it ended;
    (None, REFUSED) where it could not be read, a status without both lines included (W1)."""
    text = _status_text(root, pid)
    if text in (ENDED, REFUSED):
        return None, text
    name = uid = None
    for line in text.split("\n"):
        if line.startswith("Name:"):
            name = line[5:].strip()
        elif line.startswith("Uid:"):
            f = line[4:].split()
            uid = int(f[0]) if f and f[0].isdigit() else None
        if name is not None and uid is not None:
            break
    return (name, uid) if name is not None and uid is not None else (None, REFUSED)


def _ids():
    """This process's effective uid and its groups, the primary one included (W1)."""
    return os.geteuid(), set(os.getgroups()) | {os.getegid()}


# W1: the values of /proc's hidepid option, both spellings, and whether each hides other accounts' processes
_HIDEPID = {"0": False, "off": False, "1": True, "noaccess": True, "2": True, "invisible": True,
            "4": True, "ptraceable": True}
OPEN, HIDDEN = "open", "hidden"


def proc_view(root):
    """W1: whether /proc shows this account the processes of other accounts. From /proc/self/mountinfo, the line whose
    mount point is /proc and whose type is proc; where there are several, the last decides (the mount on top). Its
    options hold hidepid= and gid=. Returns (view, why): OPEN with no hidepid, hidepid off, an effective uid of 0, or
    this account in the gid= group; HIDDEN under noaccess, invisible or ptraceable; UNREADABLE where mountinfo cannot
    be read, has no such line, or holds a hidepid this tool does not know. A non-root process holding CAP_SYS_PTRACE
    also sees every process: that world is not read, and it reads hidden here."""
    a = read_text(root, "/proc/self/mountinfo")
    if a.kind != VALUE:
        return UNREADABLE, f"/proc's mount options: {a.why}"
    opts = None
    for line in a.value.split("\n"):
        f = line.split(" ")
        if " - " not in line or len(f) < 6 or f[4] != "/proc":
            continue
        after = line.split(" - ", 1)[1].split(" ")
        if after[0] == "proc":
            opts = f[5].split(",") + (after[2].split(",") if len(after) > 2 else [])
    if opts is None:
        return UNREADABLE, "/proc's mount options: no line for /proc in mountinfo"
    hide = gid = None
    for o in opts:
        if o.startswith("hidepid="):
            hide = o[len("hidepid="):]
        elif o.startswith("gid="):
            gid = o[len("gid="):]
    if hide is None:
        return OPEN, ""
    if hide not in _HIDEPID:
        return UNREADABLE, "/proc's mount options: a hidepid this tool does not know"
    euid, groups = _ids()
    if not _HIDEPID[hide] or euid == 0 or (gid is not None and gid.isdigit() and int(gid) in groups):
        return OPEN, ""
    return HIDDEN, f"/proc hidepid={hide}"


def _program_file(root, pid):
    """Where one process's program lies, by its exe link; None where it was not read. Never kept, shown or logged."""
    try:
        exe = os.readlink(os.path.join(root, f"proc/{pid}/exe"))
    except OSError:
        return None
    return exe[:-len(" (deleted)")] if exe.endswith(" (deleted)") else exe


def _program_name(root, pid, comm, home=None):
    """G5.1: the short name; the program file's name only where the short name was cut at 15 bytes and the file's
    name begins with it (a program file named by its version, such as "2.1.332", never replaces its name); and
    "claude" where the short name is itself that version, for Claude Code's own program alone (D197)."""
    if len(comm.encode()) < COMM_LIMIT:
        return _shown_name(comm, pid, home, lambda p: _program_file(root, p))
    exe = os.path.basename(_program_file(root, pid) or "")
    return exe if exe.startswith(comm) else comm


def read_processes(root, uid, before=None, seconds=None, hz=100, page=4096, home=None):
    """G5.1, G5.4: what is running, grouped by program name. The person's own processes (their uid): CPU now (from
    two readings), CPU since start, memory, age, a terminal or none, who started them, and the facts of G5.4. Every
    other account's processes: counted by program name, and nothing else of them is read (INV3). Never a command
    line, an environment or an open file (INV2). Returns (Answer, ticks to keep for the next run)."""
    names = list_dir(root, "/proc")
    if names is None:
        return Answer(NOT_PRESENT, why="no /proc"), {}
    up = read_uptime(root)
    if up.kind != VALUE:
        return Answer(UNREADABLE, why="no uptime: the ages could not be worked out"), {}
    groups, others, accounts, zombies, total, ticks, unread = {}, {}, set(), 0, 0, {}, 0
    rate_ok = before is not None and seconds is not None and seconds >= MIN_WINDOW
    for n in names:
        if not n.isdigit():
            continue
        name, owner = _status(root, n)
        if owner == ENDED:
            continue  # it ended between the list and the read
        total += 1
        if owner == REFUSED:
            unread += 1  # W1: could not be read, never taken as ended
            continue
        if owner != uid:
            others[name] = others.get(name, 0) + 1
            accounts.add(owner)
            continue
        a = read_text(root, f"/proc/{n}/stat")
        if a.kind != VALUE or ")" not in a.value:
            continue
        comm = a.value[a.value.index("(") + 1:a.value.rindex(")")]
        f = a.value[a.value.rindex(")") + 2:].split()
        try:
            state, ppid, tty = f[0], int(f[1]), int(f[4])
            cpu, start, rss = int(f[11]) + int(f[12]), int(f[19]), int(f[21]) * page
        except (IndexError, ValueError):
            continue
        if state == "Z":
            zombies += 1
        key = f"{n}:{start}"
        ticks[key] = [cpu]
        age = max(0.0, up.value - start / hz)
        prog = _program_name(root, n, comm, home)
        g = groups.setdefault(prog, {"program": prog, "count": 0, "cpu_now": 0.0 if rate_ok else None,
                                     "cpu_since_start": 0.0, "memory": 0, "oldest_s": 0.0, "with_terminal": 0,
                                     "started_by": {}, "long_with_no_terminal": 0, "left_by_starter": 0})
        g["count"] += 1
        g["memory"] += rss
        g["oldest_s"] = max(g["oldest_s"], round(age, 1))
        g["cpu_since_start"] += (cpu / hz) / age * 100.0 if age > 0 else 0.0
        if rate_ok and key in before:
            g["cpu_now"] += max(0, cpu - before[key][0]) / hz / seconds * 100.0
        if tty:
            g["with_terminal"] += 1
        c = read_text(root, f"/proc/{n}/cgroup")
        by = started_by(c.value) if c.kind == VALUE else "other"
        g["started_by"][by] = g["started_by"].get(by, 0) + 1
        if not tty and age >= LONG_RUN_S:
            g["long_with_no_terminal"] += 1
        if ppid == 1 and by not in ("service", "your services", "container", "virtual machine"):
            g["left_by_starter"] += 1
    mine = sorted(groups.values(), key=lambda g: (-(g["cpu_now"] or 0), -g["cpu_since_start"], -g["memory"], g["program"]))
    for g in mine:
        g["cpu_since_start"] = round(g["cpu_since_start"], 1)
        if g["cpu_now"] is not None:
            g["cpu_now"] = round(g["cpu_now"], 1)
    view, view_why = proc_view(root)
    seen = view == OPEN
    value = {"total": total, "zombies": zombies, "mine": mine[:TOP_PROGRAMS], "mine_more": max(0, len(mine) - TOP_PROGRAMS),
             "others": {"accounts": len(accounts) if seen else None,
                        "by_program": dict(sorted(others.items(), key=lambda kv: (-kv[1], kv[0]))) if seen else None,
                        "view": view, "why": view_why, "unread": unread}}
    why = "" if rate_ok else "CPU now needs two readings at least three seconds apart"
    return Answer(VALUE, value, why=why), ticks


# ---------------------------------------------------------------- G5.2 Jobs on a schedule (Linux)

JOBS_EVERY_S = 60.0   # jobs are read at most once a minute, with the slow rows; the snapshot carries the read's time
CRONTAB_EVERY_S = 3600.0  # the person's crontab at most hourly: each listing makes cron write a line to the system log
_CRON_AT = frozenset({"@reboot", "@yearly", "@annually", "@monthly", "@weekly", "@daily", "@midnight", "@hourly"})
_SKIP_WORDS = frozenset({"if", "then", "else", "elif", "do", "!", "command", "{", "("})
_TEST_WORDS = frozenset({"test", "[", "[[", ".", "source", "true", ":", "cd", "fi", "done", "esac", "}", ")"})
# Programs that start another: the one they start is the job's program. The number is how many plain words (a
# duration, a lock file) come before it, after the wrapper's own options.
_WRAPPERS = {"exec": 0, "nohup": 0, "nice": 0, "ionice": 0, "chronic": 0, "env": 0, "time": 0, "timeout": 1,
             "flock": 1}
_UNIT_DIRS = ("/etc/systemd/system", "/run/systemd/system", "/usr/lib/systemd/system", "/lib/systemd/system")
_USER_UNIT_DIRS = ("/etc/systemd/user", "/usr/lib/systemd/user", "/lib/systemd/user")


def _program_of(command):
    """G5.2: the program a job's line starts, and how many steps the line has. Only the name leaves this function:
    the line itself, its arguments and its assignments are dropped here. A step that only tests, sets or moves
    (test, [, cd, ., an assignment, `command -v`) is not the program."""
    import re
    parts = [x for x in re.split(r"&&|\|\||;|\|", command)]
    for part in parts:
        spaced = part.replace("{", " { ").replace("(", " ( ").replace(")", " ) ")
        try:
            import shlex
            words = shlex.split(spaced)
        except ValueError:  # a quote this step does not close (it closes in a later step): split on spaces
            words = spaced.split()
        while words:
            w = words[0]
            if w in _SKIP_WORDS and not (w == "command" and words[1:2] == ["-v"]) or \
                    re.match(r"[A-Za-z_][A-Za-z0-9_]*=", w):
                words.pop(0)
            elif os.path.basename(w) in _WRAPPERS:
                plain = _WRAPPERS[os.path.basename(w)]
                words.pop(0)
                while words and words[0].startswith("-"):
                    opt = words.pop(0)
                    if "=" not in opt and len(opt) == 2 and words and re.fullmatch(r"-?[0-9]+", words[0]):
                        words.pop(0)  # an option's number, as in nice -n 19
                del words[:plain]
            else:
                break
        if not words or words[0] in _TEST_WORDS or words[0] == "command":
            continue
        name = os.path.basename(words[0].strip("'\""))
        return (name if re.fullmatch(r"[A-Za-z0-9._+@-]{1,64}", name) else None), len(parts)
    return None, len(parts)


def _job(schedule, command, source):
    program, steps = _program_of(command)
    row = {"schedule": schedule, "program": program, "from": source}
    if program is None:
        row["why"] = "program not named from its line"
    if steps > 1:
        row["steps"] = steps
    return row


def _cron_lines(text, with_user):
    """(schedule, user or None, command) per job line; environment lines and anything else are not jobs. A count of
    lines that look like neither comes back too, so a line is never silently lost."""
    import re
    out, odd = [], 0
    for line in text.split("\n"):
        t = line.strip()
        if not t or t.startswith("#"):
            continue
        f = t.split(None, 6 if with_user else 5) if not t.startswith("@") else t.split(None, 2 if with_user else 1)
        if t.startswith("@"):
            n = 1
        elif re.match(r"[A-Za-z_][A-Za-z0-9_]*\s*=", t):
            continue  # an environment line: may hold a secret, never read further
        else:
            n = 5
        sched = f[:n]
        ok = len(f) > n + (1 if with_user else 0) and (
            (n == 1 and sched[0] in _CRON_AT) or
            (n == 5 and all(re.fullmatch(r"[0-9*,/-]{1,32}", x) for x in sched[:3]) and
             all(re.fullmatch(r"(?:[0-9*,/-]|[A-Za-z]{3}){1,16}", x) for x in sched[3:]))) and \
            (not with_user or re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.-]{0,31}\$?", f[n]) is not None)
        if not ok:
            odd += 1
            continue
        user = f[n] if with_user else None
        out.append((" ".join(sched), user, f[-1]))
    return out, odd


def _passwd_entry(root, uid):
    a = read_text(root, "/etc/passwd")
    if a.kind == VALUE:
        for line in a.value.split("\n"):
            f = line.split(":")
            if len(f) >= 7 and f[2] == str(uid):
                return f[0], f[5]
    if root == "/":
        import pwd
        try:
            e = pwd.getpwuid(uid)
            return e.pw_name, e.pw_dir
        except KeyError:
            pass
    return None, None


def _home(root, uid, state=None):
    """(the person's home, why not): on Windows, where no account has a user number (uid None, as collect asks there),
    Windows' own answer (win_home: the token's profile folder, never USERPROFILE);
    with a user number, the account database's under the root, as on Linux (a test's planted machine, on any
    system)."""
    if IS_WINDOWS and uid is None:
        a = win_home(state)
        return (a.value, "") if a.kind == VALUE else (None, a.why)
    _, home = _passwd_entry(root, uid)
    return (home, "") if home else (None, "the person's home could not be found")


def _unit_file(root, dirs, name):
    """A unit's text found by its name in the unit folders under root (a link's target is never followed: it names
    a path on the real machine). A template instance falls back to its template."""
    names = [name]
    if "@" in name:
        base, rest = name.split("@", 1)
        names.append(base + "@" + rest[rest.rfind("."):])
    for n in names:
        for d in dirs:
            a = read_text(root, os.path.join(d, n))
            if a.kind == VALUE:
                return a.value
    return None


def _unit_keys(text, keys):
    out = {}
    for line in text.split("\n"):
        t = line.strip()
        if "=" in t and not t.startswith(("#", ";")):
            k, v = t.split("=", 1)
            if k.strip() in keys and k.strip() not in out:
                out[k.strip()] = v.strip()
    return out


def _timers(root, dirs, wants):
    """Enabled timers: the names linked in a timers.target.wants folder, each with its schedule and its service's
    program. A service's start line is read for the program's name and dropped here."""
    import re
    rows = []
    for w in wants:
        for n in list_dir(root, w) or []:
            if not n.endswith(".timer"):
                continue
            t = _unit_file(root, dirs, n)
            if t is None:
                rows.append({"schedule": None, "program": None, "from": "timer", "why": "its unit file is not found"})
                continue
            k = _unit_keys(t, ("OnCalendar", "OnBootSec", "OnStartupSec", "OnUnitActiveSec", "OnUnitInactiveSec",
                               "OnActiveSec", "Unit"))
            words = {"OnCalendar": "{}", "OnBootSec": "{} after boot", "OnStartupSec": "{} after start",
                     "OnUnitActiveSec": "every {}", "OnUnitInactiveSec": "{} after the last run ended",
                     "OnActiveSec": "{} after the timer started"}
            sched = "; ".join(words[x].format(k[x]) for x in words
                              if x in k and re.fullmatch(r"[0-9A-Za-z *:,./~_+-]{1,64}", k[x]))
            svc = k.get("Unit") if re.fullmatch(r"[A-Za-z0-9:_.@\\-]{1,128}", k.get("Unit", "")) else n[:-6] + ".service"
            st = _unit_file(root, dirs, svc)
            start = _unit_keys(st, ("ExecStart",)).get("ExecStart", "") if st else ""
            row = _job(sched or None, start.lstrip("-@:+!|"), "timer")
            if not st:
                row["why"] = "its service's unit file is not found"
            elif not sched:
                row["why"] = "its schedule could not be read"
            rows.append(row)
    return rows


def _crontab_now(path, now):
    """The person's own table through `crontab -l`, read for each job's schedule and program and dropped here."""
    import re
    tab = helper("crontab", CRONTAB_ASK, path=path)
    out = {"at": now, "rows": [], "odd": 0, "said": ""}
    if tab.kind == VALUE:
        lines, out["odd"] = _cron_lines(tab.value, False)
        out["rows"] = [_job(sched, command, "your crontab") for sched, _, command in lines]
    elif tab.kind == NOT_PRESENT:
        out["said"] = "no crontab program on this machine"
    elif not re.match(r"crontab exit 1: no crontab for ", tab.why):
        out["said"] = "your crontab could not be read (" + tab.why.split(":")[0] + ")"  # its words can carry a line
    return out


def _read_jobs_now(root, uid, path, tab=None, now=None):
    import re
    name, home = _passwd_entry(root, uid)
    mine, system, others, odd, unread = [], [], 0, 0, []
    for src, with_user in [("/etc/crontab", True)] + [(f"/etc/cron.d/{n}", True) for n in list_dir(root, "/etc/cron.d") or []
                                                       if not n.startswith(".") and "~" not in n]:
        a = read_text(root, src, empty_ok=True)
        if a.kind != VALUE:
            if a.kind == UNREADABLE:
                unread.append(src)
            continue
        lines, n_odd = _cron_lines(a.value, with_user)
        odd += n_odd
        for sched, user, command in lines:
            if user == "root":
                system.append(_job(sched, command, "cron"))
            elif name is not None and user == name:
                mine.append(_job(sched, command, "cron"))
            else:
                others += 1
    for every in ("hourly", "daily", "weekly", "monthly"):
        for n in list_dir(root, f"/etc/cron.{every}") or []:
            if not n.startswith(".") and n != "placeholder" and re.fullmatch(r"[A-Za-z0-9_-]{1,64}", n):
                system.append({"schedule": every, "program": n, "from": "cron"})
    system += _timers(root, _UNIT_DIRS, ["/etc/systemd/system/timers.target.wants"])
    user_dirs = ((os.path.join(home, ".config/systemd/user"),) if home else ()) + _USER_UNIT_DIRS
    user_wants = ([os.path.join(home, ".config/systemd/user/timers.target.wants")] if home else []) + \
        ["/etc/systemd/user/timers.target.wants"]
    mine += _timers(root, user_dirs, user_wants)
    if tab is None:
        tab = _crontab_now(path, now)
    mine += tab["rows"]
    odd += tab["odd"]
    tab_said = tab["said"]
    value = {"mine": mine, "system": system, "others": others}
    if tab.get("at") is not None and not tab_said:  # G5.11: "read" only where the table answered (or there is none)
        value["crontab_at"] = tab["at"]
    if tab_said:
        value["crontab_said"] = tab_said  # one of the tool's fixed texts, with the error's kind only
    if unread:
        value["unread"] = unread  # the system's cron files that could not be read, by their fixed paths
    if odd:
        value["lines_not_read"] = odd
    why = "; ".join([f"{x}: could not be read" for x in unread] + ([tab_said] if tab_said else []))
    return Answer(VALUE, value, why=why), tab


def read_jobs(root, uid, state=None, now=None, path=None):
    """G5.2: jobs on a schedule, each with its schedule and its program's name, never its line (row D24). The
    person's own, the system's (root's cron and the system's timers), and another account's as a count. Read at most
    once a minute; inside the minute the saved read answers, with the time it was made. The person's crontab is asked
    at most once an hour (each listing makes cron write one line to the system log), its rows kept with their time."""
    cache = os.path.join(state, "jobs.json") if state else None
    saved = read_json(cache) if cache else None
    if isinstance(saved, dict) and isinstance(saved.get("at"), (int, float)) and now is not None and \
            0 <= now - saved["at"] < JOBS_EVERY_S and isinstance(saved.get("value"), dict):
        return Answer(VALUE, saved["value"], why=saved.get("why", ""), at=saved["at"])
    tab = saved.get("tab") if isinstance(saved, dict) else None
    if not (isinstance(tab, dict) and isinstance(tab.get("at"), (int, float)) and now is not None and
            0 <= now - tab["at"] < CRONTAB_EVERY_S and isinstance(tab.get("rows"), list)):
        tab = None
    a, tab = _read_jobs_now(root, uid, path, tab, now)
    if now is not None:
        a.at = now
        if cache:
            write_whole(cache, json.dumps({"at": now, "value": a.value, "why": a.why, "tab": tab}))
    return a


# ---------------------------------------------------------------- G5.3 Listening servers (Linux)

NAME_EVERY_S = 60.0     # the person's own servers are named at most once a minute (with the slow rows)
NAME_LIMIT_S = 1.0      # and within this time; past it, the rest read "not named in time"


def _addr_scope(hexaddr):
    """Loopback, all interfaces, or one address, from a socket table's hex address."""
    import ipaddress
    h = hexaddr.split(":")[0]
    try:
        if len(h) == 8:
            ip = ipaddress.IPv4Address(bytes.fromhex(h)[::-1])
        elif len(h) == 32:
            raw = b"".join(bytes.fromhex(h[i:i + 8])[::-1] for i in range(0, 32, 8))
            ip = ipaddress.IPv6Address(raw)
            if ip.ipv4_mapped:
                ip = ip.ipv4_mapped
        else:
            return None
    except ValueError:
        return None
    if ip.is_unspecified:
        return "all interfaces"
    if ip.is_loopback:
        return "loopback"
    return "one address"


def listening_sockets(root):
    """Listening TCP sockets from /proc/net/tcp and tcp6: (port, scope, uid, inode). Nothing of a process is opened."""
    out, seen_any = [], False
    for table in ("/proc/net/tcp", "/proc/net/tcp6"):
        a = read_text(root, table)
        if a.kind == NOT_PRESENT:
            continue
        if a.kind != VALUE:
            return a
        seen_any = True
        for line in a.value.split("\n")[1:]:
            f = line.split()
            if len(f) < 10 or f[3] != "0A" or not f[7].isdigit() or not f[9].isdigit():
                continue
            scope = _addr_scope(f[1])
            try:
                port = int(f[1].rsplit(":", 1)[1], 16)
            except (IndexError, ValueError):
                continue
            if scope:
                out.append((port, scope, int(f[7]), int(f[9])))
    if not seen_any:
        return Answer(NOT_PRESENT, why="no /proc/net/tcp")
    return Answer(VALUE, out)


def _name_sockets(root, uid, inodes, deadline, home=None):
    """G5.3 (a to g): tie the person's own listening sockets to their programs by the socket entries of the person's
    OWN processes' open-file links. A link's text is dropped in the statement after the one that read it, which keeps
    only a socket's number from it; an
    error is named by its class only; nothing else of a process is opened. Returns ({inode: program}, late)."""
    names, late = {}, False
    pids = list_dir(root, "/proc") or []
    for n in pids:
        if not n.isdigit():
            continue
        if time.monotonic() > deadline:
            late = True
            break
        name, owner = _status(root, n)
        if owner != uid or name is None:
            continue
        fd_dir = os.path.join(root, f"proc/{n}/fd")
        try:
            entries = os.listdir(fd_dir)
        except OSError:  # gone, or refused: its servers read "could not be named"
            continue
        for e in entries:
            try:
                ino = os.readlink(os.path.join(fd_dir, e))
                ino = int(ino[8:-1]) if ino.startswith("socket:[") and ino.endswith("]") else None
            except (OSError, ValueError):
                ino = None
            if ino is not None and ino in inodes and ino not in names:
                names[ino] = _program_name(root, n, name, home)
        if len(names) == len(inodes):
            break
    return names, late


def read_listening(root, uid, state=None, now=None, limit=NAME_LIMIT_S, home=None):
    """G5.3: local servers listening: port and scope (loopback, all interfaces, one address). The person's own name
    their program; another account's are a count (D25). Names are looked for only when the person has a listening
    socket of their own, at most once a minute, within a time limit."""
    socks = listening_sockets(root)
    if socks.kind != VALUE:
        return socks
    mine, others = {}, set()
    for port, scope, owner, inode in socks.value:
        if owner != uid:
            others.add((port, scope, owner))
            continue
        key = (port, scope)
        if key not in mine:
            mine[key] = inode
    cache = os.path.join(state, "listening-names.json") if state else None
    saved = read_json(cache) if cache else None
    fresh = isinstance(saved, dict) and isinstance(saved.get("at"), (int, float)) and now is not None and \
        0 <= now - saved["at"] < NAME_EVERY_S and isinstance(saved.get("names"), dict)
    names, late, asked = {}, False, False
    if mine:
        if fresh:
            names = {int(k): v for k, v in saved["names"].items() if str(k).isdigit()}
        else:
            asked = True
            names, late = _name_sockets(root, uid, set(mine.values()), time.monotonic() + limit, home)
            if cache and now is not None:
                write_whole(cache, json.dumps({"at": now, "names": {str(k): v for k, v in names.items()}}))
    rows = []
    for (port, scope), inode in sorted(mine.items()):
        r = {"port": port, "scope": scope, "program": names.get(inode)}
        if r["program"] is None:
            r["why"] = ("program not named in time" if late else "program could not be named" if asked
                        else "program not named yet (named at most once a minute)")
        rows.append(r)
    return Answer(VALUE, {"mine": rows, "others": len(others)})


# ---------------------------------------------------------------- G5.8 to G5.10 Burning now on a Mac

def _mac_seconds(text):
    """ps's `time` ([[dd-]hh:]mm:ss.cc, minutes may pass 59) and `etime` ([[dd-]hh:]mm:ss) in seconds; None if not."""
    days, _, rest = text.rpartition("-")
    parts = rest.split(":")
    try:
        n = float(parts[-1])
        for i, p in enumerate(reversed(parts[:-1])):
            n += int(p) * (60 if i == 0 else 3600)
        return n + (int(days) * 86400 if days else 0)
    except ValueError:
        return None


CLAUDE_VERSIONS = ".local/share/claude/versions"  # D168: where Claude Code's own installer keeps its program, one file a version


def _mac_program_path(pid):
    """D168: where one process's program lies, by the system's own proc_pidpath (no program is started); None where it
    could not be read. Asked only for the person's own processes named by a version number; never kept, shown or logged."""
    try:
        import ctypes
        lib = ctypes.CDLL("/usr/lib/libproc.dylib")
        lib.proc_pidpath.argtypes, lib.proc_pidpath.restype = [ctypes.c_int, ctypes.c_char_p, ctypes.c_uint32], ctypes.c_int
        buf = ctypes.create_string_buffer(4096)  # PROC_PIDPATHINFO_MAXSIZE
        n = lib.proc_pidpath(pid, buf, len(buf))
        return os.fsdecode(buf.raw[:n]) if n > 0 else None
    except (ImportError, OSError, AttributeError, ValueError):
        return None


def _shown_name(prog, pid, home, path_of):
    """D168, D197: "claude" for a process named by a version number only where its program is that very file in Claude Code's
    own versions folder under the person's home; any other, and one whose path was not read, keeps the system's name."""
    import re
    if not home or not re.fullmatch(r"\d+\.\d+\.\d+", prog):
        return prog
    own, path = os.path.join(home, CLAUDE_VERSIONS, prog), path_of(pid)
    # as the home is written, and as it leads: the home, or a folder of it, may be a link
    mine = {os.path.normpath(p) for p in (own, os.path.join(os.path.realpath(home), CLAUDE_VERSIONS, prog), os.path.realpath(own))}
    return "claude" if path and os.path.normpath(path) in mine else prog


def mac_processes(root, uid, now, before=None, seconds=None, said=None, home=None, path_of=None):
    """G5.8: what is running on a Mac, from one start of ps, grouped as on Linux, by `ucomm`: the system's own short
    name for each program (cut by it at 16 characters), not `comm`, which showed a process's first argument in the
    CI control. Of the person's own processes named by a version number the program's path is looked at for one answer
    (is it Claude Code's own? D168) and dropped; no path is kept, logged or shown. A line that is not the form (a name
    holding a slash among them) is passed over, its words nowhere. Who started a process, and whether its starter left it, are not read on
    a Mac. Returns (Answer, ticks to keep for the next run).
    `said`: the run's one answer of ps, where handed it (Agents reads the same answer, G6.4)."""
    a = said if said is not None else mac_ask(root, "ps")
    if a.kind != VALUE:
        return a, {}
    groups, others, accounts, zombies, total, ticks = {}, {}, set(), 0, 0, {}
    rate_ok = before is not None and seconds is not None and seconds >= MIN_WINDOW
    for line in a.value.split("\n"):
        f = line.split(None, 8)
        if len(f) < 9 or not (f[0].isdigit() and f[1].isdigit() and f[2].isdigit() and f[7].isdigit()):
            continue
        cpu, age = _mac_seconds(f[5]), _mac_seconds(f[6])
        prog = _ucomm(f[8])
        if cpu is None or age is None or prog is None:
            continue
        total += 1
        if int(f[2]) != uid:
            others[prog] = others.get(prog, 0) + 1
            accounts.add(int(f[2]))
            continue
        if f[4].startswith("Z"):
            zombies += 1
        key = f"{f[0]}:{prog}"
        ticks[key] = [round(cpu * 100)]
        prog = _shown_name(prog, int(f[0]), home, path_of or _mac_program_path)
        tty = f[3] not in ("??", "-")
        g = groups.setdefault(prog, {"program": prog, "count": 0, "cpu_now": 0.0 if rate_ok else None,
                                     "cpu_since_start": 0.0, "memory": 0, "oldest_s": 0.0, "with_terminal": 0,
                                     "started_by": None, "long_with_no_terminal": 0, "left_by_starter": None})
        g["count"] += 1
        g["memory"] += int(f[7]) * 1024
        g["oldest_s"] = max(g["oldest_s"], round(age, 1))
        g["cpu_since_start"] += cpu / age * 100.0 if age > 0 else 0.0
        if rate_ok and key in before:
            g["cpu_now"] += max(0, cpu * 100 - before[key][0]) / 100 / seconds * 100.0
        if tty:
            g["with_terminal"] += 1
        elif age >= LONG_RUN_S:
            g["long_with_no_terminal"] += 1
    if not total:
        return Answer(UNREADABLE, why="ps: no line in its form"), {}
    mine = sorted(groups.values(), key=lambda g: (-(g["cpu_now"] or 0), -g["cpu_since_start"], -g["memory"], g["program"]))
    for g in mine:
        g["cpu_since_start"] = round(g["cpu_since_start"], 1)
        if g["cpu_now"] is not None:
            g["cpu_now"] = round(g["cpu_now"], 1)
    value = {"total": total, "zombies": zombies, "mine": mine[:TOP_PROGRAMS], "mine_more": max(0, len(mine) - TOP_PROGRAMS),
             "others": {"accounts": len(accounts), "by_program": dict(sorted(others.items(), key=lambda kv: (-kv[1], kv[0])))}}
    why = "" if rate_ok else "CPU now needs two readings at least three seconds apart"
    return Answer(VALUE, value, why=why), ticks


FILETIME_EPOCH = 11644473600  # seconds from 1601, Windows' FILETIME start, to 1970
WIN_NOT_YET = "not read on Windows by this build yet"
# G15.1: Windows' performance counters (pdh.dll), by their English paths
PDH_FMT_DOUBLE, PDH_FMT_NOCAP100 = 0x00000200, 0x00008000
PDH_MORE_DATA, PDH_NO_DATA = 0x800007D2, 0x800007D5
PDH_CSTATUS_NO_OBJECT, PDH_CSTATUS_NO_COUNTER = 0xC0000BB8, 0xC0000BB9
PDH_CANNOT_READ_NAME_STRINGS = 0xC0000BC8
PDH_CSTATUS_NO_MACHINE = 0x800007D0  # "the computer could not be reached": Windows 10's answer over ssh (D179)
WIN_ZONES_HP = r"\Thermal Zone Information(*)\High Precision Temperature"  # tenths of a kelvin
WIN_ZONES_K = r"\Thermal Zone Information(*)\Temperature"                 # whole kelvins
WIN_GPU_RUN = r"\GPU Engine(*)\Running Time"            # 100 ns of work per process and engine, since it started
WIN_GPU_DED = r"\GPU Adapter Memory(*)\Dedicated Usage"  # bytes of the adapter's own memory in use now
WIN_COUNTER_ALWAYS = r"\System\System Up Time"          # every Windows has it: whether this logon reads counters at all
WIN_PERF_LIMIT = r"\Processor Information(_Total)\% Performance Limit"     # 100 = the CPU's speed is not limited now
# D179, D180: what Windows did not give, by the code it answered; no cause is named, for none was read. No
# "; " inside: a GPU row joins its reasons with it, and the terminal and the page part them there
WIN_COUNTERS_REFUSED = "Windows did not give these counters to this sign-in (PDH 0xc0000bc8, seen when read over ssh)"
WIN_COUNTERS_NOT_GIVEN = ("Windows did not give these counters to this sign-in (PDH 0x800007d0, seen when read over "
                          "ssh on Windows 10)")
# D114: the same reason in a form that fits 80 columns with its indent and brackets, for the terminal; the snapshot
# keeps the long form, for the page
WIN_COUNTERS_REFUSED_SHORT = "Windows did not give counters to this sign-in (PDH 0xc0000bc8)"
WIN_COUNTERS_NOT_GIVEN_SHORT = "Windows did not give counters to this sign-in (PDH 0x800007d0)"
# D178: a sample of a GPU's own counters Windows marks not valid (the layer gives it as None); fits 80 columns whole
WIN_GPU_SAMPLE_BAD = "Windows marked a sample of its GPU counters not valid"


def win_processes(now, before=None, seconds=None):
    """G15.1 (slice two): what is running on Windows, grouped as on Linux and a Mac, from the Windows layer's process
    list: each process's program name (Windows' own image name, never a path), start, CPU time and working set; never
    its command line, environment or memory (the maintainer's ruling of 2026-12-04). Whose it is reads in three
    answers: this account's; another account's, counted by program name and nothing else of it read (INV3); or could
    not be read, counted apart. A terminal, a starter and defunct processes are not things Windows keeps as Linux
    does: said by None, never 0. Returns (Answer, ticks to keep for the next run)."""
    try:
        listed = _win().process_list()
        me = _win().token()[0]
    except OSError as e:
        return Answer(UNREADABLE, why=f"the process list could not be read ({type(e).__name__})"), {}
    groups, others, accounts, unread, total, ticks = {}, {}, set(), 0, 0, {}
    rate_ok = before is not None and seconds is not None and seconds >= MIN_WINDOW
    for p in listed:
        name = p.get("name")
        if not p.get("pid") or not name:
            continue  # the idle count (number 0) is no process
        prog = clean(name)
        try:
            sid = _win().account(p["pid"])
        except ProcessLookupError:
            continue  # it ended between the list and the read
        except OSError:
            sid = None
        total += 1
        if sid != me:
            others[prog] = others.get(prog, 0) + 1
            if sid is None:
                unread += 1
            else:
                accounts.add(sid)
            continue
        cpu = p["cpu"] / 10_000_000
        age = max(0.0, now - (p["created"] / 10_000_000 - FILETIME_EPOCH))
        key = f"{p['pid']}:{p['created']}"
        ticks[key] = [round(cpu * 100)]
        g = groups.setdefault(prog, {"program": prog, "count": 0, "cpu_now": 0.0 if rate_ok else None,
                                     "cpu_since_start": 0.0, "memory": 0, "oldest_s": 0.0, "with_terminal": None,
                                     "started_by": None, "long_with_no_terminal": None, "left_by_starter": None})
        g["count"] += 1
        g["memory"] += p["memory"]
        g["oldest_s"] = max(g["oldest_s"], round(age, 1))
        g["cpu_since_start"] += cpu / age * 100.0 if age > 0 else 0.0
        if rate_ok and key in before:
            g["cpu_now"] += max(0, cpu * 100 - before[key][0]) / 100 / seconds * 100.0
    if not total:
        return Answer(UNREADABLE, why="Windows listed no process"), {}
    mine = sorted(groups.values(), key=lambda g: (-(g["cpu_now"] or 0), -g["cpu_since_start"], -g["memory"], g["program"]))
    for g in mine:
        g["cpu_since_start"] = round(g["cpu_since_start"], 1)
        if g["cpu_now"] is not None:
            g["cpu_now"] = round(g["cpu_now"], 1)
    value = {"total": total, "zombies": None, "mine": mine[:TOP_PROGRAMS], "mine_more": max(0, len(mine) - TOP_PROGRAMS),
             "others": {"accounts": len(accounts), "by_program": dict(sorted(others.items(), key=lambda kv: (-kv[1], kv[0]))),
                        "account_unread": unread}}
    why = "" if rate_ok else "CPU now needs two readings at least three seconds apart"
    return Answer(VALUE, value, why=why), ticks


def _text_scope(text):
    """Loopback, all interfaces, or one address, from an address as text."""
    import ipaddress
    try:
        ip = ipaddress.ip_address(text)
    except ValueError:
        return None
    if getattr(ip, "ipv4_mapped", None):
        ip = ip.ipv4_mapped
    return "all interfaces" if ip.is_unspecified else "loopback" if ip.is_loopback else "one address"


def win_listening():
    """G15.1 (slice two), by the rule of G5.3: this account's own listening servers by port, scope and program name;
    another account's counted, one per port, scope and account, and nothing else of them read (INV3). Whose a server
    is reads in three answers: this account's, another account's, or could not be read (counted apart). The table
    is Windows' own; a program is named from the process list's image name, never a path or a command line."""
    try:
        socks = _win().tcp_listeners()
        me = _win().token()[0]
    except OSError as e:
        return Answer(UNREADABLE, why=f"the listening table could not be read ({type(e).__name__})")
    mine, others, unread, accounts = {}, set(), set(), {}
    for addr, port, pid in socks:
        scope = _text_scope(addr)
        if scope is None:
            continue
        if pid not in accounts:
            try:
                accounts[pid] = _win().account(pid)
            except ProcessLookupError:
                accounts[pid] = False  # it ended between the table and the read: not counted
            except OSError:
                accounts[pid] = None
        sid = accounts[pid]
        if sid is False:
            continue
        if sid is None:
            unread.add((port, scope, pid))
        elif sid != me:
            others.add((port, scope, sid))
        else:
            mine.setdefault((port, scope), pid)
    names = {}
    if mine:
        try:
            names = {p["pid"]: p["name"] for p in _win().process_list() if p.get("pid")}
        except OSError:
            names = None
    rows = []
    for (port, scope), pid in sorted(mine.items()):
        name = (names or {}).get(pid)
        r = {"port": port, "scope": scope, "program": clean(name) if name else None}
        if r["program"] is None:
            r["why"] = "program could not be named"
        rows.append(r)
    return Answer(VALUE, {"mine": rows, "others": len(others), "unread": len(unread)})


def _saved_read(cache, now, every):
    saved = read_json(cache) if cache else None
    if isinstance(saved, dict) and isinstance(saved.get("at"), (int, float)) and now is not None and \
            0 <= now - saved["at"] < every and isinstance(saved.get("value"), dict):
        return saved
    return None


MAC_NAMES_SAID = "program names are not read on a Mac"


def mac_listening(root, state, now):
    """G5.9: the person's own listening TCP servers on a Mac, from lsof at most once a minute: of each name field
    only the port and the scope; nothing of any process. Only this account's are asked for (-a -u, its own number)."""
    cache = os.path.join(state, "listening-mac.json") if state else None
    saved = _saved_read(cache, now, NAME_EVERY_S)
    if saved:
        return Answer(VALUE, saved["value"], at=saved["at"])
    a = mac_ask(root, "lsof")
    if a.kind == UNREADABLE and a.why in ("lsof exit 1" + MAC_QUIET, "lsof exit 1" + MAC_WARNED):  # none listed (G5.12)
        text = ""
    elif a.kind != VALUE:
        return a
    else:
        text = a.value
    seen = set()
    for line in text.split("\n"):
        if not line.startswith("n"):
            continue  # the process's id line, and anything else, dropped here
        addr, _, port = line[1:].rpartition(":")
        if not port.isdigit() or not addr:
            continue
        scope = "all interfaces" if addr == "*" else "loopback" if addr in ("127.0.0.1", "[::1]", "localhost") \
            else "one address"
        seen.add((int(port), scope))
    value = {"mine": [{"port": p, "scope": sc, "program": None, "why": MAC_NAMES_SAID} for p, sc in sorted(seen)],
             "others": None}
    if cache and now is not None:
        write_whole(cache, json.dumps({"at": now, "value": value}))
    return Answer(VALUE, value, at=now)


MAC_JOB_FOLDERS = (("~/Library/LaunchAgents", "your launch agents", "mine"),
                   ("/Library/LaunchAgents", "launch agents", "system"),
                   ("/Library/LaunchDaemons", "launch daemons", "system"))
_CALENDAR_KEYS = ("Month", "Day", "Weekday", "Hour", "Minute")


def _read_bytes(root, path):
    """A file's bytes up to the cap, in three answers; over the cap is could not be read, never parsed in part."""
    full = os.path.join(root, path.lstrip("/"))
    try:
        with open(full, "rb") as f:
            data = f.read(READ_CAP + 1)
    except FileNotFoundError:
        return Answer(NOT_PRESENT, why="not there")
    except OSError as e:
        return Answer(UNREADABLE, why=type(e).__name__)
    if len(data) > READ_CAP:
        return Answer(UNREADABLE, why="over 1 MiB")
    return Answer(VALUE, data)


def _launchd_job(data):
    """G5.10: the label, the schedule and the program's last part; every other key is dropped here."""
    import plistlib
    d = plistlib.loads(data)
    if not isinstance(d, dict):
        raise ValueError("not a dict")
    every, cal = d.get("StartInterval"), d.get("StartCalendarInterval")
    if not isinstance(every, int) and not isinstance(cal, (dict, list)):
        return None  # no schedule: not a job on a schedule
    if isinstance(every, int):
        schedule = f"every {human_time(every)}"
    else:
        cals = cal if isinstance(cal, list) else [cal]
        words = []
        for c in cals[:3]:
            if isinstance(c, dict):
                words.append(" ".join(f"{k} {c[k]}" for k in _CALENDAR_KEYS if isinstance(c.get(k), int)))
        schedule = ("calendar " + "; ".join(w for w in words if w)).strip()
    prog = d.get("Program")
    if not isinstance(prog, str):
        args = d.get("ProgramArguments")
        prog = args[0] if isinstance(args, list) and args and isinstance(args[0], str) else None
    label = d.get("Label") if isinstance(d.get("Label"), str) else None
    return {"schedule": schedule, "program": prog.rstrip("/").rsplit("/", 1)[-1] if prog else None,
            "label": clean(label)[:120] if label else None}


def mac_jobs(root, state, now):
    """G5.10: jobs on a schedule on a Mac, from the launchd files of three folders (never launchctl), at most once a
    minute. The person's crontab is not read on a Mac."""
    cache = os.path.join(state, "jobs-mac.json") if state else None
    fresh = _saved_read(cache, now, JOBS_EVERY_S)
    if fresh:
        return Answer(VALUE, fresh["value"], at=fresh["at"])
    out = {"mine": [], "system": [], "others": None}
    for folder, said, side in MAC_JOB_FOLDERS:
        where = os.path.expanduser(folder) if folder.startswith("~") else folder
        names = list_dir(root, where) or []
        for n in sorted(names):
            if not n.endswith(".plist"):
                continue
            b = _read_bytes(root, f"{where}/{n}")
            if b.kind != VALUE:
                if b.kind == UNREADABLE:
                    out[side].append({"schedule": None, "program": None, "label": None, "from": said,
                                      "why": f"{clean(n)[:80]} could not be read ({b.why})"})
                continue
            try:
                job = _launchd_job(b.value)
            except Exception as e:  # noqa: BLE001  a file that does not parse is named by the error's class only
                out[side].append({"schedule": None, "program": None, "label": None, "from": said,
                                  "why": f"{clean(n)[:80]} could not be read ({type(e).__name__})"})
                continue
            if job:
                out[side].append(dict(job, **{"from": said}))
    out["crontab"] = None  # G5.10: the person's crontab is not read on a Mac
    if cache and now is not None:
        write_whole(cache, json.dumps({"at": now, "value": out}))
    return Answer(VALUE, out, at=now)


_TASK_WORDS = {"LogonTrigger": "at sign-in", "BootTrigger": "at start-up", "IdleTrigger": "when idle",
               "EventTrigger": "on an event", "RegistrationTrigger": "when registered",
               "SessionStateChangeTrigger": "on a session change"}
_ISO_SPAN = r"P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?"  # an ISO 8601 span, as a task's repetition


def _task_trigger_words(t):
    """One trigger of a task in words; its other elements (an event's query among them) are never read."""
    import re
    kind = t.tag
    if kind == "TimeTrigger":
        span = re.fullmatch(_ISO_SPAN, (t.findtext("Repetition/Interval") or "").strip())
        if span and any(span.groups()):
            dd, hh, mm, ss = (int(x or 0) for x in span.groups())
            return f"every {human_time(dd * 86400 + hh * 3600 + mm * 60 + ss)}"
        return "repeating" if t.find("Repetition") is not None else "once"
    if kind == "CalendarTrigger":
        start = (t.findtext("StartBoundary") or "").strip()
        at = f" at {start[11:16]}" if re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d.*", start) else ""
        for by, one, many, every in (("ScheduleByDay", "daily", "days", "DaysInterval"),
                                     ("ScheduleByWeek", "weekly", "weeks", "WeeksInterval")):
            if t.find(by) is not None:
                n = (t.findtext(f"{by}/{every}") or "1").strip()
                return (one if n in ("", "1") or not n.isdigit() else f"every {int(n)} {many}") + at
        return "monthly" + at if t.find("ScheduleByMonth") is not None or \
            t.find("ScheduleByMonthDayOfWeek") is not None else "on a calendar" + at
    return _TASK_WORDS.get(kind, "on a trigger")


_WINDOWS_TASKS = "\\microsoft\\windows"  # the Task Scheduler's folder that Windows keeps its own jobs in
_STARTS_WHAT_IT_IS_TOLD = {"cmd", "powershell", "powershell_ise", "pwsh", "wscript", "cscript", "mshta", "bash", "wsl"}


def _task_windows_own(folder, actions, windows):
    """Row D208: whether a job is Windows' own, so that it may stand under one line with the others of its kind: the
    Task Scheduler listed it in Windows' own folder, and each thing it does starts a Windows component or a program
    inside the Windows folder (`windows`). Whatever else it may be is a no, and the job stays listed: a program from
    anywhere else, or by its name alone; a shell, which starts what it is told; a program handed a path outside the
    Windows folder, or started in a folder outside it; a folder that was not read. The arguments and the folder it starts
    in are looked at for that one answer and dropped."""
    import re
    at = str(folder or "").lower()
    if not actions or not (at == _WINDOWS_TASKS or at.startswith(_WINDOWS_TASKS + "\\")):
        return False
    roots = ["%windir%\\", "%systemroot%\\"]
    if re.match(r"[A-Za-z]:\\[^\\]", windows or ""):
        roots.append(windows.rstrip("\\").lower() + "\\")

    def inside(path):
        """The parts of a path under the Windows folder; none where it is not there, climbs out, or is Windows' place for
        what is temporary."""
        path = path.strip().strip('"').strip().replace("/", "\\").lower()
        root = next((r for r in roots if (path + "\\").startswith(r)), None)
        parts = (path + "\\")[len(root):].rstrip("\\").split("\\") if root else []
        bad = ".." in parts or parts[:1] == ["temp"] or re.search("[:%]", "".join(parts))
        return [] if bad else parts

    for a in actions:
        if a.tag == "ComHandler":
            continue
        if a.tag != "Exec":
            return False
        parts = inside(a.findtext("Command") or "")
        if not parts or not all(parts) or parts[-1].rsplit(".", 1)[0] in _STARTS_WHAT_IT_IS_TOLD:
            return False
        started_in = (a.findtext("WorkingDirectory") or "").strip()  # a file named by its name alone may be found there
        if started_in and not inside(started_in):
            return False
        handed = (a.findtext("Arguments") or "").replace("/", "\\").lower()
        for r in roots:
            handed = handed.replace(r, "")
        if re.search(r"[a-z]:\\|\\\\|\.\.|%", handed):
            return False
    return True


def _task_job(data, folder=None, windows=None):
    """G15.1, slice two: one scheduled task's definition (Windows' own XML of it), named as a job is on Linux and a
    Mac: the task's name, its triggers in words, and the last part of the program's path in its first action that
    starts one. The arguments, the folder it starts in, a component's data, the description and the author are never
    kept: the parse drops them here. A task turned off, or with no trigger on, is no job on a schedule (None). A
    definition that names a document type or entities, or is over the cap, is refused before the parse."""
    import re
    import xml.etree.ElementTree as ET
    if len(data) > READ_CAP:
        raise ValueError("over 1 MiB")
    text = data.decode("utf-16") if data[:2] in (b"\xff\xfe", b"\xfe\xff") else data.decode("utf-8")
    if "<!DOCTYPE" in text or "<!ENTITY" in text:
        raise ValueError("names a document type")
    root = ET.fromstring(re.sub(r"\A\s*<\?xml[^>]*\?>", "", text))
    for el in root.iter():
        el.tag = el.tag.rsplit("}", 1)[-1]
    if (root.findtext("Settings/Enabled") or "").strip() == "false":
        return None
    triggers = [t for t in root.findall("Triggers/*") if (t.findtext("Enabled") or "").strip() != "false"]
    if not triggers:
        return None
    words = list(dict.fromkeys(_task_trigger_words(t) for t in triggers))
    schedule = "; ".join(words[:3]) + (f"; and {len(words) - 3} more" if len(words) > 3 else "")
    actions = root.findall("Actions/*")
    execs = [a for a in actions if a.tag == "Exec"]
    job = {"schedule": schedule, "program": None, "label": None, "as": None}
    uri = (root.findtext("RegistrationInfo/URI") or "").strip()
    if uri:
        job["label"] = clean(uri)[:120]
    who = root.find("Principals/Principal")
    if who is not None:
        job["as"] = (who.findtext("UserId") or who.findtext("GroupId") or "").strip() or None
    if not execs:
        job["why"] = "starts a Windows component, not a program" if actions else "starts nothing"
    else:
        command = (execs[0].findtext("Command") or "").strip().strip('"').strip()
        program = re.split(r"[\\/]", command)[-1] if command else ""
        if program:
            job["program"] = clean(program)[:120]
        else:
            job["why"] = "the program could not be named"
    if len(actions) > 1:
        job["steps"] = len(actions)  # as a Linux line with more steps says how many (G5.2)
    if _task_windows_own(folder, actions, windows):
        job["windows"] = True  # row D208
    return job


def _task_side(who, me):
    """Whose a task is, by the account its definition names (its principal), as read_jobs sorts a cron line: this
    account's; the system's (a service account or a group Windows itself makes, as root's lines are on Linux);
    another person's account (one a machine or domain made, S-1-5-21-...); or None, could not be read (no account
    named, or one named by a name, which this read does not look up)."""
    if not who:
        return None
    if who == me:
        return "mine"
    if who.startswith("S-1-5-21-"):
        return "others"
    if who.startswith("S-1-"):
        return "system"
    return None


def win_jobs(state, now):
    """G15.1, slice two: jobs on a schedule on Windows, from the definitions of the scheduled tasks this account can
    read, at most once a minute. Whose each is reads in three answers (G15.1, as for a process): this account's are
    drawn by name, schedule and program; the system's the same, as root's are on Linux; another account's counted and
    nothing else of them kept; a task whose definition or account could not be read counted apart. A list that
    cannot be read at all is said, never no tasks."""
    cache = os.path.join(state, "jobs-windows.json") if state else None
    fresh = _saved_read(cache, now, JOBS_EVERY_S)
    if fresh:
        return Answer(VALUE, fresh["value"], at=fresh["at"])
    try:
        me = WIN.token()[0]
        defs = WIN.task_definitions()
    except OSError as e:
        return Answer(UNREADABLE, why=f"the scheduled tasks could not be read ({type(e).__name__})")
    out = {"mine": [], "system": [], "others": 0, "tasks_unread": 0}
    for one in defs:
        if isinstance(one, BaseException):
            out["tasks_unread"] += 1
            continue
        try:
            job = _task_job(one[1], one[0], os.environ.get("SystemRoot"))
        except Exception:  # noqa: BLE001  a definition that does not parse: counted, never a byte of it said
            out["tasks_unread"] += 1
            continue
        if job is None:
            continue
        side = _task_side(job.pop("as"), me)
        if side is None:
            out["tasks_unread"] += 1
        elif side == "others":
            out["others"] += 1
        else:
            if side == "mine":
                job.pop("windows", None)  # this account's own is never one of Windows' own
            out[side].append(dict(job, **{"from": "your scheduled tasks" if side == "mine" else "scheduled tasks"}))
    if cache and now is not None:
        write_whole(cache, json.dumps({"at": now, "value": out}))
    return Answer(VALUE, out, at=now)


# ---------------------------------------------------------------- G2 The collector and its snapshot

NAME = "windstorm-machine-dashboard"
FORMAT = 1               # the snapshot's format number; a reader refuses one it does not know
INTERVAL = 5.0           # seconds: a snapshot younger than this is fresh (G2.7)
MAX_WINDOW = 600.0       # seconds: kept counters older than this make no rate; the next run starts a new window
LOG_LIMIT = 256 * 1024   # bytes: the log is cut to its newer half past this


def state_folder():
    """The skill's own folder under the person's home: the system's data folder for the person. On Windows under
    LOCALAPPDATA, in three answers (G15.2): there; not set or empty, or no folder, a stop with words (never the home
    folder in its place); could not be read, said so."""
    if IS_WINDOWS:
        import stat as st_
        base = os.environ.get("LOCALAPPDATA")
        nothing = "nothing was read or made"
        if not base:
            raise NoPlace(f"LOCALAPPDATA is not set, so the dashboard has no folder of its own here; {nothing}. "
                          "Next: start it from a session of your own Windows account, where Windows sets LOCALAPPDATA")
        try:
            folder = st_.S_ISDIR(os.stat(base).st_mode)
        except (FileNotFoundError, NotADirectoryError):
            folder = False
        except OSError as e:
            raise NoPlace(f"LOCALAPPDATA ({base}) could not be read ({type(e).__name__}); {nothing}. Next: ask "
                          "again once that folder can be read by your account")
        if not folder:
            raise NoPlace(f"LOCALAPPDATA ({base}) is not a folder; {nothing}. Next: LOCALAPPDATA must name your "
                          "account's local application data folder")
        return os.path.join(base, NAME)
    if sys.platform == "darwin":
        return os.path.join(os.path.expanduser("~"), "Library", "Application Support", NAME)
    base = os.environ.get("XDG_DATA_HOME") or os.path.join(os.path.expanduser("~"), ".local", "share")
    return os.path.join(base, NAME)


class NotOurs(Exception):
    """The state folder is not the person's own, whose it is could not be read, or it could not be made (G2.10).
    `made` names the error's class when the folder could not be made."""

    def __init__(self, folder, made="", why=""):
        super().__init__(folder)
        self.made, self.why = made, why


class Word(str):
    """A run's one word, with the tool's own reason beside it where there is one (the word compares as itself)."""

    def __new__(cls, word, why=""):
        w = super().__new__(cls, word)
        w.why = why
        return w


def _refused(e):
    """G15.2: "refused", with why the folder could not be made and whose it is: every command says the same words."""
    word = Word("refused", e.made)
    word.cause = e.why
    return word


def _owner(path):
    return os.stat(path).st_uid


# G15.1 (slice two): the Task Scheduler's read calls, by name: (the call's slot in its interface's table, as taskschd.h
# orders them after IUnknown's three and IDispatch's four; its arguments after the object). Each name is in one
# interface only. No call that runs, ends, makes, changes or removes a task is here, and the layer reaches the Task
# Scheduler through this table alone.
_TASK_CALLS = {
    "Release": (2, ()),                                              # IUnknown
    "GetFolder": (7, ("void_p", "out")),                             # ITaskService: the root folder, by a BSTR path
    "Connect": (10, ("variant",) * 4),                               # ITaskService: this machine, this account
    "GetFolders": (10, ("long", "out")),                             # ITaskFolder: its folders
    "get_Path": (8, ("out",)),                                       # ITaskFolder: where it stands, a BSTR
    "GetTasks": (14, ("long", "out")),                               # ITaskFolder: its tasks (1: the hidden ones too)
    "get_Count": (7, ("long_out",)),                                 # either collection
    "get_Item": (8, ("variant", "out")),                             # either collection, from 1
    "get_Xml": (20, ("out",)),                                       # IRegisteredTask: its definition, a BSTR
}


class CountersNotGiven(OSError):
    """D179: Windows ended the add of the one counter every Windows keeps with "the computer could not be reached"
    (0x800007D0): it gave this sign-in no counter. No refusal was read, so this is no PermissionError."""


class _Win:
    """G15.2: the tool's one Windows layer, by ctypes against advapi32 and kernel32, the W calls alone (a path is
    text, never bytes of a code page). Each failure is an OSError of Windows' own error, never an absence."""

    def __init__(self):
        import ctypes
        from ctypes import wintypes as w
        self.c = ctypes
        a = self.adv = ctypes.WinDLL("advapi32", use_last_error=True)
        k = self.k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k.GetCurrentProcess.restype = w.HANDLE
        k.CloseHandle.argtypes = [w.HANDLE]
        k.LocalFree.argtypes = [ctypes.c_void_p]
        a.OpenProcessToken.argtypes = [w.HANDLE, w.DWORD, ctypes.POINTER(w.HANDLE)]
        a.GetTokenInformation.argtypes = [w.HANDLE, ctypes.c_int, ctypes.c_void_p, w.DWORD, ctypes.POINTER(w.DWORD)]
        a.ConvertSidToStringSidW.argtypes = [ctypes.c_void_p, ctypes.POINTER(w.LPWSTR)]
        a.GetNamedSecurityInfoW.argtypes = [w.LPCWSTR, ctypes.c_int, w.DWORD] + [ctypes.POINTER(ctypes.c_void_p)] * 5
        a.GetNamedSecurityInfoW.restype = w.DWORD
        self.w = w

    def _error(self, code=None):
        return self.c.WinError(self.c.get_last_error() if code is None else code)

    def _sid(self, psid):
        out = self.w.LPWSTR()
        if not self.adv.ConvertSidToStringSidW(psid, self.c.byref(out)):
            raise self._error()
        try:
            return out.value
        finally:
            self.k32.LocalFree(self.c.cast(out, self.c.c_void_p))

    def _token_sid(self, handle, kind):
        c, w = self.c, self.w
        need = w.DWORD()
        self.adv.GetTokenInformation(handle, kind, None, 0, c.byref(need))
        buf = c.create_string_buffer(max(need.value, 8))
        if not self.adv.GetTokenInformation(handle, kind, buf, len(buf), c.byref(need)):
            raise self._error()
        return self._sid(c.c_void_p.from_buffer(buf).value)  # TOKEN_USER and TOKEN_OWNER start with the SID's address

    def _open_token(self, process):
        h = self.w.HANDLE()
        if not self.adv.OpenProcessToken(process, 0x0008, self.c.byref(h)):  # TOKEN_QUERY
            raise self._error()
        return h

    def token(self):
        """This process's token: (its user's SID, the SID it gives new objects as their owner)."""
        h = self._open_token(self.k32.GetCurrentProcess())
        try:
            return self._token_sid(h, 1), self._token_sid(h, 4)  # TokenUser, TokenOwner
        finally:
            self.k32.CloseHandle(h)

    def owner(self, path):
        """The owner SID of a file or folder."""
        c = self.c
        owner, sd = c.c_void_p(), c.c_void_p()
        err = self.adv.GetNamedSecurityInfoW(path, 1, 0x1, c.byref(owner), None, None, None, c.byref(sd))
        if err:
            raise self._error(err)
        try:
            return self._sid(owner.value)
        finally:
            self.k32.LocalFree(sd)

    def profile(self):
        """This token's profile folder: Windows' own answer (GetUserProfileDirectoryW on this process's own token)."""
        c, w = self.c, self.w
        ue = c.WinDLL("userenv", use_last_error=True)
        ue.GetUserProfileDirectoryW.argtypes = [w.HANDLE, w.LPWSTR, c.POINTER(w.DWORD)]
        ue.GetUserProfileDirectoryW.restype = w.BOOL
        h = self._open_token(self.k32.GetCurrentProcess())
        try:
            size = w.DWORD(0)
            ue.GetUserProfileDirectoryW(h, None, c.byref(size))  # asks the length the folder's name needs
            buf = c.create_unicode_buffer(max(size.value, 1))
            if not ue.GetUserProfileDirectoryW(h, buf, c.byref(size)):
                raise self._error()
            return buf.value
        finally:
            self.k32.CloseHandle(h)

    def job(self, process):
        """D88: a job object that holds a started helper's tree (process: its Popen) from now on, ended whole when its last handle closes
        (KILL_ON_JOB_CLOSE), so the tool's own end ends that tree too; the handle is never inherited. The calls are
        declared here, at their first use. A failure is an OSError of Windows' own error; the job is then closed."""
        c, k, w = self.c, self.k32, self.w
        if not self.__dict__.get("_job_declared"):
            k.CreateJobObjectW.argtypes = [c.c_void_p, w.LPCWSTR]
            k.CreateJobObjectW.restype = w.HANDLE
            k.SetInformationJobObject.argtypes = [w.HANDLE, c.c_int, c.c_void_p, w.DWORD]
            k.AssignProcessToJobObject.argtypes = [w.HANDLE, w.HANDLE]
            k.TerminateJobObject.argtypes = [w.HANDLE, w.UINT]
            self._job_declared = True

        class Basic(c.Structure):
            _fields_ = [("PerProcessUserTimeLimit", c.c_int64), ("PerJobUserTimeLimit", c.c_int64),
                        ("LimitFlags", w.DWORD), ("MinimumWorkingSetSize", c.c_size_t),
                        ("MaximumWorkingSetSize", c.c_size_t), ("ActiveProcessLimit", w.DWORD),
                        ("Affinity", c.c_size_t), ("PriorityClass", w.DWORD), ("SchedulingClass", w.DWORD)]

        class Extended(c.Structure):
            _fields_ = [("BasicLimitInformation", Basic), ("IoInfo", c.c_uint64 * 6),
                        ("ProcessMemoryLimit", c.c_size_t), ("JobMemoryLimit", c.c_size_t),
                        ("PeakProcessMemoryUsed", c.c_size_t), ("PeakJobMemoryUsed", c.c_size_t)]
        h = k.CreateJobObjectW(None, None)  # no security attributes: the handle is not inherited
        if not h:
            raise self._error()
        try:
            info = Extended()
            info.BasicLimitInformation.LimitFlags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
            if not k.SetInformationJobObject(h, 9, c.byref(info), c.sizeof(info)):  # JobObjectExtendedLimitInformation
                raise self._error()
            if not k.AssignProcessToJobObject(h, int(process._handle)):
                raise self._error()
        except BaseException:
            k.CloseHandle(h)
            raise
        return h

    def end_job(self, h):
        """Ends every process the job holds; True where Windows says it did."""
        return bool(self.k32.TerminateJobObject(h, 1))

    def close(self, h):
        self.k32.CloseHandle(h)

    def _open_process(self, pid):
        """A process opened for limited query alone. Its calls are declared here, at their first use, never with the
        layer: the tool's own folder work (its token, a folder's owner) looks up nothing that reads the machine."""
        k, w = self.k32, self.w
        if "OpenProcess" not in self.__dict__.get("_declared", ()):
            k.OpenProcess.argtypes = [w.DWORD, w.BOOL, w.DWORD]
            k.OpenProcess.restype = w.HANDLE
            k.QueryFullProcessImageNameW.argtypes = [w.HANDLE, w.DWORD, w.LPWSTR, self.c.POINTER(w.DWORD)]
            self._declared = ("OpenProcess", "QueryFullProcessImageNameW")
        return k.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION

    def process(self, pid):
        """(the account SID, the image path) of a process; ProcessLookupError where there is none of that number,
        PermissionError where this account may not look."""
        c, w = self.c, self.w
        h = self._open_process(pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            code = c.get_last_error()
            if code == 87:  # ERROR_INVALID_PARAMETER: no process has that number
                raise ProcessLookupError(pid)
            raise self._error(code)
        try:
            t = self._open_token(h)
            try:
                sid = self._token_sid(t, 1)
            finally:
                self.k32.CloseHandle(t)
            size = w.DWORD(32768)
            buf = c.create_unicode_buffer(size.value)
            if not self.k32.QueryFullProcessImageNameW(h, 0, buf, c.byref(size)):
                raise self._error()
            return sid, buf.value
        finally:
            self.k32.CloseHandle(h)

    # G15.1 (slice two): what is running, by program name and times alone
    def process_list(self):
        """Every process as Windows lists it, from NtQuerySystemInformation (its process class, 5): each one's number,
        image name (Windows' own short name, never a path), start (FILETIME), CPU time (user and kernel, in 100 ns)
        and working set. Nothing more is taken from the list: never a command line, an environment or memory."""
        c = self.c

        class Entry(c.Structure):
            _fields_ = [("next", c.c_uint32), ("threads", c.c_uint32), ("private_ws", c.c_int64),
                        ("hard_faults", c.c_uint32), ("threads_high", c.c_uint32), ("cycles", c.c_uint64),
                        ("created", c.c_int64), ("user", c.c_int64), ("kernel", c.c_int64),
                        ("name_len", c.c_uint16), ("name_max", c.c_uint16), ("name", c.c_void_p),
                        ("priority", c.c_int32), ("pid", c.c_void_p), ("parent", c.c_void_p),
                        ("handles", c.c_uint32), ("session", c.c_uint32), ("key", c.c_void_p),
                        ("peak_vm", c.c_size_t), ("vm", c.c_size_t), ("faults", c.c_uint32),
                        ("peak_ws", c.c_size_t), ("ws", c.c_size_t)]
        query = c.WinDLL("ntdll").NtQuerySystemInformation
        size = 1 << 20
        for _ in range(8):  # the list grows between the asking and the answer: ask again with room to spare
            buf = c.create_string_buffer(size)
            got = c.c_uint32()
            status = query(5, buf, size, c.byref(got)) & 0xFFFFFFFF
            if status != 0xC0000004:  # STATUS_INFO_LENGTH_MISMATCH
                break
            size = max(size * 2, got.value + (1 << 16))
        if status:
            raise OSError(errno.EIO, f"NtQuerySystemInformation: status {status:#x}")
        out, at = [], 0
        while True:
            e = Entry.from_buffer(buf, at)
            out.append({"pid": e.pid or 0, "name": c.wstring_at(e.name, e.name_len // 2) if e.name else "",
                        "created": e.created, "cpu": e.user + e.kernel, "memory": e.ws})
            if not e.next:
                return out
            at += e.next

    def tcp_listeners(self):
        """Every listening TCP socket, IPv4 and IPv6, as (local address as text, port, owning process number), from
        GetExtendedTcpTable (its owner-pid listener table, 3): Windows' own list; no process is opened."""
        import ipaddress
        c = self.c
        ip = c.WinDLL("iphlpapi")

        class Row4(c.Structure):
            _fields_ = [(k, c.c_uint32) for k in ("state", "local", "port", "remote", "rport", "pid")]

        class Row6(c.Structure):
            _fields_ = [("local", c.c_ubyte * 16), ("scope", c.c_uint32), ("port", c.c_uint32),
                        ("remote", c.c_ubyte * 16), ("rscope", c.c_uint32), ("rport", c.c_uint32),
                        ("state", c.c_uint32), ("pid", c.c_uint32)]
        out = []
        for family, row in ((2, Row4), (23, Row6)):  # AF_INET, AF_INET6
            size = c.c_uint32(0)
            err = ip.GetExtendedTcpTable(None, c.byref(size), False, family, 3, 0)
            for _ in range(8):  # the table grows between the asking and the answer: ask again with room to spare
                buf = c.create_string_buffer(size.value + 4096)
                size = c.c_uint32(len(buf))
                err = ip.GetExtendedTcpTable(buf, c.byref(size), False, family, 3, 0)
                if err != 122:  # ERROR_INSUFFICIENT_BUFFER
                    break
            if err:
                raise self._error(err)
            n = c.c_uint32.from_buffer(buf).value
            for r in (row * n).from_buffer(buf, 4):
                v = r.port & 0xFFFF  # the port in network order in the low two bytes
                port = ((v & 0xFF) << 8) | (v >> 8)
                addr = ipaddress.IPv4Address(r.local.to_bytes(4, "little")) if family == 2 else \
                    ipaddress.IPv6Address(bytes(r.local))
                out.append((str(addr), port, r.pid))
        return out

    def tcp_connections(self):
        """G9.5: every IPv4 TCP connection as (local address, local port, remote address, remote port, state, owning
        process number), from GetExtendedTcpTable (its owner-pid connections table, 4): Windows' own list; no process
        is opened."""
        c = self.c
        ip = c.WinDLL("iphlpapi")

        class Row(c.Structure):
            _fields_ = [(k, c.c_uint32) for k in ("state", "local", "port", "remote", "rport", "pid")]

        def port(v):  # the port in network order in the low two bytes
            v &= 0xFFFF
            return ((v & 0xFF) << 8) | (v >> 8)

        def addr(v):
            return ".".join(str(b) for b in v.to_bytes(4, "little"))
        size = c.c_uint32(0)
        err = ip.GetExtendedTcpTable(None, c.byref(size), False, 2, 4, 0)  # AF_INET, TCP_TABLE_OWNER_PID_CONNECTIONS
        for _ in range(8):  # the table grows between the asking and the answer: ask again with room to spare
            buf = c.create_string_buffer(size.value + 4096)
            size = c.c_uint32(len(buf))
            err = ip.GetExtendedTcpTable(buf, c.byref(size), False, 2, 4, 0)
            if err != 122:  # ERROR_INSUFFICIENT_BUFFER
                break
        if err:
            raise self._error(err)
        n = c.c_uint32.from_buffer(buf).value
        return [(addr(r.local), port(r.port), addr(r.remote), port(r.rport), r.state, r.pid)
                for r in (Row * n).from_buffer(buf, 4)]

    # G15.1 (slice two): the scheduled tasks, from the Task Scheduler's own interface
    def _variant(self, number=None):
        """A VARIANT, empty or a number (VT_I4); its type made once, so every call's argument is of the one type."""
        c = self.c
        if not hasattr(self, "_Variant"):
            class Value(c.Union):
                _fields_ = [("long", c.c_int32), ("room", c.c_void_p * 2)]

            class Variant(c.Structure):
                _fields_ = [("vt", c.c_ushort), ("r1", c.c_ushort), ("r2", c.c_ushort), ("r3", c.c_ushort),
                            ("v", Value)]
            self._Variant = Variant
        v = self._Variant()
        if number is not None:
            v.vt, v.v.long = 3, number  # VT_I4
        return v

    def _vcall(self, obj, name, *args):
        """One call of the Task Scheduler's, by its name in _TASK_CALLS; a failing HRESULT is an OSError of it."""
        c = self.c
        slot, kinds = _TASK_CALLS[name]
        types = {"void_p": c.c_void_p, "out": c.POINTER(c.c_void_p), "long": c.c_int32,
                 "long_out": c.POINTER(c.c_int32), "variant": type(self._variant())}  # the one type
        table = c.cast(c.c_void_p(obj), c.POINTER(c.POINTER(c.c_void_p))).contents
        hr = c.WINFUNCTYPE(c.c_long, c.c_void_p, *(types[k] for k in kinds))(table[slot])(obj, *args)
        if name != "Release" and hr < 0:
            hr &= 0xFFFFFFFF
            raise self._error(hr & 0xFFFF) if hr >> 16 == 0x8007 else OSError(errno.EIO, f"{name}: HRESULT {hr:#x}")
        return hr

    def task_definitions(self):
        """Each scheduled task's definition this account may read, as Windows' own XML of it (UTF-8 bytes), with the
        folder it is listed in before it (None where that was not said; row D208), from the
        Task Scheduler's own interface: every folder, the hidden tasks too, at most 4096. The interface answers a
        standard account where the definitions' own folder cannot be listed (seen on a Windows 11 laptop,
        2026-12-04). A definition refused, or a folder whose tasks or folders could not be listed, is the error
        it raised, in the list's place of it. Nothing of a task but its definition is asked."""
        c = self.c
        ole, oa = c.WinDLL("ole32"), c.WinDLL("oleaut32")
        oa.SysAllocString.restype, oa.SysAllocString.argtypes = c.c_void_p, [c.c_wchar_p]
        oa.SysFreeString.argtypes = [c.c_void_p]
        ole.CoInitializeEx.argtypes = [c.c_void_p, c.c_uint32]
        ole.CoCreateInstance.argtypes = [c.c_void_p, c.c_void_p, c.c_uint32, c.c_void_p, c.POINTER(c.c_void_p)]
        ole.CLSIDFromString.argtypes = [c.c_wchar_p, c.c_void_p]
        started = (ole.CoInitializeEx(None, 0) & 0xFFFFFFFF) in (0, 1)  # COINIT_MULTITHREADED; S_OK or S_FALSE
        held, out = [], []

        def obj():
            p = c.c_void_p()
            held.append(p)
            return p

        def count(coll):
            n = c.c_int32()
            self._vcall(coll, "get_Count", c.byref(n))
            return n.value

        try:
            clsid, iid = (c.c_ubyte * 16)(), (c.c_ubyte * 16)()
            ole.CLSIDFromString("{0F87369F-A4E5-4CFC-BD3E-73E6154572DD}", c.byref(clsid))  # the Task Scheduler
            ole.CLSIDFromString("{2FABA4C7-4DA9-4013-9697-20CC3FD40F85}", c.byref(iid))    # its service interface
            svc = obj()
            hr = ole.CoCreateInstance(c.byref(clsid), None, 1, c.byref(iid), c.byref(svc)) & 0xFFFFFFFF  # CLSCTX_INPROC_SERVER
            if hr >> 31:
                raise self._error(hr & 0xFFFF) if hr >> 16 == 0x8007 else OSError(errno.EIO, f"HRESULT {hr:#x}")
            empty = self._variant()
            self._vcall(svc.value, "Connect", empty, empty, empty, empty)
            root, path = obj(), oa.SysAllocString("\\")
            try:
                self._vcall(svc.value, "GetFolder", path, c.byref(root))
            finally:
                oa.SysFreeString(path)
            folders = [root]
            while folders and len(out) < 4096:
                folder = folders.pop()
                where, at = None, c.c_void_p()
                try:
                    self._vcall(folder.value, "get_Path", c.byref(at))
                    where = c.wstring_at(at.value) if at.value else None
                except OSError:
                    pass  # not said: no job of it is called Windows' own
                finally:
                    if at.value:
                        oa.SysFreeString(at)
                try:
                    tasks = obj()
                    self._vcall(folder.value, "GetTasks", 1, c.byref(tasks))  # TASK_ENUM_HIDDEN
                    for i in range(1, min(count(tasks.value), 4096 - len(out)) + 1):
                        task, xml = obj(), c.c_void_p()
                        try:
                            self._vcall(tasks.value, "get_Item", self._variant(i), c.byref(task))
                            self._vcall(task.value, "get_Xml", c.byref(xml))
                            out.append((where, c.wstring_at(xml.value).encode("utf-8") if xml.value else b""))
                        except OSError as e:
                            out.append(e)
                        finally:
                            if xml.value:
                                oa.SysFreeString(xml)
                except OSError as e:
                    out.append(e)
                try:
                    subs = obj()
                    self._vcall(folder.value, "GetFolders", 0, c.byref(subs))
                    for i in range(1, count(subs.value) + 1):
                        sub = obj()
                        self._vcall(subs.value, "get_Item", self._variant(i), c.byref(sub))
                        folders.append(sub)
                except OSError as e:
                    out.append(e)
            return out
        finally:
            for p in reversed(held):
                if p.value:
                    self._vcall(p.value, "Release")
            if started:
                ole.CoUninitialize()

    def account(self, pid):
        """The account SID of a process, from its token, the process opened for limited query alone;
        ProcessLookupError where there is none of that number, PermissionError where this account may not look."""
        h = self._open_process(pid)
        if not h:
            code = self.c.get_last_error()
            if code == 87:  # ERROR_INVALID_PARAMETER: no process has that number
                raise ProcessLookupError(pid)
            raise self._error(code)
        try:
            t = self._open_token(h)
            try:
                return self._token_sid(t, 1)
            finally:
                self.k32.CloseHandle(t)
        finally:
            self.k32.CloseHandle(h)

    # G15.1: the machine's own counts, each one call
    def version(self):
        """(major, minor, build) from RtlGetVersion, which no compatibility setting bends."""
        c, w = self.c, self.w

        class Info(c.Structure):
            _fields_ = [("size", w.DWORD), ("major", w.DWORD), ("minor", w.DWORD), ("build", w.DWORD),
                        ("platform", w.DWORD), ("csd", w.WCHAR * 128)]
        info = Info()
        info.size = c.sizeof(Info)
        status = c.WinDLL("ntdll").RtlGetVersion(c.byref(info))
        if status:
            raise OSError(errno.EIO, f"RtlGetVersion: status {status & 0xFFFFFFFF:#x}")
        return info.major, info.minor, info.build

    def reg(self, key, name):
        """A text value under HKEY_LOCAL_MACHINE; None where the key or the value is not there."""
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, key) as k:
                v, kind = winreg.QueryValueEx(k, name)
        except FileNotFoundError:
            return None
        return v if isinstance(v, str) else None

    def uptime_ms(self):
        self.k32.GetTickCount64.restype = self.c.c_uint64
        return self.k32.GetTickCount64()

    def processors(self):
        self.k32.GetActiveProcessorCount.restype = self.w.DWORD
        self.k32.GetActiveProcessorCount.argtypes = [self.w.WORD]
        return self.k32.GetActiveProcessorCount(0xFFFF)  # ALL_PROCESSOR_GROUPS

    def memory(self):
        c, w = self.c, self.w

        class Status(c.Structure):
            _fields_ = [("length", w.DWORD), ("load", w.DWORD)] + [(n, c.c_uint64) for n in (
                "total", "available", "page_total", "page_available", "virtual_total", "virtual_available", "ext")]
        m = Status()
        m.length = c.sizeof(Status)
        if not self.k32.GlobalMemoryStatusEx(c.byref(m)):
            raise self._error()
        return {"total": m.total, "available": m.available}

    def core_times(self):
        """[(idle, kernel, user)] per processor, in 100 ns, from NtQuerySystemInformation (its processor performance
        class, 8); kernel time holds idle time."""
        c = self.c

        class Times(c.Structure):
            _fields_ = [(n, c.c_int64) for n in ("idle", "kernel", "user", "dpc", "interrupt")] + [("count", c.c_uint32)]
        buf = (Times * 256)()
        got = c.c_uint32()
        status = c.WinDLL("ntdll").NtQuerySystemInformation(8, c.byref(buf), c.sizeof(buf), c.byref(got))
        if status:
            raise OSError(errno.EIO, f"NtQuerySystemInformation: status {status & 0xFFFFFFFF:#x}")
        return [(t.idle, t.kernel, t.user) for t in buf[:got.value // c.sizeof(Times)]]

    DRIVE_KINDS = {2: "removable", 3: "fixed", 4: "remote", 5: "cdrom", 6: "ramdisk"}

    def drives(self):
        """[(root, kind)] of every drive letter, by GetLogicalDriveStringsW and GetDriveTypeW (no drive is touched)."""
        c = self.c
        buf = c.create_unicode_buffer(1024)
        n = self.k32.GetLogicalDriveStringsW(len(buf), buf)
        if not n:
            raise self._error()
        roots = [r for r in buf[:n].split("\0") if r]
        return [(r, self.DRIVE_KINDS.get(self.k32.GetDriveTypeW(r), "unknown")) for r in roots]

    def space(self, root):
        """(size, free to this account) of a drive, in bytes."""
        c = self.c
        free, total = c.c_uint64(), c.c_uint64()
        if not self.k32.GetDiskFreeSpaceExW(root, c.byref(free), c.byref(total), None):
            raise self._error()
        return total.value, free.value

    def fs_name(self, root):
        c = self.c
        name = c.create_unicode_buffer(64)
        if not self.k32.GetVolumeInformationW(root, None, 0, None, None, None, name, len(name)):
            raise self._error()
        return name.value or None

    def power(self):
        """(mains line, battery flags, percent) from GetSystemPowerStatus; 255 is Windows' own "unknown"."""
        c = self.c

        class Status(c.Structure):
            _fields_ = [("ac", c.c_ubyte), ("flag", c.c_ubyte), ("percent", c.c_ubyte), ("saver", c.c_ubyte),
                        ("left", c.c_uint32), ("full", c.c_uint32)]
        st = Status()
        if not self.k32.GetSystemPowerStatus(c.byref(st)):
            raise self._error()
        return st.ac, st.flag, st.percent

    def counters(self, paths, wait_s=0.0):
        """G15.1: Windows' performance counters, each asked by its ENGLISH path (PdhAddEnglishCounterW), so a Windows in
        any language answers alike: {path: [(instance, value)]}, a value None where Windows marks that instance's
        reading bad. A counter this Windows does not keep: its path is missing from the answer. Collected once, or
        twice wait_s apart for a rate. PermissionError where Windows does not give their names (0xC0000BC8: seen over
        ssh on Windows 11, 2026-12-11 and 2026-12-13, on laptops of ours; at a desktop sign-in such an account read
        them). CountersNotGiven where it answers 0x800007D0 for the counter every Windows keeps too (seen over ssh on
        Windows 10, 2026-12-21; row D179). "No data" is no refusal (row D142): it is also what
        Windows answers for counters it keeps with nothing of them there, as the thermal zones of a laptop whose
        Windows lists none; so one counter every Windows has is asked then, and where it answers the others are empty."""
        c, w = self.c, self.w
        pdh = c.WinDLL("pdh")
        pdh.PdhOpenQueryW.argtypes = [w.LPCWSTR, c.c_size_t, c.POINTER(w.HANDLE)]
        pdh.PdhAddEnglishCounterW.argtypes = [w.HANDLE, w.LPCWSTR, c.c_size_t, c.POINTER(w.HANDLE)]
        pdh.PdhCollectQueryData.argtypes = [w.HANDLE]
        pdh.PdhGetFormattedCounterArrayW.argtypes = [w.HANDLE, w.DWORD, c.POINTER(w.DWORD), c.POINTER(w.DWORD),
                                                     c.c_void_p]
        pdh.PdhCloseQuery.argtypes = [w.HANDLE]
        for f in (pdh.PdhOpenQueryW, pdh.PdhAddEnglishCounterW, pdh.PdhCollectQueryData,
                  pdh.PdhGetFormattedCounterArrayW, pdh.PdhCloseQuery):
            f.restype = w.DWORD

        class Value(c.Structure):
            _fields_ = [("status", w.DWORD), ("value", c.c_double)]  # the union's double, after its padding

        class Item(c.Structure):
            _fields_ = [("name", w.LPWSTR), ("v", Value)]

        def refused(code, what):
            e = PermissionError(errno.EACCES, f"{what}: {code:#x}")
            e.winerror = code
            return e
        q = w.HANDLE()
        r = pdh.PdhOpenQueryW(None, 0, c.byref(q))
        if r:
            raise OSError(errno.EIO, f"PdhOpenQueryW: {r:#x}")
        try:
            added = {}
            for path in paths:
                h = w.HANDLE()
                r = pdh.PdhAddEnglishCounterW(q, path, 0, c.byref(h))
                if r == PDH_CANNOT_READ_NAME_STRINGS:
                    raise refused(r, "PdhAddEnglishCounterW")
                if r == PDH_CSTATUS_NO_MACHINE and (path == WIN_COUNTER_ALWAYS or self._always_not_given(pdh, q)):
                    raise CountersNotGiven(errno.EIO, f"PdhAddEnglishCounterW: {r:#x}")
                if r in (PDH_CSTATUS_NO_OBJECT, PDH_CSTATUS_NO_COUNTER):
                    continue  # this Windows keeps no such counter
                if r:
                    raise OSError(errno.EIO, f"PdhAddEnglishCounterW: {r:#x}")
                added[path] = h
            if not added:
                return {}
            r = pdh.PdhCollectQueryData(q)
            if wait_s:
                time.sleep(wait_s)
                r = pdh.PdhCollectQueryData(q)
            if r == PDH_NO_DATA and paths != [WIN_COUNTER_ALWAYS] and self.counters([WIN_COUNTER_ALWAYS]):
                return {path: [] for path in added}  # kept, with nothing of them there now (row D142)
            if r:
                raise OSError(errno.EIO, f"PdhCollectQueryData: {r:#x}")
            out = {}
            for path, h in added.items():
                size, count = w.DWORD(0), w.DWORD(0)
                fmt = PDH_FMT_DOUBLE | PDH_FMT_NOCAP100
                r = pdh.PdhGetFormattedCounterArrayW(h, fmt, c.byref(size), c.byref(count), None)
                if r != PDH_MORE_DATA:
                    out[path] = []  # no instance now (the object is kept, nothing of it is there)
                    continue
                buf = c.create_string_buffer(size.value)
                r = pdh.PdhGetFormattedCounterArrayW(h, fmt, c.byref(size), c.byref(count), buf)
                if r:
                    raise OSError(errno.EIO, f"PdhGetFormattedCounterArrayW: {r:#x}")
                items = c.cast(buf, c.POINTER(Item))
                out[path] = [(items[i].name, items[i].v.value if items[i].v.status in (0, 1) else None)
                             for i in range(count.value)]
            return out
        finally:
            pdh.PdhCloseQuery(q)

    def _always_not_given(self, pdh, q):
        """D179: the witness. The one counter every Windows keeps, added to the same query: whether it ends with the
        same code. Only then is it this sign-in that gets no counter, and not one counter that could not be read."""
        h = self.w.HANDLE()
        return pdh.PdhAddEnglishCounterW(q, WIN_COUNTER_ALWAYS, 0, self.c.byref(h)) == PDH_CSTATUS_NO_MACHINE

    def interfaces(self):
        """G15.1: every row of Windows' interface table (GetIfTable2), no performance counter asked, so any logon reads
        it (a standard account over ssh too, seen 2026-12-11): [{alias, type, hardware, filter, oper, rx_speed, in,
        out}], the bytes received and sent since Windows started. The network's name (SSID) is not in it."""
        c = self.c

        class Row(c.Structure):  # MIB_IF_ROW2, 1352 bytes
            _fields_ = [("luid", c.c_uint64), ("index", c.c_uint32), ("guid", c.c_uint32 * 4),
                        ("alias", c.c_wchar * 257), ("desc", c.c_wchar * 257), ("phys_len", c.c_uint32),
                        ("phys", c.c_ubyte * 32), ("perm_phys", c.c_ubyte * 32), ("mtu", c.c_uint32),
                        ("type", c.c_uint32), ("tunnel", c.c_int), ("media", c.c_int), ("phys_medium", c.c_int),
                        ("access", c.c_int), ("direction", c.c_int), ("flags", c.c_ubyte), ("oper", c.c_int),
                        ("admin", c.c_int), ("connect", c.c_int), ("net_guid", c.c_uint32 * 4), ("conn", c.c_int),
                        ("tx_speed", c.c_uint64), ("rx_speed", c.c_uint64), ("in_octets", c.c_uint64),
                        ("in_rest", c.c_uint64 * 8), ("out_octets", c.c_uint64), ("out_rest", c.c_uint64 * 8)]
        if c.sizeof(Row) != 1352:
            raise OSError(errno.EIO, f"MIB_IF_ROW2 laid out as {c.sizeof(Row)} bytes, not 1352")
        ip = c.WinDLL("iphlpapi")
        ip.GetIfTable2.argtypes = [c.POINTER(c.c_void_p)]
        ip.GetIfTable2.restype = c.c_uint32
        ip.FreeMibTable.argtypes = [c.c_void_p]
        table = c.c_void_p()
        r = ip.GetIfTable2(c.byref(table))
        if r:
            raise self._error(r)
        try:
            n = c.c_uint32.from_address(table.value).value
            rows = (Row * n).from_address(table.value + 8)  # the rows start 8-aligned after the count
            return [{"alias": x.alias, "type": x.type, "hardware": bool(x.flags & 1), "filter": bool(x.flags & 2),
                     "oper": x.oper, "rx_speed": x.rx_speed, "in": x.in_octets, "out": x.out_octets} for x in rows]
        finally:
            ip.FreeMibTable(table)

    def physical_disks(self):
        """G15.1: each physical drive \\\\.\\PhysicalDriveN, opened with NO access rights (any logon may; seen 2026-12-11
        as a standard account over ssh): [{number, vendor, product, bus, seek_penalty, read, written}], bytes read and
        written since Windows started (IOCTL_DISK_PERFORMANCE), the maker's names and bus (the serial number is never
        read), and whether it incurs a seek penalty (spins). A part a drive does not answer is None."""
        c, w, k = self.c, self.w, self.k32
        k.CreateFileW.restype = w.HANDLE
        k.CreateFileW.argtypes = [w.LPCWSTR, w.DWORD, w.DWORD, c.c_void_p, w.DWORD, w.DWORD, w.HANDLE]
        k.DeviceIoControl.argtypes = [w.HANDLE, w.DWORD, c.c_void_p, w.DWORD, c.c_void_p, w.DWORD,
                                      c.POINTER(w.DWORD), c.c_void_p]
        invalid = c.c_void_p(-1).value

        def ask(h, code, query, size):
            buf, got = c.create_string_buffer(size), w.DWORD()
            q = c.create_string_buffer(query, len(query)) if query else None
            ok = k.DeviceIoControl(h, code, q, len(query) if query else 0, buf, size, c.byref(got), None)
            return buf.raw[:got.value] if ok else None

        def text(b, at):
            off = int.from_bytes(b[at:at + 4], "little")
            if not off or off >= len(b):
                return None
            end = b.find(b"\0", off)
            return b[off:end if end >= 0 else len(b)].decode("ascii", "replace").strip() or None
        out = []
        for n in range(64):
            h = k.CreateFileW(f"\\\\.\\PhysicalDrive{n}", 0, 3, None, 3, 0, None)  # share read+write, open existing
            if h in (None, invalid):
                if c.get_last_error() in (2, 3):  # no drive by that number
                    continue
                out.append({"number": n, "vendor": None, "product": None, "bus": None, "seek_penalty": None,
                            "read": None, "written": None})
                continue
            try:
                perf = ask(h, 0x70020, None, 256)  # IOCTL_DISK_PERFORMANCE
                dev = ask(h, 0x2D1400, bytes(12), 1024)  # IOCTL_STORAGE_QUERY_PROPERTY: the device, standard query
                seek = ask(h, 0x2D1400, (7).to_bytes(4, "little") + bytes(8), 64)  # its seek penalty
            finally:
                k.CloseHandle(h)
            ok = perf is not None and len(perf) >= 16
            out.append({"number": n, "vendor": text(dev, 12) if dev and len(dev) >= 32 else None,
                        "product": text(dev, 16) if dev and len(dev) >= 32 else None,
                        "bus": int.from_bytes(dev[28:32], "little") if dev and len(dev) >= 32 else None,
                        "seek_penalty": bool(seek[8]) if seek and len(seek) > 8 else None,
                        "read": int.from_bytes(perf[0:8], "little") if ok else None,
                        "written": int.from_bytes(perf[8:16], "little") if ok else None})
        return out

    def adapters(self):
        """G15.1: Windows' own list of graphics adapters (DXGI, as Task Manager's; any logon reads it, a standard
        account over ssh too, seen 2026-12-11): [{name, vendor_id, dedicated, luid, software}], the LUID spelt as
        Windows' counters spell it ("0x00000000_0x00014680"). Nothing is drawn and no device is made."""
        c = self.c

        class Guid(c.Structure):
            _fields_ = [("a", c.c_uint32), ("b", c.c_uint16), ("c", c.c_uint16), ("d", c.c_ubyte * 8)]

        class Desc(c.Structure):  # DXGI_ADAPTER_DESC1
            _fields_ = [("name", c.c_wchar * 128), ("vendor", c.c_uint32), ("device", c.c_uint32),
                        ("subsys", c.c_uint32), ("rev", c.c_uint32), ("dedicated", c.c_size_t),
                        ("dedicated_system", c.c_size_t), ("shared", c.c_size_t), ("luid_low", c.c_uint32),
                        ("luid_high", c.c_int32), ("flags", c.c_uint32)]

        def method(obj, index, *argtypes):
            table = c.cast(obj, c.POINTER(c.POINTER(c.c_void_p))).contents
            return c.WINFUNCTYPE(c.c_long, c.c_void_p, *argtypes)(table[index])
        iid = Guid(0x770AAE78, 0xF26F, 0x4DBA, (c.c_ubyte * 8)(0xA8, 0x29, 0x25, 0x3C, 0x83, 0xD1, 0xB3, 0x87))
        factory = c.c_void_p()
        hr = c.WinDLL("dxgi").CreateDXGIFactory1(c.byref(iid), c.byref(factory))  # IDXGIFactory1
        if hr:
            raise OSError(errno.EIO, f"CreateDXGIFactory1: {hr & 0xFFFFFFFF:#x}")
        out = []
        try:
            for i in range(64):
                a = c.c_void_p()
                hr = method(factory, 12, c.c_uint, c.POINTER(c.c_void_p))(factory, i, c.byref(a))  # EnumAdapters1
                if hr & 0xFFFFFFFF == 0x887A0002:  # DXGI_ERROR_NOT_FOUND: no more
                    break
                if hr:
                    raise OSError(errno.EIO, f"EnumAdapters1: {hr & 0xFFFFFFFF:#x}")
                try:
                    dsc = Desc()
                    hr = method(a, 10, c.POINTER(Desc))(a, c.byref(dsc))  # GetDesc1
                    if hr:
                        raise OSError(errno.EIO, f"GetDesc1: {hr & 0xFFFFFFFF:#x}")
                    out.append({"name": dsc.name, "vendor_id": dsc.vendor, "dedicated": dsc.dedicated,
                                "luid": f"0x{dsc.luid_high & 0xFFFFFFFF:08X}_0x{dsc.luid_low:08X}",
                                "software": bool(dsc.flags & 2)})  # DXGI_ADAPTER_FLAG_SOFTWARE
                finally:
                    method(a, 2)(a)  # Release
        finally:
            method(factory, 2)(factory)
        return out


def _win():
    global WIN
    if WIN is None:
        WIN = _Win()
    return WIN


def _msvcrt():
    import msvcrt
    return msvcrt


def _reparse(st):
    """G15.2, D156: a link or a junction by the lstat read's own marks: a reparse point whose tag is a name surrogate.
    A reparse point that is no link (a cloud file's placeholder) is the plain file or folder it stands for. Never on
    Linux or a Mac."""
    return bool(getattr(st, "st_file_attributes", 0) & FILE_ATTRIBUTE_REPARSE_POINT) and \
        bool(getattr(st, "st_reparse_tag", 0) & IO_REPARSE_TAG_NAME_SURROGATE)


def _a_link(path):
    """D156: a link on any system, a junction on Windows too (os.path.islink says no to a junction). Where the lstat
    read fails, the answer is no, as os.path.islink's was here before: this changes only what a link is."""
    import stat as st_
    try:
        st = os.lstat(path)
    except OSError:
        return False
    return st_.S_ISLNK(st.st_mode) or _reparse(st)


ADMIN_MADE = "admin"  # G15.2: the folder is the administrators', made by a run as administrator


def _mine(path):
    """G2.10, G15.2: whether path is the person's own (True or False); OSError where whose it is could not be read.
    On Windows by SID: the token's user, or the administrators where this very token gives them what it makes (an
    elevated administrator's run, seen on a laptop and on the hosted runner)."""
    if not IS_WINDOWS:
        return _owner(path) == os.getuid()
    user, new_owner = _win().token()
    sid = _win().owner(path)
    return sid == user or (sid == new_owner == ADMINISTRATORS)


def win_home(folder=None):
    """G15.1 (slice two): the person's home on Windows, for the reads of Claude Code's own files: Windows' own answer,
    the profile folder of this process's own token, never an environment variable, which anyone may set. It is the
    system's own answer, as the account database's home is on Unix, so no owner test is made on the folder itself;
    the files in it are read as on Unix, nothing more (the maintainer's rulings of 2026-12-04). Two answers: the
    folder, or could not be found (said, and nothing read). A USERPROFILE naming another folder is said in the
    tool's log, without either path, and never followed."""
    try:
        home = _win().profile()
    except OSError as e:
        return Answer(UNREADABLE, why=f"this account's profile folder could not be found ({type(e).__name__})")
    told = os.environ.get("USERPROFILE")
    if told and folder and os.path.normcase(os.path.normpath(told)) != os.path.normcase(os.path.normpath(home)):
        log(folder, "USERPROFILE names another folder than Windows' own profile of this account; Windows' own is "
                    "the one read")
    return Answer(VALUE, home)


def _why_not_mine(path):
    """G15.2: the way back's cause, where a folder not read as the person's own is the administrators'."""
    if not IS_WINDOWS:
        return ""
    try:
        return ADMIN_MADE if _win().owner(path) == ADMINISTRATORS else ""
    except OSError:
        return ""


ADMIN_WAY_BACK = ("it was made by a run as administrator; run the uninstall once as administrator, or start the "
                  "dashboard as administrator")


class NoPlace(Exception):
    """G15.2: on Windows the state folder has no place: LOCALAPPDATA is not set, is empty, is no folder or could not
    be read. Its text is the tool's own words, with the one next step."""


def _head(fd):
    """G15.2: the lock file's pid text, read from its start wherever the file stands (Windows has no pread)."""
    os.lseek(fd, 0, os.SEEK_SET)
    return os.read(fd, 64).decode("ascii", "replace")


def _lock_take(fd):
    """G2.11, G15.2: True where this run now holds the lock, False where another run holds it; OSError for any other
    refusal, never taken as free. On Windows one byte at LOCK_AT, sought before the call (msvcrt locks from where the
    file stands), so the pid text at the start stays readable while the lock is held."""
    if not IS_WINDOWS:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return True
        except OSError as e:
            if e.errno in (errno.EWOULDBLOCK, errno.EAGAIN):
                return False
            raise
    m = _msvcrt()
    os.lseek(fd, LOCK_AT, os.SEEK_SET)
    try:
        m.locking(fd, m.LK_NBLCK, 1)
        return True
    except OSError as e:
        if e.errno in (errno.EACCES, errno.EDEADLK):
            return False
        raise


def _lock_drop(fd):
    """G15.2: on Windows the byte is let go before the file is closed, sought first; on Linux and a Mac the close does
    it. A refusal here is let pass: the close that follows ends the lock as well."""
    if not IS_WINDOWS:
        return
    m = _msvcrt()
    try:
        os.lseek(fd, LOCK_AT, os.SEEK_SET)
        m.locking(fd, m.LK_UNLCK, 1)
    except OSError:
        pass


def _open_lock(path):
    """G2.11, G15.2: the lock file, made if not there, never through a link (_open_no_link)."""
    return _open_no_link(path, os.O_RDWR | os.O_CREAT)


def _open_no_link(path, flags):
    """G2.10, G15.2: a file of the tool's own, opened with flags, made if they say so, never through a link:
    O_NOFOLLOW where the system has it; on Windows a reparse point or anything not a plain file there is refused,
    before the open and after it (the same file both times)."""
    import stat as st_
    if IS_WINDOWS:
        try:
            st = os.lstat(path)
        except FileNotFoundError:
            st = None
        if st is not None and (_reparse(st) or not st_.S_ISREG(st.st_mode)):
            raise OSError(errno.ELOOP, "a reparse point or no plain file", path)
    fd = os.open(path, flags | O_NOFOLLOW | O_BINARY, 0o600)
    if IS_WINDOWS:
        try:
            st, there = os.fstat(fd), os.lstat(path)
            if _reparse(there) or (st.st_ino, st.st_dev) != (there.st_ino, there.st_dev):
                raise OSError(errno.ELOOP, "a reparse point or no plain file", path)
        except BaseException:
            os.close(fd)
            raise
    return fd


class TakenOff(Exception):
    """G13.2: under --if-made the state folder is not there: the dashboard was taken off here, and nothing is made."""


def _folder_mode():
    """G2.8, G15.2 (row D199): 700 for each folder of ours; on Windows no mode, where Python writes 0o700 as a protected
    list that names the person only as the owner: made from an elevated window, their other sessions could not even
    read whose it is, and the way back was not named."""
    return {} if IS_WINDOWS else {"mode": 0o700}


def own_folder(folder, make=True):
    """Make the state folder if it is not there, mode 700, and say 700 again (G2.8). A folder that is not the
    person's own, or whose owner could not be read, is refused: nothing is written into it (G2.10). With make
    False (collect --if-made, G13.2) a folder that is not there is TakenOff and nothing is made."""
    if not make:
        word = _gone(folder)
        if word == "off":
            raise TakenOff(folder)
        if word is not None:
            raise NotOurs(folder, made=word.why)
    if make:  # under make False no making call is reached at all: never makes, by construction (G13.2)
        try:
            os.makedirs(folder, exist_ok=True, **_folder_mode())
        except OSError as e:  # a parent that refuses, a file where the folder should be: nothing is written
            raise NotOurs(folder, made=type(e).__name__)
    try:
        if IS_WINDOWS and _reparse(os.lstat(folder)):  # G15.2: its files would be elsewhere
            raise NotOurs(folder)
        mine = _mine(folder)
    except FileNotFoundError:
        if not make:
            raise TakenOff(folder)  # gone right after the read: off, as at the two places midway
        mine = False
    except OSError:
        mine = False
    if not mine:
        raise NotOurs(folder, why=_why_not_mine(folder))
    if IS_WINDOWS:
        return  # G15.2: no mode there; the folder inherits who may read it from the place it is made in (_folder_mode)
    try:
        os.chmod(folder, 0o700)
    except FileNotFoundError:
        if make:
            raise
        raise TakenOff(folder)


def _gone(folder):
    """G13.2: three answers for the state folder's own name, read by lstat and never followed: "off" where the name
    reads as absent; a refused Word with the error's class where it is there and is no folder (a file, a link that
    leads nowhere) or the read fails any other way (a parent that cannot be searched); None where a folder is there.
    An error is never an absence."""
    import stat as st_
    try:
        st = os.lstat(folder)
    except FileNotFoundError:
        return "off"
    except OSError as e:
        return Word("refused", type(e).__name__)
    if st_.S_ISDIR(st.st_mode):
        return None
    try:
        return None if st_.S_ISLNK(st.st_mode) and os.path.isdir(folder) else Word("refused", "NotADirectoryError")
    except OSError as e:
        return Word("refused", type(e).__name__)


def _narrow(fd):
    """A file of ours that was there before keeps its mode on open: say 600 again where it is ours (G2.8)."""
    if IS_WINDOWS:
        return  # G15.2: no mode there
    try:
        if os.fstat(fd).st_uid == os.getuid():
            os.fchmod(fd, 0o600)
    except OSError:
        pass


def log(folder, line):
    """One line of the tool's own words in a bounded log. Never a command line, a value of a secret, or a key."""
    path = os.path.join(folder, "collector.log")
    stamp = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    try:
        if os.path.exists(path) and os.path.getsize(path) > LOG_LIMIT:
            with open(path, encoding="utf-8", errors="replace") as f:
                keep = f.read()[-LOG_LIMIT // 2:]
            write_whole(path, keep[keep.find("\n") + 1:])
        fd = _open_no_link(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT)
        _narrow(fd)
        with os.fdopen(fd, "a", encoding="utf-8") as f:
            f.write(f"{stamp} {line}\n")
    except OSError:
        pass  # a log that cannot be written never stops the reads


def read_json(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def read_own(path):
    """G2.14: a file of this tool's own, in three answers: its value, not there, or there and not read, with the error's
    class alone as its reason. On Windows a read is refused for the moment another run's rename takes (Python's open
    gives no number for it, only "permission denied"), so there a refusal is asked again for HELD_S. Only for files that
    another process of this tool renames: read_json never waits."""
    end = time.monotonic() + HELD_S
    while True:
        try:
            with open(path, encoding="utf-8") as f:
                return Answer(VALUE, json.load(f))
        except FileNotFoundError:
            return Answer(NOT_PRESENT, why="not there")
        except PermissionError as e:
            if not IS_WINDOWS or time.monotonic() >= end:
                return Answer(UNREADABLE, why=type(e).__name__)
        except (OSError, ValueError) as e:
            return Answer(UNREADABLE, why=type(e).__name__)
        time.sleep(HELD_STEP_S)


def _kept(saved, key):
    """Counters a run kept, back as an Answer of tuples; anything else is no reading."""
    v = (saved or {}).get(key)
    if not isinstance(v, dict):
        return None
    try:
        return Answer(VALUE, {k: tuple(int(x) for x in pair) for k, pair in v.items()})
    except (TypeError, ValueError):
        return None


def fenced(fn, *args):
    """G2.9: a read that raises becomes that row's could not be read, named by the error's class only (an error's
    text can carry a path); the other rows land."""
    try:
        return fn(*args)
    except Exception as e:  # noqa: BLE001  any read's failure is its row's answer, never the run's end
        return Answer(UNREADABLE, why=f"the read failed ({type(e).__name__})")


def collect_machine(root, saved, now, state=None, path=None, platform=None):
    """G3 rows and the counters to keep for the next run's rates (G2.3)."""
    if (platform or sys.platform) == "darwin":
        return collect_mac_machine(root, saved, now)
    if IS_WINDOWS and platform is None:  # G15.1
        return collect_win_machine(root, saved, now, state, path)
    rows = {k: fenced(fn, root) for k, fn in (
        ("identity", read_identity), ("uptime", read_uptime), ("cpu", read_cpu), ("load", read_load),
        ("memory", read_memory), ("pressure", read_pressure), ("filesystems", read_filesystems),
        ("drives", read_drives), ("links", read_links), ("power", read_power))}
    rows["gpus"] = fenced(read_gpus, root, state, now, path)
    counters = {k: fenced(fn, root) for k, fn in (("cpu", cpu_counters), ("disk", disk_counters),
                                                    ("net", net_counters), ("throttle", throttle_counters))}
    then = (saved or {}).get("at")
    window = (now - then) if isinstance(then, (int, float)) else None
    old = window is not None and window > MAX_WINDOW
    before = {k: (None if old else fenced(_kept, saved, k)) for k in counters}
    win = None if old else window
    close = win is not None and win < MIN_WINDOW  # G3.4: every row of two readings waits for the same window

    def held(fn, k, *more):
        if close and counters[k].kind == VALUE and before[k] is not None and before[k].kind == VALUE:
            return Answer(NEXT_READ, why=close_why(win))
        return fenced(fn, before[k], counters[k], *more)
    rows["cpu_busy"] = held(cpu_busy, "cpu")
    rows["disk_rates"] = held(disk_rates, "disk", win, rows["drives"])
    rows["net_rates"] = held(net_rates, "net", win, rows["links"])
    rows["throttling"] = held(throttling, "throttle")
    if saved and not old and window is not None and 0 <= window < MIN_WINDOW:
        keep = saved  # too close: keep the older readings, so the next run has a window of at least MIN_WINDOW
    else:
        keep = {"at": now}
        keep.update({k: {n: list(p) for n, p in a.value.items()} for k, a in counters.items() if a.kind == VALUE})
    return rows, keep, win


BUSY_EXIT = 4                # another run holds the lock; the mod counts it only when no newer rows follow
REFUSED_EXIT = 3             # G10.15: `collect` refused the state folder; the mod then writes nothing there
OFF_EXIT = 5                 # G13.2: collect --if-made found no state folder: taken off here; nothing made
NEWER_EXIT = 6               # G2.12: a newer version of this tool is at work in the folder; this run wrote nothing
FLOOR_EXIT = 7               # G13.1: the Python running the tool is below its floor (said at the file's top)
# exit 8 is never given again: in 0.1.x it was the stop on Windows (G13.4), lifted in 0.2.0 by D75
STALE_S = 120.0              # G2.12: a newer version's snapshot younger than this keeps the folder; older is taken over


VERSION_MOST = 32  # G2.12: a longer text is no version (as the mod's own bound): one file never ends every later run


def version_key(text):
    """G2.12: a version is a dotted run of whole numbers of any length, compared number by number, a prefix being
    older (0.1.0 < 0.1.0.1 < 0.1.1). Anything else (a letter, a suffix, nothing, more than VERSION_MOST characters)
    is no version: never newer, and never fresh."""
    import re
    if not isinstance(text, str) or len(text) > VERSION_MOST or not re.fullmatch(r"[0-9]+(?:\.[0-9]+)*", text):
        return None
    return tuple(int(x) for x in text.split("."))


def newer_at_work(snap, now):
    """G2.12: (version, age) of a newer copy of this tool at work in this folder, from the snapshot's head fields only
    (tool, version, at; whatever its format), or None. At work: written less than STALE_S ago, and not in the future
    (a clock put back, or a snapshot from elsewhere, never holds the folder)."""
    if not isinstance(snap, dict) or snap.get("tool") != NAME:
        return None
    theirs, mine, at = version_key(snap.get("version")), version_key(VERSION), snap.get("at")
    if theirs is None or mine is None or theirs <= mine or not isinstance(at, (int, float)) or isinstance(at, bool):
        return None
    return (snap["version"], now - at) if 0 <= now - at < STALE_S else None


def who_wrote(path, now):
    """G2.15: the snapshot as read_own gives it, (version, age) of a newer copy at work or None, and "" or why it is
    not known. One that is there and could not be read is told by its own time, read without opening it: changed less
    than STALE_S ago, a newer copy may be at work; older, nobody is; ahead of the clock, as newer_at_work takes a
    readable one's: not at work, so a clock put back never stops the dashboard."""
    own = read_own(path)
    if own.kind != UNREADABLE:
        return own.value, newer_at_work(own.value, now), ""
    try:
        age = now - os.stat(path).st_mtime
    except FileNotFoundError:  # it went between the two
        return None, None, ""
    except OSError as e:
        return None, None, f"{own.why}, and its time {type(e).__name__}"
    return None, None, own.why if 0 <= age < STALE_S else ""


STARTS_FILE = "starts.json"  # G10.15: the mod's mark of failed starts, in the state folder; a good run removes it


def collect_said(word, folder):
    """G10.15: what `collect` prints, one line: its word, what happened, and the one next step. The skill's text tells
    a person's agent to paste it whole, so every word stands alone."""
    log_ = os.path.join(folder, "collector.log")
    if word == "newer":
        version, age = word.why
        return (f"newer: version {clean(version)} of this dashboard wrote here {human_time(max(0, age))} ago; this copy is "
                f"version {VERSION}, so it read nothing and wrote nothing.\n"
                f"1. Restart this session to see the dashboard of version {clean(version)}.\n"
                f"2. If a restart changes nothing, version {VERSION} is the one installed here: its rows come back by "
                f"themselves a few minutes after the last session on version {clean(version)} ends.")
    if word == "refused" and getattr(word, "why", ""):
        return (f"refused: the state folder {folder} could not be made ({word.why}); nothing was written; "
                f"next: put a folder of your own at {folder}")
    return {
        "fresh": f"fresh: the snapshot was made less than {INTERVAL:g} s ago, so nothing was read; next: nothing to do, "
                 "the band shows it at its next look",
        "written": "written: this machine was read and the snapshot written; next: nothing to do, the band shows it at "
                   "its next look",
        "busy": (f"busy: the collector's lock is {word.why}" if getattr(word, "why", "") else
                 "busy: another run of the collector holds the lock") +
                f"; next: ask again in a minute; if {'the same process' if 'process' in getattr(word, 'why', '') else 'it'}"
                " still holds it then, that run is stuck; whether to end it is the person's own decision, never an agent's (it may"
                " be the page's own program, or a run they started by hand); this tool ends nothing",
        "refused": (f"refused: the state folder {folder} is not yours: {ADMIN_WAY_BACK}; nothing was written"
                    if getattr(word, "cause", "") == ADMIN_MADE else
                    f"refused: the state folder {folder} is not yours, or whose it is could not be read; nothing was "
                    f"written; next: the folder at {folder} must belong to your own account"),
        "unread": f"unread: the snapshot could not be read ({getattr(word, 'why', '')}), so it is not known whether a newer "
                  "version of this dashboard is at work here; this machine was not read and nothing was written; next: "
                  f"nothing to do, it is tried again at the next run; if this stays for more than 2 minutes, read {log_}",
        "held": f"held: {getattr(word, 'why', '')} could not be replaced in {HELD_S:g} s: another program holds it open, or "
                "it may not be written; this machine was read, and the rows before it stand, with their own age; next: "
                f"nothing to do, the next run tries again; if this comes back each time, read {log_}",
        "unlocked": f"unlocked: the lock could not be taken; nothing was read; next: read {log_}, which says why",
        "off": f"off: the state folder {folder} is not there (taken off here, or never set up here); nothing was read or "
               "made; next: nothing to do; a session started from now on sets it up again only if the plugin is still "
               "installed",
    }.get(str(word), f"{word}: a word this tool does not know; next: report it as a fault of the dashboard")


class Marked(str):
    """G10.19: an item of the band and the pane with its share (for a bar of 10 cells) and its colour, green, yellow
    or red. It is a string everywhere else: the terminal view and the page draw its words alone."""

    def __new__(cls, text, pct=None, colour=None):
        made = super().__new__(cls, text)
        made.pct, made.colour = pct, colour
        return made


def pct_colour(pct):
    """G10.19: a share in our bands: green under 70%, yellow from 70%, red from 90%."""
    yellow, red = OUR_PCT_BANDS
    return "red" if pct >= red else "yellow" if pct >= yellow else "green"


def marked(text, pct=None, colour=None):
    """An item with its share and colour; a share with no colour given takes our bands."""
    if pct is not None and colour is None:
        colour = pct_colour(pct)
    return Marked(text, None if pct is None else round(float(pct), 1), colour)


def _worse(a, b):
    order = (None, "green", "yellow", "red")
    return a if order.index(a) >= order.index(b) else b


def _lock_holder_name(root, pid):
    """The program name of the process that holds the lock, where it reads as the person's own; None where it is
    another account's. A process that is gone raises FileNotFoundError, any other failure OSError."""
    where = os.path.join(root, "proc", str(pid))
    if os.stat(where).st_uid != os.getuid():
        return None
    with open(os.path.join(where, "comm"), encoding="utf-8", errors="replace") as f:
        return f.read().strip()


def _lock_holder(root, text):
    """G10.15: who holds the collector's lock, in one of three answers: named, no holder named, could not be read.
    The process number and its program name only, never its arguments."""
    pid = text.strip()
    if not pid.isdigit():
        return "held, with no holder named"
    if IS_WINDOWS:  # G15.2: three answers, and a process this account may not look at is never "free"
        try:
            sid, image = _win().process(int(pid))
            user, _ = _win().token()
        except ProcessLookupError:
            return "held, with no holder named"
        except PermissionError:
            return "held by a process this account cannot name"
        except OSError:
            return "held; its holder could not be read"
        name = image.replace("/", "\\").rsplit("\\", 1)[-1]  # the program's name, never its path
        return f"held by process {pid} ({clean(name)})" if sid == user else f"held by process {pid}, not one of yours"
    try:
        name = _lock_holder_name(root, int(pid))
    except FileNotFoundError:
        if not os.path.isdir(os.path.join(root, "proc")):  # no process table to read (a Mac): never "no holder"
            return "held; its holder could not be read"
        return "held, with no holder named"
    except OSError:
        return "held; its holder could not be read"
    return f"held by process {pid} ({clean(name)})" if name is not None else f"held by process {pid}, not one of yours"


def collect(root="/", folder=None, interval=INTERVAL, now=None, force=False, path=None, if_made=False, platform=None,
            uid=None):
    """One run (G2): fresh -> nothing; another run holds the lock -> nothing; else every read, then the snapshot
    written whole. Returns one word: "fresh", "busy", "written", "refused" (the state folder is not the person's own,
    G2.10) or "unlocked" (the lock could not be taken for another reason than another run, G2.11). `path` is where
    helpers are looked for: the person's PATH when None; a test hands its own folder, or "" for none.
    `platform` and `uid` are a test's planted machine only (G15.1): with a platform named, the root is read that
    platform's way on any system, and `uid` is that machine's user number; the real run names neither."""
    if uid is not None and platform is None:
        raise ValueError("collect: a user number is taken only with a named platform (a planted machine's); "
                         "the real run names neither")
    if platform is not None and uid is None and IS_WINDOWS:
        raise ValueError("collect: a named platform on Windows needs its planted user number; Windows has none of "
                         "its own to give")
    win = IS_WINDOWS and platform is None  # G15.1: Windows' own readers only for the machine this runs on
    me = None if win else (uid if uid is not None else os.getuid())
    folder = folder or state_folder()
    try:
        own_folder(folder, make=not if_made)
    except TakenOff:
        return "off"  # G13.2: taken off here; nothing read, nothing made
    except NotOurs as e:
        return _refused(e)
    snap_path = os.path.join(folder, "snapshot.json")
    now = time.time() if now is None else now
    old, newer, unknown = who_wrote(snap_path, now)
    # G2.12: after the folder check (a folder not the person's own is refused first and nothing in it believed),
    # before anything is opened or written, also under --now: a newer version at work keeps the folder
    if newer:
        return Word("newer", newer)
    if unknown:  # G2.15: never taken for none
        log(folder, f"the snapshot could not be read ({unknown}); it is not known whether a newer version is at work, so "
                    "nothing was read and nothing written")
        return Word("unread", unknown)
    # G2.12: fresh only for a snapshot this version wrote: an older version's, or one whose version is no version, is
    # written over at once, so an older session's timer can never hold a newer version out of the folder
    if not force and isinstance(old, dict) and old.get("version") == VERSION and isinstance(old.get("at"), (int, float)) \
            and 0 <= now - old["at"] < interval:
        return "fresh"
    lock_path = os.path.join(folder, "collector.lock")
    try:
        fd = _open_lock(lock_path)
    except OSError as e:
        gone = _gone(folder)  # G13.2: the folder went before the lock: nothing made (no file is made in a missing one)
        if gone is not None:
            return gone
        log(folder, f"the lock file could not be opened ({type(e).__name__}); nothing was read")
        return "unlocked"
    held = False
    _narrow(fd)
    try:
        try:
            held = _lock_take(fd)
        except OSError as e:
            log(folder, f"the lock could not be taken ({type(e).__name__}); nothing was read")
            return "unlocked"
        if not held:
            try:
                holder = _lock_holder(root, _head(fd))
            except OSError:
                holder = "held; its holder could not be read"
            return Word("busy", holder)
        _, newer, unknown = who_wrote(snap_path, now)  # G2.12 again under the lock: two runs that start together
        if newer:
            return Word("newer", newer)
        if unknown:
            return Word("unread", unknown)
        last = _head(fd).strip()
        if last:  # a run that ended without clearing the lock file: the kernel freed its lock when it ended
            log(folder, f"the run before (process {last[:12]}) ended before it finished; this run goes on")
        os.lseek(fd, 0, os.SEEK_SET)
        os.ftruncate(fd, 0)
        os.write(fd, str(os.getpid()).encode())
        clear_litter(snap_path)
        counters_path = os.path.join(folder, "counters.json")
        clear_litter(counters_path)
        started = time.monotonic()
        mac = (platform or sys.platform) == "darwin"
        rows, keep, window = collect_machine(root, read_json(counters_path), now, folder, path, platform)
        procs_before = (read_json(counters_path) or {}).get("procs")
        procs_before = procs_before if isinstance(procs_before, dict) else None
        home = None  # D168, D197: the person's, where Claude Code's own program lies
        ps_said = fenced(mac_ask, root, "ps") if mac else None  # G5.8, G6.4: one start of ps for Burning and Agents
        try:
            home = None if win else _passwd_entry(root, me)[1]
            if win:  # G15.1: by the Windows layer; no user number on Windows
                procs, procs_ticks = win_processes(now, procs_before, window)
            elif mac:
                procs, procs_ticks = mac_processes(root, me, now, procs_before, window, ps_said, home=home)
            else:
                procs, procs_ticks = read_processes(root, me, procs_before, window,
                                                    os.sysconf("SC_CLK_TCK"), os.sysconf("SC_PAGE_SIZE"), home)
        except Exception as e:  # noqa: BLE001  G2.9: its own row's answer, never the run's end
            procs, procs_ticks = Answer(UNREADABLE, why=f"the read failed ({type(e).__name__})"), {}
        if keep.get("at") == now:
            keep["procs"] = procs_ticks
        if win:  # G15.1: the reads not built for Windows yet say so; none asks for a user number
            listening, jobs = fenced(win_listening), fenced(win_jobs, folder, now)
            agents = fenced(read_agents, root, None, folder, now, path)  # the home is Windows' own answer (win_home)
            running = [x["session_id"] for x in agents.value.get("sessions", [])
                       if isinstance(x, dict) and isinstance(x.get("session_id"), str)] \
                if agents.kind == VALUE and isinstance(agents.value, dict) else []  # their context is kept (G7.4)
            usage = fenced(read_usage, root, None, folder, now, running)
            account = fenced(read_account, root, None, folder, now)
        else:
            if mac:  # G5.9, G5.10
                listening, jobs = fenced(mac_listening, root, folder, now), fenced(mac_jobs, root, folder, now)
            else:
                listening = fenced(read_listening, root, me, folder, now, NAME_LIMIT_S, home)
                jobs = fenced(read_jobs, root, me, folder, now, path)
            agents = fenced(read_agents, root, me, folder, now, path, ps_said)
            running = [x["session_id"] for x in agents.value.get("sessions", [])
                       if isinstance(x, dict) and isinstance(x.get("session_id"), str)] \
                if agents.kind == VALUE and isinstance(agents.value, dict) else []  # their context is kept (G7.4)
            usage = fenced(read_usage, root, me, folder, now, running)
            account = fenced(read_account, root, me, folder, now)
        try:
            heat = collect_heat(root, folder, now, rows, platform, path)
        except Exception as e:  # noqa: BLE001  G2.9: the panel's failure is its row's answer, never the run's end
            heat = {"temperatures": Answer(UNREADABLE, why=f"the read failed ({type(e).__name__})")}
            rows.pop("throttling", None)
        snap = {"tool": NAME, "version": VERSION, "format": FORMAT, "at": now,
                "panels": {"machine": {k: a.as_dict() for k, a in rows.items()},
                           "heat": {k: a.as_dict() for k, a in heat.items()},
                           "burning": {"processes": procs.as_dict(), "listening": listening.as_dict(),
                                       "jobs": jobs.as_dict()},
                           "agents": {"claude_code": agents.as_dict()},
                           "fuel": {"claude_code": usage.as_dict(),
                                    "account": account.as_dict()}}}
        for k in ("cpu_busy", "disk_rates", "net_rates"):
            snap["panels"]["machine"][k]["window_s"] = None if window is None else round(window, 3)
        band = None
        try:
            snap["views"], band = views(snap, now), _carried(band_rows(snap, now))
        except Exception as e:  # a drawing that fails costs the band its rows, never the snapshot (G2.9)
            snap["views"] = None
            log(folder, f"the views could not be drawn ({type(e).__name__})")
        try:
            snap["clock"] = clock_said(snap, now)  # G10.23: the moments' words, for the page
        except Exception as e:  # noqa: BLE001  the same: the page's moments go unsaid, never the snapshot
            snap["clock"] = None
            log(folder, f"the moments' words could not be made ({type(e).__name__})")
        try:
            at_said = date_words(now)  # G10.15 (row D130): for the not-updating line
        except Exception as e:  # noqa: BLE001  the same: the line goes without its moment
            at_said = None
            log(folder, f"the reading's moment could not be put in words ({type(e).__name__})")
        try:
            snap["page"] = page_rows(snap, now, lambda line: log(folder, line))  # G9.7: panels 4 and 5 for the page, apart from the mod's views
        except Exception as e:  # noqa: BLE001  the same: the page loses two panels, never the snapshot
            snap["page"] = None
            log(folder, f"the page's rows could not be drawn ({type(e).__name__})")
        snap["took_s"] = round(time.monotonic() - started, 3)
        write_whole(counters_path, json.dumps(keep))
        write_whole(snap_path, json.dumps(snap, ensure_ascii=False, separators=(",", ":")))
        # G10.13: the band's rows alone (G10.19), small, for the mod: a session reads this file, never the whole snapshot
        views_path = os.path.join(folder, "views.json")
        clear_litter(views_path)
        write_whole(views_path, json.dumps({"tool": NAME, "version": VERSION, "format": FORMAT, "at": now, "at_said": at_said, "views": {"full": band, "short": snap["views"]["short"]} if band else None},
                                           ensure_ascii=False, separators=(",", ":")))
        try:
            os.unlink(os.path.join(folder, STARTS_FILE))  # G10.15: a good run clears the mark of failed starts
        except FileNotFoundError:
            pass
        except OSError as e:
            log(folder, f"the mark of failed starts could not be removed ({type(e).__name__})")
        os.ftruncate(fd, 0)
        return "written"
    except Held as e:  # G2.13: the file before it stands, with its own age; the next run tries again
        name = os.path.basename(e.filename)
        log(folder, f"{name} could not be replaced in {HELD_S:g} s (another program holds it open, or it may not be "
                    "written); the one before it stands")
        os.ftruncate(fd, 0)
        return Word("held", name)
    except (FileNotFoundError, NotADirectoryError):
        gone = _gone(folder)  # G13.2: the folder went during the run: no write could make it again
        if gone is not None:
            return gone
        raise
    finally:
        if held:
            _lock_drop(fd)
        os.close(fd)


# ---------------------------------------------------------------- G6 Agents (Claude Code)

TARDIGRADE_COPY = ".local/share/windstorm-tardigrade/tardigrade.py"  # where its own setup installs it (its README)
CENSUS_EVERY_S = 60.0     # the census is asked at most once a minute
CENSUS_TIMEOUT_S = 10.0   # and given this long
SESSION_FIELDS = ("name", "status", "window", "folder", "started_at", "updated_at", "session_id")
COUNT_FIELDS = ("running", "with_window", "hidden", "down", "waiting", "other_users")
BY_CENSUS, BY_OWN = "Windstorm Tardigrade", "the dashboard's own read"
NO_TARDIGRADE = "Windstorm Tardigrade is not set up on this machine; with it set up, the two rows above are read"
TARDIGRADE_WINDOWS = (0, 1, 12)  # G15.1: the version of Tardigrade that brings Windows; before it, never asked there
# G15.1 (row D237): what is said on Windows where it is not asked; the two rows are not promised before they were seen there
NO_TARDIGRADE_WINDOWS = ("Windstorm Tardigrade is not set up on this machine; reading the two rows above with it is not "
                         "yet seen on Windows")
_FIRST = ".".join(map(str, TARDIGRADE_WINDOWS))  # one place for the number: the words and the asking go by the same
TARDIGRADE_BEFORE_WINDOWS = (f"Windstorm Tardigrade's copy here is older than {_FIRST}, the first for Windows; the "
                             "dashboard's own read answers")
TARDIGRADE_UNKNOWN_WINDOWS = (f"Windstorm Tardigrade's version could not be read; {_FIRST} is the first for Windows; the "
                              "dashboard's own read answers")
WINDOW_UNTOLD = "window or not: Windstorm Tardigrade cannot tell on Windows"  # row D238
NOT_SIGNED_IN = "a session not yet signed in has no record of it, and is seen only if it runs as claude.exe"


class Shape(Exception):
    """A census whose shape is not the one this tool knows: could not be read, never a guess (G6.3)."""


def _census_session(r):
    """G6.2: the named fields of one census row, and nothing else of it."""
    if not isinstance(r, dict):
        raise Shape("a session that is not a record")
    out = {}
    for src, dst, kinds in (("name", "name", str), ("status", "status", str), ("window", "window", bool),
                            ("cwd", "folder", str), ("started_at", "started_at", int),
                            ("updated_at", "updated_at", int), ("session_id", "session_id", str)):
        v = r.get(src)
        if not isinstance(v, kinds) or (kinds is int and isinstance(v, bool)):
            raise Shape(f"a session's {src} is missing or of another kind")
        out[dst] = clean(v) if isinstance(v, str) else v
    return out


def census_fields(c):
    """G6.2, G6.3: from a census, the named fields only; any other shape raises Shape."""
    if not isinstance(c, dict):
        raise Shape("not a record")
    if "cannot_tell" in c:
        raise Shape("Tardigrade could not tell which sessions run")
    counts = {}
    for k in COUNT_FIELDS:
        v = c.get(k)
        if not isinstance(v, int) or isinstance(v, bool):
            raise Shape(f"the count {k} is missing or not a number")
        counts["other_accounts" if k == "other_users" else k] = v
    ss = c.get("sessions")
    if not isinstance(ss, dict) or not all(isinstance(ss.get(k), list) for k in ("with_window", "hidden", "down")):
        raise Shape("its lists of sessions are not the ones this tool knows")
    sessions = [_census_session(r) for r in ss["with_window"] + ss["hidden"]]
    down = []
    for r in ss["down"]:
        if not isinstance(r, dict) or not isinstance(r.get("name"), str) or not isinstance(r.get("cwd"), str):
            raise Shape("a session that is down has no name or folder")
        down.append({"name": clean(r["name"]), "folder": clean(r["cwd"])})
    return {"sessions": sessions, "down": down, "counts": counts}


def _tardigrade_version(root, home):
    """Tardigrade's version from its copy's own VERSION line, read as text and never run (G6.3)."""
    import re
    a = read_text(root, f"{home}/{TARDIGRADE_COPY}")
    if a.kind != VALUE:
        return None
    m = re.search(r'^VERSION = "([0-9]+(?:\.[0-9]+)+)"\s*$', a.value, re.M)
    return m.group(1) if m else None


def _proc_names(root):
    """Each process's id, short name and owner from /proc (Linux): only the Name and Uid lines of its status file.
    One that ended between the list and the read is passed over; one that could not be read is yielded with the
    name and owner None (W1: an error is never an absence)."""
    try:
        pids = sorted(int(n) for n in os.listdir(os.path.join(root, "proc")) if n.isdigit())
    except OSError as e:
        raise Shape(f"the process table could not be listed ({type(e).__name__})")
    for pid in pids:
        name, owner = _status(root, pid)
        if owner == ENDED:
            continue
        yield (pid, None, None) if owner == REFUSED else (pid, name, str(owner))


def _ucomm(field):
    """G5.8: ps's ucomm column as the name kept: the system's short name, whole; None where it is not that form
    (empty, or holding a slash, which ucomm never does): the line is then passed over."""
    name = field.strip()
    return name if name and "/" not in name else None


def _ps_names(ps):
    """G6.4 on a Mac: each process's id, the system's short name for its program (ucomm, G5.8) and its owner, from
    the run's one answer of ps; a line not in its form is passed over."""
    if ps.kind != VALUE:
        raise Shape(f"the process list could not be read ({ps.why})")
    for line in ps.value.split("\n"):
        f = line.split(None, 8)
        if len(f) == 9 and f[0].isdigit() and f[2].isdigit() and _ucomm(f[8]) is not None:
            yield int(f[0]), _ucomm(f[8]), f[2]


def _own_sessions(root, uid, home, ps=None):
    """G6.4: the person's own Claude Code processes, each with the named fields of the file Claude Code keeps beside
    it (sessions/<pid>.json); another account's as a count. A process's arguments and environment are never opened.
    On a Mac (`ps` handed) the processes come from the run's one start of ps."""
    import re
    sessions, others, missing, unread, lost = [], 0, 0, 0, 0
    for pid, comm, owner in (_ps_names(ps) if ps is not None else _proc_names(root)):
        if comm is None:
            unread += 1  # W1: its name could not be read, so whether it is Claude Code is not known
            continue
        if not (comm == "claude" or re.fullmatch(r"\d+\.\d+\.\d+", comm)):  # as Tardigrade's census counts them
            continue
        if owner != str(uid):
            others += 1
            continue
        sj, there = _session_file(os.path.join(root, home.lstrip("/"), ".claude", "sessions", f"{pid}.json"))
        if sj is None:
            missing, lost = missing + (not there), lost + there
            continue
        row = _session_row(sj)
        if row:
            sessions.append(row)
    counts = {"running": len(sessions), "with_window": None, "hidden": None, "down": None,
              "waiting": None,  # the word once counted was carried by no session file read so far: not read here
              "other_accounts": others, "no_session_file": missing, "session_file_unread": lost}
    return {"sessions": sessions, "down": [], "counts": counts, "others_view": {"unread": unread}}


def _session_file(path):
    """G6.4 (row D151): one session file and whether it is there: one that is refused, half written or of another form is
    there and not read, never "no session file"."""
    try:
        with open(path, encoding="utf-8") as f:
            sj = json.load(f)
    except (FileNotFoundError, NotADirectoryError):
        return None, False
    except (OSError, ValueError):
        return None, True
    return (sj if isinstance(sj, dict) and isinstance(sj.get("sessionId"), str) else None), True


def _session_row(sj):
    """G6.4: the named fields of one session file Claude Code keeps (sessions/<pid>.json); None for one that is not
    an interactive session. Nothing else of the file is kept."""
    if sj.get("kind", "interactive") != "interactive":
        return None

    def ms(k):
        v = sj.get(k)
        return int(v / 1000) if isinstance(v, (int, float)) and not isinstance(v, bool) else None
    return {"name": clean(sj.get("name") or "") if isinstance(sj.get("name"), str) else "",
            "status": clean(sj["status"]) if isinstance(sj.get("status"), str) else "",
            "window": None, "folder": clean(sj["cwd"]) if isinstance(sj.get("cwd"), str) else "",
            "started_at": ms("startedAt"), "updated_at": ms("updatedAt"), "session_id": clean(sj["sessionId"])}


def _own_sessions_win(home):
    """G15.1 (slice two): this account's Claude Code sessions on Windows (the maintainer's ruling of 2026-12-04).
    Claude Code's own record of a signed-in session (.claude/sessions/<pid>.json) names one whatever its program's
    name (claude.exe, or node.exe for one started through Node) when that process is alive, is this account's, and
    started before the record was last written; a number a later process took is not that session. Beside them each
    claude.exe by its name: one of this account's with no record is counted as with no session file; another
    account's counted; one whose account could not be read counted apart. The key file beside a record is never
    opened: only names ending in .json are read. Beside the answer, its sessions under a name other than claude.exe."""
    me = _win().token()[0]
    procs = {p["pid"]: p for p in _win().process_list() if p.get("pid")}
    folder = os.path.join(home, ".claude", "sessions")
    try:
        names = os.listdir(folder)
    except FileNotFoundError:
        names = []
    except OSError as e:
        raise Shape(f"Claude Code's session records could not be listed ({type(e).__name__})")
    records = {}
    for n in names:
        if not (n.endswith(".json") and n[:-5].isdigit()):
            continue
        pid, p = int(n[:-5]), procs.get(int(n[:-5]))
        if p is None:
            continue  # its process has ended: a record left behind
        try:
            written = os.stat(os.path.join(folder, n)).st_mtime
        except FileNotFoundError:
            continue
        except OSError:  # there, and whose it is cannot be told: counted as not read (row D151)
            records[pid] = None
            continue
        if p["created"] / 10_000_000 - FILETIME_EPOCH > written:
            continue  # the number now names a process started after the record: not that session
        records[pid] = os.path.join(folder, n)
    named = {pid for pid, p in procs.items() if (p.get("name") or "").lower() == "claude.exe"}
    sessions, others, missing, unread, lost, elsewhere = [], 0, 0, 0, 0, []
    for pid in sorted(set(records) | named):
        try:
            owner = _win().account(pid)
        except ProcessLookupError:
            continue
        except OSError:
            unread += 1
            continue
        if owner != me:
            others += 1
            continue
        sj, there = _session_file(records[pid]) if records.get(pid) else (None, pid in records)
        if sj is None:
            missing, lost = missing + (not there), lost + there
            continue
        row = _session_row(sj)
        if row:
            sessions.append(row)
            if pid not in named:
                elsewhere.append(row)
    counts = {"running": len(sessions), "with_window": None, "hidden": None, "down": None, "waiting": None,
              "other_accounts": others, "no_session_file": missing, "account_unread": unread,
              "session_file_unread": lost}
    return {"sessions": sessions, "down": [], "counts": counts, "note": NOT_SIGNED_IN}, elsewhere


def _beside_census_win(v, home):
    """G15.1: what Tardigrade's census leaves unsaid on Windows is said beside it. Row D238: it gives every session a
    window there, one that a task or a service started too; so unless it calls one hidden, a window is not known. Row
    D239: it lists claude.exe alone: the dashboard's own read adds a session under another name. Whose a claude.exe is
    comes from that read too: one that Windows does not let this account open counts in the census as another account's
    and here as not read, and the two counts together would say it twice."""
    v["counts"] = c = dict(v["counts"])
    if not c["hidden"]:
        c.update(with_window=None, hidden=None)
        v["sessions"] = [dict(s, window=None) for s in v["sessions"]]
        v["window_untold"] = True
    try:
        own, node = _own_sessions_win(home)
    except (Shape, OSError) as e:
        v["note"] = f"sessions under a name other than claude.exe could not be read ({e if isinstance(e, Shape) else type(e).__name__})"
        return
    have = {s["session_id"] for s in v["sessions"]}
    node = [s for s in node if s["session_id"] not in have]
    v["sessions"] = v["sessions"] + node
    c.update({k: own["counts"][k] for k in ("other_accounts", "account_unread")}, running=c["running"] + len(node),
             waiting=c["waiting"] + sum(s["status"] == "waiting" for s in node))
    if node:
        v["note"] = (f"{len(node)} of these found by the dashboard's own read; Windstorm Tardigrade looks for claude.exe "
                     "alone on Windows")


def read_agents(root, uid, state=None, now=None, path=None, ps=None):
    """G6: panel 4 for Claude Code. Tardigrade's census where its own setup installed it, asked at most once a minute
    with a time limit, named fields only; a slow or failed call keeps the last good answer with its time. An unknown
    shape, a version that cannot be read, or no copy: the dashboard's own narrower read answers. Says which answered."""
    home, why_not = _home(root, uid, state)
    if not home:
        return Answer(UNREADABLE, why=why_not)
    win = IS_WINDOWS and uid is None  # Windows' own way, as _home: a planted machine by user number is read as Linux
    cache = os.path.join(state, "agents.json") if state else None
    saved = read_json(cache) if cache else None
    saved = saved if isinstance(saved, dict) else {}
    good = saved.get("good") if isinstance(saved.get("good"), dict) else None
    why, fresh = "", False
    version = _tardigrade_version(root, home)
    copy = os.path.join(root, home.lstrip("/"), TARDIGRADE_COPY)
    st, err = look_at(copy)
    if err:
        why, good = f"Tardigrade's census could not be read: its copy could not be looked at ({err})", None
    elif st is None or not os.path.isfile(copy):  # a plugin's cache folder is never called: only the copy its setup made
        why, good = NO_TARDIGRADE_WINDOWS if win else NO_TARDIGRADE, None
    elif win and version is None:
        why, good = TARDIGRADE_UNKNOWN_WINDOWS, None
    elif win and tuple(int(x) for x in version.split(".")) < TARDIGRADE_WINDOWS:
        why, good = TARDIGRADE_BEFORE_WINDOWS, None  # G15.1: never asked before the version that brings Windows
    elif version is None:
        why, good = "Tardigrade's census could not be read: its version could not be read", None
    elif now is not None and isinstance(saved.get("asked_at"), (int, float)) and 0 <= now - saved["asked_at"] < CENSUS_EVERY_S:
        why = saved.get("why", "")
    else:
        fresh = True
        a = helper("tardigrade", CENSUS_ASK, timeout=CENSUS_TIMEOUT_S, copy=copy, log_to=state)
        if a.kind == VALUE:
            try:
                good = dict(census_fields(json.loads(a.value)), at=now, version=version)
            except (ValueError, Shape) as e:
                why, good = f"Tardigrade's census could not be read: {e if isinstance(e, Shape) else 'not JSON'}", None
        else:
            why = f"Tardigrade's census could not be read: {a.why.replace('tardigrade', 'the census')}"
    if fresh and cache:
        write_whole(cache, json.dumps({"asked_at": now, "why": why, "good": good}))
    if good is not None:
        v = {k: good[k] for k in ("sessions", "down", "counts")}
        v.update(answered_by=f"{BY_CENSUS} {good['version']}", census_at=good["at"], census_why=why,
                 others_view={"unread": None})
        if win:
            _beside_census_win(v, home)
    else:
        try:
            v = _own_sessions_win(home)[0] if win else _own_sessions(root, uid, home, ps)
        except Shape as e:
            return Answer(UNREADABLE, why=str(e))
        v.update(answered_by=BY_OWN, census_at=None, census_why=why)
    # W1: where /proc hides other accounts' processes from this one, no count of their agents is taken, the census's
    # included; a Mac's ps and Windows' process list see every account's
    view, view_why = proc_view(root) if ps is None and not win else (OPEN, "")
    v.setdefault("others_view", {"unread": None}).update(view=view, why=view_why)
    if view != OPEN:
        v["counts"] = dict(v["counts"], other_accounts=None)
    return Answer(VALUE, v, at=now)


# ---------------------------------------------------------------- G7 Fuel and money (Claude Code)

USAGE_SECONDS_PER_LOOK = 0.25   # G7.4: the time one look spends reading transcripts at most; the rest waits
USAGE_BYTES_PER_RUN = 64 << 20  # and the bytes it reads at most
USAGE_TODAY_SECONDS = 4.0       # while a part of TODAY is unread, a look spends up to this on today's part alone, first
USAGE_TODAY_JUMP = 4 << 20      # more than this unread before today's part: today's part is read first, the rest after it
USAGE_FOLDERS_PER_LOOK = 100    # and the project folders whose ids it loads and writes at most
USAGE_LINE_CAP = 8 << 20        # a line longer than this is passed over unread, and counted
USAGE_SESSIONS_SHOWN = 50       # sessions in the answer, the latest first; how many more there are is said
USAGE_DAYS_SHOWN = 35           # days in the answer, up to today; the index keeps every day it counted
USAGE_EVERY_S = 30.0            # once caught up, the transcripts are looked at most this often; while history
#                                 waits, every run looks, so a machine with much history is whole in minutes
USAGE_FIELDS = (("input", "input_tokens"), ("output", "output_tokens"),
                ("cache_write", "cache_creation_input_tokens"), ("cache_read", "cache_read_input_tokens"))
_MODEL_ID = None
_SESSION_ID = None
_STAMP = None


def _usage_patterns():
    global _MODEL_ID, _SESSION_ID, _STAMP
    if _STAMP is None:
        import re
        _MODEL_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:@\[\]/-]{0,79}")
        _SESSION_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,79}")
        _STAMP = re.compile(r"(\d{4})-(\d\d)-(\d\d)T(\d\d):(\d\d):(\d\d)(\.\d+)?Z")
    return _MODEL_ID, _SESSION_ID, _STAMP


class NoCount(ValueError):
    """G7.9 (row D235): an answer of a model whose tokens are not where this version reads them. `at`: its time, or
    None."""
    at = None


def _usage_record(line):
    """One transcript line -> (time, model, session id, numbers, message id) for a usage line; None for a line that
    is JSON but no answer of a model; raises ValueError for a line that is not JSON, and NoCount for an answer whose
    kind, usage or time is not as this version knows them. Only these named fields are taken: never the message's text,
    its folder or anything else (G7.2)."""
    r = json.loads(line)
    try:
        return _usage_fields(r)
    except ValueError as e:
        e = NoCount(str(e))
        t = _usage_patterns()[2].fullmatch(r["timestamp"]) if isinstance(r.get("timestamp"), str) else None
        e.at = _moment(t) if t else None
        raise e from None


def _moment(t):
    import calendar
    return calendar.timegm(tuple(int(x) for x in t.groups()[:6]) + (0, 0, 0)) + float(t.group(7) or 0)


def _usage_fields(r):
    model_re, sid_re, stamp_re = _usage_patterns()
    if not isinstance(r, dict) or not isinstance(r.get("message"), dict):
        return None
    m = r["message"]
    model = m.get("model")
    if model == "<synthetic>":  # Claude Code's own stand-in message: no model was asked
        return None
    u = m.get("usage")
    if r.get("type") != "assistant":
        if m.get("role") == "assistant" and isinstance(model, str):
            raise ValueError("an answer in a record of another kind")
        return None
    if not isinstance(u, dict) or not ("input_tokens" in u and "output_tokens" in u):
        raise ValueError("an answer with no count")
    nums = {}
    for name, key in USAGE_FIELDS:
        v = u.get(key, 0)
        if v is None:
            v = 0
        if isinstance(v, bool) or not isinstance(v, int) or v < 0:
            raise ValueError("usage that is not counts")
        nums[name] = v
    t = stamp_re.fullmatch(r.get("timestamp") or "") if isinstance(r.get("timestamp"), str) else None
    if not t:
        raise ValueError("no time")
    at = _moment(t)
    model = model if isinstance(model, str) and model_re.fullmatch(model) else "unknown model"
    sid = r.get("sessionId")
    sid = sid if isinstance(sid, str) and sid_re.fullmatch(sid) else None
    mid = m.get("id") if isinstance(m.get("id"), str) else None
    mid = hashlib.sha256(mid.encode("utf-8", "replace")).hexdigest()[:16] if mid else None
    return at, model, sid, nums, mid, bool(r.get("isSidechain")), _usage_extra(u, nums)


def _count(v):
    return v if isinstance(v, int) and not isinstance(v, bool) and v >= 0 else None


def _usage_extra(u, nums):
    """G7.6: what a price needs beyond the four counts: the cache writes by how long they were kept (where the line
    says), the web searches, and the three words a price may hang on (speed, service tier, inference geography).
    Only these named fields; nothing is added from iterations or output_tokens_details."""
    import re
    cc = u.get("cache_creation")
    w5 = _count(cc.get("ephemeral_5m_input_tokens")) if isinstance(cc, dict) else None
    w1 = _count(cc.get("ephemeral_1h_input_tokens")) if isinstance(cc, dict) else None
    if w5 is None or w1 is None:
        w5 = w1 = 0
    wu = max(0, nums["cache_write"] - w5 - w1)
    stu = u.get("server_tool_use")
    web = (_count(stu.get("web_search_requests")) or 0) if isinstance(stu, dict) else 0
    words = []
    for key in PRICE_WORDS:
        v = u.get(key)
        words.append("" if v is None or v == "" else v if isinstance(v, str) and re.fullmatch(r"[a-z0-9_-]{1,24}", v)
                     else "other")
    return {"w5m": w5, "w1h": w1, "wu": wu, "web_search": web, "words": "|".join(words)}


def _transcripts(projects, unread=None):
    """(name under projects/, full path) of every transcript: <project>/<session>.jsonl, and the subagents' files one
    or two folders below it. Only folders are listed and only .jsonl files are named; nothing else is opened. A folder
    or an entry that could not be looked at goes in `unread` by its error's kind, never passed over in silence (G1.9)."""
    out = []
    unread = [] if unread is None else unread

    def walk(folder, rel, depth):
        try:
            entries = list(os.scandir(folder))
        except FileNotFoundError:
            return  # gone between its listing and this one
        except OSError as e:
            unread.append(type(e).__name__)
            return
        for e in entries:
            name = f"{rel}/{e.name}" if rel else e.name
            try:
                if e.is_dir(follow_symlinks=False):
                    if depth < 3:
                        walk(e.path, name, depth + 1)
                elif e.name.endswith(".jsonl") and depth >= 1 and e.is_file(follow_symlinks=False):
                    out.append((name, e.path))
            except FileNotFoundError:
                continue
            except OSError as e_:
                unread.append(type(e_).__name__)
    walk(projects, "", 0)
    return out


def _usage_lines(body):
    """The lines of a chunk that can hold an answer of a model, found by the word itself, so the rest is never split up."""
    i = body.find(b'"assistant"')
    while i >= 0:
        a, e = body.rfind(b"\n", 0, i) + 1, body.find(b"\n", i)
        e = len(body) if e < 0 else e
        if body.find(b'"usage"', a, e) >= 0 or body.find(b'"model"', a, e) >= 0:
            yield body[a:e]
        i = body.find(b'"assistant"', e)


def _start_of_day(fh, low, size, day):
    """Where the lines of `day` (its first moment, as the transcripts write a time) begin, at or after `low`: by halves,
    for a transcript grows in the order of time. A line out of that order is only read later, with the rest."""
    import re
    stamp = re.compile(rb'"timestamp": ?"(\d{4}-\d\d-\d\dT[0-9:.]{8,14}Z)"')

    def first_at(p, whole):  # the first line with a time at or after p: (its offset, its time)
        fh.seek(p)
        if not whole:
            fh.readline(USAGE_LINE_CAP)
        while fh.tell() < min(size, p + 2 * USAGE_LINE_CAP):
            a = fh.tell()
            m = stamp.search(fh.readline(USAGE_LINE_CAP))
            if m:
                return a, m.group(1)
        return None, None
    lo, hi = low, size
    while hi - lo > 1 << 18:
        mid = (lo + hi) // 2
        a, t = first_at(mid, False)
        if t is None or t >= day or a >= hi:
            hi = mid
        else:
            lo = a
    fh.seek(lo)
    while fh.tell() < size:
        a = fh.tell()
        m = stamp.search(fh.readline(USAGE_LINE_CAP))
        if m and m.group(1) >= day:
            return a
    return size


def _add(into, day, model, nums):
    row = into.setdefault(day, {}).setdefault(model, {k: 0 for k, _ in USAGE_FIELDS})
    for k, v in nums.items():
        row[k] = row.get(k, 0) + v


USAGE_HEAD_BYTES = 4096  # a transcript's first bytes, hashed: the same bytes under a new file number are the same file


def _head_of(path, n):
    try:
        with open(path, "rb") as f:
            return hashlib.sha256(f.read(n)).hexdigest()[:16]
    except OSError:
        return None


def _project_ids(state, project):
    """The reply ids already counted in one project folder, as hashes, each with the number of the transcript that
    counted it (kept for a reader of the index; a rewrite counts the whole folder again): a reply that appears in two files of one folder (a subagent's, a session's history carried into a
    new file) is counted once. One small file per folder, read only when that folder has new lines."""
    path = os.path.join(state, USAGE_IDS, hashlib.sha256(project.encode("utf-8", "replace")).hexdigest()[:16])
    ids = {}
    try:
        with open(path, encoding="ascii") as f:
            for ln in f:
                h, _, n = ln.strip().partition(" ")
                if len(h) == 16 and n.isdigit():
                    ids[h] = int(n)
    except (OSError, UnicodeDecodeError):
        pass
    return path, ids


USAGE_INDEX_FORMAT = 2  # G7.6: the index keeps the cache writes by kind and the price words; an older one is counted anew
# G2.12: the index's files carry its number in their names, so two versions whose indexes differ (another format, or
# other thresholds) each keep their own and neither counts the history anew in turns. A later version whose index an
# earlier release would count anew keeps it under a new number; uninstall knows the form with any number as ours.
USAGE_INDEX = f"usage-{USAGE_INDEX_FORMAT}.json"
USAGE_IDS = f"usage-ids-{USAGE_INDEX_FORMAT}"
USAGE_ANSWER = f"usage-answer-{USAGE_INDEX_FORMAT}.json"
PRICE_WORDS = ("speed", "service_tier", "inference_geo")
PRICE_RATES = ("input", "write_5m", "write_1h", "read", "output")
PRICES_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "prices.json")
MONTH_DAYS = 365.25 / 12


def read_prices(path=None):
    """G7.6: the tool's own price table, shipped with it and changed by hand in a release, never fetched. Every rate is
    written out per model as the page gives it, every model id it stands for written out (no match by prefix). A
    table that is missing or does not read in every part is could not be read, whole."""
    path = path or PRICES_PATH
    try:
        with open(path, "rb") as f:
            raw = f.read(READ_CAP + 1)
        doc = json.loads(raw.decode("utf-8")) if len(raw) <= READ_CAP else None
    except (OSError, ValueError):
        doc = None
    bad = Answer(UNREADABLE, why="the price table does not read")
    import re

    def rates(e):
        return all(isinstance(e.get(k), (int, float)) and not isinstance(e.get(k), bool) and e[k] >= 0 for k in PRICE_RATES)
    if not isinstance(doc, dict) or doc.get("format") != 1 or not isinstance(doc.get("models"), list) or \
            not isinstance(doc.get("read_on"), str) or not re.fullmatch(r"\d{4}-\d\d-\d\d", doc["read_on"]) or \
            not isinstance(doc.get("source"), str):
        return bad
    seen = set()
    for e in doc["models"]:
        if not isinstance(e, dict) or not isinstance(e.get("name"), str) or not rates(e) or \
                not isinstance(e.get("ids"), list) or not e["ids"]:
            return bad
        for i in e["ids"]:
            if not isinstance(i, str) or not i or i in seen:
                return bad
            seen.add(i)
        over = e.get("over")
        if over is not None and not (isinstance(over, dict) and rates(over) and _count(over.get("prompt_tokens_over"))):
            return bad
    for k in ("standard_words", "dearer_words"):
        w = doc.get(k, {})
        if not isinstance(w, dict) or not all(isinstance(v, list) and all(isinstance(x, str) for x in v) for v in w.values()):
            return bad
    return Answer(VALUE, doc)


def price_of(table, model):
    """The table's entry for this model id, matched whole; None where the table has no price for it."""
    for e in table["models"]:
        if model in e["ids"]:
            return e
    return None


def _thresholds(table):
    if table.kind != VALUE:
        return {}
    return {i: e["over"]["prompt_tokens_over"] for e in table.value["models"] if e.get("over") for i in e["ids"]}


def _add_priced(into, day, model, nums, extra, over):
    """G7.6: a reply's tokens in the bins a price needs, per local day, model and the reply's three words; a reply
    whose prompt (all of its input: input, cache reads, cache writes) is over its model's threshold goes in bins
    of its own, every token of it."""
    prompt = nums["input"] + nums["cache_read"] + nums["cache_write"]
    p = "over_" if over is not None and prompt > over else ""
    row = into.setdefault(day, {}).setdefault(model, {}).setdefault(extra["words"], {})
    for k, v in (("input", nums["input"]), ("output", nums["output"]), ("read", nums["cache_read"]),
                 ("w5m", extra["w5m"]), ("w1h", extra["w1h"]), ("wu", extra["wu"])):
        if v:
            row[p + k] = row.get(p + k, 0) + v
    if extra["web_search"]:
        row["web_search"] = row.get("web_search", 0) + extra["web_search"]


def _merge(into, src):
    for k, v in src.items():
        if isinstance(v, dict):
            _merge(into.setdefault(k, {}), v)
        elif isinstance(v, int) and not isinstance(v, bool):
            into[k] = into.get(k, 0) + v


def _words_kind(table, words):
    """standard, dearer (a word the page prices above the standard rate: priced at it, so the figure is at least),
    or no word (a word the table has no price for: not priced)."""
    std, dear, kind = table.get("standard_words", {}), table.get("dearer_words", {}), "standard"
    for key, v in zip(PRICE_WORDS, (words.split("|") + ["", "", ""])[:3]):
        if v == "" or v in std.get(key, []):
            continue
        if v in dear.get(key, []):
            kind = "dearer"
            continue
        return "no word"
    return kind


def cost_of(table, priced, oldest, first_at):
    """G7.6: the cost at API rates per local day (the days shown), since the oldest record read, and the averages.
    Every figure is "at least": an interactive session makes requests it saves in no record ("not saved", D146); any
    further reason beside it. Models with counted tokens and no price are named."""
    if table.kind != VALUE:
        return table
    t = table.value
    days, total, no_price, web = {}, {"usd": 0.0, "at_least": True, "why": ["not saved"], "priced": 0, "unpriced": {}}, set(), 0
    for day in sorted(priced):
        out = {"usd": 0.0, "at_least": True, "why": ["not saved"], "priced": 0, "unpriced": {}}
        for model, variants in priced[day].items():
            e = price_of(t, model)
            for words, bins in variants.items():
                web += bins.get("web_search", 0)
                tokens = sum(v for k, v in bins.items() if k != "web_search")
                if not tokens:
                    continue
                kind = _words_kind(t, words)
                why = set()
                if e is None:
                    no_price.add(model)
                    why.add("no price")
                    out["unpriced"][model] = out["unpriced"].get(model, 0) + tokens
                elif kind == "no word":
                    why.add("no word")
                else:
                    out["priced"] += tokens
                    if kind == "dearer":
                        why.add("dearer")
                    for p, r in (("", e), ("over_", e.get("over"))):
                        if r is None:
                            continue
                        out["usd"] += (bins.get(p + "input", 0) * r["input"] + bins.get(p + "output", 0) * r["output"]
                                       + bins.get(p + "read", 0) * r["read"] + bins.get(p + "w5m", 0) * r["write_5m"]
                                       + bins.get(p + "w1h", 0) * r["write_1h"] + bins.get(p + "wu", 0) * r["write_5m"]) / 1e6
                        if bins.get(p + "wu"):
                            why.add("unsplit")
                out["why"] = sorted(set(out["why"]) | why)
        total["usd"] += out["usd"]
        total["priced"] += out["priced"]
        _merge(total["unpriced"], out["unpriced"])
        total["why"] = sorted(set(total["why"]) | set(out["why"]))
        if day >= oldest:
            days[day] = out
    since = time.strftime("%Y-%m-%d", time.localtime(first_at)) if isinstance(first_at, (int, float)) else None
    return Answer(VALUE, {"read_on": t["read_on"], "source": t["source"], "days": days, "all": total,
                          "since": since, "since_at": first_at, "no_price": sorted(no_price), "web_searches": web})


ACCOUNT_EVERY_S = 300.0         # Claude Code's account file is read again only when it changed, and at most this often
ACCOUNT_CAP = 32 << 20          # bytes: the file keeps every folder's history, so it is far longer than READ_CAP


def _account_fields(doc):
    """G7.1: of the account file's object, the plan's name and the first-start time, each in three answers; nothing
    else of it is kept, so the email, the ids and the folders' history never leave this function."""
    import calendar
    oa = doc.get("oauthAccount")
    if oa is None:
        plan = Answer(NOT_PRESENT, why="no account signed in")
    elif isinstance(oa, dict) and isinstance(oa.get("planDisplayName"), str) and oa["planDisplayName"].strip():
        plan = Answer(VALUE, clean(oa["planDisplayName"])[:60])
    elif isinstance(oa, dict) and "planDisplayName" not in oa:
        plan = Answer(NOT_PRESENT, why="the account names no plan")
    else:
        plan = Answer(UNREADABLE, why="the plan is not in the shape this tool knows")
    first = doc.get("firstStartTime")
    m = _usage_patterns()[2].fullmatch(first) if isinstance(first, str) else None
    if first is None:
        start = Answer(NOT_PRESENT, why="no first start written")
    elif m:
        start = Answer(VALUE, float(calendar.timegm(tuple(int(x) for x in m.groups()[:6]) + (0, 0, 0))))
    else:
        start = Answer(UNREADABLE, why="the first start is not in the shape this tool knows")
    return {"plan": plan.as_dict(), "first_start": start.as_dict()}


def read_account(root, uid, state, now):
    """G7.1: from Claude Code's own account file (~/.claude.json) the plan's name and the first-start time only. The
    file is read again only when its size or time changed, and at most every ACCOUNT_EVERY_S; between, the last
    answer stands, from a small file that holds the two and nothing else."""
    home, why = _home(root, uid, state)
    if not home:
        return Answer(UNREADABLE, why=why)
    rel = os.path.join(home, ".claude.json")
    try:
        st = os.stat(os.path.join(root, rel.lstrip("/")))
    except FileNotFoundError:
        return Answer(NOT_PRESENT, why="no Claude Code account file here")
    except OSError as e:
        return Answer(UNREADABLE, why=f"the account file could not be looked at ({type(e).__name__})")
    mark = [st.st_size, st.st_mtime_ns]
    path = os.path.join(state, "account-answer.json")
    clear_litter(path)
    last = read_json(path)
    if isinstance(last, dict) and isinstance(last.get("asked_at"), (int, float)) \
            and last.get("answer") in (VALUE, UNREADABLE) and isinstance(last.get("why"), str) \
            and (last["answer"] != VALUE or isinstance(last.get("value"), dict)) \
            and ((last["answer"] == VALUE and last.get("mark") == mark) or 0 <= now - last["asked_at"] < ACCOUNT_EVERY_S):
        # a value stands while the bytes are the same; a failure only inside the window, since a refused read is not
        # a fact of the bytes and may be put right with the same size and time
        return Answer(last["answer"], last.get("value"), why=last["why"], at=last["asked_at"])
    answer = _account_answer(root, rel)
    try:  # a failed read is kept and paced as a good one: a long file is not read again at every run
        write_whole(path, json.dumps({"asked_at": now, "mark": mark, "answer": answer.kind,
                                      "value": answer.value, "why": answer.why}))
    except OSError:
        pass  # the answer stands; the next run reads the file again
    answer.at = now
    return answer


def _account_answer(root, rel):
    a = read_text(root, rel, cap=ACCOUNT_CAP)
    if a.kind != VALUE:
        return Answer(UNREADABLE, why=a.why) if a.kind == NOT_PRESENT else a
    try:
        doc = json.loads(a.value)
    except ValueError:
        return Answer(UNREADABLE, why="the account file is not JSON")
    if not isinstance(doc, dict):
        return Answer(UNREADABLE, why="the account file is not in the shape this tool knows")
    return Answer(VALUE, _account_fields(doc))


def read_usage(root, uid, state, now, running=(), prices=None):
    """G7.2, G7.4: the person's Claude Code transcripts as numbers. Between looks the last answer stands, from a small
    file, so the index is read only when a look is due. A look reads only what was added since the last, whole lines
    only, within USAGE_SECONDS_PER_LOOK and USAGE_BYTES_PER_RUN, today's part of each first, then the newest; only a line that names
    a reply's usage is parsed. A half-written last line waits. A transcript shorter than what was read, or another
    file under its name, is read again from its start with the rest of its folder, the folder's old numbers taken out. Per transcript the index keeps how
    far it was read, its numbers per local day and model, its last session record; per project folder, the hashes
    of the reply ids counted there (a reply written as several lines, or in two files of one folder, counts once)."""
    home, why = _home(root, uid, state)
    if not home:
        return Answer(UNREADABLE, why=why)
    projects = os.path.join(root, home.lstrip("/"), ".claude", "projects")
    st, err = look_at(projects)
    if err:  # G1.9: a transcripts folder that could not be looked at is never "no transcripts"
        return Answer(UNREADABLE, why=f"the transcripts folder could not be looked at ({err})")
    if st is None or not os.path.isdir(projects):
        return Answer(NOT_PRESENT, why="no Claude Code transcripts here")
    answer_path, index_path = os.path.join(state, USAGE_ANSWER), os.path.join(state, USAGE_INDEX)
    clear_litter(answer_path)
    last = read_json(answer_path)
    if isinstance(last, dict) and isinstance(last.get("asked_at"), (int, float)) and isinstance(last.get("value"), dict) \
            and not last["value"].get("behind_bytes") and 0 <= now - last["asked_at"] < USAGE_EVERY_S:
        return Answer(VALUE, last["value"], at=last["asked_at"])
    clear_litter(index_path)
    # An index that is gone, or there and not JSON (ours, damaged), means nothing is counted yet: the folders' ids
    # kept from before stand for no counted reply, so they go before anything is read. An index there whose read
    # failed may be whole: this look counts nothing and writes nothing.
    try:
        with open(index_path, "rb") as f:
            raw = f.read()
    except FileNotFoundError:
        raw = None
    except OSError:
        return Answer(UNREADABLE, why="the index of the transcripts could not be read")
    try:
        saved = json.loads(raw) if raw is not None else None
    except ValueError:
        saved = None
    # G7.6: the table's thresholds decide which bins a reply's tokens go in, so an index made under other ones, or of
    # an older format (with no write kinds), is counted anew, never mixed with what is counted now. A table that does
    # not read is an error, not an absence: the index stands, new replies go in the bins by the thresholds it was
    # made under, and only the cost says could not be read.
    table = read_prices(prices)
    thresholds = _thresholds(table)
    if isinstance(saved, dict) and saved.get("format") != USAGE_INDEX_FORMAT:
        saved = None
    if isinstance(saved, dict) and table.kind != VALUE and isinstance(saved.get("thresholds"), dict) and \
            all(_count(v) is not None for v in saved["thresholds"].values()):
        thresholds = saved["thresholds"]
    if isinstance(saved, dict) and saved.get("thresholds") != thresholds:
        saved = None
    # a usage-ids that is a link is never written through: it goes, and the count starts over as for a lost index
    if not isinstance(saved, dict) or _a_link(os.path.join(state, USAGE_IDS)):  # D156: a junction too
        saved = {}
        # only the tool's own names (16 hex characters), only regular files, only in a real folder: a usage-ids that
        # is a link is taken away as a link, never walked, so what it points at stays whole
        import re
        import stat as _stat
        ids_folder = os.path.join(state, USAGE_IDS)
        if _a_link(ids_folder):
            os.unlink(ids_folder)  # on Windows Python's unlink takes a junction away as a link, never what it leads to
        try:
            gone = os.listdir(ids_folder) if os.path.isdir(ids_folder) else []
        except FileNotFoundError:
            gone = []
        for n in gone:
            path_ = os.path.join(ids_folder, n)
            try:
                if re.fullmatch(r"[0-9a-f]{16}", n) and _stat.S_ISREG(os.lstat(path_).st_mode):
                    os.unlink(path_)
            except FileNotFoundError:
                pass
    files = saved.get("files") if isinstance(saved.get("files"), dict) else {}
    not_read = saved.get("not_read_lines", 0)
    not_read = not_read if isinstance(not_read, int) and not isinstance(not_read, bool) else 0
    next_n = max([f.get("n", 0) for f in files.values() if isinstance(f, dict) and isinstance(f.get("n"), int)] + [0]) + 1
    found, unread = [], []  # G1.9: what could not be looked at or read in this look, by its error's kind
    for rel, full in _transcripts(projects, unread):
        try:
            st = os.stat(full)
        except FileNotFoundError:
            continue
        except OSError as e:
            unread.append(type(e).__name__)
            continue
        found.append((st.st_mtime, rel, full, st))
    found.sort(key=lambda x: (-x[0], x[1]))
    budget, behind, until = USAGE_BYTES_PER_RUN, 0, 0.0
    ids_of, changed = {}, set()
    # A transcript is known by its name and its first bytes, not by its file number alone: the same bytes under a
    # new number (a home restored or moved) are the same file. A transcript shorter than what was read, or whose
    # first bytes changed, sends its folder to be counted again; what was counted from a file no longer on disk
    # stays counted, its entry and its ids kept. A transcript nothing was read from yet (new, empty when seen, or
    # waiting in a recount under way) is only a file not yet read: never a reason to count its folder again.
    redo, moved = set(), False
    for _, rel, full, st in found:
        f = files.get(rel)
        if not isinstance(f, dict) or (f.get("offset") == 0 and not f.get("tail")):
            continue
        tail = f.get("tail")
        if tail is not None and not (isinstance(tail, list) and len(tail) == 2 and all(isinstance(x, int) for x in tail)):
            redo.add(rel.split("/", 1)[0])
        elif not isinstance(f.get("offset"), int) or st.st_size < max([f["offset"]] + (tail or [])):
            redo.add(rel.split("/", 1)[0])
        elif f.get("ino") != st.st_ino or st.st_size != f["offset"]:
            head = f.get("head")
            if not (isinstance(head, list) and len(head) == 2 and _head_of(full, head[0]) == head[1]):
                redo.add(rel.split("/", 1)[0])
            elif f.get("ino") != st.st_ino:
                f["ino"], moved = st.st_ino, True
    dirty = bool(redo) or moved
    on_disk = {rel for _, rel, _, _ in found}
    for project in sorted(redo):
        for r in sorted(r for r in files if r.split("/", 1)[0] == project and r in on_disk):
            files[r] = {"n": next_n, "ino": None, "offset": 0, "days": {}, "session": None}
            next_n += 1
    # A file counted again gets a new number, and an id is kept only while its number is a file's in the index: when
    # a folder's ids are loaded, those of the old numbers are dropped (in this look, or in a later one when a look
    # ended before its ids were written), so a recount goes on over as many looks as it needs; gone files' ids stay.
    live = {f.get("n") for f in files.values() if isinstance(f, dict)}

    def count(f, rel, project, body, written):
        """The replies of whole lines, each once in its folder, into this transcript's numbers. `written`: when the file
        was last written, the day of an answer whose own time does not read."""
        nonlocal not_read
        if project not in ids_of:
            path, ids = _project_ids(state, project)
            kept = {h: n for h, n in ids.items() if n in live}
            if len(kept) < len(ids):
                changed.add(project)
            ids_of[project] = (path, kept)
        ids = ids_of[project][1]
        top = rel.count("/") == 1  # a session's own file; a subagent's numbers count in the days, not its context
        for line in _usage_lines(body):  # a line that is not a reply's usage: passed over unparsed
            try:
                rec = _usage_record(line.decode("utf-8"))
            except NoCount as e:  # G7.9: never a silent 0
                not_read += 1
                when = time.strftime("%Y-%m-%d", time.localtime(written if e.at is None else e.at))
                lost = f.setdefault("no_count", {})
                lost[when] = lost.get(when, 0) + 1
                continue
            except (ValueError, UnicodeDecodeError):
                not_read += 1
                continue
            if rec is None:
                continue
            at, model, sid, nums, mid, side, extra = rec
            if top and not side and (f.get("session") is None or at >= f["session"]["at"]):
                # a fact of this session's own file, also when the reply was counted in another file
                f["session"] = {"id": sid or os.path.basename(rel)[:-len(".jsonl")][:80], "model": model, "at": at,
                                "context_tokens": nums["input"] + nums["cache_write"] + nums["cache_read"]}
            if mid is not None:
                if mid in ids:
                    continue
                ids[mid] = f["n"]
                changed.add(project)
            when = time.strftime("%Y-%m-%d", time.localtime(at))
            _add(f["days"], when, model, nums)
            _add_priced(f.setdefault("priced", {}), when, model, nums, extra, thresholds.get(model))
            f["first_at"] = at if not isinstance(f.get("first_at"), (int, float)) else min(f["first_at"], at)

    def part(f, rel, full, at, put, skip, stop, written):
        """One chunk of a transcript from `at` up to `stop`, whole lines only: how much of that stretch still waits. How
        far it came goes to `put`; `skip` names the mark of a line past the cap that is being passed over."""
        nonlocal budget, not_read
        left = stop - at
        whole_budget = budget == USAGE_BYTES_PER_RUN
        try:
            with open(full, "rb") as fh:
                if not f.get("head"):
                    first = fh.read(USAGE_HEAD_BYTES)
                    f["head"] = [len(first), hashlib.sha256(first).hexdigest()[:16]]
                fh.seek(at)
                chunk = fh.read(min(budget, left))
                if f.get(skip):  # the rest of a line past the cap: passed over to its end, already counted
                    nl = chunk.find(b"\n")
                    gone = len(chunk) if nl < 0 else nl + 1
                    at, budget, left, chunk = at + gone, budget - gone, left - gone, chunk[gone:]
                    put(at)
                    if nl < 0:
                        if left:
                            budget = 0
                        return left
                    f[skip] = False
                end = chunk.rfind(b"\n")
                if end < 0 and len(chunk) < left:  # one line longer than what is left of this look's reading
                    if not whole_budget:
                        budget = 0  # the next look starts with it
                        return left
                    more = fh.read(USAGE_LINE_CAP)
                    nl = more.find(b"\n")
                    if nl < 0 and len(more) < USAGE_LINE_CAP:
                        return 0  # still being written
                    if nl < 0 or len(chunk) + nl + 1 > USAGE_LINE_CAP:
                        gone = len(chunk) + (nl + 1 if nl >= 0 else len(more))
                        put(at + gone)
                        budget, not_read, f[skip] = 0, not_read + 1, nl < 0
                        return max(0, left - gone)
                    chunk += more[:nl + 1]
                    end = len(chunk) - 1
        except FileNotFoundError:
            return 0
        except OSError as e:
            unread.append(type(e).__name__)
            return 0
        if end < 0:
            return 0  # a half-written line: it waits
        body = chunk[:end + 1]
        put(at + len(body))
        budget = max(0, budget - len(body))
        cut = at + len(body) < stop and len(chunk) < left  # cut by this look's limit: the rest waits for the next
        if cut:
            budget = 0
        count(f, rel, rel.split("/", 1)[0], body, written)
        return stop - at - len(body) if cut else 0

    # Today first: in every transcript written to since midnight, today's part is found and read before anything older,
    # so today's figures are whole after a few looks also where weeks of history wait. What stands before it is read
    # after, up to where today's part began; `tail` is that stretch, [its start, how far it was read].
    midnight = time.mktime(time.localtime(now)[:3] + (0, 0, 0, 0, 0, -1))
    day = time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(midnight)).encode()
    today_waits, today_until = 0, time.monotonic() + USAGE_TODAY_SECONDS
    for mtime, rel, full, st in found:
        project = rel.split("/", 1)[0]
        f = files.get(rel)
        if not isinstance(f, dict):
            f = files[rel] = {"n": next_n, "ino": st.st_ino, "offset": 0, "days": {}, "session": None}
            live.add(next_n)
            next_n += 1
            dirty = True
        if f.get("ino") is None:
            f["ino"] = st.st_ino
        if mtime < midnight or st.st_size == (f["tail"][1] if f.get("tail") else f["offset"]):
            continue
        dirty = True
        if time.monotonic() >= today_until or (project not in ids_of and len(ids_of) >= USAGE_FOLDERS_PER_LOOK):
            today_waits += 1
            continue
        budget = USAGE_BYTES_PER_RUN  # today's parts are bounded by the time, each by one chunk
        if not f.get("tail") and st.st_size - f["offset"] > USAGE_TODAY_JUMP and not f.get("skipping"):
            try:
                with open(full, "rb") as fh:
                    start = _start_of_day(fh, f["offset"], st.st_size, day)
            except OSError as e:
                unread.append(type(e).__name__)
                continue
            if start - f["offset"] > USAGE_TODAY_JUMP:
                f["tail"] = [start, start]
        if f.get("tail"):
            t = f["tail"]
            if part(f, rel, full, t[1], lambda x: t.__setitem__(1, x), "tail_skipping", st.st_size, mtime):
                today_waits += 1
        elif part(f, rel, full, f["offset"], lambda x: f.__setitem__("offset", x), "skipping", st.st_size, mtime):
            today_waits += 1
    budget, until = USAGE_BYTES_PER_RUN, time.monotonic() + (0 if today_waits else USAGE_SECONDS_PER_LOOK)
    for mtime, rel, full, st in found:
        project = rel.split("/", 1)[0]
        f = files[rel]
        stop = f["tail"][0] if f.get("tail") else st.st_size
        if stop > f["offset"]:
            dirty = True  # an offset or a skip may move even when no reply is counted
            if budget <= 0 or time.monotonic() >= until or (project not in ids_of and len(ids_of) >= USAGE_FOLDERS_PER_LOOK):
                behind += stop - f["offset"]
            else:
                behind += part(f, rel, full, f["offset"], lambda x: f.__setitem__("offset", x), "skipping", stop, mtime)
        if f.get("tail"):
            if f["offset"] >= f["tail"][0]:  # what stood before today's part is read: the two are one again
                f["offset"], f["skipping"] = f["tail"][1], bool(f.pop("tail_skipping", False))
                del f["tail"]
            elif st.st_size > f["tail"][1] and today_waits:
                behind += st.st_size - f["tail"][1]
    days, sessions, firsts, every, priced, no_count = {}, {}, [], {}, {}, {}
    where = {}  # a session's own file, by name: the project folders something was counted from under it (D147)
    oldest = time.strftime("%Y-%m-%d", time.localtime(now - (USAGE_DAYS_SHOWN - 1) * 86400))
    for rel, f in files.items():
        if f.get("days") and rel.count("/") == 1:
            project, name = rel.split("/")
            where.setdefault(name, set()).add(project)
        _merge(priced, f.get("priced") or {})
        for day, n in (f.get("no_count") or {}).items():
            no_count[day] = no_count.get(day, 0) + n
        for day, models in (f.get("days") or {}).items():
            for model, nums in models.items():
                _add(every, "all", model, nums)
                if day >= oldest:
                    _add(days, day, model, nums)
        s = f.get("session")
        if isinstance(s, dict) and (s["id"] not in sessions or s["at"] >= sessions[s["id"]]["at"]):
            sessions[s["id"]] = {k: s[k] for k in ("model", "context_tokens", "at")}
        if isinstance(f.get("first_at"), (int, float)):
            firsts.append(f["first_at"])
    # the latest 50, and beside them every running session (its context matters most when it wakes after days)
    latest = sorted(sessions, key=lambda k: -sessions[k]["at"])[:USAGE_SESSIONS_SHOWN]
    latest += sorted({k for k in running if k in sessions} - set(latest))
    value = {"sessions": {k: sessions[k] for k in latest}, "sessions_more": len(sessions) - len(latest), "days": days,
             "all": every.get("all", {}),
             "first_at": min(firsts) if firsts else None, "behind_bytes": behind, "today_waits": today_waits, "not_read_lines": not_read,
             "no_count": no_count, "two_folders": sum(1 for p in where.values() if len(p) > 1),
             "not_read_paths": len(unread), "not_read_why": sorted(set(unread))}
    value["cost"] = cost_of(table, priced, oldest, min(firsts) if firsts else None).as_dict()
    # The index first, then the folders' ids, then the answer: a look ended between them can count a reply twice
    # (one cut at an offset, or a copy in another file), never lose one.
    if dirty or not os.path.exists(index_path):
        write_whole(index_path, json.dumps({"format": USAGE_INDEX_FORMAT, "thresholds": thresholds, "files": files,
                                            "not_read_lines": not_read}, separators=(",", ":")))
    if changed:
        try:  # G13.2: by mkdir, so its parent must be there: a run never makes the state folder again from here
            os.mkdir(os.path.join(state, USAGE_IDS), **_folder_mode())
        except FileExistsError:
            pass
        for path, ids in (ids_of[p] for p in sorted(changed)):
            clear_litter(path)
            write_whole(path, "".join(f"{h} {n}\n" for h, n in ids.items()))
    write_whole(answer_path, json.dumps({"asked_at": now, "value": value}, separators=(",", ":")))
    return Answer(VALUE, value, at=now)


# ---------------------------------------------------------------- G8 The terminal view

SEP = " · "
_MORE = ("+{n} more on the page", "+{n} more", "+{n}")
_BAND_WHOSE = {"its own": "its own limit", "ours": "our bands"}


def _band_said(band, whose, full):
    """The band with whose limit it is; in the compact size the usual case, the sensor's own limit, goes unsaid."""
    return f"{band} ({_BAND_WHOSE[whose]})" if full or whose != "its own" else band


def clean(text):
    """G8.6: a name from the machine with its control characters taken out (escapes, bidi overrides, C1 codes), so
    no planted name can move the cursor, clear the screen or set the title."""
    import unicodedata
    return "".join(c for c in str(text) if not unicodedata.category(c).startswith("C"))


def cells(text):
    """Columns a line takes in a terminal: a wide character counts two, a combining mark none."""
    import unicodedata
    n = 0
    for c in text:
        if unicodedata.combining(c):
            continue
        n += 2 if unicodedata.east_asian_width(c) in "WF" else 1
    return n


def merge_dropped(lines, width):
    """G8.3 (D109): lines dropped whole next to each other are one line, saying how many and where they are. A line
    that is only its head and "+N more on the page", and the lines after it with no label that are only that, become
    the first one's head and the sum, in the longest form of the count that fits; a line with words in it, a line
    with a label of its own, and "+N more" (items not on the page) are never merged."""
    pure = re.compile(r"(.{10})\+(\d+) more on the page")
    out, run = [], None  # run: [head, count, the lines it stands for]
    for ln in lines + [None]:
        m = pure.fullmatch(ln) if ln is not None else None
        if m and run and m.group(1) == " " * 10:
            run[1] += int(m.group(2))
            run[2].append(ln)
            continue
        if run:
            if len(run[2]) == 1:
                out.append(run[2][0])
            else:
                said = [run[0] + f.format(n=run[1]) for f in _MORE]
                out.append(next((x for x in said if cells(x) <= width), run[0].rstrip()))
            run = None
        if m:
            run = [m.group(1), int(m.group(2)), [ln]]
        elif ln is not None:
            out.append(ln)
    return out


def _words_fit(text, width):
    """Whole words from the start of text that fit in width; a word that does not fit is dropped, never cut."""
    out = ""
    for w in text.split(" "):
        cand = (out + " " + w) if out else w
        if cells(cand) > width:
            break
        out = cand
    return out


def fit(head, items, width, tail="", more=0):
    """G8.3: one line no wider than width. Items are dropped whole from the end, and the line then says how many
    went; the tail (the snapshot's age) is dropped last; a word is never cut. `more` counts items the row does not
    carry (shown nowhere): they are added to the count, and the line then says "+N more", never "on the page"."""
    items = [i for i in items if i]
    for k in range(len(items), -1, -1):
        dropped = len(items) - k + more
        body = SEP.join(items[:k])
        for more_said in ([""] if not dropped else [m.format(n=dropped) for m in (_MORE if not more else _MORE[1:])]):
            parts = [p for p in (body, more_said, tail) if p]
            line = (head + SEP.join(parts)) if head.endswith(" ") or not head else head + " " + SEP.join(parts)
            if cells(line) <= width:
                return line.rstrip()
    for t in (tail, ""):
        line = (head + t).rstrip() if head.endswith(" ") else " ".join(x for x in (head.strip(), t) if x)
        if cells(line) <= width:
            return line
    return _words_fit(head.strip(), width)


class Sentence(str):
    """G8.3 (row D146): fixed words of the full size a person must read whole. Where its row cannot hold it on one
    line, the full size carries it on over more lines under the label column, by whole words, never to the page."""


def _wrapped(head, text, width):
    """A Sentence's lines at a width: whole words, the first line after its head, the rest under the label column;
    [] where one word is wider than the room, so the row is dropped as before and a word is never cut."""
    room = width - cells(head)
    out, line = [], ""
    for w in text.split(" "):
        if cells(w) > room:
            return []
        cand = f"{line} {w}" if line else w
        if line and cells(cand) > room:
            out.append(line)
            cand = w
        line = cand
    out.append(line)
    return [(head if k == 0 else " " * cells(head)) + x for k, x in enumerate(out)]


WRAP_FROM = 40  # columns: from here a row goes on over more lines; narrower, it is fitted to one (G8.3)


def _laid(head, items, width, tail=""):
    """G8.3 (order of 2026-12-24): a row at a width: its items one after another, going on under the label column where
    the line ends, so no graphics card and no amount is ever dropped for width. An item wider than the room goes on by
    its words; a word wider than the room (a folder, a link) is cut into the room's widths, as the band does."""
    items = [i for i in items if i] + ([tail] if tail else [])
    room, out, line = width - 10, [], ""
    head = head if head.strip() else " " * 10 if head else ""
    first = width - cells(head)
    for item in items:
        free = room if out else first
        cand = f"{line}{SEP}{item}" if line else item
        if cells(cand) <= free:
            line = cand
            continue
        if line:
            out.append(line)
            line = ""
        if cells(item) <= room:
            line = item
            continue
        for w in item.split(" "):
            cand = f"{line} {w}" if line else w
            if line and cells(cand) > (room if out else first):
                out.append(line)
                line, cand = "", w
            while cells(cand) > (room if out else first):
                k = len(cand)
                while cells(cand[:k]) > (room if out else first):
                    k -= 1
                out.append(cand[:k])
                cand = cand[k:]
            line = cand
    out.append(line)
    return [((head if k == 0 else " " * 10) + x).rstrip() for k, x in enumerate(out)]


def _fixed(v, digits=0):
    """G9.9: a figure in fixed digits as the page's toFixed draws it: the float's exact value, a tie away from zero."""
    if v != v or v in (float("inf"), float("-inf")):
        return f"{v:.{digits}f}"
    p, q = float(v).as_integer_ratio()  # exact: q is a power of two
    whole, rest = divmod(abs(p) * 10 ** digits, q)
    whole += 2 * rest >= q
    text = str(whole).rjust(digits + 1, "0")
    text = text[:-digits] + "." + text[-digits:] if digits else text
    return ("-" if p < 0 else "") + text  # as toFixed: a sign only below zero, so -0.4 is "-0" and -0.0 is "0"


def human_bytes(n):
    if n is None:
        return "?"
    for unit, size in (("TiB", 2 ** 40), ("GiB", 2 ** 30), ("MiB", 2 ** 20), ("KiB", 2 ** 10)):
        if abs(n) >= size:
            v = n / size
            return f"{_fixed(v, 1)} {unit}" if v < 100 else f"{_fixed(v)} {unit}"
    return f"{_fixed(n)} B"


def human_time(s):
    s = int(max(0, s))
    d_, h, m = s // 86400, s % 86400 // 3600, s % 3600 // 60
    if d_:
        return f"{d_}d {h}h"
    if h:
        return f"{h}h {m}m"
    if m:
        return f"{m}m {s % 60}s"
    return f"{s} s"


WEEKDAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def clock_words(t, now):
    """G10.23: a moment as this machine's clock shows it, hours and minutes, formatted by hand (no locale, no %-I, which
    Windows refuses): "3:17 PM" today; "Tue 3:17 PM" within the last six days, so the weekday is never today's and stays
    the latest one of that name for days; "Dec 2" before that, with ", 2025" in another year. Words that stay true
    however long after they are drawn, where an age ("4m 39s ago") is true only at the moment it is measured."""
    lt, ln = time.localtime(t), time.localtime(now)
    hm = f"{lt.tm_hour % 12 or 12}:{lt.tm_min:02d} {'AM' if lt.tm_hour < 12 else 'PM'}"
    if (lt.tm_year, lt.tm_yday) == (ln.tm_year, ln.tm_yday):
        return hm
    if 0 < now - t < 6 * 86400:
        return f"{WEEKDAYS[lt.tm_wday]} {hm}"
    day = f"{MONTHS[lt.tm_mon - 1]} {lt.tm_mday}"
    return day if lt.tm_year == ln.tm_year else f"{day}, {lt.tm_year}"


def date_words(t):
    """G10.15 (row D130): a moment in words that stay true however long they stand: "Dec 12, 3:17 PM"."""
    lt = time.localtime(t)
    return f"{MONTHS[lt.tm_mon - 1]} {lt.tm_mday}, {lt.tm_hour % 12 or 12}:{lt.tm_min:02d} {'AM' if lt.tm_hour < 12 else 'PM'}"


def _read_at(words):
    """G10.23: "at 3:17 PM" for a time of today, "Tue 3:17 PM" or "Dec 2" as they are."""
    return f"at {words}" if words[:1].isdigit() else words


def _moments(snap):
    """G10.23: the moments the band and the page show as clock times, each a whole second: the machine's start, each
    program's oldest process (yours), and the crontab's read. Read from the rows the snapshot carries, each from its
    own read's time, never from the drawing's."""
    panels = snap.get("panels", {})
    out = []
    up = _row(panels.get("machine", {}), "uptime")
    if up and up["answer"] == VALUE:
        out.append(up["at"] - up["value"])
    burning = panels.get("burning", {})
    procs = _row(burning, "processes")
    if procs and procs["answer"] == VALUE:
        out += [procs["at"] - g.get("oldest_s", 0) for g in procs["value"].get("mine", [])]
    jobs = _row(burning, "jobs")
    if jobs and jobs["answer"] == VALUE and isinstance(jobs["value"].get("crontab_at"), (int, float)):
        out.append(jobs["value"]["crontab_at"])
    return out


def clock_said(snap, now):
    """G10.23: for the page, each moment's words as the band draws them, keyed by the whole second (the page's script
    floors the same sum: a moment is a positive count of seconds, so int() is the floor), so the page says the same
    words in this machine's time, not the browser's."""
    return {str(int(t)): clock_words(t, now) for t in _moments(snap)}


def _num(v, digits=0):
    return _fixed(v, digits) if isinstance(v, (int, float)) else "?"


def counted(n, one, many=None):
    """G8.9: a count with its noun's number: "1 process", "2 processes"."""
    return f"{n} {one if n == 1 else many or one + 's'}"
def _shown(v):
    """G10.19: a share as the words say it (13% for 12.5), so its bar and colour agree with its number; None where
    it is no number."""
    return float(_num(v)) if isinstance(v, (int, float)) and v == v and v not in (float("inf"), float("-inf")) else None


def _row(panel, name):
    r = panel.get(name)
    return r if isinstance(r, dict) and r.get("answer") in KINDS else None


class Said(str):
    """G8.4: the words "X could not be read" in the full size, carrying their reason. The drawing puts them on a line
    of their own and the reason, in brackets, on the line under them, so a reason too long for the width is dropped
    alone ("+1 more on the page") and never takes the words with it (D110)."""
    why = ""


_SHORT_WHY = {WIN_COUNTERS_REFUSED: WIN_COUNTERS_REFUSED_SHORT,
              WIN_COUNTERS_NOT_GIVEN: WIN_COUNTERS_NOT_GIVEN_SHORT}  # D114: a reason too long for 80 columns, short here


def _why(text):
    """D114: a reason as the terminal draws it: its short form where it has one (the snapshot keeps the long one)."""
    return f"({clean(_SHORT_WHY.get(text, text))})"


def _said(r, full, label):
    """G8.4: a row that could not be read, in words, with its reason in the full size."""
    words = f"{label} could not be read".strip()
    if not (full and r.get("why")):
        return words
    said = Said(words)
    said.why = _why(r.get("why") or "no reason given")
    return said


def _next(r, full, label):
    """G3.4: a row at the next read, in words only, never its value field: its why in the full size."""
    why = clean(r.get("why") or "")
    return f"{label}: " + (why if full and why.endswith(NEXT_WHY) else NEXT_READ)


class _Drawing:
    """The rows of one drawing, each a head and its items; `lines` fits them to the width (G8.3). The same rows go
    into the snapshot for the band and the pane (G10.6), which fit them to their own width."""

    def __init__(self, width, full):
        self.width, self.full, self.rows, self.one = width, full, [], False

    def add(self, label, items):
        said = [i for i in items if isinstance(i, Said) and i.why]
        items = [i for i in items if i and not any(i is x for x in said)]
        head = f"{label:<10}" if label else " " * 10
        if items or not said:
            self.rows.append({"head": head, "items": items, "age": False})
            head = " " * 10
        for s in said:  # D110: the words on a line of their own, the reason under them
            self.rows += [{"head": head, "items": [str(s)], "age": False},
                          {"head": " " * 10, "items": [s.why], "age": False}]
            head = " " * 10

    def lines(self, snap, now, interval):
        age = _age(snap, now, interval)
        out = []
        for r in self.rows:
            its = [i for i in r["items"] if i]
            if (self.full and len(its) == 1 and isinstance(its[0], Sentence) and not r["age"]
                    and cells(r["head"] + its[0]) > self.width):  # D146: a fixed sentence goes on, never to the page
                wrapped = _wrapped(r["head"], its[0], self.width)
                if wrapped:
                    out += wrapped
                    continue
            if self.width >= WRAP_FROM and not self.one:
                out += _laid(r["head"], r["items"], self.width, age if r["age"] else "")
            else:
                out.append(fit(r["head"], r["items"], self.width, age if r["age"] else ""))
        return merge_dropped([ln for ln in out if ln.strip()], self.width)

    def each(self, label, items, none=""):
        """Full size: one item per line under its label; with no item, the label and `none`, so what follows it is
        never read as another section's."""
        if not items and none:
            items = [none]
        for i, item in enumerate(items):
            self.add(label if i == 0 else "", [item])


def _machine(m, dr, size, now):
    full = size == "full"
    ident = _row(m, "identity")
    up = _row(m, "uptime")
    items = []
    if ident and ident["answer"] == VALUE:
        v = ident["value"]
        items += [clean(v.get("system") or ""), clean(v.get("kernel") or ""),
                  clean(" ".join(x for x in (v.get("maker"), v.get("model")) if x)),
                  " ".join(x for x in (clean(v.get("kind") or ""), "(virtual)" if v.get("virtual") else "") if x)]
    elif ident and ident["answer"] == UNREADABLE:
        items.append(_said(ident, full, "identity"))
    if up and up["answer"] == VALUE:  # G10.23: since a clock time, true until the next drawing
        items.insert(0, f"up since {clock_words(up['at'] - up['value'], now)}")
    elif up and up["answer"] == UNREADABLE:  # G8.4 (row D195), here and below: a reading that did not answer is said
        items.insert(0, _said(up, full, "start time"))
    items = [x for x in items if x]
    if items:  # G1.3: a row with nothing to say is not laid out, not even its head
        dr.add("Machine", items)

    cpu, busy, load, pres = (_row(m, k) for k in ("cpu", "cpu_busy", "load", "pressure"))
    items = []
    if cpu and cpu["answer"] == VALUE:
        items += [clean(x) for x in cpu["value"].get("models", [])] + [f"{cpu['value'].get('logical')} logical"]
        sp = cpu["value"].get("split")  # G3.12: only where a Mac lists every kind with its count
        if isinstance(sp, list) and sp:
            items.append(", ".join(f"{count} {clean(name).lower() if name else 'of a kind the system does not name'}"
                                   for name, count in sp))
    elif cpu and cpu["answer"] == UNREADABLE:
        items.append(_said(cpu, full, "CPU model"))
    if busy and busy["answer"] == VALUE:
        items.insert(0, marked(f"{_num(busy['value']['total'])}% busy", _shown(busy["value"]["total"])))
    elif busy and busy["answer"] == UNREADABLE:
        items.insert(0, _said(busy, full, "CPU busy"))
    elif busy and busy["answer"] == NEXT_READ:
        items.insert(0, _next(busy, full, "CPU busy"))
    if load and load["answer"] == VALUE:
        items.append("load " + " ".join(_num(x, 2) for x in load["value"]))
    elif load and load["answer"] == UNREADABLE:
        items.append(_said(load, full, "load"))
    if pres and pres["answer"] == VALUE and pres["value"].get("cpu") is not None:
        items.append(f"waiting for CPU {_num(pres['value']['cpu'], 1)}%")
    elif pres and pres["answer"] == UNREADABLE:
        items.append(_said(pres, full, "pressure"))
    if items:
        dr.add("CPU", items)
    if full and busy and busy["answer"] == VALUE and busy["value"].get("cores"):
        dr.add("", ["cores " + " ".join(_num(x) for x in busy["value"]["cores"])])

    mem = _row(m, "memory")
    if mem and mem["answer"] == VALUE:
        v = mem["value"]
        items = [marked(f"{human_bytes(v['used'])} of {human_bytes(v['total'])} ({_num(100 * v['used'] / v['total'])}%)",
                        _shown(100 * v['used'] / v['total'])) if v.get("total") else "?"]
        if v.get("swap_total"):
            items.append(marked(f"swap {human_bytes(v['swap_used'])} of {human_bytes(v['swap_total'])}",
                                100 * (v['swap_used'] or 0) / v['swap_total']))
        if pres and pres["answer"] == VALUE and pres["value"].get("level"):  # G3.13: a Mac's own pressure word
            items.append(f"pressure {clean(pres['value']['level'])}")
        dr.add("Memory", items)
    elif mem and mem["answer"] == UNREADABLE:
        word = pres["value"].get("level") if pres and pres["answer"] == VALUE else None  # row D198: read all the same
        word = [f"pressure {clean(word)}"] if word else []
        dr.add("Memory", [_said(mem, full, "")] + ([] if full else word))
        if full and word:  # under the lost row's own words, never before them
            dr.add("", word)

    fs = _row(m, "filesystems")
    if fs and fs["answer"] == VALUE:
        items, unread = [], 0
        for f in fs["value"]:
            if f.get("mount") is None:  # G3.14: a Mac's other volume, by its type only, never its name
                kind = clean(f.get("type") or "unknown")
                items.append(f"a {'network share' if f.get('network') else 'volume'} of type {kind}, not measured")
                continue
            where = clean(f.get("mount", "?"))
            if f.get("network"):
                items.append(f"{where} network share, not measured")
            elif f.get("answer") != VALUE or (f.get("size") and f.get("free") is None):  # G3.19: never as full
                if not full and cells(where) > 30:
                    unread += 1
                else:
                    items.append(f"{where} could not be read")
            elif f.get("size"):
                kind = f", {clean(f['type'])}" if f.get("type") else ""  # G3.18 (row D155): its type, as the page shows it
                items.append(f"{where} {disk_pct(f)}% of {human_bytes(f['size'])}{kind}")
        if unread:
            items.append(f"{unread} more could not be read")
        if not full:  # volumes only their type is known of (a Mac's others) say the same words: once, with their number
            same = {i: items.count(i) for i in items}
            items = [i.replace("a volume ", f"{n} volumes ", 1).replace("a network share ", f"{n} network shares ", 1)
                     if n > 1 else i for i, n in same.items()]
        (dr.each if full else dr.add)("Disks", items)
    elif fs and fs["answer"] == UNREADABLE:
        dr.add("Disks", [_said(fs, full, "file systems")])

    rates = _row(m, "disk_rates")
    if rates and rates["answer"] == VALUE and rates["value"]:
        # G8.8: a rate left out (a drive new since the last reading, or its counters went backwards) is the name alone
        items = [f"{clean(n)} read {human_bytes(rw[0])}/s write {human_bytes(rw[1])}/s" if rw else clean(n)
                 for n, rw in rates["value"].items()]
        (dr.each if full else dr.add)("Drives", items)
    elif rates and rates["answer"] == NEXT_READ:
        dr.add("Drives", [_next(rates, full, "drive rates")])
    elif rates and rates["answer"] == UNREADABLE:
        dr.add("Drives", [_said(rates, full, "drive rates")])
    links, net = _row(m, "links"), _row(m, "net_rates")
    if links and (links["answer"] == UNREADABLE or links["answer"] == VALUE and links["value"]):
        nr = net["value"] if net and net["answer"] == VALUE else {}
        lost = links["answer"] == UNREADABLE  # row D198: the rates are said beside links that were lost, never left out
        items = [_said(links, full, "network links")] if lost else []
        for ln in [] if lost else links["value"]:
            if not full and ln.get("state") not in ("up", None):  # None: a Mac link with no state word (G3.15)
                continue
            state = ln.get("state")
            wifi = ln.get("wifi") and "wi-fi" not in str(ln["name"]).lower()  # Windows names its Wi-Fi so already
            t = f"{clean(ln['name'])}{' Wi-Fi' if wifi else ''}" + (f" {clean(state)}" if state else "")
            if ln.get("speed_mbps"):
                t += f" {ln['speed_mbps']} Mb/s"
            if nr.get(ln["name"]):  # G8.8: a link new since the last reading, or gone backwards, has no rate
                rx, tx = nr[ln["name"]]
                t += f" in {human_bytes(rx)}/s out {human_bytes(tx)}/s"
            items.append(t)
        if lost and net and net["answer"] in (VALUE, NEXT_READ):  # a rate is kept for a listed link alone: none will come
            items.append("network rates could not be read")
        elif net and net["answer"] == NEXT_READ:
            items.append(_next(net, full, "network rates"))
        elif net and net["answer"] == UNREADABLE:
            items.append(_said(net, full, "network rates"))
        if items:
            (dr.each if full else dr.add)("Network", items)
    power = _row(m, "power")
    if power and power["answer"] == VALUE and power["value"]:
        v = power["value"]
        items = [f"{clean(b.get('name', 'battery'))} {_num(b.get('percent'))}%"
                 + (" charging" if str(b.get("status") or "").lower() == "charging" else "")  # G3.8: the reader's own word
                 for b in v.get("batteries", [])]
        if v.get("mains") is not None:
            items.append("on mains" if v["mains"] else "on battery")
        dr.add("Power", items)
    elif power and power["answer"] == UNREADABLE:
        dr.add("Power", [_said(power, full, "power")])
    gpus = _row(m, "gpus")
    if gpus and gpus["answer"] == VALUE and gpus["value"]:
        items = []
        for g in gpus["value"]:
            t = clean(g.get("name") or g.get("vendor") or "GPU")
            if g.get("busy") is not None:
                t += f" {_num(g['busy'])}%" + (f" busy over {_num(g['busy_s'])} s" if full and g.get("busy_s") else "")
            elif g.get("busy_unread"):
                t += " busy could not be read"  # D178: its why beside the GPUs
            elif g.get("busy_next"):
                t += " busy at the next read"
            if g.get("vram_total") and g.get("vram_used") is None:  # in words, never a mark or a zero (its why beside)
                t += f" {human_bytes(g['vram_total'])} memory, in use " + ("could not be read" if g.get("vram_unread")
                                                                          else "not given")
            elif g.get("vram_total"):
                t += f" {human_bytes(g.get('vram_used'))} of {human_bytes(g['vram_total'])}"
            if g.get("temp_c") is not None:
                band, whose = gpu_band(g)
                t += f" {_num(g['temp_c'])} C" + (f" {_band_said(band, whose, full)}" if band else "")
            if full and g.get("power_w") is not None:
                t += f" {_num(g['power_w'])} W"
            if full and g.get("fan") is not None:
                t += f" fan {_num(g['fan'])}%"
            if g.get("source") == "kernel" and g.get("nothing"):
                t += " (no figure from the kernel)"  # a card the kernel names and gives no figure of: said, never blank
            pct = _shown(g.get("busy"))  # G10.19: the share as said; the colour the worse of it and its heat
            heat = HEAT_COLOUR.get(gpu_band(g)[0]) if g.get("temp_c") is not None else None
            items.append(marked(t, pct, _worse(pct_colour(pct) if pct is not None else None, heat)))
        parts = [x for x in (gpus.get("why") or "").split("; ") if x]
        if parts and not full:
            items.append("part could not be read")
        (dr.each if full else dr.add)("GPUs", items)
        if full:
            for x in parts:
                said = Said("part could not be read")  # D110: the words on a line of their own, the reason under
                said.why = _why(x)
                dr.add("", [said])
    elif gpus and gpus["answer"] == UNREADABLE:
        dr.add("GPUs", [_said(gpus, full, "GPUs")])
    _left_out(m, dr, full)


def _left_out(panel, dr, full):
    """Row D200: the full size says which readings are not made on a Mac; another system's panel has no such row."""
    r = _row(panel, "left_out")
    if full and r and r["answer"] == VALUE:
        dr.add("", [Sentence(f"not read on a Mac in this version: {clean(r['value'])}")])


def _job_item(j, whose):
    """One job in the full size. A job whose file could not be read (a Mac's, G5.10) says so on a line of its own in
    words of a fixed length, and the file's name with the reason under it (D110): "a job file of launch daemons could
    not be read (the system's)", then "(x.plist: the reason)"; a reason that names the file already is not doubled."""
    why, src = clean(j.get("why", "")), clean(j.get("from", ""))
    head, sep, reason = why.partition(" could not be read (")
    if not j.get("program") and sep and reason.endswith(")"):
        said = Said(f"a job file of {src} could not be read ({whose})")
        said.why = f"({reason}" if head in reason else f"({head}: {reason}"
        return said
    return f"{clean(j.get('schedule') or 'schedule not read')} {clean(j.get('program') or why)} ({src}, {whose})"


def _heat(h, dr, size):
    full = size == "full"
    temps, unread, headed = [], [], False
    for k in ("temperatures", "drives"):
        r = _row(h, k)
        if r and r["answer"] == VALUE:
            temps += [t for t in r["value"] if t.get("answer") == VALUE and t.get("c") is not None]
            unread += [clean(t.get("name") or t.get("label") or t.get("chip") or "?") for t in r["value"]
                       if t.get("answer") == UNREADABLE]
        elif r and r["answer"] == UNREADABLE:
            dr.add("" if headed else "Heat", [_said(r, full, k)])  # D110: the label heads one line
            headed = True
    temps.sort(key=lambda t: -t["c"])
    items = []
    for t in temps if full else temps[:2]:
        band, whose = heat_band(t["c"], t.get("max"), t.get("crit"))
        items.append(marked(f"{clean(t.get('name') or t.get('label') or t.get('chip') or '?')} {_num(t['c'])} C "
                            f"{_band_said(band, whose, full)}", None, HEAT_COLOUR.get(band)))
    # G1.1 (row D185): a sensor that did not answer is named, beside those that did; the short form names three
    items += [f"{n} could not be read" for n in (unread if full else unread[:3])]
    if not full and len(unread) > 3:
        items.append(f"{counted(len(unread) - 3, 'more temperature')} could not be read")
    thr = _row(h, "throttling")
    tail = []
    th = _row(h, "thermal")  # G4.5: a Mac's own thermal state
    if th and th["answer"] == VALUE:
        v = th["value"]
        lv = [f"{w} warning level {v[k]}" for k, w in (("thermal_level", "thermal"), ("performance_level", "performance"))
              if isinstance(v.get(k), int) and (v[k] or k == "thermal_level")]
        tail += lv or ["no thermal warning recorded"]
        if isinstance(v.get("speed_limit"), int) and v["speed_limit"] < 100:
            tail.append(f"CPU speed limited to {v['speed_limit']}%")
    elif th and th["answer"] == UNREADABLE:
        tail.append(_said(th, full, "thermal state"))
    if thr and thr["answer"] == VALUE and "limit_now" in thr["value"]:  # G15.1: Windows' reading of the moment
        lim = thr["value"]["limit_now"]
        tail.append(f"CPU speed limited to {lim}% now" if isinstance(lim, int) and lim < 100 else "CPU speed not limited now")
    elif thr and thr["answer"] == VALUE:
        tail.append("throttled since the last run" if thr["value"].get("throttled") else "not throttled since the last run")
    elif thr and thr["answer"] == UNREADABLE:
        tail.append(_said(thr, full, "throttling"))
    elif thr and thr["answer"] == NEXT_READ:
        tail.append(_next(thr, full, "throttling"))
    fans = _row(h, "fans")
    if fans and fans["answer"] == VALUE and fans["value"]:
        read = [f for f in fans["value"] if f.get("answer") == VALUE]  # D185: one not read is never one standing still
        if read:
            tail.append(f"{len([f for f in read if f.get('rpm')])} of {counted(len(read), 'fan')} turning")
        lost = sum(1 for f in fans["value"] if f.get("answer") == UNREADABLE)
        if lost:
            tail.append(f"{counted(lost, 'fan')} could not be read")
    elif fans and fans["answer"] == UNREADABLE:
        tail.append(_said(fans, full, "fans"))
    if not full and len(temps) > 2:
        items.insert(2, f"+{counted(len(temps) - 2, 'cooler sensor')}")
    if full:
        dr.each("" if headed else "Heat", items)
        if fans and fans["answer"] == VALUE:
            dr.each("Fans", [f"{clean(f.get('label', '?'))} {_num(f.get('rpm'))} rpm"
                             + (f" ({_num(f['share'])}% of its range)" if f.get("share") is not None else "")
                             if f.get("answer") == VALUE else f"{clean(f.get('label', '?'))} could not be read"
                             for f in fans["value"] if f.get("answer") in (VALUE, UNREADABLE)])
        zones = _row(h, "zones")
        if zones and zones["answer"] == VALUE:
            dr.each("Zones", [f"{clean(z.get('zone', '?'))} {_num(z.get('c'))} C" + "".join(
                f" {clean(t.get('type', '?'))} at {_num(t.get('c'))} C" for t in z.get("trips", []))
                if z.get("answer") == VALUE else f"{clean(z.get('zone', '?'))} could not be read"
                for z in zones["value"] if z.get("answer") in (VALUE, UNREADABLE)])
        elif zones and zones["answer"] == UNREADABLE:
            dr.add("Zones", [_said(zones, full, "thermal zones")])
        if tail:
            dr.add("" if items or headed else "Heat", tail)
        mm = _row(h, "macmon")
        if mm and mm["answer"] == VALUE and mm["value"].get("here") is False:
            dr.add("", list(MACMON_ITEMS))
        _left_out(h, dr, full)
    elif items or tail:
        dr.add("" if headed else "Heat", items + tail)


SCREEN_LIST = 3   # names a long list gives in the compact size, the first screen; the rest are counted by what they are
FULL_LIST = 40    # jobs and listening servers the full size gives; the page has them all


def _listed(items, what):
    """A long list as the full size gives it: its first FULL_LIST, then how many more the page has."""
    return items[:FULL_LIST] + ([f"+{len(items) - FULL_LIST} more {what} on the page"] if len(items) > FULL_LIST else [])


def _burning(b, dr, size, now):
    full = size == "full"
    procs = _row(b, "processes")
    if procs and procs["answer"] == VALUE:
        v = procs["value"]
        oth = v.get("others") or {}
        # G5.14: where other accounts are not seen, the total is only what this account sees, and says so
        seen = oth.get("view", OPEN) == OPEN
        items = [counted(v.get("total"), "process", "processes") if seen else f"{v.get('total')} you can see"]
        if v.get("zombies"):
            items.append(f"{v['zombies']} defunct")
        nameless = oth.get("account_unread") or 0  # G15.1: on Windows, read, but whose it is could not be read
        items += _others_words(oth, "processes",
                               lambda: f"{counted(sum(oth.get('by_program', {}).values()) - nameless, 'process', 'processes')}"
                                       f" of {counted(oth['accounts'], 'other account')}")
        if nameless:  # G15.1: the third answer, never folded into another account's
            items.append(f"{counted(nameless, 'process', 'processes')} whose account could not be read")
        dr.add("Burning", items)
        groups = v.get("mine", [])
        for g in groups if full else groups[:SCREEN_LIST]:
            facts = [f"{clean(g['program'])} ×{g['count']}",
                     f"{_num(g['cpu_now'])}% CPU" if g.get("cpu_now") is not None else "CPU now not yet read",
                     human_bytes(g.get("memory")),  # G10.23: the oldest one's start, as a clock time
                     ("since " if g["count"] == 1 else "oldest since ") + clock_words(procs["at"] - g.get("oldest_s", 0), now)]
            if g.get("long_with_no_terminal") and full:
                facts.append(f"{g['long_with_no_terminal']} running a day or more with no terminal")
            if g.get("left_by_starter") and full:
                facts.append(f"{g['left_by_starter']} left running by what started them")
            dr.add("", facts)
        if not full and groups:
            rest = len(groups) - SCREEN_LIST + v.get("mine_more", 0)
            some = "at least " if v.get("mine_more") else ""  # the groups the snapshot does not carry are not in the sums
            long, left = (sum(g.get(k) or 0 for g in groups) for k in ("long_with_no_terminal", "left_by_starter"))
            dr.add("", [f"+{rest} more program{'' if rest == 1 else 's'} of yours" if rest > 0 else "",
                        f"{some}{long} running a day or more with no terminal" if long else "",
                        f"{some}{left} left running by what started them" if left else ""])
    elif procs and procs["answer"] == UNREADABLE:
        dr.add("Burning", [_said(procs, full, "processes")])
    lis = _row(b, "listening")
    if lis and lis["answer"] == VALUE:
        mine = lis["value"].get("mine", [])
        if full:
            dr.each("Listening", _listed([f"{r['port']} {r['scope']} " + (clean(r["program"]) if r.get("program")
                                                                           else clean(r.get("why", "")))
                                          for r in mine], "of yours"), none="none of yours")
            if lis["value"].get("others"):
                dr.add("", [f"{lis['value']['others']} of other accounts"])
            if lis["value"].get("unread"):  # G15.1: the third answer, said apart
                dr.add("", [f"{lis['value']['unread']} whose account could not be read"])
        else:
            scopes = {}
            for r in mine:
                scopes[r["scope"]] = scopes.get(r["scope"], 0) + 1
            items = [f"{len(mine)} of yours"] + [f"{n} {s}" for s, n in sorted(scopes.items())]
            if lis["value"].get("others"):
                items.append(f"{lis['value']['others']} of other accounts")
            if lis["value"].get("unread"):
                items.append(f"{lis['value']['unread']} whose account could not be read")
            dr.add("Listening", items)
    elif lis and lis["answer"] == UNREADABLE:
        dr.add("Listening", [_said(lis, full, "listening servers")])
    jobs = _row(b, "jobs")
    if jobs and jobs["answer"] == VALUE:
        v = jobs["value"]
        said = v.get("crontab_said") if isinstance(v.get("crontab_said"), str) else ""
        failed = said.startswith("your crontab could not be read")
        part = bool(v.get("unread") or v.get("lines_not_read") or v.get("tasks_unread"))  # G5.11: a part not read
        tasks_unread = f"{counted(v['tasks_unread'], 'scheduled task')} whose account could not be read" \
            if v.get("tasks_unread") else ""
        if full:
            own = sum(1 for j in v.get("system", []) if j.get("windows") is True)  # row D208: under one line, the last
            dr.each("Jobs", _listed([_job_item(j, "yours") for j in v.get("mine", [])], "jobs of yours") +
                    _listed([_job_item(j, "the system's") for j in v.get("system", []) if j.get("windows") is not True],
                            "of the system's jobs") +
                    ([f"{own} of Windows' own scheduled jobs (the page lists each)"] if own else []),
                    none="none that could be read" if failed or part else "none of yours or the system's")
            if v.get("others"):
                dr.add("", [f"{v['others']} of other accounts"])
            for src in v.get("unread") or []:
                dr.add("", [f"{clean(str(src))} could not be read"])
            if v.get("lines_not_read"):
                n = v["lines_not_read"]
                dr.add("", [f"{n} cron line{'' if n == 1 else 's'} could not be read"])
            if tasks_unread:
                dr.add("", [tasks_unread])
            if isinstance(v.get("crontab_at"), (int, float)):
                dr.add("", [f"your crontab read {_read_at(clock_words(v['crontab_at'], now))}"])  # G10.23
            if said:
                dr.add("", [clean(said)])
            if "crontab" in v and v["crontab"] is None:  # G5.10: a Mac's
                dr.add("", ["your crontab is not read on a Mac"])
        else:
            items = [f"{len(v.get('mine', []))} of yours"] + (["your crontab could not be read"] if failed else []) + \
                [f"{len(v.get('system', []))} of the system"]
            if v.get("others"):
                items.append(f"{v['others']} of other accounts")
            if tasks_unread:
                items.append(tasks_unread)
            elif part:
                items.append("part could not be read")
            if isinstance(v.get("crontab_at"), (int, float)):
                items.append(f"your crontab read {_read_at(clock_words(v['crontab_at'], now))}")  # G10.23
            dr.add("Jobs", items)
    elif jobs and jobs["answer"] == UNREADABLE:
        dr.add("Jobs", [_said(jobs, full, "jobs")])


def disk_pct(f):
    """How full a file system is, as `df` says it: the used part of what a person's files can take, the part kept
    for the system left out, rounded up. A Mac's row has no `used` (its volumes share one space): what is not free."""
    if not isinstance(f.get("used"), (int, float)):
        return int(_num(100 * (f["size"] - f.get("free", 0)) / f["size"]))
    room = f["used"] + f.get("free", 0)
    return -(-100 * f["used"] // room) if room else 0


def _others_words(o, what, counted):
    """W1: what is said of other accounts' processes or agents. Hidden and not read are said in words, with no
    figure: never a 0 and never none. Where they are open, the count only above 0 (`counted`), as before; processes
    whose status could not be read are said as such. A snapshot with no view (a Mac, an older one) reads open."""
    view = o.get("view", OPEN)
    if view == HIDDEN:
        out = [f"other accounts' {what} are hidden on this computer"]
    elif view != OPEN:
        out = [f"other accounts' {what} could not be read"]
    else:
        out = [counted()] if o.get("accounts") else []
    n = o.get("unread")
    if isinstance(n, int) and n > 0:
        out.append(f"{n} process{'' if n == 1 else 'es'} could not be read")
    return out


def _agents(a, dr, size, now):
    """G6.5: panel 4 for Claude Code: the counts, the sessions, and which read answered."""
    full = size == "full"
    r = _row(a, "claude_code")
    if not r or r["answer"] == NOT_PRESENT:  # G8.4: not present is not laid out
        return
    if r["answer"] != VALUE:
        dr.add("Agents", [_said(r, full, "agents")])
        return
    v, c = r["value"], r["value"].get("counts", {})
    n = c.get('running', len(v.get('sessions', [])))
    items = [f"{n} Claude Code session" + ("" if n == 1 else "s")]
    if c.get("waiting"):
        items.append(f"{c['waiting']} waiting on you")
    if c.get("hidden"):
        items.append(f"{c['hidden']} with no window")
    if c.get("down"):
        items.append(f"{c['down']} down")
    items += _others_words(dict(v.get("others_view") or {}, accounts=c.get("other_accounts")), "agents",
                           lambda: f"{c['other_accounts']} of other accounts")
    if c.get("no_session_file"):
        items.append(f"{c['no_session_file']} with no session file")
    if c.get("session_file_unread"):
        items.append(f"{c['session_file_unread']} whose session file could not be read")
    if c.get("account_unread"):
        items.append(f"{c['account_unread']} whose account could not be read")
    dr.add("Agents", items)
    sessions, by = v.get("sessions", []), f"by {clean(v.get('answered_by', '?'))}"
    if full or len(sessions) <= SCREEN_LIST:
        dr.add("", [by])
    else:
        states = {}
        for sn in sessions:
            said = clean(sn.get("status") or "status not said")
            states[said] = states.get(said, 0) + 1
        dr.add("", [f"{k} {said}" for said, k in sorted(states.items(), key=lambda x: -x[1])] + [by])
        sessions = sorted(sessions, key=lambda sn: {"waiting": 0, "busy": 1}.get(sn.get("status"), 2))
    for sn in sessions if full else sessions[:SCREEN_LIST]:
        facts = [clean(sn.get("name") or "no name"), clean(sn.get("status") or "status not said")]
        if sn.get("window") is False:
            facts.append("no window")
        if isinstance(sn.get("started_at"), (int, float)):
            facts.append(f"up since {clock_words(sn['started_at'], now)}")  # G10.23
        if full and sn.get("folder"):
            facts.append(clean(sn["folder"]))
        dr.add("", facts)
    if not full and len(sessions) > SCREEN_LIST:
        k = len(sessions) - SCREEN_LIST
        dr.add("", [f"+{k} more session{'' if k == 1 else 's'}"])
    if full:
        for dn in v.get("down", []):
            dr.add("", [f"down: {clean(dn.get('name') or 'no name')}", clean(dn.get("folder") or "")])
        if v.get("answered_by") == BY_OWN:
            dr.add("", ["window or not: not read without Windstorm Tardigrade"])
            dr.add("", ["waiting on you: not read without Windstorm Tardigrade"])
        if v.get("window_untold"):
            dr.add("", [WINDOW_UNTOLD])
        if v.get("census_why"):
            dr.add("", [Sentence(clean(v["census_why"]))])
        if v.get("note"):
            dr.add("", [Sentence(clean(v["note"]))])
        if isinstance(v.get("census_at"), (int, float)) and now - v["census_at"] > 2 * CENSUS_EVERY_S:
            dr.add("", [f"the census answered {human_time(now - v['census_at'])} ago"])


def human_count(n):
    """A count of tokens: 820, 4.5 k, 52 k, 4.1 M, 1.2 G."""
    if not isinstance(n, (int, float)):
        return "?"
    for unit, size in (("G", 1e9), ("M", 1e6), ("k", 1e3)):
        if abs(n) >= size:
            v = n / size
            return f"{_fixed(v, 1)} {unit}" if v < 10 else f"{_fixed(v)} {unit}"
    return _fixed(n)


FUEL_SAID = ("Tokens as Claude Code wrote them in its transcripts on this machine; use on another machine or on the web "
             "is not here.")
UNSAVED_SAID = ("not in these tokens or in the cost: requests an interactive Claude Code session makes and does not save "
                "in its record, so every cost here says at least")  # D146: once, for both
QUOTA_SAID = "quota left: not readable without your login token; this tool does not read it"


def _sum_in(models):
    """(in, out, cache read) over models: in is the input, the cache written and the cache read."""
    i = o = c = 0
    for n in (models or {}).values():
        i += n.get("input", 0) + n.get("cache_write", 0) + n.get("cache_read", 0)
        o += n.get("output", 0)
        c += n.get("cache_read", 0)
    return i, o, c


def _fuel_today(r, now):
    if not r or r["answer"] != VALUE:
        return None
    return (r["value"].get("days") or {}).get(time.strftime("%Y-%m-%d", time.localtime(now)), {})


CONTEXT_SHOWN = 10  # running sessions named in the context row, the largest first; the rest are counted
STILL_COUNTING = " (still counting)"  # after a token figure while earlier transcripts wait to be read (G7.5)
PART_UNREAD = " (a part could not be read)"  # G1.9: after a figure while a transcript or its folder could not be read


def _today_waits(v):
    """Whether a part of today's transcripts is still unread: only then is today's own figure still counting."""
    return v.get("today_waits", v.get("behind_bytes"))


TOKENS_UNREAD = "tokens could not be read (Claude Code may have changed its files)"  # G7.9 (row D235)


def _no_count(v, now):
    """G7.9: today's answers of a model in whose record no count was found where this version reads one."""
    return (v.get("no_count") or {}).get(time.strftime("%Y-%m-%d", time.localtime(now)), 0)


def _unread_said(v):
    """G1.9 (row D150): the transcripts and folders this look could not read, by count and error kind, or ''."""
    n = v.get("not_read_paths") or 0
    if not n:
        return ""
    return (f"{n} transcript{'' if n == 1 else 's'} or folder{'' if n == 1 else 's'} could not be read "
            f"({', '.join(clean(str(k)) for k in v.get('not_read_why') or []) or 'no kind said'}); the figures leave "
            f"{'it' if n == 1 else 'them'} out")


def _fuel(panels, dr, size, now):
    """G7.5: panel 5 for Claude Code, in the maintainer's ruled words."""
    full = size == "full"
    r = _row(panels.get("fuel", {}), "claude_code")
    if not r or r["answer"] == NOT_PRESENT:
        return
    if r["answer"] != VALUE:
        dr.add("Fuel", [_said(r, full, "fuel")])
        return
    v, today = r["value"], _fuel_today(r, now)
    i, o, c = _sum_in(today)
    items = [f"today {human_count(i)} tokens in", f"{human_count(o)} out" + (STILL_COUNTING if _today_waits(v) else "")
             + (PART_UNREAD if v.get("not_read_paths") or _no_count(v, now) else "")]
    if not today and _no_count(v, now):  # G7.9: never "0" for answers whose count was not found
        items = [TOKENS_UNREAD]
    if i:
        items.append(f"{_num(100 * c / i)}% of the input read from cache")
        most = max(today, key=lambda m: sum(today[m].values()))
        items.append(f"most: {clean(most)}")
    dr.add("Fuel", items)
    ag = _row(panels.get("agents", {}), "claude_code")
    running = ag["value"].get("sessions", []) if ag and ag["answer"] == VALUE else []
    ctx = []
    for sn in running:
        u = (v.get("sessions") or {}).get(sn.get("session_id"))
        if isinstance(u, dict) and isinstance(u.get("context_tokens"), (int, float)):
            ctx.append((u["context_tokens"], clean(sn.get("name") or "no name")))
    if ctx:
        ctx.sort(key=lambda x: -x[0])
        parts = [f"{name} {human_count(n)}" for n, name in ctx[:CONTEXT_SHOWN if full else SCREEN_LIST]]
        rest = len(ctx) - len(parts)
        dr.add("", [f"context at last reply: {parts[0]}"] + parts[1:]
               + ([f"+{rest} more session{'' if rest == 1 else 's'}"] if rest else []))
    if full and len(running) > len(ctx):
        k = len(running) - len(ctx)
        dr.add("", [f"{k} running session{'' if k == 1 else 's'} with no context figure yet"])
    if not full:
        return
    for model in sorted(today or {}):
        mi, mo, _ = _sum_in({model: today[model]})
        dr.add("", [f"today by model: {clean(model)} {human_count(mi)} in", f"{human_count(mo)} out"])
    for k in range(6, 0, -1):
        t = now - k * 86400
        day = (v.get("days") or {}).get(time.strftime("%Y-%m-%d", time.localtime(t)))
        if day:
            di, do, _ = _sum_in(day)
            dr.add("", [f"{time.strftime('%a', time.localtime(t))}  {human_count(di)} in", f"{human_count(do)} out"])
    ai, ao, _ = _sum_in(v.get("all"))
    if isinstance(v.get("first_at"), (int, float)):
        first = time.strftime("%Y-%m-%d", time.localtime(v["first_at"]))
        dr.add("", [f"all days {human_count(ai)} in", f"{human_count(ao)} out, counted since {first}, the oldest "
                    "transcript kept here"])
    if v.get("behind_bytes"):
        dr.add("", [f"reading earlier transcripts: {human_bytes(v['behind_bytes'])} to go"])
    if v.get("sessions_more"):
        dr.add("", [f"+{counted(v['sessions_more'], 'more session')} in the transcripts not shown"])
    if v.get("not_read_lines"):
        dr.add("", [f"{counted(v['not_read_lines'], 'line')} not read"])
    if _unread_said(v):
        dr.add("", [Sentence(_unread_said(v))])
    if v.get("two_folders"):  # D147: ids are kept per folder, so a copied or moved record counts in each
        k = v["two_folders"]
        dr.add("", [Sentence(f"{k} session{' has its record' if k == 1 else 's have their records'} in more than "
                    "one project folder: a reply that stands in both is counted twice")])
    dr.add("", [Sentence(FUEL_SAID)])
    dr.add("", [Sentence(UNSAVED_SAID)])
    dr.add("", [Sentence(QUOTA_SAID)])


def money(v):
    return f"${v:,.2f}" if v < 100 else f"${v:,.0f}"


COST_WHY = {"unsplit": "some cache writes do not say how long they were kept, so they are priced at the 5-minute rate",
            "dearer": "some replies ran at a speed or a place the page prices above the standard rate; they are priced "
                      "at the standard rate",
            "no word": "some replies carry a word the table has no price for; they are not priced",
            "no price": "some models have no price known yet; their tokens are counted, their cost is not"}


COST_NOT_A_BILL = ("These figures are list prices times the tokens counted on this machine. They are not a bill; "
                   "a subscription plan is billed differently.")


OLDER_WAIT = "older days are still being read; their sum comes when it is whole"
PRICES_OLD_DAYS = 45  # from here on the cost says how old its price list is, not its date alone


def _cost(panels, dr, size, now):
    """G7.6: the cost at API rates, every figure on the line that says so and the table's date; never money owed."""
    import datetime
    full = size == "full"
    r = _row(panels.get("fuel", {}), "claude_code")
    if not r or r["answer"] != VALUE or not isinstance(r["value"].get("cost"), dict):
        if full:  # row D198: with no Fuel row above it, the plan carries that name itself
            _account(panels, dr, "Fuel" if not r or r["answer"] == NOT_PRESENT else "")
        return
    c = r["value"]["cost"]
    if c["answer"] != VALUE:
        dr.add("Cost", [f"cost at API rates could not be read ({c['why']})"])
        if full:
            _account(panels, dr)
        return
    v = c["value"]
    # while earlier transcripts wait to be read, every figure says so and no average is drawn (an average over a
    # history half read is no average)
    waiting = bool(r["value"].get("behind_bytes"))
    # G1.9, G7.9: a part could not be read, so no figure stands as whole
    part = bool(r["value"].get("not_read_paths") or r["value"].get("no_count"))
    more = PART_UNREAD if part else ""
    at_least = lambda x: "at least " if x["at_least"] else ""  # noqa: E731
    today, facts = time.strftime("%Y-%m-%d", time.localtime(now)), []
    old = (datetime.date.fromisoformat(today) - datetime.date.fromisoformat(v["read_on"])).days
    said = (f"at API rates (list prices of {v['read_on']}"
            + (f", {old} days old: newer prices are not in it" if old > PRICES_OLD_DAYS else "") + ")")

    def amount(x, words):  # never a $0.00 for tokens whose price is not known (order of 2026-12-24)
        return f"{at_least(x)}{money(x['usd'])}{words}" if x["usd"] or not (x.get("unpriced") or x.get("priced") == 0) else ""
    if today in v["days"]:
        day = v["days"][today]
        words = (STILL_COUNTING if _today_waits(r["value"]) else "") + (PART_UNREAD if part else "")
        if amount(day, words):
            facts.append(f"today {amount(day, words)}")
        for m, n in sorted((day.get("unpriced") or {}).items(), key=lambda x: -x[1]):
            facts.append(f"no price known for {clean(m)} yet: its {human_count(n)} tokens of today are in no amount here")
    elif _no_count(r["value"], now):
        facts.append("today's cost could not be read")
    if v.get("since") and waiting:  # the owner's word of 2026-12-24: weeks half read beside a day are a false sum
        facts.append(OLDER_WAIT)
    elif v.get("since") and amount(v["all"], more):
        a = v["all"]
        facts.append(f"since {v['since']}, the oldest record this dashboard has read: {amount(a, more)}")
        span = (datetime.date.fromisoformat(today) - datetime.date.fromisoformat(v["since"])).days + 1
        if span > 0 and not part:
            per = a["usd"] / span
            facts.append(f"{at_least(a)}{money(per)} a day, {at_least(a)}{money(per * MONTH_DAYS)} a month on average")
    items = facts[:1] + [said] + facts[1:]  # today's amount stands first, beside the words that say what it is
    dr.add("Cost", items)
    if not full:
        return
    dr.add("", [Sentence(COST_NOT_A_BILL)])
    for m in v.get("no_price", []):
        dr.add("", [f"no price known for {clean(m)} yet: not in the price list of {v['read_on']}"])
    for w in v["all"]["why"]:
        if w in COST_WHY:
            dr.add("", [Sentence(f"at least: {COST_WHY[w]}")])
    if v.get("web_searches"):
        n = v["web_searches"]
        dr.add("", [f"{n} web search{'' if n == 1 else 'es'}, charged apart"])
    first_day = _account(panels, dr)
    # said only once nothing waits, and of what was read, never of what happened to older records
    if first_day and v.get("since") and first_day < v["since"] and not waiting and not part:
        dr.add("", [Sentence(f"Claude Code was first started here on {first_day}; this dashboard found no record "
                             f"older than {v['since']} on this machine")])


def _account(panels, dr, label=""):
    """G7.1: the plan and the first start, each said where it could not be read (rows D193, D198), whether the cost was
    read or not. Returns the first start's day, or None."""
    first_day, acc = None, panels.get("fuel", {}).get("account")
    if isinstance(acc, dict) and acc.get("answer") == UNREADABLE:  # row D193: an account file past the limit, refused, or odd
        dr.add(label, ["plan and first start could not be read"])
    if isinstance(acc, dict) and acc.get("answer") == VALUE and isinstance(acc.get("value"), dict):
        plan, first = acc["value"].get("plan") or {}, acc["value"].get("first_start") or {}
        facts = []
        if plan.get("answer") == VALUE:
            facts.append(f"plan {clean(plan['value'])}")
        elif plan.get("answer") == UNREADABLE:
            facts.append("plan could not be read")
        first_day = time.strftime("%Y-%m-%d", time.localtime(first["value"])) if first.get("answer") == VALUE else None
        if first_day:
            facts.append(f"first start {first_day}")
        elif first.get("answer") == UNREADABLE:
            facts.append("first start could not be read")
        if facts:
            dr.add(label, facts)
    return first_day


AHEAD_SAID = "read at a time ahead of the clock here"  # G10.26 (row D153), as the band's own words


def _age(snap, now, interval):
    age = now - snap.get("at", now)
    if age < -interval:  # G10.26: rows read at a time ahead of the clock are never drawn as current
        return AHEAD_SAID
    return f"last read {human_time(age)} ago"  # G10.14: the same words fresh or old; the time says which


def _one_line(snap, width, now, interval):
    m, h, b = (snap.get("panels", {}).get(k, {}) for k in ("machine", "heat", "burning"))
    items = []
    up, busy, load, mem, fs = (_row(m, k) for k in ("uptime", "cpu_busy", "load", "memory", "filesystems"))
    if up and up["answer"] == VALUE:  # G10.23
        items.append(f"up since {clock_words(up['at'] - up['value'], now)}")
    elif up and up["answer"] == UNREADABLE:  # G8.4 (row D195)
        items.append("start time could not be read")
    if busy and busy["answer"] == VALUE:
        items.append(f"CPU {_num(busy['value']['total'])}%")
    elif busy and busy["answer"] == UNREADABLE:
        items.append("CPU busy could not be read")
    elif busy and busy["answer"] == NEXT_READ:
        items.append("CPU busy at the next read")
    if load and load["answer"] == VALUE:
        items.append(f"load {_num(load['value'][0], 2)}")
    elif load and load["answer"] == UNREADABLE:
        items.append("load could not be read")
    if mem and mem["answer"] == VALUE and mem["value"].get("total"):
        items.append(f"memory {_num(100 * mem['value']['used'] / mem['value']['total'])}%")
    elif mem and mem["answer"] in (VALUE, UNREADABLE):  # a value with no total is no reading either
        items.append("memory could not be read")
    if fs and fs["answer"] == VALUE:
        root = [f for f in fs["value"] if f.get("mount") == "/" and not f.get("network")]
        if root and (root[0].get("answer") != VALUE or (root[0].get("size") and root[0].get("free") is None)):  # G3.19
            items.append("/ could not be read")
        elif root and root[0].get("size"):
            items.append(f"/ {disk_pct(root[0])}%")
    elif fs and fs["answer"] == UNREADABLE:
        items.append("file systems could not be read")
    t = _row(h, "temperatures")
    if t and t["answer"] == VALUE:
        temps = sorted((x for x in t["value"] if x.get("c") is not None), key=lambda x: -x["c"])
        if temps:
            band, whose = heat_band(temps[0]["c"], temps[0].get("max"), temps[0].get("crit"))
        lost = any(x.get("answer") == UNREADABLE for x in t["value"])
        if temps:  # rows D191, D195: a figure and its doubt are one item, so no narrow line drops the doubt alone
            items.append(f"hottest {_num(temps[0]['c'])} C {band}" + (PART_UNREAD if lost else ""))
        elif lost:
            items.append("part of the temperatures could not be read")
    elif t and t["answer"] == UNREADABLE:
        items.append("temperatures could not be read")
    ag = _row(snap.get("panels", {}).get("agents", {}), "claude_code")
    if ag and ag["answer"] == VALUE:
        c = ag["value"].get("counts", {})
        said = [f"{c['waiting']} waiting"] if c.get("waiting") else []
        if c.get("no_session_file"):  # row D191: these run and are not in the count, which never stands without them
            said.append(f"{c['no_session_file']} with no session file")
        if c.get("session_file_unread"):
            said.append(f"{c['session_file_unread']} whose session file could not be read")
        if c.get("account_unread"):  # as panel 4 says it: they may be the person's own
            said.append(f"{c['account_unread']} whose account could not be read")
        items.append(f"agents {c.get('running', 0)}" + (f" ({', '.join(said)})" if said else ""))
    elif ag and ag["answer"] == UNREADABLE:
        items.append("agents could not be read")
    fuel = _row(snap.get("panels", {}).get("fuel", {}), "claude_code")
    today = _fuel_today(fuel, now)
    if today:
        i, o, _ = _sum_in(today)
        fv = (fuel or {}).get("value", {})
        items.append(f"tokens today {human_count(i)} in · {human_count(o)} out" + (STILL_COUNTING if _today_waits(fv) else "")
                     + (PART_UNREAD if fv.get("not_read_paths") or _no_count(fv, now) else ""))
    elif fuel and fuel["answer"] == UNREADABLE:
        items.append("fuel could not be read")
    elif fuel and fuel["answer"] == VALUE and _no_count(fuel["value"], now):
        items.append(TOKENS_UNREAD)
    elif fuel and fuel["answer"] == VALUE and fuel["value"].get("not_read_paths"):  # G1.11: nothing counted, and not all read
        items.append("part of the tokens could not be read")
    p = _row(b, "processes")
    if p and p["answer"] == VALUE and p["value"].get("mine"):
        top = p["value"]["mine"][0]
        items.append(f"top {clean(top['program'])}" + (f" {_num(top['cpu_now'])}%" if top.get("cpu_now") is not None else ""))
    elif p and p["answer"] == UNREADABLE:
        items.append("processes could not be read")
    if not p or p["answer"] != UNREADABLE:  # row D191: the busiest of those that answered; two panels look, said once
        others = (p["value"].get("others") or {}) if p and p["answer"] == VALUE else {}
        view = (ag["value"].get("others_view") or {}) if ag and ag["answer"] == VALUE else {}
        refused = max(n if isinstance(n, int) else 0 for n in (others.get("unread"), view.get("unread")))
        if refused > 0:
            items.append(f"{counted(refused, 'process', 'processes')} could not be read")
    return [{"head": "", "items": [i for i in items if i], "age": True}]


SHORT_PROGRAMS = 3  # programs named in the Burning now line, the busiest first


def _first_items(draw_into):
    """The items of a panel's compact rows: a list of (head, items)."""
    dr = _Drawing(80, False)
    draw_into(dr)
    return [(r["head"].strip(), [i for i in r["items"] if i]) for r in dr.rows]


def _coloured(text, pct):
    """A share in the short lines: its colour, with no bar, so a line keeps its place for figures."""
    return marked(text, None, pct_colour(_shown(pct))) if _shown(pct) is not None else text


def _short_machine(m, now):
    items = []
    busy, load, mem, pres, fs, gpus, up = (_row(m, k) for k in ("cpu_busy", "load", "memory", "pressure", "filesystems",
                                                                "gpus", "uptime"))
    if busy and busy["answer"] == VALUE:
        items.append(_coloured(f"CPU {_num(busy['value']['total'])}% busy", busy["value"]["total"]))
    elif busy and busy["answer"] == UNREADABLE:
        items.append("CPU busy could not be read")
    elif busy and busy["answer"] == NEXT_READ:
        items.append("CPU busy at the next read")
    if mem and mem["answer"] == VALUE and mem["value"].get("total"):
        share = 100 * mem["value"]["used"] / mem["value"]["total"]
        items.append(_coloured(f"memory {_num(share)}%", share))
    elif mem and mem["answer"] == UNREADABLE:
        items.append("memory could not be read")
    if pres and pres["answer"] == VALUE and pres["value"].get("level"):  # G3.13: a Mac's own pressure word
        items.append(f"pressure {clean(pres['value']['level'])}")
    elif pres and pres["answer"] == UNREADABLE:  # G8.4 (row D195), here and below
        items.append("pressure could not be read")
    if gpus and gpus["answer"] == VALUE:
        for g in gpus["value"] or []:
            if g.get("busy") is not None:
                items.append(_coloured(f"GPU {_num(g['busy'])}% busy", g["busy"]))
            elif g.get("busy_unread"):
                items.append("GPU busy could not be read")
    elif gpus and gpus["answer"] == UNREADABLE:
        items.append("GPUs could not be read")
    if fs and fs["answer"] == VALUE:
        sized = [(100 * (f["size"] - f["free"]) / f["size"], clean(f.get("mount", "?"))) for f in fs["value"]
                 if f.get("answer") == VALUE and f.get("size") and f.get("free") is not None
                 and f.get("mount") is not None and not f.get("network")]
        if sized:  # the fullest, by name
            share, where = max(sized)
            items.append(f"{'fullest disk ' if len(sized) > 1 else 'disk '}{where} {_num(share)}%")
        lost = sum(1 for f in fs["value"] if f.get("answer") == UNREADABLE or  # G3.19: a size with no free space read
                   (f.get("answer") == VALUE and f.get("size") and f.get("free") is None and not f.get("network")))
        if lost:
            items.append(f"{counted(lost, 'disk')} could not be read")
    elif fs and fs["answer"] == UNREADABLE:
        items.append("file systems could not be read")
    if load and load["answer"] == VALUE:
        items.append(f"load {_num(load['value'][0], 2)}")
    elif load and load["answer"] == UNREADABLE:
        items.append("load could not be read")
    for head, its in _first_items(lambda dr: _machine({"power": m.get("power")}, dr, "compact", now)):
        items += its
    if up and up["answer"] == VALUE:  # G10.23
        items.append(f"up since {clock_words(up['at'] - up['value'], now)}")
    elif up and up["answer"] == UNREADABLE:
        items.append("start time could not be read")
    return items


def _short_heat(h):
    """The hottest first, then what is not a temperature (throttling, fans, what could not be read), then the others."""
    items = [i for _, its in _first_items(lambda dr: _heat(h, dr, "compact")) for i in its]
    temps = [i for i in items if isinstance(i, Marked)]
    return temps[:1] + [i for i in items if not isinstance(i, Marked)] + temps[1:]


def _short_burning(b, now):
    items = []
    procs, lis, jobs = (_row(b, k) for k in ("processes", "listening", "jobs"))
    if procs and procs["answer"] == VALUE:
        v = procs["value"]
        seen = (v.get("others") or {}).get("view", OPEN) == OPEN  # G5.14
        items.append(counted(v.get("total"), "process", "processes") if seen else f"{v.get('total')} you can see")
        for g in v.get("mine", [])[:SHORT_PROGRAMS]:
            items.append(f"{clean(g['program'])} " + (f"{_num(g['cpu_now'])}% CPU" if g.get("cpu_now") is not None
                                                      else human_bytes(g.get("memory"))))
        for key, words in (("long_with_no_terminal", "running a day or more with no terminal"),
                           ("left_by_starter", "left running by what started them")):
            n = sum(g.get(key) or 0 for g in v.get("mine", []))
            if n:
                items.append(f"{n} {words}")
        if v.get("zombies"):
            items.append(f"{v['zombies']} defunct")
        nameless = (v.get("others") or {}).get("account_unread") or 0  # G15.1
        if nameless:
            items.append(f"{counted(nameless, 'process', 'processes')} whose account could not be read")
        refused = (v.get("others") or {}).get("unread")
        if isinstance(refused, int) and refused > 0:
            items.append(f"{counted(refused, 'process', 'processes')} could not be read")
    elif procs and procs["answer"] == UNREADABLE:
        items.append("processes could not be read")
    if lis and lis["answer"] == VALUE:
        items.append(f"{counted(len(lis['value'].get('mine', [])), 'server')} of yours listening")
        if lis["value"].get("unread"):  # G15.1
            items.append(f"{counted(lis['value']['unread'], 'server')} whose account could not be read")
    elif lis and lis["answer"] == UNREADABLE:
        items.append("listening servers could not be read")
    if jobs and jobs["answer"] == VALUE:
        items.append(f"{counted(len(jobs['value'].get('mine', [])), 'job')} of yours")
        if any("could not be read" in i for _, its in _first_items(lambda dr: _burning({"jobs": b["jobs"]}, dr, "compact", now))
               for i in its):
            items.append("part of the jobs could not be read")
    elif jobs and jobs["answer"] == UNREADABLE:
        items.append("jobs could not be read")
    return items


def _short_fuel(panels, now):
    items = []
    for head, its in _first_items(lambda dr: (_fuel(panels, dr, "compact", now), _cost(panels, dr, "compact", now))):
        if head == "Fuel":
            items += its[:2]
        elif head == "Cost":  # G7.6: the figure stands with the words of what it is and of its table's date
            today, said = ([i for i in its if i.startswith(w)] for w in ("today ", "at API rates"))
            items += [f"{today[0]} {said[0]}"] if today and said else [i for i in its if "could not be read" in i]
    return items


def _short_rows(snap, now):
    """G10.24 (row D90): one short line for each panel this snapshot holds, in the other sizes' own words and figures.
    The name stands in the Machine line, and the age is the first line's tail; a panel with nothing to say has no line."""
    panels = snap.get("panels", {})
    said = (("Machine Dashboard", _short_machine(panels.get("machine", {}), now)),
            ("Heat", _short_heat(panels.get("heat", {}))),
            ("Burning", _short_burning(panels.get("burning", {}), now)),
            ("Agents", [i for _, its in _first_items(lambda dr: _agents(panels.get("agents", {}), dr, "compact", now))[:1]
                        for i in its]),
            ("Fuel", _short_fuel(panels, now)))
    rows = [{"head": f"{head:<10}" if len(head) < 10 else head + " ", "items": [i for i in items if i], "age": False}
            for head, items in said]
    rows = [r for r in rows if r["items"]]
    if rows:
        rows[0]["age"] = True
    return rows


def _rows(snap, size, now):
    """The rows of one size: dicts of head, items, and whether the snapshot's age is the row's tail."""
    if size == "line":
        return _one_line(snap, 80, now, INTERVAL)
    if size == "short":
        return _short_rows(snap, now)
    dr = _Drawing(80, size == "full")
    panels = snap.get("panels", {})
    dr.rows.append({"head": "", "items": ["Machine Dashboard"], "age": True})
    _machine(panels.get("machine", {}), dr, size, now)
    _heat(panels.get("heat", {}), dr, size)
    _burning(panels.get("burning", {}), dr, size, now)
    _agents(panels.get("agents", {}), dr, size, now)
    for part in (_cost, _fuel) if size == "full" else (_fuel, _cost):  # the money first where the rows are many
        part(panels, dr, size, now)
    return dr.rows


def draw(snap, size="compact", width=80, now=None, interval=INTERVAL):
    """G8: the snapshot as lines of text, in one of four sizes, none wider than width. Reads nothing but `snap`."""
    now = time.time() if now is None else now
    dr = _Drawing(max(10, int(width)), size == "full")
    dr.one = size in ("line", "short")  # one row is one line (G10.24): what does not fit it is counted
    dr.rows = _rows(snap, size, now)
    return dr.lines(snap, now, interval)


# What a low screen leaves out, in this order: the lists under a row, then whole rows. Never the cost, the heat, the
# graphics cards, the processor, the memory (order of 2026-12-24)
LOW_SCREEN = (("Agents", True), ("Burning", True), ("Fuel", True), ("Listening", False), ("Jobs", False),
              ("Drives", False), ("Network", False), ("Machine", False), ("Disks", False))


def fitted(rows_of, height):
    """The compact drawing no higher than `height` lines, as far as LOW_SCREEN goes: `rows_of(left out)` gives its
    lines. The last line names what is not there and how to see it, so nothing goes unsaid."""
    left = []
    lines = rows_of(left)
    for name, under in LOW_SCREEN:
        if len(lines) <= height:
            break
        left = left + [(name, under)]
        lines = rows_of(left)
    return lines


def _low(snap, width, now, interval, left):
    dr, rows, head = _Drawing(max(10, int(width)), False), [], ""
    for r in _rows(snap, "compact", now):
        under = not r["head"].strip()
        head = head if under else r["head"].strip()
        if not any(name == head and (under or not only_under) for name, only_under in left):
            rows.append(r)
    names = [f"the lists under {n}" if u else n for n, u in left]
    if names:
        rows.append({"head": "", "items": ["not on this low screen (show --full has it): " + ", ".join(names)], "age": False})
    dr.rows = rows
    return dr.lines(snap, now, interval)


# Under the prompt the first rows are the ones a person sees without a key: the short form, the most important first
# (2026-12-24: on a machine with 38 sensors the first 19 of 217 rows ended in the heat; no program, agent or cost showed)
BAND_ORDER = ("CPU", "Memory", "GPUs", "Heat", "Cost", "Fuel", "Agents", "Burning", "Disks", "Network", "Power", "Listening",
              "Jobs", "Drives", "Machine")
BAND_ALL = ["every value this machine gave, panel by panel"]


def band_rows(snap, now):
    """G10.19: the band's and the pane's rows: the short form's panels in BAND_ORDER, then every row of the full size."""
    first, parts, head = [], {}, None
    for r in _rows(snap, "compact", now):
        head = r["head"].strip() or head
        (first if head is None else parts.setdefault(head, [])).append(r)
    full = _rows(snap, "full", now)[1:]
    ordered = [n for n in BAND_ORDER if n in parts] + [n for n in parts if n not in BAND_ORDER]
    return (first + [r for n in ordered for r in parts[n]]
            + ([{"head": f"{'All':<10}", "items": list(BAND_ALL), "age": False}] + full if full else []))


def views(snap, now):
    """G10.6: the rows of the four sizes as the snapshot carries them for the band and the pane, each item with the
    columns it takes in a terminal, so the mod fits a row to its width with no reading and no table of characters."""
    return {size: _carried(_rows(snap, size, now)) for size in ("line", "short", "compact", "full")}


def _carried(rows):
    """Rows as a file carries them for the mod: each item with its columns, and its share and colour where it has one."""
    return [dict({"head": r["head"], "items": [[i, cells(i)] for i in r["items"]], "age": r["age"]},
                 **({"marks": [[i.pct, i.colour] if isinstance(i, Marked) else None for i in r["items"]]}
                    if any(isinstance(i, Marked) for i in r["items"]) else {}))
            for r in rows if r["head"].strip() or r["items"]]


NOT_DRAWN = "could not be drawn from this reading"  # G9.7 (row D131): the page's own words are the same


def page_rows(snap, now, say=lambda line: None):
    """G9.7: the page's panels 4 and 5 are the full size's own rows (one set of words, the terminal's), each a head and
    its items as text; the page draws them and the panels' values never reach it (served_snapshot). A panel whose
    rows could not be drawn says so in its place, and `say` gets the line for the log (row D131)."""
    panels, out = snap.get("panels", {}), {}
    for name, draw_into in (("agents", lambda dr: _agents(panels.get("agents", {}), dr, "full", now)),
                            ("fuel", lambda dr: (_cost(panels, dr, "full", now), _fuel(panels, dr, "full", now)))):
        dr = _Drawing(80, True)
        try:
            draw_into(dr)
            out[name] = [{"head": r["head"].strip(), "items": r["items"]} for r in dr.rows if r["head"].strip() or r["items"]]
        except Exception as e:  # noqa: BLE001  one panel's drawing, never the other's nor the snapshot
            out[name] = [{"head": "", "items": [NOT_DRAWN]}]
            say(f"the page's rows of {name} could not be drawn ({type(e).__name__})")
    return out


PAGE_LEAVES_OUT = ("agents", "fuel")  # G9.7: drawn on the page from their rows; their values (session ids) never sent


def served_snapshot(snap):
    """G9.7: the snapshot as the page gets it: panels 4 and 5 only as their drawn rows."""
    if not isinstance(snap.get("panels"), dict):
        return snap
    return dict(snap, panels={k: v for k, v in snap["panels"].items() if k not in PAGE_LEAVES_OUT})


SHOW_WAITS_S = 45.0  # the longest `show` goes on reading before it draws what it has


def _needs_more(snap):
    """Whether one more read would complete this look: a share that needs two readings and has one, or a part of today's
    transcripts still unread. A row that could not be read is no reason: it would say the same again."""
    if not isinstance(snap, dict) or snap.get("format") != FORMAT:
        return False
    panels = snap.get("panels", {})
    fuel, procs = _row(panels.get("fuel", {}), "claude_code"), _row(panels.get("burning", {}), "processes")
    twice = [_row(panels.get("machine", {}), k) for k in ("cpu_busy", "net_rates", "disk_rates")]
    mine = procs["value"].get("mine") if procs and procs["answer"] == VALUE else None
    return bool(any(r and r["answer"] == NEXT_READ for r in twice)
                or (mine and all(g.get("cpu_now") is None for g in mine))  # a Mac: CPU busy at once, each program's not
                or (fuel and fuel["answer"] == VALUE and fuel["value"].get("today_waits")))


def show(root="/", folder=None, size="compact", width=None, now=None, path=None, interval=INTERVAL, height=None):
    """G8.1: one collector run (fresh or busy leaves the snapshot as it is), then the drawing. (exit code, lines)."""
    import shutil as _sh
    folder = folder or state_folder()
    word = collect(root, folder, interval=interval, now=now, path=path)
    if word == "refused":  # G15.2, G2.10: a folder not the person's own: its cause and the way back, nothing in it believed
        return 1, collect_said(word, folder).split("\n")
    own = read_own(os.path.join(folder, "snapshot.json"))
    snap = own.value
    until = time.monotonic() + (SHOW_WAITS_S if now is None else 0)
    while now is None and word in ("written", "fresh") and _needs_more(snap) and time.monotonic() < until:
        time.sleep(1.0)  # two readings a second apart; and today's part of the transcripts, read to its end
        word = collect(root, folder, interval=0, path=path)
        own = read_own(os.path.join(folder, "snapshot.json"))
        snap = own.value
    if word == "newer" and not (isinstance(snap, dict) and snap.get("format") == FORMAT):
        return NEWER_EXIT, collect_said(word, folder).split("\n")  # G2.12: the block, the last thing printed
    if own.kind == UNREADABLE:  # G2.14: there and not read is never "no snapshot yet"
        return 1, [f"the snapshot could not be read ({own.why}; the collector said: {word})"]
    if not isinstance(snap, dict):
        return 1, [f"no snapshot yet (the collector said: {word})"]
    if snap.get("format") != FORMAT:
        return 1, [f"the snapshot is in format {clean(snap.get('format'))}; this tool reads format {FORMAT}"]
    if width is None:
        width = _sh.get_terminal_size((80, 24)).columns
    # G2.12: a newer version's snapshot of a format this copy knows is drawn as it is, and the block that says why the
    # exit is 6 follows it, the last thing printed
    if size == "compact" and height and height >= 10:
        at = time.time() if now is None else now
        drawn = fitted(lambda left: _low(snap, width, at, interval, left), height - 1)  # one line for the prompt
    else:
        drawn = draw(snap, size, width, now, interval)
    return (NEWER_EXIT, drawn + collect_said(word, folder).split("\n")) if word == "newer" else (0, drawn)


# ---------------------------------------------------------------- G9 The page

PAGE_FILE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "page", "index.html")
LOOPBACK_HOSTS = ("127.0.0.1", "localhost", "[::1]")
REQUEST_LIMIT = 8192      # bytes: a longer request head is answered with nothing
PAGE_BEAT_S = 5.0         # while it runs, the page's program renews page.json this often (G10.12)
BESIDE_S = 86400.0        # G2.12 (row D128): a page's program that has run beside a newer version this long says so
PAGE_AT_ONCE = 32         # connections served at once (G9.6); past it a connection is closed with no byte, at once
REQUEST_WAIT_S = 2.0      # one deadline for the whole head: a head not arrived whole in this time gets nothing


def page_port(folder):
    """G9.2: the port the page's program used last, kept in page.json beside the current key; None when none was kept."""
    own_folder(folder)
    kept = read_own(os.path.join(folder, "page.json")).value
    port = kept.get("port") if isinstance(kept, dict) else None
    return port if isinstance(port, int) and 0 < port < 65536 else None


def _page_bytes():
    """The page and its Content-Security-Policy: inline script and style allowed by their own hashes only."""
    import base64
    import hashlib
    import re
    with open(PAGE_FILE, "rb") as f:
        body = f.read()
    text = body.decode("utf-8")
    hashes = {}
    for tag in ("script", "style"):
        hashes[tag] = " ".join("'sha256-" + base64.b64encode(hashlib.sha256(m.encode("utf-8")).digest()).decode() + "'"
                               for m in re.findall(rf"<{tag}>(.*?)</{tag}>", text, re.S))
    csp = (f"default-src 'none'; script-src {hashes['script']}; style-src {hashes['style']}; connect-src 'self'; "
           "img-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
    return body, csp


def _host_is_loopback(value, port):
    v = value.strip().lower()
    if v.startswith("["):
        host, _, rest = v.partition("]")
        host += "]"
        rest = rest[1:] if rest.startswith(":") else rest
    else:
        host, _, rest = v.partition(":")
    if host not in LOOPBACK_HOSTS:
        return False
    return rest == "" or rest == str(port)


def _answer(conn, status, kind, body, extra=()):
    head = [f"HTTP/1.1 {status}", f"Content-Type: {kind}", f"Content-Length: {len(body)}", "Cache-Control: no-store",
            "Referrer-Policy: no-referrer", "X-Content-Type-Options: nosniff", "X-Frame-Options: DENY",
            "Connection: close"] + list(extra)
    conn.sendall(("\r\n".join(head) + "\r\n\r\n").encode("ascii") + body)


# ---------------------------------------------------------------- G9.5 Whose a connection is (Linux)

TABLE_ROOT = "/"  # the page's program reads the system's own table of connections
TABLE_READ_CAP = 32 << 20  # bytes: a table is about 150 bytes a row, so past READ_CAP at about 7,000 connections;
#                           its own cap holds about 200,000, and past it the table is still could not be read
PEER_OWN, PEER_OTHER, PEER_UNREAD = "own", "other", "unread"
SAID_OTHER = ("The page answered nothing to a connection from another account on this machine, with its key or without "
              "it. If that was your own browser reaching the page through another account's program (a proxy, a "
              "forward), it gets nothing here; the terminal view needs no page: dashboard.py show --full.")
SAID_UNREAD = ("The page answered nothing to a connection whose account could not be read from the system's table of "
               "connections. The terminal view needs no page: dashboard.py show --full.")
SAID_UNREAD_WINDOWS = ("The page answered nothing to a connection whose program's account could not be read (this "
                       "account may not look into another account's programs). The terminal view needs no page: "
                       "dashboard.py show --full.")
SAID_COUNTS = ("Answered nothing this run: {other} connection(s) from another account, {unread} whose account could "
               "not be read.")
SAID_NOT_STARTED = ("The page did not start: the page's program could not read its own connection as yours, so the "
                    "page cannot be kept for you only. Nothing is listening. The terminal view needs no page: "
                    "dashboard.py show --full.")
SAID_PAGE_TAKEN = ("Another start of the page's program now holds the link the band shows; this one keeps answering the tab "
                   "it opened and renews that link again only once no other start holds it. End it with Ctrl-C when that "
                   "tab is closed.")
SAID_MAC = ("On a Mac that other people also log in to, the page is not promised to be for you only; the terminal view "
            "(dashboard.py show --full) needs no page.")


class PageNotForYou(Exception):
    """The start's own check could not read its own connection as the person's (G9.5)."""


def _hex4(addr):
    import socket
    ip, port = addr
    return "%08X:%04X" % (int.from_bytes(socket.inet_aton(ip), "little"), port)


def _hex6_mapped(addr):
    """An IPv4 address as the IPv6 table lists a dual-stack socket's: ::ffff:a.b.c.d, four words in host order."""
    import socket
    ip, port = addr
    return "0000000000000000FFFF0000%08X:%04X" % (int.from_bytes(socket.inet_aton(ip), "little"), port)


def peer_account(peer, local, me, tcp, tcp6):
    """G9.5: whose the other end of a loopback connection is, in three answers: the person's own, another account's,
    or could not be read (a table not read, no row, more than one row, a row that does not parse). `peer` and
    `local` are as the server's accept names them; `tcp`, `tcp6` the tables' text (None: not read). A row of a closed
    end carries account 0 (seen on kernel 6.8), so a row of account 0 counts only in the open state (01)."""
    import re
    if not tcp:
        return PEER_UNREAD
    found = []
    for text, want in ((tcp, (_hex4(peer), _hex4(local))), (tcp6, (_hex6_mapped(peer), _hex6_mapped(local)))):
        if text is None:
            continue
        lines = text.split("\n")
        if not lines[0].split() or lines[0].split()[0] != "sl":
            return PEER_UNREAD
        for ln in lines[1:]:
            f = ln.split()
            if not f:
                continue
            if len(f) < 10 or not all(re.fullmatch(r"[0-9A-Fa-f]+:[0-9A-Fa-f]{4}", x) for x in f[1:3]) or \
                    not re.fullmatch(r"[0-9A-Fa-f]{2}", f[3]) or not f[7].isdigit():
                return PEER_UNREAD
            if (f[1].upper(), f[2].upper()) == want:
                found.append((f[3].upper(), int(f[7])))
    found = [(st, uid) for st, uid in found if uid != 0 or st == "01"]
    if len(found) != 1:
        return PEER_UNREAD
    return PEER_OWN if found[0][1] == me else PEER_OTHER


def table_owner(root, me):
    """The page's check on Linux: each connection read in the tables under root, at the moment it is accepted."""
    def owner(peer, local):
        tcp = read_text(root, "/proc/net/tcp", cap=TABLE_READ_CAP)
        tcp6 = read_text(root, "/proc/net/tcp6", empty_ok=True, cap=TABLE_READ_CAP)
        return peer_account(peer, local, me, tcp.value if tcp.kind == VALUE else None,
                            tcp6.value if tcp6.kind == VALUE else None)
    return owner


def win_owner():
    """The page's check on Windows (G9.5): each connection found, at the moment it is accepted, in Windows' own table
    of connections: the one row whose local end is the other end's and whose remote end is the page's names the
    program's process, whose account (from its token) is compared with the page's own. No row, more than one, process
    0, a process this account may not look into or one gone, and any read that fails: could not be read. The page's
    own account is read at the first connection, so making the server reads nothing."""
    me = []

    def owner(peer, local):
        try:
            if not me:
                me.append(_win().token()[0])
            rows = [r for r in _win().tcp_connections()
                    if (r[0], r[1]) == tuple(peer[:2]) and (r[2], r[3]) == tuple(local[:2])]
            if len(rows) != 1 or not rows[0][5]:
                return PEER_UNREAD
            return PEER_OWN if _win().account(rows[0][5]) == me[0] else PEER_OTHER
        except Exception:  # noqa: BLE001  a check that cannot read answers nothing, never lets a connection through
            return PEER_UNREAD
    return owner


class PageServer:
    """G9: serves the page and the snapshot on 127.0.0.1 under the key's path, and nothing else to anyone. A request
    without the key, for another path, with another method, or whose Host is not the loopback is answered with
    nothing: the connection is closed with no byte sent. No request is logged."""

    def __init__(self, folder, port=None, root="/", path=None, interval=INTERVAL, owner_of=None, say=None,
                 platform=None):
        import threading
        self.folder, self.root, self.path, self.interval = folder, root, path, interval
        self.want_port = page_port(folder) if port is None else port
        self.key = self.server = self.thread = self.beat = self.ending = None
        self.platform = sys.platform if platform is None else platform
        linux = self.platform.startswith("linux")
        self.owner_of = owner_of if owner_of is not None else table_owner(TABLE_ROOT, os.getuid()) if linux \
            else win_owner() if self.platform == "win32" else None
        self.say = say or (lambda line: None)
        self.refused = {PEER_OTHER: 0, PEER_UNREAD: 0}
        self.counting = threading.Lock()
        self.busy = 0  # connections being served now (G9.6)
        self.lost = False  # G9.8: another start holds page.json; said once, until this start holds it again
        self.newer_since = None  # G2.12 (row D128): when a newer version's snapshot was first read here
        self.look_at = 0.0

    def beside(self, snap, now):
        """G2.12 (row D128): [that version, this one] once this program has run beside a newer version for a day and
        the snapshot read now is a newer one's, else None. Its own snapshots, written while no newer version is at
        work, do not put the time back."""
        theirs, mine = version_key(snap.get("version")), version_key(VERSION)
        if theirs is None or mine is None or theirs <= mine:
            return None
        if self.newer_since is None:
            self.newer_since = now
        return [clean(snap["version"]), VERSION] if now - self.newer_since >= BESIDE_S else None

    def look(self, now):
        """The same look once an hour with no tab open, so the day is counted from the update, not from the next tab."""
        if 0 <= now - self.look_at < 3600:
            return
        self.look_at = now
        snap = read_own(os.path.join(self.folder, "snapshot.json")).value
        if isinstance(snap, dict):
            self.beside(snap, now)

    def _refuse(self, kind):
        """G9.5: said once per kind on the program's own terminal, in fixed words; counted for the end of the run."""
        with self.counting:
            self.refused[kind] += 1
            first = self.refused[kind] == 1
        if first:
            unread = SAID_UNREAD_WINDOWS if self.platform == "win32" else SAID_UNREAD
            self.say(view_said(SAID_OTHER if kind == PEER_OTHER else unread, platform=self.platform))

    def handle(self, conn):
        import hmac
        if self.owner_of is not None:
            kind = self.owner_of(tuple(conn.getpeername()[:2]), tuple(conn.getsockname()[:2]))
            if kind != PEER_OWN:
                self._refuse(kind if kind == PEER_OTHER else PEER_UNREAD)
                return  # G9.5: no byte, with the key or without it
        deadline = time.monotonic() + REQUEST_WAIT_S  # one deadline for the whole head, not one per read
        data = b""
        try:
            while b"\r\n\r\n" not in data and len(data) <= REQUEST_LIMIT:
                left = deadline - time.monotonic()
                if left <= 0:
                    return
                conn.settimeout(left)
                chunk = conn.recv(4096)
                if not chunk:
                    break
                data += chunk
        except OSError:
            return
        if b"\r\n\r\n" not in data or len(data) > REQUEST_LIMIT:
            return
        try:
            lines = data.split(b"\r\n\r\n", 1)[0].decode("ascii").split("\r\n")
        except UnicodeDecodeError:
            return
        first = lines[0].split(" ")
        if len(first) != 3 or first[0] != "GET" or first[2] not in ("HTTP/1.0", "HTTP/1.1"):
            return
        hosts = [ln.split(":", 1)[1] for ln in lines[1:] if ln.lower().startswith("host:")]
        if len(hosts) != 1 or not _host_is_loopback(hosts[0], self.port):
            return
        target = first[1]
        if not target.startswith("/"):
            return
        key, sep, rest = target[1:].partition("/")
        if not sep or not hmac.compare_digest(key.encode("ascii", "replace"), self.key.encode("ascii")):
            return
        if rest == "":
            body, csp = _page_bytes()
            _answer(conn, "200 OK", "text/html; charset=utf-8", body, [f"Content-Security-Policy: {csp}"])
        elif rest == "snapshot.json":
            word = collect(self.root, self.folder, interval=self.interval, path=self.path)  # G9.4: fresh or busy runs nothing
            own = read_own(os.path.join(self.folder, "snapshot.json"))
            snap = own.value
            if word == "newer" and not (isinstance(snap, dict) and snap.get("format") == FORMAT):
                # G2.12: this server's own answer, in a format the page knows: what was read, and it asks again
                snap = {"tool": NAME, "format": FORMAT, "newer": [clean(word.why[0]), VERSION]}
            elif isinstance(snap, dict):
                beside = self.beside(snap, time.time())
                if beside:
                    snap = dict(snap, beside=beside)
            if not isinstance(snap, dict):  # this server's own answer: ask again; G2.14: which of the two it is
                snap = {"tool": NAME, "format": FORMAT, "not read" if own.kind == UNREADABLE else "no snapshot": True}
            body = json.dumps(served_snapshot(snap), ensure_ascii=False).encode()
            _answer(conn, "200 OK", "application/json", body,
                    ["Content-Security-Policy: default-src 'none'; frame-ancestors 'none'"])

    def start(self):
        """G9.1: every start makes a new key, so a tab left open from an earlier start, or a program that listens on
        the port once this one has ended, never holds a key that still works. page.json keeps the current key (600)
        while the program runs, so the band can show the link."""
        import secrets
        import socket
        import socketserver
        import threading
        outer = self

        class Handler(socketserver.BaseRequestHandler):
            def handle(self):
                with outer.counting:  # G9.6: past the cap, closed with no byte, at once
                    if outer.busy >= PAGE_AT_ONCE:
                        return
                    outer.busy += 1
                try:
                    outer.handle(self.request)
                except OSError:
                    pass
                finally:
                    with outer.counting:
                        outer.busy -= 1

        class Server(socketserver.ThreadingTCPServer):
            daemon_threads = True
            # On Unix: started again on its kept port at once. On Windows the same option lets a second program, of any
            # account, take a port that has a live listener (G9.2, row D125): there the port is asked for alone.
            allow_reuse_address = outer.platform != "win32"

            def server_bind(self):
                if outer.platform == "win32" and hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
                    self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
                super().server_bind()

            def handle_error(self, request, client_address):
                pass  # G9.1: nothing about a request is printed or logged

        try:
            self.server = Server(("127.0.0.1", int(self.want_port or 0)), Handler)
        except OSError:
            if not self.want_port:
                raise
            self.server = Server(("127.0.0.1", 0), Handler)  # the kept port is taken: a new one, said in the link
        self.address = self.server.server_address
        self.port = self.address[1]
        if self.owner_of is not None and self._own_check() != PEER_OWN:
            self.server.server_close()
            self.server = None
            raise PageNotForYou()
        if self.platform == "darwin":
            self.say(SAID_MAC)
        self.key = secrets.token_urlsafe(32)
        self.url = f"http://127.0.0.1:{self.port}/{self.key}/"
        self._beat()
        self.ending = threading.Event()

        def beat():  # G10.12: the band shows the link only while this stamp is young
            while not self.ending.wait(PAGE_BEAT_S):  # it keeps looking after a refusal: the link may come free again
                try:
                    self._renew()
                    self.look(time.time())
                except OSError:
                    pass
        self.beat = threading.Thread(target=beat, daemon=True)
        self.beat.start()
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        return self

    def _own_check(self):
        """G9.5: before any link, one connection to its own port from itself, judged and nothing else. The check takes
        connections from the queue itself until it meets its own (the accepted end's peer is the check's own socket's
        address), all within one 2 second limit, so the server never meets it. Any other connection taken meanwhile
        (a program of any account still calling a kept port) gets no byte, is closed, and is not the check's answer.
        Its own not met in time: could not be read, and the page does not start."""
        import socket
        c = None
        deadline = time.monotonic() + 2.0
        try:
            c = socket.create_connection(("127.0.0.1", self.port), timeout=2)
            mine = tuple(c.getsockname()[:2])
            while True:
                left = deadline - time.monotonic()
                if left <= 0:
                    return PEER_UNREAD
                self.server.socket.settimeout(left)
                a, peer = self.server.socket.accept()
                try:
                    if tuple(peer[:2]) == mine:
                        return self.owner_of(mine, tuple(a.getsockname()[:2]))
                finally:
                    a.close()  # its own, once judged; any other, unanswered
        except OSError:
            return PEER_UNREAD
        finally:
            self.server.socket.settimeout(None)
            if c is not None:
                c.close()

    def _beat(self):
        write_whole(os.path.join(self.folder, "page.json"),
                    json.dumps({"key": self.key, "port": self.port, "alive_at": time.time()}))

    def _holder(self):
        """G9.8: whose page.json is, in three answers. "free": not there, a JSON object with no key member (a start
        that ended and cleared its own), or one whose key is this start's own. "other": a JSON object whose key is a
        text and not this start's (another start, of any version). "unread": everything else (the read failed any
        other way, bytes that are no text, not JSON, JSON nested past the parser, JSON that is no object, a key that
        is no text, a file longer than READ_CAP): nothing is written over it. No content of the file makes this
        raise."""
        try:
            with open(os.path.join(self.folder, "page.json"), "rb") as f:
                data = f.read(READ_CAP + 1)  # bounded, as the tool's other reads
        except FileNotFoundError:
            return "free"
        except OSError:
            return "unread"
        if len(data) > READ_CAP:
            return "unread"
        try:
            kept = json.loads(data.decode("utf-8"))
        except (ValueError, RecursionError):  # undecodable bytes and json's own error are ValueErrors; deep nesting
            return "unread"
        if not isinstance(kept, dict):
            return "unread"
        if "key" not in kept:
            return "free"
        if not isinstance(kept["key"], str):
            return "unread"
        return "free" if kept["key"] == self.key else "other"

    def _renew(self):
        """G9.8: the stamp is renewed only while page.json is this start's own. Once another start holds it, this one
        writes it no more, says so once, and keeps answering the tab it opened; once page.json carries no other start's
        key (that start ended and cleared its own), this one takes the link back at its next beat. A page.json that
        could not be read is neither: that beat writes nothing and says nothing. The check comes right before each
        write; a start that writes between the two is written over once, and then that start says the words.
        False: not renewed."""
        holder = self._holder()
        if holder == "unread":
            return False
        if holder == "other":
            if not self.lost:
                self.say(SAID_PAGE_TAKEN)
            self.lost = True
            return False
        self.lost = False
        self._beat()
        return True

    def wait(self):
        """Until the server ends, in turns of half a second: on Windows a wait with no limit hears no Ctrl-C before
        Python 3.14 (seen 2026-12-13 on 3.9 and 3.13: Ctrl-C did nothing), so the page could not be ended as its first
        line says."""
        while self.thread.is_alive():
            self.thread.join(0.5)

    def stop(self):
        """Ends the server; page.json then keeps the port and no key (a key is good for one start only)."""
        if self.ending is not None:
            self.ending.set()
        if self.beat is not None:
            self.beat.join()  # no stamp after the last word below
        if self.server:
            if self.thread is not None:
                self.server.shutdown()  # waits for serve_forever: only once its thread was started
            self.server.server_close()
            self.server = None
        if self.key is not None and self._holder() == "free":  # another start's, or one not read: left (G9.8)
            try:
                write_whole(os.path.join(self.folder, "page.json"), json.dumps({"port": self.port}))
            except OSError:
                pass  # the key it held is good for no later start in any case
        with self.counting:
            other, unread = self.refused[PEER_OTHER], self.refused[PEER_UNREAD]
            self.refused = {PEER_OTHER: 0, PEER_UNREAD: 0}
        if other or unread:
            self.say(SAID_COUNTS.format(other=other, unread=unread))



# ---------------------------------------------------------------- G13 Uninstall
# G13.3: every name this tool makes in its state folder. A name of another version that this one does not know is
# kept and named: an older uninstall beside a newer version at work removes nothing at all. band.json and pane.json: an
# earlier build's kept rows; nothing writes them now (G10.14)
OWN_FILES = frozenset((
    "snapshot.json", "views.json", "page.json", STARTS_FILE, "counters.json", "collector.log", "band.json", "pane.json",
    "account-answer.json", "agents.json", "drive-temperatures.json", "gpu-limits.json", "jobs.json",
    "listening-names.json", "jobs-mac.json", "jobs-windows.json", "listening-mac.json", "macmon.json"))
# G10.20: config.json (the person's band_rows) is not on it: nothing of the tool writes it, so it is the person's, and
# the uninstall keeps it and names it (the family's rule: a foreign file does not stop a leave)
LOCK_NAME = "collector.lock"
UNINSTALL_WAIT_S = 15.0   # a collector's run holding the lock is waited for this long, then the uninstall says busy
UNINSTALL_PASSES = 3      # a collector that starts between the lock's removal and the folder's: a pass again, bounded
UNINSTALL_SHOWN = 20      # kept names said, the rest counted
CATALOG_LINE = f"claude plugin marketplace remove {NAME}"  # D161: said on Windows, after the plugin's line
FAMILY = "thewindstorm"  # the family's catalog, from 0.2.0 the README's: removing it uninstalls every plugin that came from it (Claude Code's own page)
FAMILY_LINE = CATALOG_LINE.replace(NAME, FAMILY)
FAMILY_STEP = f"the catalog {FAMILY}, only if you use no other plugin from it, since this takes off every plugin you have from it: "
LIST_LINE = "claude plugin marketplace list"
PLUGIN_LINE = f"claude plugin uninstall {NAME}"  # the form seen to work (exit 0), with no catalog's name in it
PLACES = {  # where each takes a window that does not set it, below the home
    "XDG_DATA_HOME": (".local", "share"), "LOCALAPPDATA": ("AppData", "Local"), "CLAUDE_CONFIG_DIR": (".claude",)}


def place_told(var, env=None):
    """The place VAR names here, where a window without it takes another; "" where it is the ordinary place or not set."""
    told = (os.environ if env is None else env).get(var)
    same = lambda path: os.path.normcase(os.path.abspath(path))  # noqa: E731
    return "" if not told or same(told) == same(os.path.join(os.path.expanduser("~"), *PLACES[var])) else told


def view_said(said, env=None, platform=None):
    """G13.8 (row D219): the page's words that name the terminal view, with the place they hold for where a window without
    the variable takes another; a Mac's folder follows no variable."""
    platform = platform or sys.platform
    var = "LOCALAPPDATA" if platform == "win32" else "XDG_DATA_HOME"
    told = "" if platform == "darwin" else place_told(var, env)
    return f"{said} Where {var} is not {os.path.abspath(told)}, as it is here, that view shows another folder." if told else said


def folder_named(folder, windows):
    """G13.8 (row D218): the words that hold a printed uninstall line to FOLDER, "" where a window without XDG_DATA_HOME or
    LOCALAPPDATA, and this one, take it by themselves. A word of the line and no variable: the py launcher and Python's
    install manager look for their Pythons under LOCALAPPDATA."""
    same = lambda a, b: os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))  # noqa: E731
    below = PLACES["LOCALAPPDATA"] if windows else ("Library", "Application Support") if sys.platform == "darwin" else PLACES["XDG_DATA_HOME"]
    try:
        here = state_folder()
    except NoPlace:
        here = None
    if here and same(folder, here) and same(folder, os.path.join(os.path.expanduser("~"), *below, NAME)):
        return ""
    return os.path.abspath(folder)


def at_place(line, var, windows=None, env=None):
    """G13.8 (row D218): a command line printed to be typed later, in another window too, reaches the place this run
    worked on. Where VAR names a place other than the one a window without it takes, the line sets it: `env` for sh, bash,
    zsh and fish; in Windows' PowerShell for that line alone, the window's own value put back after it."""
    windows = os.name == "nt" if windows is None else windows
    told = place_told(var, env)
    if not told:
        return line
    if windows:
        shell = "in PowerShell: "
        quoted = "'" + told.replace("'", "''") + "'"
        return f"{shell}$was=$env:{var}; $env:{var}={quoted}; {line[len(shell):] if line.startswith(shell) else line}; $env:{var}=$was"
    import shlex
    return f"env {var}={shlex.quote(os.path.abspath(told))} {line}"


def own_entry(name, is_dir):
    """G13.3: whether a name in the state folder is one this tool makes: its files, the index files and the ids
    folder of any number N, and a cut write's temporary name beside any of its files."""
    import re
    if is_dir:
        return re.fullmatch(r"usage-ids-[0-9]+", name) is not None
    if name in OWN_FILES or name == LOCK_NAME or re.fullmatch(r"usage-(?:answer-)?[0-9]+\.json", name):
        return True
    m = re.fullmatch(r"\.(.+)\.[0-9]+\.tmp", name)
    return bool(m) and m.group(1) != LOCK_NAME and own_entry(m.group(1), False)


def own_id(name):
    """G13.3: a name the tool makes in an ids folder: 16 hex digits, or a cut write's temporary name beside one."""
    import re
    return re.fullmatch(r"\.?[0-9a-f]{16}(?:\.[0-9]+\.tmp)?", name) is not None and \
        (name.startswith(".") == name.endswith(".tmp"))


def _names(names):
    shown = [clean(n) for n in sorted(names)[:UNINSTALL_SHOWN]]
    more = len(names) - len(shown)
    return ", ".join(shown) + (f" and {more} more" if more > 0 else "")


def python_answers(ask=None):
    """D116: whether python on this Windows PATH is a real Python, read as the band reads it: the python found on the
    PATH started by its full path (a helper: helper() never starts a bare name, which Windows would look up first in
    the folder of the Python running this) with the band's line and the install manager's setting at 0, kept only on
    exit 0 with one line, the full path of an .exe file. The Store's stand-in ends 9009: not kept."""
    a = (ask or (lambda: helper("python", PYTHON_ASK)))()
    lines = [x.strip() for x in (a.value or "").splitlines() if x.strip()] if a.kind == VALUE else []
    return len(lines) == 1 and re.match(r"^([A-Za-z]:\\|\\\\)", lines[0]) is not None and \
        lines[0].lower().endswith(".exe")


def again_line(script, windows=None, ask=None, folder=None):
    """The uninstall's line to run it again. G15.6: on Windows never python3 (the Store's stand-in there); python only
    where python on the PATH answers as a real Python (D116), the path in double quotes where it needs any (cmd and
    PowerShell both read them) and in PowerShell's form where it holds a sign one of the two would read; on anything else py -3, in PowerShell's form (what Windows' own terminal opens) with
    the install manager's setting first, as every py line carries it, the shell named, the path in PowerShell's single
    quotes (a $ or a ` in them is read as written). Elsewhere python3 and the shell's own quotes. G13.8: the line names
    FOLDER where another window would take another."""
    windows = os.name == "nt" if windows is None else windows
    told = folder_named(folder, windows) if folder else ""
    words = ["uninstall"] + (["--folder", told] if told else [])
    if windows:
        real = python_answers(ask)
        if real and all(re.fullmatch(r"[\w:\\/. ~-]*", w) for w in [script] + words):  # cmd and PowerShell read it alike
            return f"python -I {subprocess.list2cmdline([script] + words)}"
        start = "python -I" if real else "$env:PYTHON_MANAGER_AUTOMATIC_INSTALL='0'; py -3 -I"
        quoted = ["'" + w.replace("'", "''") + "'" for w in [script] + words[2:]]
        return " ".join([f"in PowerShell: {start}", quoted[0]] + words[:2] + quoted[1:])
    import shlex
    return f"python3 -I {' '.join(shlex.quote(w) for w in [script] + words)}"


def uninstall(folder=None, now=None, wait_s=UNINSTALL_WAIT_S, script=None, windows=None):
    """G13.3: takes away the tool's own files from the state folder, and the folder once it is empty; keeps and names
    anything else; touches nothing outside it and nothing of Claude Code's. (exit code, lines); the last lines are
    one numbered block, each command last on its line."""
    import stat as st_
    folder = folder or state_folder()
    again = again_line(script or os.path.abspath(__file__), folder=folder)
    plugin_line, catalog_line, family_line = (at_place(x, "CLAUDE_CONFIG_DIR") for x in (PLUGIN_LINE, CATALOG_LINE, FAMILY_LINE))
    now = time.time() if now is None else now
    gone = [f"uninstall: nothing of the dashboard is here: the state folder {folder} is not there; nothing was taken "
            "away.",
            f"Next: nothing more to do once the plugin is taken off; if your plugin list still shows {NAME}, take it "
            f"off with: {plugin_line}"]
    listed = at_place(LIST_LINE, "CLAUDE_CONFIG_DIR")
    catalog = f"its own catalog, if your list of catalogs ({listed}) still shows it"
    windows = IS_WINDOWS if windows is None else windows
    if windows:  # D161: the lines that take it off: the plugin, 0.1.0's own catalog, the family's with its condition
        gone += [f"Then {catalog}: {catalog_line}", f"Last, {FAMILY_STEP}{family_line}"]
    read = _gone(folder)  # the folder's own name, three answers: an error is never an absence
    if read == "off":
        return 0, gone
    if read is not None and read.why != "NotADirectoryError":  # it could not look: it says nothing of what is there
        return REFUSED_EXIT, [f"refused: the state folder {folder} could not be read ({read.why}), so this uninstall "
                              "could not look and does not say whether the dashboard's files are there; nothing was "
                              "taken away.",
                              f"Next: ask for the uninstall again once that place can be read: {again}"]
    if read is not None:
        return REFUSED_EXIT, [f"refused: the state folder {folder}, or a folder above it, is there and is no folder "
                              f"({read.why}); nothing was taken away, and what is at that place is left as it is.",
                              *gone[1:]]
    if os.path.islink(folder):  # its files would be elsewhere: nothing is taken through a link
        return REFUSED_EXIT, [f"refused: the state folder {folder} is a link to another place; the dashboard's files, "
                              "if any, are in the folder it leads to and were left as they are; this uninstall takes "
                              "nothing through a link.", *gone[1:]]
    try:
        own_folder(folder, make=False)
    except TakenOff:
        return 0, gone
    except NotOurs as e:
        if e.why == ADMIN_MADE:  # G15.2: the way back, named; nothing is taken and no ownership is taken
            return REFUSED_EXIT, [f"refused: the state folder {folder} is not yours: it was made by a run as "
                                  "administrator; nothing was taken away.",
                                  "Next: run the uninstall once as administrator, or start the dashboard as "
                                  f"administrator: {again}"]
        return REFUSED_EXIT, [f"refused: the state folder {folder} is not yours, or whose it is could not be read; "
                              "nothing was taken away; it never takes away a folder that is not yours.",
                              *gone[1:]]

    def newer_said(newer):
        version, age = newer
        return [f"newer: version {clean(version)} of this dashboard wrote here {human_time(max(0, age))} ago; this "
                f"copy is version {VERSION}, so it took nothing away.",
                f"1. Ask for the uninstall again in a session started since the update: that session runs version "
                f"{clean(version)}."]
    snap_path = os.path.join(folder, "snapshot.json")
    head, newer, unknown = who_wrote(snap_path, now)  # read before anything is taken: the version that wrote here last
    if newer:
        return NEWER_EXIT, newer_said(newer)

    def unknown_said(why):
        return [f"stopped: the snapshot could not be read ({why}) and may have been written less than 2 minutes ago, so it "
                "is not known whether a newer version of this dashboard is at work here. Nothing was taken away.",
                f"1. Ask for the uninstall again in 2 minutes: {again}"]
    if unknown:
        return 1, unknown_said(unknown)
    theirs = version_key(head.get("version")) if isinstance(head, dict) and head.get("tool") == NAME else None
    later = None  # a newer version that wrote here and is not at work: (version, age), its age unknown as None
    if theirs is not None and version_key(VERSION) is not None and theirs > version_key(VERSION):
        at = head.get("at")
        later = (head["version"], now - at if isinstance(at, (int, float)) and not isinstance(at, bool) else None)
    me = None if IS_WINDOWS else os.getuid()
    lock_path = os.path.join(folder, LOCK_NAME)

    def theirs_to_take(path, st):
        """G13.3, G15.2: a plain file of this account, never a reparse point; on Windows whose it is by SID."""
        if not st_.S_ISREG(st.st_mode) or _reparse(st):
            return False
        return _mine(path) if IS_WINDOWS else st.st_uid == me
    removed, kept, unread, reparse, done = 0, [], [], [], False
    for _ in range(UNINSTALL_PASSES):
        kept, unread, reparse = [], [], []
        try:
            fd = _open_lock(lock_path)
        except OSError as e:
            unread.append(f"{LOCK_NAME} ({type(e).__name__})")
            break
        held = False
        try:
            end = time.monotonic() + wait_s
            while True:
                try:
                    held = _lock_take(fd)
                    if held:
                        break
                    raise BlockingIOError(errno.EWOULDBLOCK, "held")
                except OSError as e:
                    if e.errno not in (errno.EWOULDBLOCK, errno.EAGAIN) or time.monotonic() >= end:
                        took = f"{removed} of its files were taken away; " if removed else "nothing was taken away; "
                        return BUSY_EXIT, [f"busy: a run of the collector held the lock for {wait_s:g} s; {took}"
                                           "the rest stays as it is.",
                                           f"1. Ask for the uninstall again in a minute: {again}"]
                    time.sleep(0.2)
            _, newer, unknown = who_wrote(snap_path, now)  # again under the lock: a newer run just finished
            if newer and not removed:
                return NEWER_EXIT, newer_said(newer)
            if unknown and not removed:
                return 1, unknown_said(unknown)
            page_json = read_own(os.path.join(folder, "page.json"))
            if page_json.kind == UNREADABLE and not removed:
                # G2.15: at any age. A page writes nothing over a page.json it cannot read (G9.8), so its time stands
                # still while it runs, and its port is in the file: nothing else here tells that it runs
                return 1, [f"stopped: page.json could not be read ({page_json.why}), so this uninstall cannot say whether "
                           "the page's program is running. Nothing was taken away and nothing was ended.",
                           "1. If the page's program is running, end it: Ctrl-C where it runs.",
                           f"2. Then remove this one file yourself: {os.path.join(folder, 'page.json')}",
                           f"3. Ask for the uninstall again: {again}"]
            page = page_json.value
            alive = page.get("alive_at") if isinstance(page, dict) and isinstance(page.get("key"), str) else None
            if isinstance(alive, (int, float)) and not isinstance(alive, bool) and 0 <= now - alive <= 3 * PAGE_BEAT_S:
                # D111: only what is known: a page ended from outside (its terminal closed, a crash) keeps its key,
                # so a link renewed within the window may be a program that has ended
                return 1, [f"stopped: the page renewed its link {human_time(now - alive)} ago, so its program may still "
                           "be running. Nothing was taken away and nothing was ended.",
                           "1. If the page's program is still running, end it: Ctrl-C where it runs.",
                           f"2. Ask for the uninstall again in {human_time(3 * PAGE_BEAT_S)}: {again}"]
            try:
                entries = sorted(os.listdir(folder))
            except OSError as e:
                unread.append(f"the folder's list ({type(e).__name__})")
                entries = []
            for name in entries:
                if name == LOCK_NAME:
                    continue
                path = os.path.join(folder, name)
                try:
                    st = os.lstat(path)
                except FileNotFoundError:
                    continue
                except OSError as e:
                    unread.append(f"{name} ({type(e).__name__})")
                    continue
                if _reparse(st):  # G15.2: a link or junction is never taken, counted and named
                    reparse.append(name)
                    continue
                try:
                    take = own_entry(name, False) and theirs_to_take(path, st)  # another account's: kept
                except OSError as e:
                    unread.append(f"{name} ({type(e).__name__})")
                    continue
                if take:
                    try:
                        os.unlink(path)
                        removed += 1
                    except FileNotFoundError:
                        pass
                    except OSError as e:
                        unread.append(f"{name} ({type(e).__name__})")
                elif st_.S_ISDIR(st.st_mode) and own_entry(name, True):
                    try:
                        inside = sorted(os.listdir(path))
                    except OSError as e:
                        unread.append(f"{name} ({type(e).__name__})")
                        continue
                    for sub in inside:
                        p = os.path.join(path, sub)
                        try:
                            sub_st = os.lstat(p)
                            if _reparse(sub_st):
                                reparse.append(f"{name}/{sub}")
                                continue
                            ok = own_id(sub) and theirs_to_take(p, sub_st)
                        except FileNotFoundError:
                            continue
                        except OSError as e:
                            unread.append(f"{name}/{sub} ({type(e).__name__})")
                            continue
                        if not ok:
                            kept.append(f"{name}/{sub}")
                            continue
                        try:
                            os.unlink(p)
                            removed += 1
                        except FileNotFoundError:
                            pass
                        except OSError as e:
                            unread.append(f"{name}/{sub} ({type(e).__name__})")
                    try:
                        os.rmdir(path)  # only when empty: what was kept keeps it
                    except FileNotFoundError:
                        pass
                    except OSError:
                        if not any(k.startswith(name + "/") for k in kept + unread + reparse):
                            unread.append(f"{name} (not empty)")
                else:
                    kept.append(name)
            if not IS_WINDOWS:
                try:
                    os.unlink(lock_path)  # the lock last, while it is still held
                except FileNotFoundError:
                    pass
                except OSError as e:
                    unread.append(f"{LOCK_NAME} ({type(e).__name__})")
        finally:
            if held:
                _lock_drop(fd)
            os.close(fd)
        if IS_WINDOWS:  # G15.2: Windows removes no file still open: let go, closed, then removed
            try:
                os.unlink(lock_path)
            except FileNotFoundError:
                pass
            except OSError as e:
                if getattr(e, "winerror", None) != 32:  # not ERROR_SHARING_VIOLATION: it says why, as any file
                    unread.append(f"{LOCK_NAME} ({type(e).__name__})")
                else:  # another run took the lock in that gap and keeps it
                    try:
                        with open(lock_path, "rb") as f:
                            holder = _lock_holder("", f.read(64).decode("ascii", "replace"))
                    except OSError:
                        holder = "held; its holder could not be read"
                    took = f"{removed} of its files were taken away; " if removed else "nothing was taken away; "
                    return BUSY_EXIT, [f"busy: the dashboard's lock is held by another run ({holder}); {took}the "
                                       "folder stays.",
                                       f"1. Run the uninstall again when it ends: {again}"]
        if kept or unread or reparse:
            break  # the folder stays for what was kept
        try:
            os.rmdir(folder)  # only when empty; the folders above it are never touched
            done = True
            break
        except FileNotFoundError:
            done = True
            break
        except OSError:
            continue  # a collector started between the lock's removal and now: one more pass
    if not done and not kept and not unread and not reparse:
        try:
            unread = [f"{n} (made again during the uninstall)" for n in sorted(os.listdir(folder))]
        except OSError as e:
            unread = [f"the folder's list ({type(e).__name__})"]
    took = f"took away the dashboard's own {removed} file{'' if removed == 1 else 's'}"
    if kept and later:  # beside a newer version's files: what is kept may be that version's own
        version, age = later
        when = f" {human_time(max(0, age))} ago" if age is not None else ""
        out = [f"uninstall: {took} from {folder}." if removed else f"uninstall: nothing was taken away from {folder}.",
               f"Kept, as not this copy's own: {_names(kept)}; the folder stays for them."]
        if unread:
            out.append(f"Kept, as it could not be read or taken away: {_names(unread)}.")
        if reparse:
            out.append(_reparse_said(reparse))
        out += [f"newer: version {clean(version)} of this dashboard wrote here{when}; this copy is version {VERSION}, "
                f"and what is kept may be that version's own.",
                f"1. Ask for the uninstall again in a session started since the update: that session runs version "
                f"{clean(version)}."]
        return NEWER_EXIT, out
    if kept and not removed and not done and not unread and not reparse:  # took nothing, read everything: no second run is asked for
        return 0, [f"uninstall: nothing of the dashboard's own is left in {folder}; nothing was taken away.",
                   f"Kept, as not the dashboard's own: {_names(kept)}; they are yours or another program's, so the "
                   "folder stays for them.",
                   *gone[1:]]
    out = [f"uninstall: {took} and its state folder {folder}." if done else f"uninstall: {took} from {folder}."]
    if kept:
        out.append(f"Kept, as not the dashboard's own: {_names(kept)}; the folder stays for them.")
    if unread:
        out.append(f"Kept, as it could not be read or taken away: {_names(unread)}.")
    if reparse:
        out.append(_reparse_said(reparse))
    out += [f"1. Take off the plugin (a session started or resumed before this can make the folder again at its first "
            f"look; step 2 then takes it away): {plugin_line}",
            f"2. Then run this uninstall once more; it says that nothing of the dashboard is here, or what it took "
            f"away: {again}"]
    if windows:
        out += [f"3. Then take off {catalog}: {catalog_line}", f"4. Last, {FAMILY_STEP}{family_line}"]
    return (1 if unread or reparse else 0), out


def _reparse_said(names):
    """G15.2: the uninstall's count and names of what it never takes: a link or a junction (a reparse point)."""
    return (f"Kept, as {len(names)} reparse point(s) (a link or a junction), never taken nor followed: "
            f"{_names(names)}; the folder stays for them.")

def reader_gone(e):
    """G13.5: a write failed because whatever reads the output has stopped reading: BrokenPipeError (errno EPIPE) on
    Linux and a Mac, OSError [Errno 22] (EINVAL) on Windows. Any other failure of a write is not this one: a full
    disk (ENOSPC) is raised as before, never swallowed into a silent exit 0."""
    return isinstance(e, BrokenPipeError) or getattr(e, "errno", None) in (errno.EPIPE, errno.EINVAL)


def to_nowhere(stream):
    """G13.5: the output's descriptor now writes nowhere, so Python's own flush at exit finds a place for what is
    left and the run ends with its own code, with nothing on stderr."""
    try:
        fd = os.open(os.devnull, os.O_WRONLY)
        os.dup2(fd, stream.fileno())
        os.close(fd)
    except (OSError, ValueError, AttributeError):
        pass


class Out:
    """G13.5: the person's output, for a reader that may stop reading. A write that fails because the reader has
    stopped (reader_gone) is let go, and every write after it too: the run goes on and ends with its own code. Any
    other failure of a write is raised as before. A stream closed before the run (the file's first act gave it a
    writer on os.devnull) is a reader already gone from the start."""

    def __init__(self, stream):
        self.stream, self.gone = stream, bool(getattr(stream, "closed_before_the_run", False))

    def write(self, text):
        if not self.gone:
            try:
                return self.stream.write(text)
            except OSError as e:
                self.went(e)
        return len(text)

    def flush(self):
        if not self.gone:
            try:
                self.stream.flush()
            except OSError as e:
                self.went(e)

    def went(self, e):
        if not reader_gone(e):
            raise e
        self.gone = True
        to_nowhere(self.stream)

    def __getattr__(self, name):
        return getattr(self.stream, name)


def main(argv):
    """Every command, its output held by Out (G13.5): its last words are flushed here, so a reader that has stopped
    is met inside the run and never by Python's own flush at exit."""
    before = sys.stdout
    sys.stdout = Out(before)
    try:
        try:
            code = run_command(argv)
        except NoPlace as no_place:  # G15.2: no folder of its own here: the words, with the cause and the way back
            print(str(no_place))
            code = REFUSED_EXIT
        sys.stdout.flush()
        return code
    finally:
        sys.stdout = before


# ---------------------------------------------------------------- G14.19 Whether Claude Code updates this plugin by itself

UPDATE_STOPS = ("DISABLE_UPDATES", "DISABLE_AUTOUPDATER", "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC")
UPDATE_KEPT_ON = "FORCE_AUTOUPDATE_PLUGINS"  # Claude Code's pages: beside any of the three it keeps plugin updates on
NO_WORDS = ("", "0", "false", "no", "off")
CLAUDE_FILE_CAP = 8 << 20
ADDED_BY_HAND = ("github", "git", "directory", "file")  # a catalog's source where a person added it: off by default. One
#                 added from claude.ai is on by default, so of any other source the default is not known


def _claude_json(folder, name):
    """One of Claude Code's own files as a JSON object, in the three answers; its reason names the file alone."""
    a = read_text(folder, "/" + name, cap=CLAUDE_FILE_CAP)
    if a.kind != VALUE:
        return Answer(a.kind, why=f"{name}: {a.why.rsplit(': ', 1)[-1]}")
    try:
        doc = json.loads(a.value)
    except (ValueError, RecursionError):
        doc = None
    return Answer(VALUE, doc) if isinstance(doc, dict) else Answer(UNREADABLE, why=f"{name}: not in the form this version reads")


def _company_folder():
    """G14.19: Claude Code's system folder for the settings a company gives it, as its own page names it. Names it only."""
    if IS_WINDOWS:
        return "C:\\Program Files\\ClaudeCode"
    return "/Library/Application Support/ClaudeCode" if sys.platform == "darwin" else "/etc/claude-code"


def update_switch(folder, env):
    """G14.19: whether Claude Code updates this plugin by itself, by its own documented order: a variable that stops
    every catalog's updates, then autoUpdate on the catalog's entry in the person's settings, then on Claude Code's own
    record of it, then off, the default for a catalog a person adds by hand (ADDED_BY_HAND). A value: {"on", "catalog", "by"}. Of the three files
    only the plugin's own catalog name, that entry's autoUpdate and the four variables are taken. A company's settings stand
    above all of these, as files in the system's folder or as Claude Code's copy of what came over the network: where one
    bears on updates it is not worked out, so the answer is could not be read, with none of its text. Reads only."""
    kept = _claude_json(folder, "plugins/installed_plugins.json")
    if kept.kind == UNREADABLE:
        return kept
    rows = (kept.value or {}).get("plugins", {}) if kept.kind == VALUE else {}
    if not isinstance(rows, dict):
        return Answer(UNREADABLE, why="plugins/installed_plugins.json: not in the form this version reads")
    names = sorted(k.split("@", 1)[1] for k in rows if k.startswith(NAME + "@") and rows[k])
    if not names:
        return Answer(NOT_PRESENT, why="Claude Code has no install of it from a catalog for this account")
    if len(names) > 1:
        return Answer(UNREADABLE, why="it is installed from more than one catalog")
    system, more, whose = _company_folder(), "managed-settings.d", "a company's settings for Claude Code"
    try:
        inside = list_dir(system, more) or []
    except OSError:
        return Answer(UNREADABLE, why=f"{whose}: {more}: the system refused the read")
    for root, name in [(system, "managed-settings.json"), (folder, "remote-settings.json")] + \
            [(system, f"{more}/{n}") for n in inside if n.endswith(".json") and not n.startswith(".")]:
        a, shown = _claude_json(root, name), name.split("/")[0]  # a file's name in that folder is the company's own text
        if a.kind == UNREADABLE:
            return Answer(UNREADABLE, why=f"{whose}: {shown}: {a.why.rsplit(': ', 1)[-1]}")
        held = json.dumps(a.value, ensure_ascii=False).lower() if a.kind == VALUE else ""
        if any(w.lower() in held for w in (names[0], "extraKnownMarketplaces", UPDATE_KEPT_ON, *UPDATE_STOPS)):
            return Answer(UNREADABLE, why=f"{whose}, {shown}, bear on updates, and this version does not work out what they say")
    settings, known = _claude_json(folder, "settings.json"), _claude_json(folder, "plugins/known_marketplaces.json")
    for a in (settings, known):
        if a.kind == UNREADABLE:
            return a
    own = (settings.value or {}).get("env")
    env = dict(env, **{k: v for k, v in own.items() if isinstance(v, str)}) if isinstance(own, dict) else env
    if str(env.get(UPDATE_KEPT_ON) or "").strip().lower() in NO_WORDS:
        for k in UPDATE_STOPS:  # the last of the three counts wherever it is set at all, by Claude Code's page
            v = str(env.get(k) or "").strip().lower()
            if v and (v not in NO_WORDS or k == UPDATE_STOPS[2]):
                return Answer(VALUE, {"on": False, "catalog": names[0], "by": k})
    said = (settings.value or {}).get("extraKnownMarketplaces")
    for rows, name in ((said, "settings.json"), (known.value, "plugins/known_marketplaces.json")):
        entry = rows.get(names[0]) if isinstance(rows, dict) else None
        if isinstance(entry, dict) and "autoUpdate" in entry:
            if not isinstance(entry["autoUpdate"], bool):
                return Answer(UNREADABLE, why=f"{name}: autoUpdate is neither true nor false")
            return Answer(VALUE, {"on": entry["autoUpdate"], "catalog": names[0], "by": None})
    entry = (known.value or {}).get(names[0])
    source = entry.get("source") if isinstance(entry, dict) else None
    if not isinstance(source, dict) or source.get("source") not in ADDED_BY_HAND:
        return Answer(UNREADABLE, why="neither file says on or off, and where the catalog came from is not a source this version knows")
    return Answer(VALUE, {"on": False, "catalog": names[0], "by": None})


def update_said(env=None):
    """G14.19: the version command's second line, one of three: on, off (with what to do), could not be read (rule: an
    error is never "off"); a copy Claude Code did not install says that instead."""
    env = os.environ if env is None else env
    try:
        folder = env.get("CLAUDE_CONFIG_DIR")
        if not folder:
            home, why = _home("/", None, state_folder()) if IS_WINDOWS else (os.path.expanduser("~"), "")
            folder = os.path.join(home, ".claude") if home else None
        a = update_switch(folder, env) if folder else Answer(UNREADABLE, why=why)
    except Exception as e:  # the version stands whatever these files hold
        a = Answer(UNREADABLE, why=type(e).__name__)
    if a.kind == NOT_PRESENT:
        return f"Automatic updates: not by Claude Code, {a.why.replace('Claude Code', 'which', 1)}."
    # G13.8 (row D219): whose switch it is, with no path in a line that people paste
    whose = "This is the Claude Code started with CLAUDE_CONFIG_DIR as it is set here. " if place_told("CLAUDE_CONFIG_DIR", env) else ""
    if a.kind != VALUE:
        return (f"Automatic updates by Claude Code: could not be read ({clean(a.why)}). {whose}Claude Code shows it: type /plugin, "
                "open the Marketplaces tab, choose this plugin's catalog.")
    catalog = clean(a.value["catalog"])
    if a.value["on"]:
        return f"Automatic updates by Claude Code: on in your settings for the catalog {catalog}."
    if a.value["by"]:
        return f"Automatic updates by Claude Code: off for every catalog here, because {a.value['by']} is set."
    return (f"Automatic updates by Claude Code: off in your settings for the catalog {catalog}. {whose}To switch them on: in Claude "
            f"Code type /plugin, open the Marketplaces tab, choose {catalog}, choose \"Turn on auto-update\".")


# G13.7: the commands, each with the words it knows and what it does, as a question for help prints them. A word that is
# not here stops the command before its first read or write.
COMMANDS = (
    ("--version", (), "--version", ("the name and the version, and whether Claude Code updates this plugin by itself",)),
    ("collect", ("--now", "--if-made"), "collect [--now] [--if-made]",
     ("reads this machine and writes what it read in the dashboard's own folder;", "--now: also where the last read is fresh;",
      "--if-made: only where that folder is there already")),
    ("show", ("--line", "--full", "--width"), "show [--line | --full] [--width N]",
     ("draws this machine here in the terminal, N columns wide, after a collect", "where the last read is not fresh")),
    ("page", (), "page", ("starts the page, for this machine alone, and prints its link; Ctrl-C ends it",)),
    ("uninstall", ("--folder",), "uninstall [--folder PATH]", ("takes away the dashboard's own files in its folder, and says what is left;",
                                                               f"--folder: in that folder, by its whole path, which ends in {NAME}")),
)
HELP_WORDS = ("--help", "-h")
WIDTH_MOST = 5  # digits: no terminal is wider, and Python stops at a number of thousands of digits


def commands_said():
    lines = ["The commands:"]
    for _, _, form, words in COMMANDS:
        lines += [f"  {form}"] + [f"      {w}" for w in words]
    return "\n".join(lines + ["  --help or -h", "      prints this and does nothing else, alone or after a command"])


def named(word):
    """A typed word as it can be said on any terminal: its control characters out, plain letters, not endless."""
    word = clean(word).encode("ascii", "backslashreplace").decode("ascii")
    return f'"{word[:60]}..."' if len(word) > 60 else f'"{word}"'


def not_run(argv):
    """G13.7: the answer to a question for help and to a line the tool does not know whole, as (code, words), before
    anything is read or made; None where the command is to run. No command at all is asked for by its list too."""
    known = {c: options for c, options, _, _ in COMMANDS}
    stop, command, rest = "", argv[1] if len(argv) > 1 else None, argv[2:]
    if command in HELP_WORDS or (command in known and any(w in HELP_WORDS for w in rest)):
        return 0, f"{NAME} {VERSION}: see what your machine has, what is running on it, and what it costs you\n{commands_said()}"
    if command is None:
        stop = "no command was given"
    elif command not in known:
        stop = f"{named(command)} is not a command of this version"
    while not stop and rest:
        word, rest = rest[0], rest[1:]
        if word not in known[command]:
            stop = f"{command} does not know {named(word)}"
        elif word == "--width":
            n, rest = rest[0] if rest else None, rest[1:]
            if n is None or not (n.isascii() and n.isdigit() and len(n) <= WIDTH_MOST):
                stop = "show: --width takes a number of columns, " + ("and none follows it" if n is None else f"not {named(n)}")
        elif word == "--folder":  # G13.8: a folder of the dashboard's own name alone, never a word taken for one
            n, rest = rest[0] if rest else None, rest[1:]
            if n is None or not os.path.isabs(n) or os.path.basename(os.path.normpath(n)) != NAME:
                stop = f"uninstall: --folder takes the whole path of a folder named {NAME}, " + (
                    "and none follows it" if n is None else f"not {named(n)}")
            elif word in rest:
                stop = "uninstall: --folder is there twice"
    return (2, f"{stop}; nothing was read or changed.\n{commands_said()}") if stop else None


def run_command(argv):
    answer = not_run(argv)
    if answer:
        print(answer[1])
        return answer[0]
    if argv[1:2] == ["--version"]:
        print(f"{NAME} {VERSION}")
        print(update_said())
        return 0
    if argv[1:2] == ["collect"]:
        word = collect(force="--now" in argv[2:], if_made="--if-made" in argv[2:])
        print(collect_said(word, state_folder()))
        return 0 if word in ("fresh", "written") else REFUSED_EXIT if word == "refused" else BUSY_EXIT if word == "busy" \
            else NEWER_EXIT if word == "newer" else OFF_EXIT if word == "off" else 1
    if argv[1:2] == ["page"]:
        import signal
        try:
            server = PageServer(state_folder(), say=lambda line: print(line, flush=True))
        except NotOurs as e:
            print(collect_said(_refused(e), state_folder()))
            return 1
        # G2.12: beside a newer version at work an older page starts nothing: nothing listens, page.json is untouched
        _, newer, unknown = who_wrote(os.path.join(server.folder, "snapshot.json"), time.time())
        if newer:
            print(collect_said(Word("newer", newer), server.folder))
            return NEWER_EXIT
        if unknown:
            print(collect_said(Word("unread", unknown), server.folder))
            return 1
        if os.name != "nt":  # G15.4: no signal is set on a path that runs on Windows; there Ctrl-C ends it
            signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))  # ended by a signal too, page.json drops the key
        try:  # the start and the link inside: a signal at any moment after the key is made still ends in finally
            server.start()
            print(f"The page: {server.url}  (open it in your browser; Ctrl-C here ends it)", flush=True)
            if getattr(sys.stdout, "gone", False):  # G13.5: nobody can read the link, so nobody can open the page
                return 0  # it stops at once, as a page ended by a signal does; finally clears the key
            server.wait()
        except KeyboardInterrupt:
            pass
        except PageNotForYou:
            print(view_said(SAID_NOT_STARTED), flush=True)
            return 1
        finally:
            server.stop()
        return 0
    if argv[1:2] == ["uninstall"]:
        code, lines = uninstall(**({"folder": argv[argv.index("--folder") + 1]} if "--folder" in argv[2:] else {}))
        print("\n".join(lines))
        return code
    if argv[1:2] == ["show"]:
        args = argv[2:]
        size = "line" if "--line" in args else "full" if "--full" in args else "compact"
        width = int(args[args.index("--width") + 1]) if "--width" in args else None
        height = None
        if sys.stdout.isatty():  # a terminal has a height; a pipe, a file and an agent's command have none
            import shutil as _sh
            height = _sh.get_terminal_size((80, 24)).lines
        code, lines = show(size=size, width=width, height=height)
        print("\n".join(lines))
        return code


if __name__ == "__main__":
    sys.exit(main(sys.argv))
