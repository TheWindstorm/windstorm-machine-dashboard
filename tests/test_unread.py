"""G1.9 (row D150): an error is never an absence. A folder or file of the person's that could not be looked at or read
is said as could not be read, with the error's kind, never as "no transcripts", "setup has not run", the default, or a
figure that looks whole. Each test plants one refusal at one call (PermissionError, on any system), so it holds where
a person's link, a mode or Windows' error 448 would give it."""
import json
import os
import re
import shutil
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import machine_guard  # noqa: E402,F401  first, so no test here reaches this machine
import marks  # noqa: E402  G14.12: a test that cannot run on Windows says so
import test_agents as ta  # noqa: E402  the planted machine of panel 4
import test_band as tb  # noqa: E402  the mod's sections run in node
import test_usage as tu  # noqa: E402  the planted transcripts of panel 5

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import dashboard as d  # noqa: E402

PART = " (a part could not be read)"


def refuse(name, target, real):
    """`real` with one path refused as a mode or a link would refuse it; every other path as it is."""
    def call(path, *a, **k):
        if os.path.normcase(os.path.abspath(os.fspath(path))) == os.path.normcase(os.path.abspath(target)):
            raise PermissionError(13, "Permission denied (planted)", os.fspath(path))
        return real(path, *a, **k)
    return mock.patch.object(d.os if name != "open" else d, name, call, create=(name == "open"))


class Transcripts(tu.Planted):
    def projects(self):
        return os.path.join(self.root, tu.HOME.lstrip("/"), ".claude", "projects")

    def drawn(self, a, size):
        snap = {"tool": d.NAME, "format": d.FORMAT, "at": tu.T0 + 60,
                "panels": {"fuel": {"claude_code": a.as_dict()}}}
        return "\n".join(d.draw(snap, size, 220, tu.T0 + 62))

    def two(self):
        self.transcript("-a", "sid-1", [tu.assistant(tu.T0, out=10, mid="m1")])
        return self.transcript("-b", "sid-2", [tu.assistant(tu.T0 + 1, out=5, sid="sid-2", mid="m2")])

    def said_part(self, a):
        self.assertEqual(a.kind, d.VALUE, a.why)
        self.assertEqual(a.value.get("not_read_paths"), 1)
        self.assertEqual(a.value.get("not_read_why"), ["PermissionError"])
        self.assertIn("1 transcript or folder could not be read (PermissionError); the figures leave it out",
                      self.drawn(a, "full"))
        self.assertIn("10 out" + PART, self.drawn(a, "compact"))  # the figure counted, and never as if whole

    def test_G1_9_at_80_and_160_columns_what_could_not_be_read_is_said_whole_under_fuel(self):
        path = self.two()
        with refuse("open", path, open):
            a = self.read()
        snap = {"tool": d.NAME, "format": d.FORMAT, "at": tu.T0 + 60, "panels": {"fuel": {"claude_code": a.as_dict()}}}
        for width in (80, 160):
            tu.said_whole(self, "\n".join(d.draw(snap, "full", width, tu.T0 + 62)),
                          "1 transcript or folder could not be read (PermissionError); the figures leave it out",
                          "Fuel", width)

    def test_G1_9_a_transcripts_folder_that_cannot_be_looked_at_is_could_not_be_read_never_none(self):
        self.two()
        with refuse("stat", self.projects(), os.stat):
            a = self.read()
        self.assertEqual(a.kind, d.UNREADABLE, a.why)  # not "no Claude Code transcripts here"
        self.assertEqual(a.why, "the transcripts folder could not be looked at (PermissionError)")
        self.assertIn("fuel could not be read", self.drawn(a, "full"))
        shutil.rmtree(self.projects())
        self.assertEqual(self.read(tu.T0 + 600).kind, d.NOT_PRESENT)  # nothing there is still not present

    def test_G1_9_a_project_folder_that_cannot_be_listed_is_counted_and_said_not_read(self):
        self.two()
        with refuse("scandir", os.path.join(self.projects(), "-b"), os.scandir):
            a = self.read()
        self.said_part(a)

    def test_G1_9_a_transcript_that_cannot_be_looked_at_is_counted_and_said_not_read(self):
        path = self.two()
        with refuse("stat", path, os.stat):
            a = self.read()
        self.said_part(a)

    def test_G1_9_a_transcript_that_cannot_be_opened_is_counted_and_said_not_read(self):
        path = self.two()
        with refuse("open", path, open):
            a = self.read()
        self.said_part(a)
        b = self.read(tu.T0 + 600)  # refused no more: read, and the mark goes
        self.assertEqual(b.value["not_read_paths"], 0)
        self.assertNotIn(PART, self.drawn(b, "compact"))


class TardigradeCopy(ta.Planted):
    @marks.not_on_windows_yet("D75",
                              "the agents' processes are read from /proc on Linux; Windows reads its processes its "
                              "own way")
    def test_G1_9_a_tardigrade_copy_that_cannot_be_looked_at_is_could_not_be_read_never_not_set_up(self):
        folder = self.copy()
        self.proc(20, "claude", ta.ME)
        self.session_file(20)
        copy = os.path.join(folder, "tardigrade.py")
        with refuse("stat", copy, os.stat):
            a = self.read()
            h = d.helper("tardigrade", d.CENSUS_ASK, copy=copy)
        self.assertEqual(a.kind, d.VALUE, a.why)
        self.assertEqual(a.value["answered_by"], d.BY_OWN)  # the dashboard's own read answers meanwhile
        self.assertNotEqual(a.value["census_why"], d.NO_TARDIGRADE)  # never "not set up on this machine"
        self.assertEqual(a.value["census_why"],
                         "Tardigrade's census could not be read: its copy could not be looked at (PermissionError)")
        self.assertEqual(self.asked(folder), [])  # nothing started
        self.assertEqual((h.kind, h.why), (d.UNREADABLE, "Tardigrade's copy could not be looked at (PermissionError)"))


def _read_cap_js(src):
    """The mod's readCap as plain JavaScript, its type marks taken out, so node runs it as it is against a stand-in `$`
    that answers as Claude Code 2.1.341 was seen to answer (W5, steered, not signed in)."""
    m = re.search(r"async function readCap\(.*?\n}\n", src, re.S)
    body = re.sub(r"\(\$: EngineInterface, folder: string\): Promise<Cap>", "($, folder)", m.group(0))
    return re.sub(r"let text: string", "let text", body)


@unittest.skipUnless(shutil.which("node"), "no node program here to run the mod's band")
class ConfigJson(unittest.TestCase):
    def test_G1_9_a_config_json_the_engine_cannot_read_is_said_with_its_code_and_an_unknown_refusal_too(self):
        src = tb._mod()
        cases = [["text", '{"band_rows": 9}'], ["ENOENT", None], ["EACCES", None], ["ELOOP", None], ["EISDIR", None],
                 ["shape", "the engine said no in words of its own"], ["string", "refused"], ["code", "ENOENT"]]
        got = tb._node(src, _read_cap_js(src) + """
const rejected = c => {
  if (c[0] === 'shape') return new Error(c[1])
  if (c[0] === 'string') return c[1]
  if (c[0] === 'code') return Object.assign(new Error('a later wording'), { code: c[1] })
  return new Error(`machine-dashboard: $.fs.read(/s/config.json) failed: ${c[0]}`)
}
const stand = c => ({ fs: {
  exists: async () => c[0] === 'text' || c[0] === 'EISDIR',  // as 2.1.341: false for EACCES and ELOOP
  read: async () => { if (c[0] === 'text') return c[1]; throw rejected(c) } } })
Promise.all(a.cases.map(c => readCap(stand(c), '/s'))).then(caps => process.stdout.write(JSON.stringify(
  { caps, said: caps.map(cap => (typeof capSaid === 'function' ? capSaid(cap) : null)) })))
""", {"cases": cases})
        half = {"rows": "half", "bad": False}
        unread = lambda c: {"rows": "half", "bad": True, "unread": c}  # noqa: E731
        self.assertEqual(got["caps"], [{"rows": 9, "bad": False}, half, unread("EACCES"), unread("ELOOP"),
                                       unread("EISDIR"), unread("unknown error"), unread("unknown error"), half])
        self.assertEqual(got["said"][2], "config.json could not be read (EACCES): half the terminal used")
        self.assertEqual(got["said"][5], "config.json could not be read (unknown error): half the terminal used")
        self.assertEqual(got["said"][1], "")  # no config.json: the default, said by nothing
        self.assertNotIn("exists", _read_cap_js(src))  # never asked whether it is there: read, and the refusal judged


def tearDownModule():
    machine_guard.check()  # G14.3: a test that reached this machine fails the run


if __name__ == "__main__":
    import finish
    finish.main()
