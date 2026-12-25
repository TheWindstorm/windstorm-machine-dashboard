#!/usr/bin/env python3
"""Windstorm Machine Dashboard: see what your machine has, what is running on it, and what it costs you.

Read only (INV1). Standard library only (INV11). Python 3.9 or newer.
This file is being built gene by gene; see DNA-STRAND-MASTER-PLAN.md.
"""
import errno
import hashlib
import json
import os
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
    try:
        sys.stdout.write("Windstorm Machine Dashboard runs on Python 3.9 or newer, on Linux and macOS (not yet on Windows).\n"
                         "The Python running it is %s (%s).\nNothing was made or changed.\n"
                         "Next: nothing to do now; the dashboard stays off here until python3 on this machine is 3.9 or "
                         "newer. The system's own python3 is never to be replaced for it.\n"
                         % (".".join(str(x) for x in sys.version_info[:3]), sys.executable or "where it was started from could not be read"))
        sys.stdout.flush()
    except OSError as e:  # G13.5: a reader that has stopped (reader_gone, below): the floor's code still ends the run
        if not (isinstance(e, BrokenPipeError) or getattr(e, "errno", None) in (errno.EPIPE, errno.EINVAL)):
            raise
        try:
            os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        except (OSError, ValueError):
            pass
    sys.exit(7)

try:
    import fcntl  # Linux and macOS; the tool runs on nothing else
except ImportError:  # pragma: no cover
    fcntl = None

sys.dont_write_bytecode = True

VERSION = "0.1.0"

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


CRONTAB_ASK = ("-l",)  # the listing of the person's own table, and nothing else
NVIDIA_QUERY = ("--query-gpu=index,name,utilization.gpu,memory.used,memory.total,temperature.gpu,power.draw,fan.speed,"
                "clocks.sm,clocks.max.sm", "--format=csv,noheader,nounits")
NVIDIA_LIMITS_ASK = ("-q", "-d", "TEMPERATURE")
NVIDIA_BUSY_ASK = ("-q", "-d", "UTILIZATION")  # the driver's own average of the last seconds, not one instant
CENSUS_ASK = ("census", "--json")  # G6.1: Tardigrade's census, nothing else (never --save, never another command)
HELPER_LISTS = {"crontab": (CRONTAB_ASK,), "nvidia-smi": (NVIDIA_QUERY, NVIDIA_LIMITS_ASK, NVIDIA_BUSY_ASK),
                "tardigrade": (CENSUS_ASK,)}


def helper(name, args, path=None, timeout=HELPER_TIMEOUT_S, copy=None):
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
        exe = shutil.which(name, path=path)
        if not exe:
            return Answer(NOT_PRESENT, why=f"no {name} on this machine")
        cmd = [exe]
    env = dict(os.environ, LC_ALL="C.UTF-8")
    env.pop("LANGUAGE", None)
    try:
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


# ---------------------------------------------------------------- G3.11 to G3.17 The Machine panel on a Mac

# G3.11: each program by its fixed path, each list written out; nothing else on a Mac is started for panel 1.
MAC_ASKS = {
    "sysctl": ("/usr/sbin/sysctl", ("hw.model", "hw.memsize", "hw.logicalcpu", "machdep.cpu.brand_string",
                                    "kern.osrelease", "kern.boottime", "kern.hv_vmm_present", "vm.loadavg",
                                    "vm.swapusage", "kern.memorystatus_vm_pressure_level")),
    "perflevels": ("/usr/sbin/sysctl", ("hw.nperflevels", "hw.perflevel0.logicalcpu", "hw.perflevel1.logicalcpu",
                                        "hw.perflevel0.name", "hw.perflevel1.name")),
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
MAC_UID_SLOT = "{uid}"  # G5.9: the one slot in a list: the account's own number, from the tool's own process
MAC_ERR_COUNTED = ("lsof",)  # G5.9: its error stream's bytes are counted, never kept: exit 1 is two answers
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


def mac_ask(root, key, place=None):
    """G3.11: one of the lists above, by its fixed path under the root (G1.6), never looked for on the PATH. Its
    standard input is closed and its standard error never read; LC_ALL=C; a time limit, and output over the cap is
    not read. Its failure is named by the program and its exit alone: an error's words can carry the account's or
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
        return Answer(UNREADABLE, why=f"{name} exit {r.returncode}" + (MAC_QUIET if quiet else ""))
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
        if p.kind == VALUE:  # G3.1, D164: only where the system names these two; never by place or count
            pk = _mac_keys(p.value)
            perf, eff = _mac_int(pk.get("hw.perflevel0.logicalcpu")), _mac_int(pk.get("hw.perflevel1.logicalcpu"))
            names = (pk.get("hw.perflevel0.name"), pk.get("hw.perflevel1.name"))
            if pk.get("hw.nperflevels") == "2" and names == ("Performance", "Efficiency") and perf and eff:
                split = {"performance": perf, "efficiency": eff}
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
    places under the root (looked at, never started); the rest is not present there in 0.1.0."""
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
            heat[k] = Answer(NOT_PRESENT, why="not read on a Mac in 0.1.0")
        rows.pop("throttling", None)
        return heat
    return {"temperatures": fenced(read_temperatures, root), "drives": fenced(read_drive_temperatures, root, folder, now),
            "zones": fenced(read_zones, root), "fans": fenced(read_fans, root), "throttling": rows.pop("throttling")}


def collect_mac_machine(root, saved, now):
    """G3 on a Mac: the same rows as on Linux, from the programs above; what is not read on a Mac says so."""
    rows = mac_machine_rows(root, now)
    rows["filesystems"] = fenced(mac_filesystems, root)
    said = fenced(mac_ask, root, "netstat")  # once a run, for the links and their counters
    rows["links"] = fenced(mac_links, root, said)
    rows["cpu_busy"] = fenced(mac_busy, root)
    for k, why in (("drives", "drives are not listed on a Mac in 0.1.0"),
                   ("disk_rates", "drive rates are not read on a Mac in 0.1.0"),
                   ("gpus", "a Mac's GPU is not read in 0.1.0"),
                   ("throttling", "throttling is not read on a Mac in 0.1.0")):
        rows[k] = Answer(NOT_PRESENT, why=why)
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
    smi = helper("nvidia-smi", NVIDIA_QUERY, path)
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
            q = helper("nvidia-smi", NVIDIA_LIMITS_ASK, path)
            limits = nvidia_limits(q.value) if q.kind == VALUE else []
            if cache and q.kind == VALUE and now is not None:
                write_whole(cache, json.dumps({"at": now, "gpus": limits}))
        q = helper("nvidia-smi", NVIDIA_BUSY_ASK, path)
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
                     "vram_total": total[1]})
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


def _program_name(root, pid, comm):
    """G5.1: the short name; the program file's name only where the short name was cut at 15 bytes and the file's
    name begins with it (a program file named by its version, such as "2.1.332", never replaces its name). A process
    whose short name IS a version (Claude Code starts some of its own so) is named by the folder its versions are in:
    ".../claude/versions/2.1.358" is claude."""
    if comm.replace(".", "").isdigit() and "." in comm:
        try:
            parts = os.readlink(os.path.join(root, f"proc/{pid}/exe")).split("/")
        except OSError:
            return comm
        return parts[-3] if len(parts) > 3 and parts[-2] == "versions" and parts[-3] else comm
    if len(comm.encode()) < COMM_LIMIT:
        return comm
    try:
        exe = os.path.basename(os.readlink(os.path.join(root, f"proc/{pid}/exe")))
    except OSError:
        return comm
    exe = exe[:-len(" (deleted)")] if exe.endswith(" (deleted)") else exe
    return exe if exe.startswith(comm) else comm


def read_processes(root, uid, before=None, seconds=None, hz=100, page=4096):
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
        prog = _program_name(root, n, comm)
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


def _name_sockets(root, uid, inodes, deadline):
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
                names[ino] = _program_name(root, n, name)
        if len(names) == len(inodes):
            break
    return names, late


def read_listening(root, uid, state=None, now=None, limit=NAME_LIMIT_S):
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
            names, late = _name_sockets(root, uid, set(mine.values()), time.monotonic() + limit)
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


def mac_processes(root, uid, now, before=None, seconds=None, said=None):
    """G5.8: what is running on a Mac, from one start of ps, grouped as on Linux, by `ucomm`: the system's own short
    name for each program (cut by it at 16 characters), not `comm`, which showed a process's first argument in the
    CI control; no path of a process enters the tool. A line that is not the form (a name holding a slash among
    them) is passed over, its words nowhere. Who started a process, and whether its starter left it, are not read on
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
    if a.kind == UNREADABLE and a.why == "lsof exit 1" + MAC_QUIET:  # exit 1 that said nothing: none listed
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
    minute. The person's crontab is not read on a Mac in 0.1.0."""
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
    out["crontab"] = None  # G5.10: the person's crontab is not read on a Mac in 0.1.0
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
    """The skill's own folder under the person's home: the system's data folder for the person."""
    if sys.platform == "darwin":
        return os.path.join(os.path.expanduser("~"), "Library", "Application Support", NAME)
    base = os.environ.get("XDG_DATA_HOME") or os.path.join(os.path.expanduser("~"), ".local", "share")
    return os.path.join(base, NAME)


class NotOurs(Exception):
    """The state folder is not the person's own, whose it is could not be read, or it could not be made (G2.10).
    `made` names the error's class when the folder could not be made."""

    def __init__(self, folder, made=""):
        super().__init__(folder)
        self.made = made


class Word(str):
    """A run's one word, with the tool's own reason beside it where there is one (the word compares as itself)."""

    def __new__(cls, word, why=""):
        w = super().__new__(cls, word)
        w.why = why
        return w


def _owner(path):
    return os.stat(path).st_uid


class TakenOff(Exception):
    """G13.2: under --if-made the state folder is not there: the dashboard was taken off here, and nothing is made."""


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
            os.makedirs(folder, mode=0o700, exist_ok=True)
        except OSError as e:  # a parent that refuses, a file where the folder should be: nothing is written
            raise NotOurs(folder, made=type(e).__name__)
    try:
        mine = _owner(folder) == os.getuid()
    except FileNotFoundError:
        if not make:
            raise TakenOff(folder)  # gone right after the read: off, as at the two places midway
        mine = False
    except OSError:
        mine = False
    if not mine:
        raise NotOurs(folder)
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
        fd = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW, 0o600)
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
WINDOWS_EXIT = 8             # G13.4: Windows outside WSL: this version reads nothing there and makes nothing
# G13.4: the tool's own words on Windows outside WSL, said by every command but --version before anything is read or made
WINDOWS_SAID = ("Windstorm Machine Dashboard {v} does not read a Windows machine yet.\n"
                "On Windows only --version answers; under WSL the dashboard runs as on Linux.\n"
                "Nothing was read, made or changed.\n"
                "Next: nothing to do now; reading Windows comes in v0.2.0.")


def on_windows():
    """G13.4: Windows' own Python (outside WSL, where Python is Linux's)."""
    return os.name == "nt"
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
        "refused": f"refused: the state folder {folder} is not yours, or whose it is could not be read; nothing was "
                   f"written; next: the folder at {folder} must belong to your own account",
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
    try:
        name = _lock_holder_name(root, int(pid))
    except FileNotFoundError:
        if not os.path.isdir(os.path.join(root, "proc")):  # no process table to read (a Mac): never "no holder"
            return "held; its holder could not be read"
        return "held, with no holder named"
    except OSError:
        return "held; its holder could not be read"
    return f"held by process {pid} ({clean(name)})" if name is not None else f"held by process {pid}, not one of yours"


def collect(root="/", folder=None, interval=INTERVAL, now=None, force=False, path=None, if_made=False, platform=None):
    """One run (G2): fresh -> nothing; another run holds the lock -> nothing; else every read, then the snapshot
    written whole. Returns one word: "fresh", "busy", "written", "refused" (the state folder is not the person's own,
    G2.10) or "unlocked" (the lock could not be taken for another reason than another run, G2.11). `path` is where
    helpers are looked for: the person's PATH when None; a test hands its own folder, or "" for none."""
    folder = folder or state_folder()
    try:
        own_folder(folder, make=not if_made)
    except TakenOff:
        return "off"  # G13.2: taken off here; nothing read, nothing made
    except NotOurs as e:
        return Word("refused", e.made)
    snap_path = os.path.join(folder, "snapshot.json")
    now = time.time() if now is None else now
    old = read_json(snap_path)
    # G2.12: after the folder check (a folder not the person's own is refused first and nothing in it believed),
    # before anything is opened or written, also under --now: a newer version at work keeps the folder
    newer = newer_at_work(old, now)
    if newer:
        return Word("newer", newer)
    # G2.12: fresh only for a snapshot this version wrote: an older version's, or one whose version is no version, is
    # written over at once, so an older session's timer can never hold a newer version out of the folder
    if not force and isinstance(old, dict) and old.get("version") == VERSION and isinstance(old.get("at"), (int, float)) \
            and 0 <= now - old["at"] < interval:
        return "fresh"
    lock_path = os.path.join(folder, "collector.lock")
    try:
        fd = os.open(lock_path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    except OSError as e:
        gone = _gone(folder)  # G13.2: the folder went before the lock: nothing made (no file is made in a missing one)
        if gone is not None:
            return gone
        log(folder, f"the lock file could not be opened ({type(e).__name__}); nothing was read")
        return "unlocked"
    _narrow(fd)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as e:
            if e.errno in (errno.EWOULDBLOCK, errno.EAGAIN):
                try:
                    holder = _lock_holder(root, os.pread(fd, 64, 0).decode("ascii", "replace"))
                except OSError:
                    holder = "held; its holder could not be read"
                return Word("busy", holder)
            log(folder, f"the lock could not be taken ({type(e).__name__}); nothing was read")
            return "unlocked"
        newer = newer_at_work(read_json(snap_path), now)  # G2.12 again under the lock: two runs that start together
        if newer:
            return Word("newer", newer)
        last = os.read(fd, 64).decode("ascii", "replace").strip()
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
        ps_said = fenced(mac_ask, root, "ps") if mac else None  # G5.8, G6.4: one start of ps for Burning and Agents
        try:
            if mac:
                procs, procs_ticks = mac_processes(root, os.getuid(), now, procs_before, window, ps_said)
            else:
                procs, procs_ticks = read_processes(root, os.getuid(), procs_before, window,
                                                    os.sysconf("SC_CLK_TCK"), os.sysconf("SC_PAGE_SIZE"))
        except Exception as e:  # noqa: BLE001  G2.9: its own row's answer, never the run's end
            procs, procs_ticks = Answer(UNREADABLE, why=f"the read failed ({type(e).__name__})"), {}
        if keep.get("at") == now:
            keep["procs"] = procs_ticks
        if mac:  # G5.9, G5.10
            listening, jobs = fenced(mac_listening, root, folder, now), fenced(mac_jobs, root, folder, now)
        else:
            listening = fenced(read_listening, root, os.getuid(), folder, now)
            jobs = fenced(read_jobs, root, os.getuid(), folder, now, path)
        agents = fenced(read_agents, root, os.getuid(), folder, now, path, ps_said)
        running = [x["session_id"] for x in agents.value.get("sessions", [])
                   if isinstance(x, dict) and isinstance(x.get("session_id"), str)] \
            if agents.kind == VALUE and isinstance(agents.value, dict) else []  # their context is kept (G7.4)
        usage = fenced(read_usage, root, os.getuid(), folder, now, running)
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
                                    "account": fenced(read_account, root, os.getuid(), folder, now).as_dict()}}}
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
            snap["page"] = page_rows(snap, now)  # G9.7: panels 4 and 5 for the page, apart from the mod's views
        except Exception as e:  # noqa: BLE001  the same: the page loses two panels, never the snapshot
            snap["page"] = None
            log(folder, f"the page's rows could not be drawn ({type(e).__name__})")
        snap["took_s"] = round(time.monotonic() - started, 3)
        write_whole(counters_path, json.dumps(keep))
        write_whole(snap_path, json.dumps(snap, ensure_ascii=False, separators=(",", ":")))
        # G10.13: the band's rows alone (G10.19), small, for the mod: a session reads this file, never the whole snapshot
        views_path = os.path.join(folder, "views.json")
        clear_litter(views_path)
        write_whole(views_path, json.dumps({"tool": NAME, "version": VERSION, "format": FORMAT, "at": now, "views": {"full": band} if band else None},
                                           ensure_ascii=False, separators=(",", ":")))
        try:
            os.unlink(os.path.join(folder, STARTS_FILE))  # G10.15: a good run clears the mark of failed starts
        except FileNotFoundError:
            pass
        except OSError as e:
            log(folder, f"the mark of failed starts could not be removed ({type(e).__name__})")
        os.ftruncate(fd, 0)
        return "written"
    except (FileNotFoundError, NotADirectoryError):
        gone = _gone(folder)  # G13.2: the folder went during the run: no write could make it again
        if gone is not None:
            return gone
        raise
    finally:
        os.close(fd)


# ---------------------------------------------------------------- G6 Agents (Claude Code)

TARDIGRADE_COPY = ".local/share/windstorm-tardigrade/tardigrade.py"  # where its own setup installs it (its README)
CENSUS_EVERY_S = 60.0     # the census is asked at most once a minute
CENSUS_TIMEOUT_S = 10.0   # and given this long
SESSION_FIELDS = ("name", "status", "window", "folder", "started_at", "updated_at", "session_id")
COUNT_FIELDS = ("running", "with_window", "hidden", "down", "waiting", "other_users")
BY_CENSUS, BY_OWN = "Windstorm Tardigrade", "the dashboard's own read"
NO_TARDIGRADE = "Windstorm Tardigrade is not set up on this machine; with it set up, the two rows above are read"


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
    sessions, others, missing, unread = [], 0, 0, 0
    for pid, comm, owner in (_ps_names(ps) if ps is not None else _proc_names(root)):
        if comm is None:
            unread += 1  # W1: its name could not be read, so whether it is Claude Code is not known
            continue
        if not (comm == "claude" or re.fullmatch(r"\d+\.\d+\.\d+", comm)):  # as Tardigrade's census counts them
            continue
        if owner != str(uid):
            others += 1
            continue
        sj = read_json(os.path.join(root, home.lstrip("/"), ".claude", "sessions", f"{pid}.json"))
        if not isinstance(sj, dict) or not isinstance(sj.get("sessionId"), str):
            missing += 1
            continue
        if sj.get("kind", "interactive") != "interactive":
            continue

        def ms(k):
            v = sj.get(k)
            return int(v / 1000) if isinstance(v, (int, float)) and not isinstance(v, bool) else None
        sessions.append({"name": clean(sj.get("name") or "") if isinstance(sj.get("name"), str) else "",
                         "status": clean(sj["status"]) if isinstance(sj.get("status"), str) else "",
                         "window": None, "folder": clean(sj["cwd"]) if isinstance(sj.get("cwd"), str) else "",
                         "started_at": ms("startedAt"), "updated_at": ms("updatedAt"),
                         "session_id": clean(sj["sessionId"])})
    counts = {"running": len(sessions), "with_window": None, "hidden": None, "down": None,
              "waiting": None,  # the word once counted was carried by no session file read so far: not read here
              "other_accounts": others, "no_session_file": missing}
    return {"sessions": sessions, "down": [], "counts": counts, "others_view": {"unread": unread}}


def read_agents(root, uid, state=None, now=None, path=None, ps=None):
    """G6: panel 4 for Claude Code. Tardigrade's census where its own setup installed it, asked at most once a minute
    with a time limit, named fields only; a slow or failed call keeps the last good answer with its time. An unknown
    shape, a version that cannot be read, or no copy: the dashboard's own narrower read answers. Says which answered."""
    name, home = _passwd_entry(root, uid)
    if not home:
        return Answer(UNREADABLE, why="the person's home could not be found")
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
    elif st is None or not os.path.isfile(copy):
        why, good = NO_TARDIGRADE, None  # a plugin's cache folder is never called: only the copy its setup made
    elif version is None:
        why, good = "Tardigrade's census could not be read: its version could not be read", None
    elif now is not None and isinstance(saved.get("asked_at"), (int, float)) and 0 <= now - saved["asked_at"] < CENSUS_EVERY_S:
        why = saved.get("why", "")
    else:
        fresh = True
        a = helper("tardigrade", CENSUS_ASK, timeout=CENSUS_TIMEOUT_S, copy=copy)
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
    else:
        try:
            v = _own_sessions(root, uid, home, ps)
        except Shape as e:
            return Answer(UNREADABLE, why=str(e))
        v.update(answered_by=BY_OWN, census_at=None, census_why=why)
    # W1: where /proc hides other accounts' processes from this one, no count of their agents is taken, the census's
    # included; a Mac's ps sees every account's
    view, view_why = proc_view(root) if ps is None else (OPEN, "")
    v["others_view"].update(view=view, why=view_why)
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


def _usage_record(line):
    """One transcript line -> (time, model, session id, numbers, message id) for a usage line; None for a line that
    is JSON but carries no usage; raises ValueError for a line that is not JSON or whose usage is not numbers. Only
    these named fields are taken: never the message's text, its folder or anything else (G7.2)."""
    import calendar
    model_re, sid_re, stamp_re = _usage_patterns()
    r = json.loads(line)
    if not isinstance(r, dict) or r.get("type") != "assistant" or not isinstance(r.get("message"), dict):
        return None
    m = r["message"]
    u = m.get("usage")
    if not isinstance(u, dict):
        return None
    model = m.get("model")
    if model == "<synthetic>":  # Claude Code's own stand-in message: no model was asked
        return None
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
    at = calendar.timegm(tuple(int(x) for x in t.groups()[:6]) + (0, 0, 0)) + float(t.group(7) or 0)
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
    """The lines of a chunk that can hold a reply's usage, found by the word itself, so the rest is never split up."""
    i = body.find(b'"usage"')
    while i >= 0:
        a, e = body.rfind(b"\n", 0, i) + 1, body.find(b"\n", i)
        e = len(body) if e < 0 else e
        if body.find(b'"assistant"', a, e) >= 0:
            yield body[a:e]
        i = body.find(b'"usage"', e)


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
    _, home = _passwd_entry(root, uid)
    if not home:
        return Answer(UNREADABLE, why="the person's home could not be found")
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
    name, home = _passwd_entry(root, uid)
    if not home:
        return Answer(UNREADABLE, why="the person's home could not be found")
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
    if not isinstance(saved, dict) or os.path.islink(os.path.join(state, USAGE_IDS)):
        saved = {}
        # only the tool's own names (16 hex characters), only regular files, only in a real folder: a usage-ids that
        # is a link is taken away as a link, never walked, so what it points at stays whole
        import re
        import stat as _stat
        ids_folder = os.path.join(state, USAGE_IDS)
        if os.path.islink(ids_folder):
            os.unlink(ids_folder)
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

    def count(f, rel, project, body):
        """The replies of whole lines, each once in its folder, into this transcript's numbers."""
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

    def part(f, rel, full, at, put, skip, stop):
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
        count(f, rel, rel.split("/", 1)[0], body)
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
            if part(f, rel, full, t[1], lambda x: t.__setitem__(1, x), "tail_skipping", st.st_size):
                today_waits += 1
        elif part(f, rel, full, f["offset"], lambda x: f.__setitem__("offset", x), "skipping", st.st_size):
            today_waits += 1
    budget, until = USAGE_BYTES_PER_RUN, time.monotonic() + (0 if today_waits else USAGE_SECONDS_PER_LOOK)
    for _, rel, full, st in found:
        project = rel.split("/", 1)[0]
        f = files[rel]
        stop = f["tail"][0] if f.get("tail") else st.st_size
        if stop > f["offset"]:
            dirty = True  # an offset or a skip may move even when no reply is counted
            if budget <= 0 or time.monotonic() >= until or (project not in ids_of and len(ids_of) >= USAGE_FOLDERS_PER_LOOK):
                behind += stop - f["offset"]
            else:
                behind += part(f, rel, full, f["offset"], lambda x: f.__setitem__("offset", x), "skipping", stop)
        if f.get("tail"):
            if f["offset"] >= f["tail"][0]:  # what stood before today's part is read: the two are one again
                f["offset"], f["skipping"] = f["tail"][1], bool(f.pop("tail_skipping", False))
                del f["tail"]
            elif st.st_size > f["tail"][1] and today_waits:
                behind += st.st_size - f["tail"][1]
    days, sessions, firsts, every, priced = {}, {}, [], {}, {}
    oldest = time.strftime("%Y-%m-%d", time.localtime(now - (USAGE_DAYS_SHOWN - 1) * 86400))
    for f in files.values():
        _merge(priced, f.get("priced") or {})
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
             "not_read_paths": len(unread), "not_read_why": sorted(set(unread))}
    value["cost"] = cost_of(table, priced, oldest, min(firsts) if firsts else None).as_dict()
    # The index first, then the folders' ids, then the answer: a look ended between them can count a reply twice
    # (one cut at an offset, or a copy in another file), never lose one.
    if dirty or not os.path.exists(index_path):
        write_whole(index_path, json.dumps({"format": USAGE_INDEX_FORMAT, "thresholds": thresholds, "files": files,
                                            "not_read_lines": not_read}, separators=(",", ":")))
    if changed:
        try:  # G13.2: by mkdir, so its parent must be there: a run never makes the state folder again from here
            os.mkdir(os.path.join(state, USAGE_IDS), 0o700)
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


def _said(r, full, label):
    """G8.4: a row that could not be read, in words, with its reason in the full size."""
    words = f"{label} could not be read".strip()
    if not (full and r.get("why")):
        return words
    said = Said(words)
    said.why = f"({clean(r.get('why') or 'no reason given')})"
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
        return [ln for ln in out if ln.strip()]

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
    items = [x for x in items if x]
    if items:  # G1.3: a row with nothing to say is not laid out, not even its head
        dr.add("Machine", items)

    cpu, busy, load, pres = (_row(m, k) for k in ("cpu", "cpu_busy", "load", "pressure"))
    items = []
    if cpu and cpu["answer"] == VALUE:
        items += [clean(x) for x in cpu["value"].get("models", [])] + [f"{cpu['value'].get('logical')} logical"]
        sp = cpu["value"].get("split")  # G3.12: only where a Mac lists both levels
        if isinstance(sp, dict) and sp.get("performance") and sp.get("efficiency"):
            items.append(f"{sp['performance']} performance, {sp['efficiency']} efficiency")
    if busy and busy["answer"] == VALUE:
        items.insert(0, marked(f"{_num(busy['value']['total'])}% busy", _shown(busy["value"]["total"])))
    elif busy and busy["answer"] == UNREADABLE:
        items.insert(0, _said(busy, full, "CPU busy"))
    elif busy and busy["answer"] == NEXT_READ:
        items.insert(0, _next(busy, full, "CPU busy"))
    if load and load["answer"] == VALUE:
        items.append("load " + " ".join(_num(x, 2) for x in load["value"]))
    if pres and pres["answer"] == VALUE and pres["value"].get("cpu") is not None:
        items.append(f"waiting for CPU {_num(pres['value']['cpu'], 1)}%")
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
        dr.add("Memory", [_said(mem, full, "")])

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
            elif f.get("answer") != VALUE and not full and cells(where) > 30:
                unread += 1
            elif f.get("answer") != VALUE:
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
    links, net = _row(m, "links"), _row(m, "net_rates")
    if links and links["answer"] == VALUE and links["value"]:
        nr = net["value"] if net and net["answer"] == VALUE else {}
        items = []
        for ln in links["value"]:
            if not full and ln.get("state") not in ("up", None):  # None: a Mac link with no state word (G3.15)
                continue
            state = ln.get("state")
            t = f"{clean(ln['name'])}{' Wi-Fi' if ln.get('wifi') else ''}" + (f" {clean(state)}" if state else "")
            if ln.get("speed_mbps"):
                t += f" {ln['speed_mbps']} Mb/s"
            if nr.get(ln["name"]):  # G8.8: a link new since the last reading, or gone backwards, has no rate
                rx, tx = nr[ln["name"]]
                t += f" in {human_bytes(rx)}/s out {human_bytes(tx)}/s"
            items.append(t)
        if net and net["answer"] == NEXT_READ:
            items.append(_next(net, full, "network rates"))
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
            if g.get("vram_total"):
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
                dr.add("", [f"part could not be read ({clean(x)})"])
    elif gpus and gpus["answer"] == UNREADABLE:
        dr.add("GPUs", [_said(gpus, full, "GPUs")])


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
    temps, headed = [], False
    for k in ("temperatures", "drives"):
        r = _row(h, k)
        if r and r["answer"] == VALUE:
            temps += [t for t in r["value"] if t.get("answer") == VALUE and t.get("c") is not None]
        elif r and r["answer"] == UNREADABLE:
            dr.add("" if headed else "Heat", [_said(r, full, k)])  # D110: the label heads one line
            headed = True
    temps.sort(key=lambda t: -t["c"])
    items = []
    for t in temps if full else temps[:2]:
        band, whose = heat_band(t["c"], t.get("max"), t.get("crit"))
        items.append(marked(f"{clean(t.get('name') or t.get('label') or t.get('chip') or '?')} {_num(t['c'])} C "
                            f"{_band_said(band, whose, full)}", None, HEAT_COLOUR.get(band)))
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
    if thr and thr["answer"] == VALUE:
        tail.append("throttled since the last run" if thr["value"].get("throttled") else "not throttled since the last run")
    elif thr and thr["answer"] == NEXT_READ:
        tail.append(_next(thr, full, "throttling"))
    fans = _row(h, "fans")
    if fans and fans["answer"] == VALUE and fans["value"]:
        spin = [f for f in fans["value"] if f.get("rpm")]
        tail.append(f"{len(spin)} of {len(fans['value'])} fans turning")
    if not full and len(temps) > 2:
        items.append(f"+{len(temps) - 2} cooler sensors")
    if full:
        dr.each("" if headed else "Heat", items)
        if fans and fans["answer"] == VALUE:
            dr.each("Fans", [f"{clean(f.get('label', '?'))} {_num(f.get('rpm'))} rpm"
                             + (f" ({_num(f['share'])}% of its range)" if f.get("share") is not None else "")
                             for f in fans["value"] if f.get("answer") == VALUE])
        zones = _row(h, "zones")
        if zones and zones["answer"] == VALUE:
            dr.each("Zones", [f"{clean(z.get('zone', '?'))} {_num(z.get('c'))} C" + "".join(
                f" {clean(t.get('type', '?'))} at {_num(t.get('c'))} C" for t in z.get("trips", []))
                for z in zones["value"] if z.get("answer") == VALUE])
        if tail:
            dr.add("" if items or headed else "Heat", tail)
        mm = _row(h, "macmon")
        if mm and mm["answer"] == VALUE and mm["value"].get("here") is False:
            dr.add("", list(MACMON_ITEMS))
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
        items = [f"{v.get('total')} processes" if seen else f"{v.get('total')} you can see"]
        if v.get("zombies"):
            items.append(f"{v['zombies']} defunct")
        items += _others_words(oth, "processes",
                               lambda: f"{sum(oth.get('by_program', {}).values())} processes of {oth['accounts']} other accounts")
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
        else:
            scopes = {}
            for r in mine:
                scopes[r["scope"]] = scopes.get(r["scope"], 0) + 1
            items = [f"{len(mine)} of yours"] + [f"{n} {s}" for s, n in sorted(scopes.items())]
            if lis["value"].get("others"):
                items.append(f"{lis['value']['others']} of other accounts")
            dr.add("Listening", items)
    elif lis and lis["answer"] == UNREADABLE:
        dr.add("Listening", [_said(lis, full, "listening servers")])
    jobs = _row(b, "jobs")
    if jobs and jobs["answer"] == VALUE:
        v = jobs["value"]
        said = v.get("crontab_said") if isinstance(v.get("crontab_said"), str) else ""
        failed = said.startswith("your crontab could not be read")
        part = bool(v.get("unread") or v.get("lines_not_read"))  # G5.11: a part of the count could not be read
        if full:
            dr.each("Jobs", _listed([_job_item(j, "yours") for j in v.get("mine", [])], "jobs of yours") +
                    _listed([_job_item(j, "the system's") for j in v.get("system", [])], "of the system's jobs"),
                    none="none that could be read" if failed or part else "none of yours or the system's")
            if v.get("others"):
                dr.add("", [f"{v['others']} of other accounts"])
            for src in v.get("unread") or []:
                dr.add("", [f"{clean(str(src))} could not be read"])
            if v.get("lines_not_read"):
                n = v["lines_not_read"]
                dr.add("", [f"{n} cron line{'' if n == 1 else 's'} could not be read"])
            if isinstance(v.get("crontab_at"), (int, float)):
                dr.add("", [f"your crontab read {_read_at(clock_words(v['crontab_at'], now))}"])  # G10.23
            if said:
                dr.add("", [clean(said)])
            if "crontab" in v and v["crontab"] is None:  # G5.10: a Mac's
                dr.add("", ["your crontab is not read on a Mac in 0.1.0"])
        else:
            items = [f"{len(v.get('mine', []))} of yours"] + (["your crontab could not be read"] if failed else []) + \
                [f"{len(v.get('system', []))} of the system"]
            if v.get("others"):
                items.append(f"{v['others']} of other accounts")
            if part:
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
        if v.get("census_why"):
            dr.add("", [Sentence(clean(v["census_why"]))])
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
             + (PART_UNREAD if v.get("not_read_paths") else "")]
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
        dr.add("", [f"+{v['sessions_more']} more sessions in the transcripts not shown"])
    if v.get("not_read_lines"):
        dr.add("", [f"{v['not_read_lines']} lines not read"])
    if _unread_said(v):
        dr.add("", [Sentence(_unread_said(v))])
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
        return
    c = r["value"]["cost"]
    if c["answer"] != VALUE:
        dr.add("Cost", [f"cost at API rates could not be read ({c['why']})"])
        return
    v = c["value"]
    # while earlier transcripts wait to be read, every figure says so and no average is drawn (an average over a
    # history half read is no average)
    waiting = bool(r["value"].get("behind_bytes"))
    part = bool(r["value"].get("not_read_paths"))  # G1.9: a part could not be read, so no figure stands as whole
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
    acc = panels.get("fuel", {}).get("account")
    if isinstance(acc, dict) and acc.get("answer") == VALUE and isinstance(acc.get("value"), dict):
        plan, first = acc["value"].get("plan") or {}, acc["value"].get("first_start") or {}
        facts = []
        if plan.get("answer") == VALUE:
            facts.append(f"plan {clean(plan['value'])}")
        first_day = time.strftime("%Y-%m-%d", time.localtime(first["value"])) if first.get("answer") == VALUE else None
        if first_day:
            facts.append(f"first start {first_day}")
        if facts:
            dr.add("", facts)
        # said only once nothing waits, and of what was read, never of what happened to older records
        if first_day and v.get("since") and first_day < v["since"] and not waiting and not part:
            dr.add("", [Sentence(f"Claude Code was first started here on {first_day}; this dashboard found no record "
                                 f"older than {v['since']} on this machine")])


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
    if busy and busy["answer"] == VALUE:
        items.append(f"CPU {_num(busy['value']['total'])}%")
    elif busy and busy["answer"] == UNREADABLE:
        items.append("CPU busy could not be read")
    elif busy and busy["answer"] == NEXT_READ:
        items.append("CPU busy at the next read")
    if load and load["answer"] == VALUE:
        items.append(f"load {_num(load['value'][0], 2)}")
    if mem and mem["answer"] == VALUE and mem["value"].get("total"):
        items.append(f"memory {_num(100 * mem['value']['used'] / mem['value']['total'])}%")
    elif mem and mem["answer"] == UNREADABLE:
        items.append("memory could not be read")
    if fs and fs["answer"] == VALUE:
        root = [f for f in fs["value"] if f.get("mount") == "/" and f.get("size")]
        if root:
            items.append(f"/ {disk_pct(root[0])}%")
    t = _row(h, "temperatures")
    if t and t["answer"] == VALUE:
        temps = sorted((x for x in t["value"] if x.get("c") is not None), key=lambda x: -x["c"])
        if temps:
            band, whose = heat_band(temps[0]["c"], temps[0].get("max"), temps[0].get("crit"))
            items.append(f"hottest {_num(temps[0]['c'])} C {band}")
    ag = _row(snap.get("panels", {}).get("agents", {}), "claude_code")
    if ag and ag["answer"] == VALUE:
        c = ag["value"].get("counts", {})
        items.append(f"agents {c.get('running', 0)}" + (f" ({c['waiting']} waiting)" if c.get("waiting") else ""))
    today = _fuel_today(_row(snap.get("panels", {}).get("fuel", {}), "claude_code"), now)
    if today:
        i, o, _ = _sum_in(today)
        fv = (_row(snap.get("panels", {}).get("fuel", {}), "claude_code") or {}).get("value", {})
        items.append(f"tokens today {human_count(i)} in · {human_count(o)} out" + (STILL_COUNTING if _today_waits(fv) else "")
                     + (PART_UNREAD if fv.get("not_read_paths") else ""))
    p = _row(b, "processes")
    if p and p["answer"] == VALUE and p["value"].get("mine"):
        top = p["value"]["mine"][0]
        items.append(f"top {clean(top['program'])}" + (f" {_num(top['cpu_now'])}%" if top.get("cpu_now") is not None else ""))
    return [{"head": "", "items": [i for i in items if i], "age": True}]


def _rows(snap, size, now):
    """The rows of one size: dicts of head, items, and whether the snapshot's age is the row's tail."""
    if size == "line":
        return _one_line(snap, 80, now, INTERVAL)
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
    """G8: the snapshot as lines of text, in one of three sizes, none wider than width. Reads nothing but `snap`."""
    now = time.time() if now is None else now
    dr = _Drawing(max(10, int(width)), size == "full")
    dr.one = size == "line"  # one line is one line: what does not fit it is counted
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
    """G10.6: the rows of the three sizes as the snapshot carries them for the band and the pane, each item with the
    columns it takes in a terminal, so the mod fits a row to its width with no reading and no table of characters."""
    return {size: _carried(_rows(snap, size, now)) for size in ("line", "compact", "full")}


def _carried(rows):
    """Rows as a file carries them for the mod: each item with its columns, and its share and colour where it has one."""
    return [dict({"head": r["head"], "items": [[i, cells(i)] for i in r["items"]], "age": r["age"]},
                 **({"marks": [[i.pct, i.colour] if isinstance(i, Marked) else None for i in r["items"]]}
                    if any(isinstance(i, Marked) for i in r["items"]) else {}))
            for r in rows if r["head"].strip() or r["items"]]


def page_rows(snap, now):
    """G9.7: the page's panels 4 and 5 are the full size's own rows (one set of words, the terminal's), each a head and
    its items as text; the page draws them and the panels' values never reach it (served_snapshot)."""
    panels, out = snap.get("panels", {}), {}
    for name, draw_into in (("agents", lambda dr: _agents(panels.get("agents", {}), dr, "full", now)),
                            ("fuel", lambda dr: (_cost(panels, dr, "full", now), _fuel(panels, dr, "full", now)))):
        dr = _Drawing(80, True)
        draw_into(dr)
        out[name] = [{"head": r["head"].strip(), "items": r["items"]} for r in dr.rows if r["head"].strip() or r["items"]]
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
    snap = read_json(os.path.join(folder, "snapshot.json"))
    until = time.monotonic() + (SHOW_WAITS_S if now is None else 0)
    while now is None and word in ("written", "fresh") and _needs_more(snap) and time.monotonic() < until:
        time.sleep(1.0)  # two readings a second apart; and today's part of the transcripts, read to its end
        word = collect(root, folder, interval=0, path=path)
        snap = read_json(os.path.join(folder, "snapshot.json"))
    if word == "newer" and not (isinstance(snap, dict) and snap.get("format") == FORMAT):
        return NEWER_EXIT, collect_said(word, folder).split("\n")  # G2.12: the block, the last thing printed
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
PAGE_AT_ONCE = 32         # connections served at once (G9.6); past it a connection is closed with no byte, at once
REQUEST_WAIT_S = 2.0      # one deadline for the whole head: a head not arrived whole in this time gets nothing


def page_port(folder):
    """G9.2: the port the page's program used last, kept in page.json beside the current key; None when none was kept."""
    own_folder(folder)
    kept = read_json(os.path.join(folder, "page.json"))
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
        self.owner_of = owner_of if owner_of is not None else table_owner(TABLE_ROOT, os.getuid()) if linux else None
        self.say = say or (lambda line: None)
        self.refused = {PEER_OTHER: 0, PEER_UNREAD: 0}
        self.counting = threading.Lock()
        self.busy = 0  # connections being served now (G9.6)
        self.lost = False  # G9.8: another start holds page.json; said once, until this start holds it again

    def _refuse(self, kind):
        """G9.5: said once per kind on the program's own terminal, in fixed words; counted for the end of the run."""
        with self.counting:
            self.refused[kind] += 1
            first = self.refused[kind] == 1
        if first:
            self.say(SAID_OTHER if kind == PEER_OTHER else SAID_UNREAD)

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
            snap = read_json(os.path.join(self.folder, "snapshot.json"))
            if word == "newer" and not (isinstance(snap, dict) and snap.get("format") == FORMAT):
                # G2.12: this server's own answer, in a format the page knows: what was read, and it asks again
                snap = {"tool": NAME, "format": FORMAT, "newer": [clean(word.why[0]), VERSION]}
            if not isinstance(snap, dict):
                snap = {"tool": NAME, "format": FORMAT, "no snapshot": True}  # this server's own answer: ask again
            body = json.dumps(served_snapshot(snap), ensure_ascii=False).encode()
            _answer(conn, "200 OK", "application/json", body,
                    ["Content-Security-Policy: default-src 'none'; frame-ancestors 'none'"])

    def start(self):
        """G9.1: every start makes a new key, so a tab left open from an earlier start, or a program that listens on
        the port once this one has ended, never holds a key that still works. page.json keeps the current key (600)
        while the program runs, so the band can show the link."""
        import secrets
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
            allow_reuse_address = True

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
    "listening-names.json", "jobs-mac.json", "listening-mac.json", "macmon.json"))
# G10.20: config.json (the person's band_rows) is not on it: nothing of the tool writes it, so it is the person's, and
# the uninstall keeps it and names it (the family's rule: a foreign file does not stop a leave)
LOCK_NAME = "collector.lock"
UNINSTALL_WAIT_S = 15.0   # a collector's run holding the lock is waited for this long, then the uninstall says busy
UNINSTALL_PASSES = 3      # a collector that starts between the lock's removal and the folder's: a pass again, bounded
UNINSTALL_SHOWN = 20      # kept names said, the rest counted
PLUGIN_LINE = f"claude plugin uninstall {NAME}"  # the form seen to work (exit 0), with no catalog's name in it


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


def uninstall(folder=None, now=None, wait_s=UNINSTALL_WAIT_S, script=None):
    """G13.3: takes away the tool's own files from the state folder, and the folder once it is empty; keeps and names
    anything else; touches nothing outside it and nothing of Claude Code's. (exit code, lines); the last lines are
    one numbered block, each command last on its line."""
    import shlex
    import stat as st_
    folder = folder or state_folder()
    again = f"python3 -I {shlex.quote(script or os.path.abspath(__file__))} uninstall"
    now = time.time() if now is None else now
    gone = [f"uninstall: nothing of the dashboard is here: the state folder {folder} is not there; nothing was taken "
            "away.",
            f"Next: nothing more to do once the plugin is taken off; if your plugin list still shows {NAME}, take it "
            f"off with: {PLUGIN_LINE}"]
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
                              gone[1]]
    if os.path.islink(folder):  # its files would be elsewhere: nothing is taken through a link
        return REFUSED_EXIT, [f"refused: the state folder {folder} is a link to another place; the dashboard's files, "
                              "if any, are in the folder it leads to and were left as they are; this uninstall takes "
                              "nothing through a link.", gone[1]]
    try:
        own_folder(folder, make=False)
    except TakenOff:
        return 0, gone
    except NotOurs:
        return REFUSED_EXIT, [f"refused: the state folder {folder} is not yours, or whose it is could not be read; "
                              "nothing was taken away; it never takes away a folder that is not yours.", gone[1]]

    def newer_said(newer):
        version, age = newer
        return [f"newer: version {clean(version)} of this dashboard wrote here {human_time(max(0, age))} ago; this "
                f"copy is version {VERSION}, so it took nothing away.",
                f"1. Ask for the uninstall again in a session started since the update: that session runs version "
                f"{clean(version)}."]
    snap_path = os.path.join(folder, "snapshot.json")
    head = read_json(snap_path)  # read before anything is taken: the version that wrote here last
    newer = newer_at_work(head, now)
    if newer:
        return NEWER_EXIT, newer_said(newer)
    theirs = version_key(head.get("version")) if isinstance(head, dict) and head.get("tool") == NAME else None
    later = None  # a newer version that wrote here and is not at work: (version, age), its age unknown as None
    if theirs is not None and version_key(VERSION) is not None and theirs > version_key(VERSION):
        at = head.get("at")
        later = (head["version"], now - at if isinstance(at, (int, float)) and not isinstance(at, bool) else None)
    me = os.getuid()
    removed, kept, unread, done = 0, [], [], False
    for _ in range(UNINSTALL_PASSES):
        kept, unread = [], []
        try:
            fd = os.open(os.path.join(folder, LOCK_NAME), os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
        except OSError as e:
            unread.append(f"{LOCK_NAME} ({type(e).__name__})")
            break
        try:
            end = time.monotonic() + wait_s
            while True:
                try:
                    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except OSError as e:
                    if e.errno not in (errno.EWOULDBLOCK, errno.EAGAIN) or time.monotonic() >= end:
                        took = f"{removed} of its files were taken away; " if removed else "nothing was taken away; "
                        return BUSY_EXIT, [f"busy: a run of the collector held the lock for {wait_s:g} s; {took}"
                                           "the rest stays as it is.",
                                           f"1. Ask for the uninstall again in a minute: {again}"]
                    time.sleep(0.2)
            newer = newer_at_work(read_json(snap_path), now)  # again under the lock: a newer run just finished
            if newer and not removed:
                return NEWER_EXIT, newer_said(newer)
            page = read_json(os.path.join(folder, "page.json"))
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
                if st_.S_ISREG(st.st_mode) and st.st_uid == me and own_entry(name, False):  # another account's: kept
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
                            ok = st_.S_ISREG(sub_st.st_mode) and sub_st.st_uid == me and own_id(sub)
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
                        if not any(k.startswith(name + "/") for k in kept + unread):
                            unread.append(f"{name} (not empty)")
                else:
                    kept.append(name)
            try:
                os.unlink(os.path.join(folder, LOCK_NAME))  # the lock last, while it is still held
            except FileNotFoundError:
                pass
            except OSError as e:
                unread.append(f"{LOCK_NAME} ({type(e).__name__})")
        finally:
            os.close(fd)
        if kept or unread:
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
    if not done and not kept and not unread:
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
        out += [f"newer: version {clean(version)} of this dashboard wrote here{when}; this copy is version {VERSION}, "
                f"and what is kept may be that version's own.",
                f"1. Ask for the uninstall again in a session started since the update: that session runs version "
                f"{clean(version)}."]
        return NEWER_EXIT, out
    if kept and not removed and not done and not unread:  # took nothing, read everything: no second run is asked for
        return 0, [f"uninstall: nothing of the dashboard's own is left in {folder}; nothing was taken away.",
                   f"Kept, as not the dashboard's own: {_names(kept)}; they are yours or another program's, so the "
                   "folder stays for them.",
                   gone[1]]
    out = [f"uninstall: {took} and its state folder {folder}." if done else f"uninstall: {took} from {folder}."]
    if kept:
        out.append(f"Kept, as not the dashboard's own: {_names(kept)}; the folder stays for them.")
    if unread:
        out.append(f"Kept, as it could not be read or taken away: {_names(unread)}.")
    out += [f"1. Take off the plugin (a session started or resumed before this can make the folder again at its first "
            f"look; step 2 then takes it away): {PLUGIN_LINE}",
            f"2. Then run this uninstall once more; it says that nothing of the dashboard is here, or what it took "
            f"away: {again}"]
    return (1 if unread else 0), out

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
        code = run_command(argv)
        sys.stdout.flush()
        return code
    finally:
        sys.stdout = before


# G13.7: the commands, each with the words it knows and what it does, as a question for help prints them. A word that is
# not here stops the command before its first read or write.
COMMANDS = (
    ("--version", (), "--version", ("the name and the version",)),
    ("collect", ("--now", "--if-made"), "collect [--now] [--if-made]",
     ("reads this machine and writes what it read in the dashboard's own folder;", "--now: also where the last read is fresh;",
      "--if-made: only where that folder is there already")),
    ("show", ("--line", "--full", "--width"), "show [--line | --full] [--width N]",
     ("draws this machine here in the terminal, N columns wide, after a collect", "where the last read is not fresh")),
    ("page", (), "page", ("starts the page, for this machine alone, and prints its link; Ctrl-C ends it",)),
    ("uninstall", (), "uninstall", ("takes away the dashboard's own files in its folder, and says what is left",)),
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
    return (2, f"{stop}; nothing was read or changed.\n{commands_said()}") if stop else None


def run_command(argv):
    answer = not_run(argv) if len(argv) > 1 or not on_windows() else None
    if answer:
        print(answer[1])
        if answer[0] == 0 and on_windows():  # the commands above do not run there yet, and the answer says so
            print(WINDOWS_SAID.format(v=VERSION))
        return answer[0]
    if argv[1:2] == ["--version"]:
        print(f"{NAME} {VERSION}")
        return 0
    if on_windows():  # G13.4: before anything is read or made; --version alone answers above
        print(WINDOWS_SAID.format(v=VERSION))
        return WINDOWS_EXIT
    if argv[1:2] == ["collect"]:
        word = collect(force="--now" in argv[2:], if_made="--if-made" in argv[2:])
        print(collect_said(word, state_folder()))
        return 0 if word in ("fresh", "written") else REFUSED_EXIT if word == "refused" else BUSY_EXIT if word == "busy" \
            else NEWER_EXIT if word == "newer" else OFF_EXIT if word == "off" else 1
    if argv[1:2] == ["page"]:
        import signal
        try:
            server = PageServer(state_folder(), say=lambda line: print(line, flush=True))
        except NotOurs:
            print("refused: the state folder is not yours, or whose it is could not be read; nothing was written")
            return 1
        # G2.12: beside a newer version at work an older page starts nothing: nothing listens, page.json is untouched
        newer = newer_at_work(read_json(os.path.join(server.folder, "snapshot.json")), time.time())
        if newer:
            print(collect_said(Word("newer", newer), server.folder))
            return NEWER_EXIT
        signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))  # ended by a signal too, page.json drops the key
        try:  # the start and the link inside: a signal at any moment after the key is made still ends in finally
            server.start()
            print(f"The page: {server.url}  (open it in your browser; Ctrl-C here ends it)", flush=True)
            if getattr(sys.stdout, "gone", False):  # G13.5: nobody can read the link, so nobody can open the page
                return 0  # it stops at once, as a page ended by a signal does; finally clears the key
            server.thread.join()
        except KeyboardInterrupt:
            pass
        except PageNotForYou:
            print(SAID_NOT_STARTED, flush=True)
            return 1
        finally:
            server.stop()
        return 0
    if argv[1:2] == ["uninstall"]:
        code, lines = uninstall()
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
