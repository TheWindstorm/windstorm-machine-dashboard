"""G9.10 (row D167): the page's table of programs never runs past its card, at any usual window width. The page's own
index.html draws made program names in one start of a headless Chrome or Chromium, one frame for each width; a probe in
each frame reads the boxes. No server and no run of the tool; the browser's own folder is the test's own."""
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import machine_guard  # noqa: E402,F401  first, so no test here reaches this machine
import marks  # noqa: E402

PAGE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "page", "index.html")
WIDTHS = (700, 1024, 1280, 1366, 1400, 1440, 1536, 1680, 1920, 2560)
# A new profile fetches the browser's own parts, 50 to 70 MB seen on Windows: none of it is asked for, and what still asks
# goes to a proxy that is not there. The page is a file, so it needs no network.
STAYS_IN = ("--disable-component-update", "--disable-background-networking", "--disable-sync", "--disable-default-apps", "--disable-extensions",
            "--disable-domain-reliability", "--disable-client-side-phishing-detection", "--proxy-server=http://127.0.0.1:9")
NAMES = {"one long name with no break": ["chrome_crashpad_handler", "claude"],
         "a long name with spaces": ["A Program With A Rather Long Name Helper (Renderer)", "claude"],
         "two long names in one table": ["chrome_crashpad_handler", "package-data-downloader-x", "claude"],
         "short names only": ["claude", "python3"]}
PROBE = """<script>
(() => { const g = NAMES.map((n, i) => ({program: n, count: 12, cpu_now: i ? null : 100, memory: 1023.4 * 2 ** 20, oldest_s: i, left_by_starter: 2}));
  const at = 1766243000, clock = {}; for (let i = 0; i < 9; i++) clock[at - i] = "12:58 PM";
  const full = v => ({at, value: v, answer: "value", state: "value"});
  const many = t => ({head: t, items: ["a row of text that wraps in its card"]});
  draw({at, clock, panels: {machine: {}, burning: {processes: full({total: 9, others: {}, mine: g})}}, page: {agents: [many("Agents")], fuel: [many("Fuel")]}});
  const m = document.getElementById("panels"), pad = document.createElement("section"); pad.textContent = "another card"; m.prepend(pad);
  const t = document.querySelector("table"), s = t && t.closest("section"), out = {case: CASE, rows: t ? t.rows.length : 0, width: innerWidth};
  if (t) { const b = s.getBoundingClientRect(), p = parseFloat(getComputedStyle(s).paddingRight) + 1;
    out.past = Math.max(...[...t.querySelectorAll("td,th")].map(c => c.getBoundingClientRect().right)) - (b.right - p);
    out.cards = getComputedStyle(m).gridTemplateColumns.split(" ").length; out.card = b.width;
    out.last = [...t.rows].slice(1).map(r => r.cells[4].textContent); }
  parent.postMessage(JSON.stringify(out), "*"); })();
</script>"""
FRAMES = """<!doctype html><meta charset="utf-8"><pre id="probe">[]</pre><script>
const got = []; addEventListener("message", e => { got.push(JSON.parse(e.data)); document.getElementById("probe").textContent = JSON.stringify(got); });
</script>"""


class Width(unittest.TestCase):
    def test_G9_10_a_long_program_name_breaks_in_its_cell(self):
        """The rule itself, held where no browser is: the name's cell, and no other, may break a word."""
        with open(PAGE, encoding="utf-8") as f:
            style = f.read().split("<style>", 1)[1].split("</style>", 1)[0]
        self.assertEqual(re.findall(r"^(.*?) \{[^}]*overflow-wrap: anywhere", style, re.M), [".k", ".v", "td:first-child"])  # a row's two halves, and a program's name

    def test_G9_10_no_column_of_the_table_of_programs_runs_past_its_card(self):
        browser = marks.browser("the page's own style and script, for the boxes they make")
        with open(PAGE, encoding="utf-8") as f:
            html = f.read()
        self.assertEqual(html.count("</body>"), 1)
        want = {f"{said}, {w} wide": (names, w) for said, names in NAMES.items() for w in WIDTHS}
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) if sys.version_info >= (3, 10) else tempfile.TemporaryDirectory() as top:
            frames = [FRAMES]
            for i, (case, (names, w)) in enumerate(want.items()):
                with open(os.path.join(top, f"p{i}.html"), "w", encoding="utf-8") as f:
                    f.write(html.replace("</body>", PROBE.replace("NAMES", json.dumps(names)).replace("CASE", json.dumps(case)) + "</body>"))
                frames.append(f'<iframe src="p{i}.html" width="{w}" height="1400" style="border:0"></iframe>')
            with open(os.path.join(top, "all.html"), "w", encoding="utf-8") as f:
                f.write("\n".join(frames))
            # The browser makes a socket in its temporary folder and does not start where that name passes the system's 107
            # bytes, as under a deep TMPDIR: it is given a short folder of this test's own, gone with it.
            with tempfile.TemporaryDirectory(prefix="w", dir="/tmp" if os.path.isdir("/tmp") else None) as short:
                r = subprocess.run([browser, "--headless", "--no-first-run", *STAYS_IN, "--user-data-dir=" + os.path.join(top, "u"), "--window-size=2600,1400",
                                    "--virtual-time-budget=4000", "--dump-dom", pathlib.Path(top, "all.html").as_uri()],
                                   stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60,
                                   env={**os.environ, "HOME": top, "TMPDIR": short})
        for _ in range(100):  # on Windows a file the ended browser still held a moment ago is refused: asked again, 10 s at most
            if not os.path.exists(top):
                break
            shutil.rmtree(top, ignore_errors=True)
            time.sleep(0.1)
        self.assertFalse(os.path.exists(top), "the browser's own folder is still there")
        said = r.stderr.decode("utf-8", "replace").strip().split("\n")[-1][:300]
        self.assertTrue(r.returncode == 0 and r.stdout, f"the browser did not draw (exit {r.returncode}); its last words: {said}")
        m = re.search(r'<pre id="probe">(.*?)</pre>', r.stdout.decode("utf-8", "replace"), re.S)
        got = {x["case"]: x for x in json.loads(m.group(1))} if m else {}
        self.assertEqual(set(got), set(want), "a frame gave no measure: not read, so not a pass")
        for case, (names, w) in want.items():
            with self.subTest(case):
                x = got[case]
                self.assertEqual((x["width"], x["rows"], x["last"]), (w, len(names) + 1, ["12:58 PM"] * len(names)))
                self.assertLessEqual(x["past"], 1, f"{x['past']:.0f} px past a card of {x['card']:.0f}, {x['cards']} cards in a row")


if __name__ == "__main__":
    import finish
    finish.main()
