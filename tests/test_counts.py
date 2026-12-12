"""G8.9 (D87): a count is drawn with its noun's number, on the band and the page: "1 process", "2 processes"; "1
other account", "2 other accounts" (the maintainer's ruling of 2026-12-04). Each count is planted once as 1 and once
as 2."""
import os
import re
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import machine_guard  # noqa: E402,F401  first, so no test here reaches this machine

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import dashboard as d  # noqa: E402

T0 = 1_800_000_000.0


def drawn(panels):
    snap = {"tool": d.NAME, "format": d.FORMAT, "at": T0, "panels": panels}
    return "\n".join("\n".join(d.draw(snap, size, 240, now=T0)) for size in ("compact", "full"))


def group(i):
    return {"program": f"prog{i}", "count": 1, "cpu_now": None, "cpu_since_start": 0.0, "memory": 0, "oldest_s": 1.0}


def procs(n, accounts, unread, more):
    by = {"svc": n + unread}
    return {"burning": {"processes": {"answer": d.VALUE, "at": T0, "value": {
        "total": n, "zombies": None, "mine": [group(i) for i in range(5 + more)], "mine_more": 0,
        "others": {"accounts": accounts, "by_program": by, "account_unread": unread}}}}}


class Counts(unittest.TestCase):
    def test_G8_9_the_band_says_one_process_and_two_processes_and_one_other_account(self):
        one, two = drawn(procs(1, 1, 1, 1)), drawn(procs(2, 2, 2, 2))
        self.assertIn("1 process ", one + " ")
        self.assertNotRegex(one, r"\b1 processes\b")
        self.assertIn("1 process of 1 other account", one)
        self.assertIn("1 process whose account could not be read", one)
        self.assertIn("+1 more program of yours on the page", one)
        self.assertIn("2 processes of 2 other accounts", two)
        self.assertIn("2 processes whose account could not be read", two)
        self.assertIn("+2 more programs of yours on the page", two)

    def test_G8_9_fans_turning_take_the_number_of_the_fans_counted(self):
        def fans(n):
            return drawn({"heat": {"fans": {"answer": d.VALUE, "value": [{"label": f"fan{i}", "rpm": 900}
                                                                         for i in range(n)]}}})
        self.assertIn("1 of 1 fan turning", fans(1))
        self.assertIn("2 of 2 fans turning", fans(2))

    def test_G8_9_no_drawn_count_stands_before_a_noun_that_cannot_agree_with_it(self):
        with open(d.__file__, encoding="utf-8") as f:
            src = f.read()
        start = src.index("def _row(panel, name):")
        views = src[start:src.index("\ndef views(snap, now):", start)]
        # a number put straight before a plural noun in an f-string is the form this row refuses: the noun must come
        # from counted(), which agrees with its number
        bad = re.findall(r"\{[^{}]*\}\s+(?:more\s+|other\s+)?(?:processes|programs|sessions|lines|fans|accounts)\b",
                         views)
        self.assertEqual(bad, [])
        with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "page", "index.html"),
                  encoding="utf-8") as f:
            page = f.read()
        self.assertNotRegex(page, r"\$\{[^}]*\}\s+other accounts")

    def test_G8_9_counted_gives_one_and_many(self):
        self.assertEqual([d.counted(n, "process", "processes") for n in (0, 1, 2)],
                         ["0 processes", "1 process", "2 processes"])
        self.assertEqual(d.counted(1, "other account"), "1 other account")
        self.assertEqual(d.counted(2, "more session"), "2 more sessions")


if __name__ == "__main__":
    import finish
    finish.main()
