"""G14.7, the macOS CI leg: on GitHub's hosted macOS machine, run by Apple's own /usr/bin/python3, never by the suite (its
name is not test_*). Every list of MAC_ASKS is asked by its fixed path, and the Machine panel's Mac readers run on the
real programs' output. It checks shapes and counts only and prints no value of the machine's: each list's answer
kind, its size in bytes and lines and its time; each row's answer kind and shape. A hosted image is not a person's Mac:
this shows the programs' forms, never what a person's Mac shows (rows D58, D59)."""
import os
import platform
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import dashboard as d  # noqa: E402

# A list that may fail on a machine of one kind, said so: the levels are listed on Apple silicon only, and a virtual
# machine may list one level or none (then the core split is could not be read, G3.12).
MAY_FAIL = {"perflevels", "lsof", "crontab", "macmon"}  # lsof and crontab end with exit 1 where nothing listens or no
# table is kept; macmon is the person's own choice, not on a hosted image


def shape(v):
    if isinstance(v, dict):
        return "{" + ", ".join(sorted(v)) + "}"
    if isinstance(v, list):
        return f"list of {len(v)}"
    return type(v).__name__


def main():
    if sys.platform != "darwin":
        print("NOT GREEN: mac_real.py is for a Mac; this is " + sys.platform)
        return 1
    bad = []
    print(f"mac_real: Python {sys.version.split()[0]} at {sys.executable}; {platform.machine()}")
    for key, (path, args) in d.MAC_ASKS.items():
        t = time.monotonic()
        a = d.mac_ask("/", key)
        took = time.monotonic() - t
        text = a.value if a.kind == d.VALUE else ""
        print(f"  {key}: {path} {' '.join(args)} -> {a.kind}{' (' + a.why + ')' if a.why else ''}; "
              f"{len(text.encode())} bytes, {text.count(chr(10))} lines; {took:.2f} s")
        if a.kind != d.VALUE and key not in MAY_FAIL:
            bad.append(f"{key}: {a.kind} ({a.why})")
    t = time.monotonic()
    rows, keep, win = d.collect_machine("/", None, time.time(), platform="darwin")
    print(f"  the Machine panel's rows: {time.monotonic() - t:.2f} s")
    for k in sorted(rows):
        a = rows[k]
        print(f"  row {k}: {a.kind}{' (' + a.why + ')' if a.why else ''}; {shape(a.value)}")

    def need(cond, words):
        if not cond:
            bad.append(words)
    v = {k: rows[k].value if rows[k].kind == d.VALUE else None for k in rows}
    ident, cpu, mem, fs, busy = v["identity"], v["cpu"], v["memory"], v["filesystems"], v["cpu_busy"]
    need(ident and ident["system"].startswith("macOS ") and ident["kernel"] and ident["model"]
         and ident["virtual"] in (True, False), "identity: system, kernel, model and virtual")
    need(isinstance(v["uptime"], float) and v["uptime"] > 0, "uptime: a number of seconds")
    need(cpu and cpu["logical"] > 0 and len(cpu["models"]) == 1, "cpu: one model and a logical count")
    need(cpu is None or cpu["split"] is None or sum(cpu["split"].values()) <= cpu["logical"], "cpu: the split fits")
    need(isinstance(v["load"], list) and len(v["load"]) == 3, "load: three numbers")
    need(mem and mem["total"] > 0 and 0 <= mem["used"] <= mem["total"]
         and (("swap_total" in mem) == ("swap_used" in mem)), "memory: total, used within it, swap whole")
    need(v["pressure"] and v["pressure"]["level"] in ("normal", "warning", "critical"), "pressure: one of three")
    need(fs and fs[0]["mount"] == "/" and fs[0].get("size", 0) > 0 and 0 <= fs[0]["free"] <= fs[0]["size"]
         and all(f["mount"] is None for f in fs[1:]), "filesystems: the startup disk, and no other volume named")
    need(rows["links"].kind in (d.VALUE, d.NOT_PRESENT), "links: a value or not present")
    need(rows["power"].kind in (d.VALUE, d.NOT_PRESENT), "power: a value or not present")
    need(busy and 0 <= busy["total"] <= 100 and busy["cores"] == [], "cpu_busy: a total from 0 to 100")
    import tempfile
    heat = d.collect_heat("/", tempfile.mkdtemp(), time.time(), dict(rows), platform="darwin")  # as collect hands them
    for k in sorted(heat):
        a = heat[k]
        print(f"  heat row {k}: {a.kind}{' (' + a.why + ')' if a.why else ''}; {shape(a.value)}")
    th = heat["thermal"].value if heat["thermal"].kind == d.VALUE else None
    need(th is not None and set(th) == {"thermal_level", "performance_level", "speed_limit"},
         "thermal: pmset's state read in one of its forms")
    apple = d._apple_silicon(rows)  # G4.8: macmon only on Apple silicon, by the CPU model the Machine row read
    print(f"  Apple silicon by the CPU model: {apple}")
    need(apple is (platform.machine() == "arm64"), "the CPU model names Apple on arm64 only")
    mm = heat.get("macmon")
    need(mm is not None and mm.kind == d.VALUE if apple else mm is None, "macmon: looked at on Apple silicon only")
    t = time.monotonic()  # G3.17: iostat, measured with its time
    b = d.mac_busy("/")
    took = time.monotonic() - t
    print(f"  busy by iostat: {b.kind}{' (' + b.why + ')' if b.why else ''}; {took:.2f} s")
    need(b.kind == d.VALUE and 0 <= b.value["total"] <= 100, "busy by iostat: a total from 0 to 100")
    state = tempfile.mkdtemp()  # G5.8 to G5.10: the Burning panel's Mac reads, their counts only
    seen = {}  # the reader's own start of ps, kept here to count its lines: a second start would list other processes
    asked = d.mac_ask

    def keep(root, key, *rest):
        seen[key] = asked(root, key, *rest)
        return seen[key]
    d.mac_ask = keep
    t = time.monotonic()
    try:
        p, _ = d.mac_processes("/", os.getuid(), time.time())
    finally:
        d.mac_ask = asked
    lines = seen.get("ps")
    n = len([x for x in lines.value.split("\n") if x.strip()]) if lines and lines.kind == d.VALUE else -1
    print(f"  processes: {p.kind}{' (' + p.why + ')' if p.why else ''}; {shape(p.value)}; {time.monotonic() - t:.2f} s")
    pv = p.value if p.kind == d.VALUE else None
    if pv:
        print(f"    {pv['total']} read as processes of {n} lines; {len(pv['mine'])} groups of this account's")
    need(pv and pv["total"] == n and pv["mine"], "processes: every line of ps read, and groups of this account's own")
    ag = d.read_agents("/", os.getuid(), state, time.time(), path="", ps=lines)  # G6.4: the same ps answer
    print(f"  agents: {ag.kind}{' (' + ag.why + ')' if ag.why else ''}; {shape(ag.value)}")
    need(ag.kind == d.VALUE and isinstance(ag.value["counts"]["running"], int), "agents: the own read from ps's answer")
    t = time.monotonic()
    li = d.mac_listening("/", state, time.time())
    print(f"  listening: {li.kind}{' (' + li.why + ')' if li.why else ''}; {shape(li.value)}; {time.monotonic() - t:.2f} s")
    if li.kind == d.VALUE:
        print(f"    {len(li.value['mine'])} of this account's; scopes: {sorted({r['scope'] for r in li.value['mine']})}")
    need(li.kind == d.VALUE, "listening: a value")
    t = time.monotonic()
    jo = d.mac_jobs("/", state, time.time())
    print(f"  jobs: {jo.kind}{' (' + jo.why + ')' if jo.why else ''}; {shape(jo.value)}; {time.monotonic() - t:.2f} s")
    jv = jo.value if jo.kind == d.VALUE else None
    if jv:
        bad_files = [j for j in jv["mine"] + jv["system"] if j.get("why")]
        tab = jv["crontab"]
        print(f"    {len(jv['mine'])} of this account's, {len(jv['system'])} of the system's on a schedule, "
              f"{len(bad_files)} could not be read; crontab exit {tab and tab['exit']}, lines {tab and tab['lines']}")
    need(jv and isinstance(jv["crontab"], dict) and isinstance(jv["crontab"]["exit"], int), "jobs: the crontab's exit")
    folder = os.path.join(tempfile.mkdtemp(), "state")  # one whole run, as `collect` makes it, drawn at each size
    t = time.monotonic()
    word = d.collect("/", folder, now=time.time(), path="")
    print(f"  a whole run: {word}; {time.monotonic() - t:.2f} s")
    need(word == "written", "a whole run: the snapshot written")
    if word == "written":
        import json
        with open(os.path.join(folder, "snapshot.json")) as f:
            snap = json.load(f)
        for panel, rows in sorted(snap["panels"].items()):
            kinds = {}
            for r in rows.values():
                kinds[r.get("answer")] = kinds.get(r.get("answer"), 0) + 1
            print(f"    panel {panel}: " + ", ".join(f"{n} {k}" for k, n in sorted(kinds.items())))
        for size in ("line", "compact", "full"):
            lines = d.draw(snap, size=size, width=100, now=time.time())
            text = "\n".join(lines)
            print(f"    drawn {size}: {len(lines)} lines, widest {max(len(x) for x in lines)}")
            need(all(len(x) <= 100 for x in lines) and "None" not in text, f"drawn {size}: within 100 columns, no None")
    for b in bad:
        print("NOT GREEN: " + b)
    if bad:
        return 1
    print(f"mac_real: {len(d.MAC_ASKS)} lists asked by their fixed paths; the Machine, Heat and Burning rows hold their shapes")
    return 0


if __name__ == "__main__":
    sys.exit(main())
