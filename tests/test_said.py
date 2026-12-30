"""G8.4 (row D195): a reading that a view draws is said there as could not be read when it did not answer. Every reading
the snapshot can hold is lost, one at a time, and every view is asked: the four sizes as the snapshot carries them for
the band and the pane, the terminal's drawing of them, and the page. A view draws a reading where its words change once
the reading is not present; there, and only there, the words for a lost one are asked for."""
import ast
import collections
import json
import os
import re
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import finish  # noqa: E402
import machine_guard  # noqa: E402,F401  first, so no test here reaches this machine
import marks  # noqa: E402
import test_win_processes  # noqa: E402  its whole run of the collector in Windows' planted world
import test_short_lines  # noqa: E402  its planted snapshot with every panel, and its runner of the page's own script

d, T0, row, NO, LOST = (getattr(test_short_lines, k) for k in ("d", "T0", "row", "NO", "LOST"))
WORDS = "could not be read"


def everything():
    """The planted machine with what Linux, a Mac and Windows can each add to a snapshot."""
    snap = test_short_lines.every_panel()
    p = snap["panels"]
    p["machine"]["power"] = row({"batteries": [{"name": "battery", "percent": 81.0, "status": "Discharging"}], "mains": True})
    p["machine"]["pressure"]["value"]["level"] = "normal"
    p["heat"]["thermal"] = row({"thermal_level": 0, "performance_level": 0})
    p["heat"]["macmon"] = row({"here": False})
    p["machine"]["left_out"], p["heat"]["left_out"] = row("a planted reading"), row("another planted reading")
    p["agents"]["claude_code"]["value"]["counts"].update(other_accounts=2)
    p["fuel"]["account"] = row({"plan": row("Planted Plan"), "first_start": row(T0 - 400 * 86400.0)})
    return snap


# A reading whose loss is said by another reading's words: which, and why.
SAID_ELSEWHERE = {
    ("heat", "macmon"): "where macmon is there and fails, the temperatures themselves are could not be read, with its reason",
    ("machine", "left_out"): "the tool's own fixed words for what it does not read on a Mac: nothing is read for them",
    ("heat", "left_out"): "the same, for the Heat panel",
}


def drawn_here(snap):
    """What the collector and the terminal draw of a snapshot, by view."""
    out = {f"the band's and the pane's {size} rows": [x for r in rows for x in [r["head"].strip()] + [i[0] for i in r["items"]]]
           for size, rows in d.views(snap, T0 + 2).items()}
    out.update({f"the terminal's {size} size": [x for ln in d.draw(snap, size, 600, T0 + 2) for x in ln.split(" · ")]
                for size in ("line", "compact", "full", "short")})
    return out


def drawn_on_the_page(snap):
    """What the page's own script draws, and the rows it is handed for the panels whose values it never gets (G9.7)."""
    rows = d.page_rows(snap, T0 + 2)
    return {"the page": test_short_lines.page_texts(snap) + [i for p in rows.values() for r in p for i in [r["head"]] + r["items"]]}


def said(texts):
    return collections.Counter(x for x in texts if WORDS in x)


def silent(name, whole, gone, lost, views):
    """The views that draw this reading and say nothing of it when it is lost: no words there that are not there
    without the reading."""
    whole, gone, lost = (views(s) for s in (whole, gone, lost))
    return [f"{name}: {v}" for v in whole if whole[v] != gone[v] and not said(lost[v]) - said(gone[v])]


def readings():
    for panel, rows in everything()["panels"].items():
        for k in rows:
            if (panel, k) in SAID_ELSEWHERE:
                continue
            gone, lost = everything(), everything()
            gone["panels"][panel][k], lost["panels"][panel][k] = NO, LOST
            yield f"{panel}.{k}", everything(), gone, lost


def readings_beside_lost_ones():
    """Every reading of a panel lost together, as one program that fails loses several (row D198): each is still asked for,
    against the same loss with that one not present. What a view draws of it whole is asked of the whole snapshot."""
    for panel, rows in everything()["panels"].items():
        for k in rows:
            if (panel, k) in SAID_ELSEWHERE:
                continue
            without, lost, gone = everything(), everything(), everything()
            for s in (lost, gone):
                s["panels"][panel] = {x: LOST for x in rows}
            without["panels"][panel][k] = gone["panels"][panel][k] = NO
            yield f"{panel}.{k}", everything(), without, gone, lost


def changed(path, value):
    """The planted snapshot with one field set, by its path under the panels; a field that is None there is taken away."""
    snap = everything()
    at = snap["panels"]
    for k in path[:-1]:
        at = at[k]
    if value is None:
        del at[path[-1]]
    else:
        at[path[-1]] = value
    return snap


def parts():
    """What a reading holds that can be lost by itself: (its name, whole, gone, lost)."""
    V = "value"
    fs, temps = ("machine", "filesystems", V), ("heat", "temperatures", V)
    for name, path, lost in (
            ("a file system", fs + (0,), {"mount": "/", "type": "ext4", "answer": WORDS}),
            ("a temperature", temps + (0,), {"chip": "coretemp", "label": "Package id 0", "answer": WORDS}),
            ("a drive's temperature", ("heat", "drives", V, 0), {"chip": "nvme", "label": "Composite", "answer": WORDS}),
            ("a fan", ("heat", "fans", V, 1), {"label": "fan 2", "answer": WORDS}),
            ("a thermal zone", ("heat", "zones", V, 0), {"zone": "acpitz", "answer": WORDS}),
            ("the cost", ("fuel", "claude_code", V, "cost"), {"answer": WORDS, "why": "PermissionError"}),
            ("the plan", ("fuel", "account", V, "plan"), LOST),
            ("the first start", ("fuel", "account", V, "first_start"), LOST)):
        yield name, everything(), changed(path, None), changed(path, lost)
    gpu = ("machine", "gpus", V, 0)
    for name, field, flag in (("a GPU's busy share", "busy", "busy_unread"), ("a GPU's memory in use", "vram_used", "vram_unread")):
        gone, lost = everything(), everything()
        for s in (gone, lost):
            s["panels"]["machine"]["gpus"][V][0][field] = None
        lost["panels"]["machine"]["gpus"][V][0][flag] = True
        yield name, everything(), gone, lost
    others = ("burning", "processes", V, "others")
    yield "other accounts' processes", everything(), changed(others, {}), changed(others, {"view": WORDS})
    yield ("other accounts' agents", everything(), changed(("agents", "claude_code", V, "counts", "other_accounts"), 0),
           changed(("agents", "claude_code", V, "others_view"), {"view": WORDS}))


# What a reading counts of its own that it could not read: (its name, the reading, the field under its value, the count).
COUNTED = (
    ("processes that refuse their status", ("burning", "processes"), ("others", "unread"), 3),
    ("processes whose account was not read", ("burning", "processes"), ("others", "account_unread"), 3),
    ("servers whose account was not read", ("burning", "listening"), ("unread",), 3),
    ("job files", ("burning", "jobs"), ("unread",), ["your timers"]),
    ("cron lines", ("burning", "jobs"), ("lines_not_read",), 3),
    ("scheduled tasks whose account was not read", ("burning", "jobs"), ("tasks_unread",), 3),
    ("agents whose account was not read", ("agents", "claude_code"), ("counts", "account_unread"), 3),
    ("transcripts", ("fuel", "claude_code"), ("not_read_paths",), 3),
)
# The one-line size draws the busiest program of the person's own and no count of processes: nothing there is short of these.
NO_COUNT_THERE = {"processes that refuse their status", "processes whose account was not read"}
ONE_LINE = ("the band's and the pane's line rows", "the terminal's line size")


class Said(unittest.TestCase):
    def ask(self, views):
        out = []
        for name, whole, gone, lost in [*readings(), *parts()]:
            out += silent(name, whole, gone, lost, views)
        for name, (panel, k), field, n in COUNTED:  # said where the reading itself is drawn
            lost, whole, gone = changed((panel, k, "value") + field, n), everything(), everything()
            gone["panels"][panel][k] = NO
            before, after, without = views(whole), views(lost), views(gone)
            drawn = [v for v in before if before[v] != without[v]]
            out += [f"{name}: {v}" for v in drawn if not said(after[v]) - said(before[v])
                    and not (name in NO_COUNT_THERE and v in ONE_LINE)]
        return out

    def test_G8_4_every_reading_a_view_draws_is_said_there_when_it_did_not_answer(self):
        self.maxDiff = None
        self.assertEqual(self.ask(drawn_here), [])

    def test_G8_4_no_reading_the_collector_writes_is_missing_from_this_list(self):
        held = {(p, k) for p, rows in everything()["panels"].items() for k in rows}
        wrote = {"windows": self.windows()}
        for platform in ("linux", "darwin"):
            with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as folder:
                self.assertEqual(d.collect(root, os.path.join(folder, "state"), now=T0, path="", platform=platform, uid=4242), "written")
                with open(os.path.join(folder, "state", "snapshot.json"), encoding="utf-8") as f:
                    wrote[platform] = json.load(f)
        for platform, snap in wrote.items():
            keys = {(p, k) for p, rows in snap["panels"].items() for k in rows}
            self.assertGreater(len(keys), 15, platform)
            self.assertEqual(keys - held, set(), platform)

    def windows(self):
        """A whole run in the planted world of Windows' own readers, as that world's test makes it."""
        run = test_win_processes.Collect("whole_run")
        run.setUp()
        try:
            return run.whole_run()
        finally:
            run.doCleanups()

    def test_G5_10_the_tool_says_no_version_number_but_its_own(self):
        """Row D196: words that name a version are false from the next one on. In the tool every string but a function's
        own words; on the page and in the mod every line's part before a remark, where a word of ours says it."""
        version = re.compile(r"(?<![\d.])\d+\.\d+\.\d+(?!\.?\d)")
        self.assertTrue(version.search("not read on a Mac in 0.1.0."))  # a full stop after it is no part of a number
        with open(d.__file__, encoding="utf-8") as f:
            tree = ast.parse(f.read())
        docs = {id(n.body[0].value) for n in ast.walk(tree) if isinstance(n, (ast.Module, ast.FunctionDef, ast.ClassDef))
                and isinstance(n.body[0], ast.Expr)}
        held = [n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str)
                and id(n) not in docs and version.search(n.value)]
        self.assertEqual(held, [d.VERSION])
        root = os.path.dirname(os.path.dirname(os.path.abspath(d.__file__)))
        its_own = {"page/index.html": [], "hooks/register.tsx": [f"const VERSION = '{d.VERSION}'"]}
        for name in its_own:
            with open(os.path.join(root, *name.split("/")), encoding="utf-8") as f:
                lines = [re.split(r"(?<!:)//|^\s*\*|/\*", x, maxsplit=1)[0] for x in f.read().split("\n")]
            self.assertEqual([x.strip() for x in lines if version.search(x.replace("127.0.0.1", ""))], its_own[name], name)

    @marks.needs_node("the page's script")
    def test_G5_10_the_page_says_that_a_macs_crontab_is_not_read_as_the_terminal_does(self):
        snap = everything()
        self.assertNotIn("not read on a Mac", " ".join(test_short_lines.page_texts(snap)))
        snap["panels"]["burning"]["jobs"]["value"]["crontab"] = None
        words = "your crontab is not read on a Mac"
        self.assertIn(words, "\n".join(d.draw(snap, "full", 200, T0 + 2)))
        self.assertIn(words, test_short_lines.page_texts(snap))

    def beside(self, views):
        out = []
        for name, whole, without, gone, lost in readings_beside_lost_ones():
            whole, without, gone, lost = (views(s) for s in (whole, without, gone, lost))
            out += [f"{name}: {v}" for v in whole if whole[v] != without[v] and not said(lost[v]) - said(gone[v])]
        return out

    def test_G8_4_a_reading_lost_beside_every_other_of_its_panel_is_said_all_the_same(self):
        self.maxDiff = None
        self.assertEqual(self.beside(drawn_here), [])

    @marks.needs_node("the page's script")
    def test_G8_4_what_was_read_is_shown_though_what_it_stands_beside_was_lost(self):
        """Row D198: a Mac's pressure word beside a lost memory, the plan and the first start beside a lost cost or lost
        records."""
        for panel, k, words, on_page in (("machine", "memory", "pressure normal", "normal"),
                                         ("fuel", "claude_code", "plan Planted Plan", "plan Planted Plan")):
            snap = everything()
            snap["panels"][panel][k] = LOST
            self.assertIn(words, "\n".join(d.draw(snap, "full", 200, T0 + 2)))
            self.assertIn(on_page, drawn_on_the_page(snap)["the page"])
        snap = everything()
        snap["panels"]["fuel"]["claude_code"]["value"]["cost"] = {"answer": WORDS, "why": "PermissionError"}
        self.assertIn("plan Planted Plan", "\n".join(d.draw(snap, "full", 200, T0 + 2)))

    @marks.needs_node("the page's script")
    def test_G8_4_a_reading_shown_beside_a_lost_one_stands_under_its_own_name_and_promises_nothing(self):
        """Row D198: the plan with no Fuel row above it carries that name, not the panel's before it; the words of a lost
        memory come before the pressure read beside it; and beside lost links no rate is promised for the next read."""
        for here in (NO, None):
            snap = everything()
            snap["panels"]["fuel"]["claude_code"] = here
            if here is None:
                del snap["panels"]["fuel"]["claude_code"]
            snap["page"] = d.page_rows(snap, T0)
            for lines in (d.draw(snap, "full", 200, T0 + 2), [r["head"] + " " + " · ".join(r["items"]) for r in snap["page"]["fuel"]]):
                plan = [ln for ln in lines if "plan Planted Plan" in ln]
                self.assertEqual([ln.split()[0] for ln in plan], ["Fuel"], lines)
        snap = everything()
        snap["panels"]["machine"]["memory"] = LOST
        lines = [ln.strip() for ln in d.draw(snap, "full", 200, T0 + 2)]
        at = [i for i, ln in enumerate(lines) if ln.startswith("Memory")]
        self.assertEqual(lines[at[0]].split(), ["Memory"] + WORDS.split())
        self.assertIn("pressure normal", lines[at[0]:at[0] + 3])
        for rates in ({"answer": d.NEXT_READ, "at": T0, "why": d.NEXT_WHY}, {"answer": "value", "at": T0, "value": {}}):
            snap = everything()
            snap["panels"]["machine"].update(links=LOST, net_rates=rates)
            for text in ("\n".join(d.draw(snap, "full", 200, T0 + 2)), "\n".join(d.draw(snap, "compact", 400, T0 + 2))):
                self.assertIn("network rates " + WORDS, text)
                self.assertNotIn("network rates: ", text)
            page = drawn_on_the_page(snap)["the page"]
            at = page.index("Rates")
            self.assertEqual(page[at + 1], WORDS, page)

    @marks.needs_node("the page's script")
    def test_G8_4_the_page_says_a_reading_lost_beside_every_other_of_its_panel_all_the_same(self):
        self.maxDiff = None
        self.assertEqual(self.beside(drawn_on_the_page), [])

    @marks.needs_node("the page's script")
    def test_G8_4_the_page_says_every_reading_it_draws_when_it_did_not_answer(self):
        self.maxDiff = None
        self.assertEqual(self.ask(drawn_on_the_page), [])


def tearDownModule():
    machine_guard.check()  # G14.3: a test that reached this machine fails the run


if __name__ == "__main__":
    finish.main()
