"""G7.6: cost at API rates. The tool's own price table, written out per model and dated, times the transcripts' counts;
nothing is fetched; what the table has no rate for is said, never priced as if it were standard."""
import json
import os
import re
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import machine_guard  # noqa: E402,F401  first, so no test here reaches this machine
from test_usage import HOME, ME, T0, Planted, said_whole  # noqa: E402

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import dashboard as d  # noqa: E402

M = 1_000_000


def stamp(t):
    return time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime(t))


def reply(t, mid, model="claude-opus-5-5", inp=0, out=0, cr=0, w5=None, w1=None, cw=None, **extra):
    """A reply's line as Claude Code writes it (key names as read in a real transcript, 2026-11-28)."""
    u = {"input_tokens": inp, "output_tokens": out, "cache_read_input_tokens": cr,
         "cache_creation_input_tokens": cw if cw is not None else (w5 or 0) + (w1 or 0),
         "service_tier": "standard", "speed": "standard", "inference_geo": "global",
         "iterations": [{"input_tokens": 9 * M, "output_tokens": 9 * M}],
         "output_tokens_details": {"thinking_tokens": 9 * M},
         "server_tool_use": {"web_search_requests": 0, "web_fetch_requests": 0}}
    if w5 is not None or w1 is not None:
        u["cache_creation"] = {"ephemeral_5m_input_tokens": w5 or 0, "ephemeral_1h_input_tokens": w1 or 0}
    u.update(extra)
    return {"type": "assistant", "timestamp": stamp(t), "sessionId": "sid-1",
            "message": {"model": model, "id": mid, "role": "assistant", "usage": u, "content": []}}


with open(d.PRICES_PATH, encoding="utf-8") as _f:
    READ_ON = json.load(_f)["read_on"]


def day(t):
    return time.strftime("%Y-%m-%d", time.localtime(t))


class Table(unittest.TestCase):
    def test_G7_6_the_table_is_written_out_per_model_and_dated(self):
        t = d.read_prices()
        self.assertEqual(t.kind, d.VALUE, t.why)
        v = t.value
        self.assertRegex(v["read_on"], r"^\d{4}-\d\d-\d\d$")
        self.assertEqual(v["source"], "https://platform.claude.com/docs/en/about-claude/pricing.md")
        seen = set()
        for m in v["models"]:
            for k in ("input", "write_5m", "write_1h", "read", "output"):  # every rate as the page gives it
                self.assertIsInstance(m[k], (int, float), (m["name"], k))
            self.assertTrue(m["ids"], m["name"])
            for i in m["ids"]:
                self.assertRegex(i, r"^claude-[a-z0-9-]+$")
                self.assertNotIn(i, seen)
                seen.add(i)
        self.assertEqual(d.price_of(v, "claude-opus-5-5")["name"], "Claude Opus 5.5")
        self.assertIsNone(d.price_of(v, "claude-opus-5-5-20990101"))  # no match by prefix
        self.assertIsNone(d.price_of(v, "claude-opus-5"[:-1]))
        self.assertEqual(d.price_of(v, "claude-haiku-5-5")["over"]["prompt_tokens_over"], 100_000)

    def test_G7_6_a_table_that_does_not_read_is_could_not_be_read(self):
        bad = os.path.join(tempfile.mkdtemp(), "prices.json")
        for text in ("{not json", json.dumps({"format": 1, "read_on": "2026-11-29", "source": "x", "models": [
                {"name": "A", "ids": ["claude-a"], "input": 1, "write_5m": 1, "write_1h": 1, "read": 1}]}),  # no output
                     json.dumps({"format": 2, "read_on": "2026-11-29", "source": "x", "models": []}),
                     json.dumps({"format": 1, "read_on": "2026-11-29", "source": "x", "models": [
                         {"name": "A", "ids": ["claude-a"], "input": 1, "write_5m": 1, "write_1h": 1, "read": 1, "output": 1},
                         {"name": "B", "ids": ["claude-a"], "input": 1, "write_5m": 1, "write_1h": 1, "read": 1, "output": 1}]})):
            with open(bad, "w", encoding="utf-8") as f:
                f.write(text)
            a = d.read_prices(bad)
            self.assertEqual(a.kind, d.UNREADABLE, text)
            self.assertNotIn("not json", a.why)
        self.assertEqual(d.read_prices(os.path.join(tempfile.mkdtemp(), "none.json")).kind, d.UNREADABLE)


class Cost(Planted):
    def put(self, records, sid="sid-1"):
        self.transcript("-home-me-work", sid, records)

    def cost(self, now=T0 + 2 * 86400, prices=None):
        a = d.read_usage(self.root, ME, self.state, now, prices=prices)
        self.assertEqual(a.kind, d.VALUE, a.why)
        return a.value

    def test_G7_6_costs_from_planted_counts(self):
        self.put([
            # day 1, exact: 4 + 20 + 0.20 + 5 + 8 dollars
            reply(T0, "a", inp=M, out=M, cr=M, w5=M, w1=M),
            # day 2: a cache write that does not say how long it was kept: the lower write rate, "at least"
            reply(T0 + 86400, "b", cw=M),
            # a prompt over the table's threshold for its model: every token at the higher rates
            reply(T0 + 86400 + 1, "c", model="claude-haiku-5-5", inp=150_000, out=M),
            reply(T0 + 86400 + 2, "d", model="claude-haiku-5-5", inp=50_000),
            # a speed the page prices above standard: priced at standard, "at least"
            reply(T0 + 86400 + 3, "e", inp=M, speed="fast"),
            # a tier the table has no word for: not priced, "at least"
            reply(T0 + 86400 + 4, "f", inp=M, service_tier="priority"),
            # a model with no price: its tokens counted, its cost not
            reply(T0 + 86400 + 5, "g", model="claude-new-9", inp=M),
            reply(T0 + 86400 + 6, "h", inp=0, server_tool_use={"web_search_requests": 3, "web_fetch_requests": 5}),
        ])
        v = self.cost()
        c = v["cost"]
        self.assertEqual(c["answer"], d.VALUE, c["why"])
        days = c["value"]["days"]
        self.assertAlmostEqual(days[day(T0)]["usd"], 37.20, places=6)
        self.assertEqual((days[day(T0)]["at_least"], days[day(T0)]["why"]), (True, ["not saved"]))  # D146
        self.assertAlmostEqual(days[day(T0 + 86400)]["usd"], 5 + 0.075 + 2.5 + 0.005 + 4, places=6)
        self.assertTrue(days[day(T0 + 86400)]["at_least"])
        self.assertEqual(sorted(days[day(T0 + 86400)]["why"]), ["dearer", "no price", "no word", "not saved", "unsplit"])
        self.assertAlmostEqual(c["value"]["all"]["usd"], 37.20 + 11.58, places=6)
        self.assertTrue(c["value"]["all"]["at_least"])
        self.assertEqual(c["value"]["no_price"], ["claude-new-9"])
        self.assertEqual(c["value"]["web_searches"], 3)
        self.assertEqual(c["value"]["read_on"], READ_ON)
        self.assertEqual(c["value"]["since"], day(T0))
        # the tokens are counted as before, whatever the price: only the four top-level counts, never iterations
        self.assertEqual(v["days"][day(T0)]["claude-opus-5-5"],
                         {"input": M, "output": M, "cache_write": 2 * M, "cache_read": M})
        self.assertEqual(v["days"][day(T0 + 86400)]["claude-new-9"]["input"], M)

    def test_G7_6_an_id_the_table_lacks_is_never_matched_by_its_beginning(self):
        self.put([reply(T0, "a", model="claude-opus-5-5-20990101", inp=M), reply(T0 + 1, "b", model="claude-opus-5-5[1m]", inp=M),
                  reply(T0 + 2, "c", inp=M)])
        v = self.cost()
        c = v["cost"]["value"]
        self.assertEqual(c["no_price"], ["claude-opus-5-5-20990101", "claude-opus-5-5[1m]"])
        self.assertAlmostEqual(c["days"][day(T0)]["usd"], 4.0, places=6)  # only the bare id is priced
        self.assertTrue(c["days"][day(T0)]["at_least"])
        self.assertEqual(v["days"][day(T0)]["claude-opus-5-5[1m]"]["input"], M)  # its tokens are shown

    def test_G7_6_a_reply_carrying_none_of_the_three_words_is_priced_as_standard(self):
        r = reply(T0, "a", inp=M)
        for k in ("speed", "service_tier", "inference_geo"):
            del r["message"]["usage"][k]
        self.put([r])
        c = self.cost()["cost"]["value"]
        self.assertAlmostEqual(c["days"][day(T0)]["usd"], 4.0, places=6)
        self.assertEqual((c["days"][day(T0)]["at_least"], c["days"][day(T0)]["why"]), (True, ["not saved"]))

    def test_G7_6_a_model_whose_counted_tokens_are_all_zero_says_nothing(self):
        self.put([reply(T0, "a", model="claude-new-9"), reply(T0 + 1, "b", inp=M)])
        c = self.cost()["cost"]["value"]
        self.assertEqual(c["no_price"], [])
        self.assertEqual(c["all"]["why"], ["not saved"])

    def test_G7_6_a_table_that_does_not_read_leaves_the_tokens_and_says_the_cost_could_not_be_read(self):
        self.put([reply(T0, "a", inp=M)])
        bad = os.path.join(tempfile.mkdtemp(), "prices.json")
        with open(bad, "w", encoding="utf-8") as f:
            f.write("{not json")
        v = self.cost(prices=bad)
        self.assertEqual(v["cost"]["answer"], d.UNREADABLE)
        self.assertEqual(v["days"][day(T0)]["claude-opus-5-5"]["input"], M)

    def test_G7_6_a_table_that_does_not_read_never_throws_the_index_away(self):
        """An error is not an absence: while the table does not read, the index stands, new replies go in the bins by
        the thresholds it was made under, and only the cost says could not be read. Over several looks, each smaller
        than the history, with the bad table once while history waits and once after it is caught up."""
        d.USAGE_BYTES_PER_RUN, kept = 4000, d.USAGE_BYTES_PER_RUN
        self.addCleanup(setattr, d, "USAGE_BYTES_PER_RUN", kept)
        bad = os.path.join(tempfile.mkdtemp(), "prices.json")
        with open(bad, "w", encoding="utf-8") as f:
            f.write("{not json")
        # prompts over Haiku 5.5's threshold: under no thresholds they would be priced at the lower rates
        for i in range(12):
            self.transcript("-home-me-work", f"sid-{i}", [reply(T0 + i, f"r{i}-{k}", model="claude-haiku-5-5", inp=150_000)
                                                         for k in range(4)])
        now, behind, looks = T0 + 86400, [], []
        for table in (None, bad) + (None,) * 40:
            a = d.read_usage(self.root, ME, self.state, now, prices=table)
            self.assertEqual(a.kind, d.VALUE, a.why)
            behind.append(a.value["behind_bytes"])
            looks.append(a.value)
            now += 60
            if not a.value["behind_bytes"] and table is None and len(looks) > 2:
                break
        self.assertGreater(behind[0], 0)  # the history is bigger than a look
        self.assertEqual(looks[1]["cost"]["answer"], d.UNREADABLE)
        self.assertTrue(all(a > b for a, b in zip(behind, behind[1:])), "the history was counted anew: " + str(behind))
        self.assertAlmostEqual(looks[-1]["cost"]["value"]["all"]["usd"], 48 * 0.075, places=6)
        # caught up: new replies under a table that does not read, then the good table again
        self.transcript("-home-me-work", "sid-0", [reply(T0 + 50, "late", model="claude-haiku-5-5", inp=150_000)],
                        append=True)
        a = d.read_usage(self.root, ME, self.state, now, prices=bad).value
        self.assertEqual((a["cost"]["answer"], a["behind_bytes"]), (d.UNREADABLE, 0))
        self.assertEqual(a["all"]["claude-haiku-5-5"]["input"], 49 * 150_000)
        a = d.read_usage(self.root, ME, self.state, now + 60, prices=None).value
        self.assertEqual(a["behind_bytes"], 0)
        self.assertAlmostEqual(a["cost"]["value"]["all"]["usd"], 49 * 0.075, places=6)
        self.assertEqual(a["all"]["claude-haiku-5-5"]["input"], 49 * 150_000)

    def test_G7_6_an_index_of_an_older_format_is_counted_anew_never_mixed(self):
        self.put([reply(T0, "a", inp=M, w5=M)])
        index = os.path.join(self.state, d.USAGE_INDEX)
        rel = "-home-me-work/sid-1.jsonl"
        full = os.path.join(self.root, HOME.lstrip("/"), ".claude", "projects", rel)
        st = os.stat(full)
        with open(full, "rb") as f:
            head = f.read(4096)
        import hashlib
        old = {"files": {rel: {"n": 1, "ino": st.st_ino, "offset": st.st_size, "session": None,
                               "head": [len(head), hashlib.sha256(head).hexdigest()[:16]],
                               "days": {day(T0): {"claude-opus-5-5": {"input": 7, "output": 0, "cache_write": 0,
                                                                     "cache_read": 0}}}}},
               "not_read_lines": 0}  # the index before G7.6: no format, no write kinds
        with open(index, "w", encoding="utf-8") as f:
            json.dump(old, f)
        v = self.cost()
        self.assertEqual(v["days"][day(T0)]["claude-opus-5-5"]["input"], M)
        self.assertAlmostEqual(v["cost"]["value"]["all"]["usd"], 4 + 5, places=6)
        with open(index, encoding="utf-8") as f:
            self.assertEqual(json.load(f)["format"], d.USAGE_INDEX_FORMAT)


class TwoIndexes(Planted):
    """G2.12: two versions in turns over one history: each keeps its index under its own number, so neither counts
    the history anew after its first catch-up."""

    def look(self, number, now):
        names = {"USAGE_INDEX_FORMAT": number, "USAGE_INDEX": f"usage-{number}.json", "USAGE_IDS": f"usage-ids-{number}",
                 "USAGE_ANSWER": f"usage-answer-{number}.json"}
        kept = {k: getattr(d, k) for k in names}
        for k, v in names.items():
            setattr(d, k, v)
        try:
            a = d.read_usage(self.root, ME, self.state, now)
        finally:
            for k, v in kept.items():
                setattr(d, k, v)
        self.assertEqual(a.kind, d.VALUE, a.why)
        return a.value

    def test_G2_12_two_versions_in_turns_never_count_the_history_anew_after_their_first_catch_up(self):
        d.USAGE_BYTES_PER_RUN, kept = 4000, d.USAGE_BYTES_PER_RUN
        self.addCleanup(setattr, d, "USAGE_BYTES_PER_RUN", kept)
        for i in range(10):
            self.transcript("-home-me-work", f"sid-{i}", [reply(T0 + i, f"r{i}-{k}", inp=M) for k in range(4)])
        now, caught = T0 + 86400, {}
        for turn in range(60):  # in turns, a look each, until both have caught up
            number = (2, 3)[turn % 2]
            v = self.look(number, now)
            now += 60
            if number in caught:
                self.assertEqual(v["behind_bytes"], 0, (number, turn))  # caught up once: never behind again
            elif not v["behind_bytes"]:
                caught[number] = turn
            if len(caught) == 2 and turn > caught[2] + 4 and turn > caught[3] + 4:
                break
        self.assertEqual(sorted(caught), [2, 3])
        for turn in range(6):  # new replies, the two still in turns: each counts only what was added
            self.transcript("-home-me-work", "sid-0", [reply(T0 + 100 + turn, f"late-{turn}", inp=M)], append=True)
            for number in (2, 3):
                v = self.look(number, now)
                now += 60
                self.assertEqual((v["behind_bytes"], v["all"]["claude-opus-5-5"]["input"]), (0, (41 + turn) * M), number)
        names = sorted(os.listdir(self.state))
        for n in ("usage-2.json", "usage-3.json", "usage-ids-2", "usage-ids-3", "usage-answer-2.json", "usage-answer-3.json"):
            self.assertIn(n, names)

class Words(Planted):
    def snap(self, fuel, account=None):
        a = {"answer": d.VALUE, "at": T0, "why": "", "value": {"sessions": [], "down": [], "counts": {"running": 0},
                                                              "answered_by": d.BY_OWN, "census_at": None, "census_why": ""}}
        fuel_panel = {"claude_code": fuel}
        if account is not None:
            fuel_panel["account"] = account
        return {"tool": d.NAME, "format": d.FORMAT, "at": T0 + 86400 + 60,
                "panels": {"agents": {"claude_code": a}, "fuel": fuel_panel}}

    def fuel(self, records):
        self.transcript("-home-me-work", "sid-1", records)
        return d.read_usage(self.root, ME, self.state, T0 + 86400 + 60).as_dict()

    def text(self, size, records, account=None):
        return "\n".join(d.draw(self.snap(self.fuel(records), account), size, 220, T0 + 86400 + 62))

    def test_G7_6_every_figure_is_said_at_api_rates_with_the_tables_date(self):
        recs = [reply(T0, "a", inp=M, out=M), reply(T0 + 86400, "b", inp=M)]
        compact = self.text("compact", recs)
        line = [x for x in compact.split("\n") if x.startswith("Cost")][0]
        self.assertIn(f"at API rates (list prices of {READ_ON}", line)
        self.assertIn("today at least $4.00", line)
        self.assertIn(f"since {day(T0)}, the oldest record this dashboard has read: at least $28.00", line)
        self.assertIn("at least $14.00 a day, at least $426 a month on average", line)
        for n in re.findall(r"\$[0-9][0-9,.]*", compact):
            self.assertIn(f"at API rates (list prices of {READ_ON}", line, n)  # every figure on the line that says it
        self.assertNotIn("owe", compact.lower())
        self.assertNotIn("$", self.text("line", recs))  # the band says no cost

    def test_G7_6_at_least_and_what_has_no_price_are_said(self):
        recs = [reply(T0 + 86400, "a", cw=M), reply(T0 + 86400 + 1, "b", model="claude-new-9", inp=M),
                reply(T0 + 86400 + 2, "c", inp=M, speed="fast"), reply(T0 + 86400 + 3, "d", inp=M, service_tier="priority")]
        compact = self.text("compact", recs)
        self.assertIn("today at least $9.00", compact)
        full = self.text("full", recs)
        self.assertIn(f"no price known for claude-new-9 yet: not in the price list of {READ_ON}", full)
        for text in (compact, full):
            self.assertIn("no price known for claude-new-9 yet: its 1.0 M tokens of today are in no amount here", text)
        self.assertIn("at least: some cache writes do not say how long they were kept, so they are priced at the "
                      "5-minute rate", full)
        self.assertIn("at least: some replies ran at a speed or a place the page prices above the standard rate; "
                      "they are priced at the standard rate", full)
        self.assertIn("at least: some replies carry a word the table has no price for; they are not priced", full)

    def test_G7_6_a_model_with_no_price_is_never_zero_dollars(self):
        """Seen on 2026-12-24: every reply of the day was of a model a month newer than the price list, and the panel
        said "today at least $0.00" beside a day's worth of tokens."""
        for size in ("compact", "full"):
            text = self.text(size, [reply(T0 + 86400, "a", model="claude-new-9", inp=M, out=M)])
            self.assertIn("no price known for claude-new-9 yet: its 2.0 M tokens of today are in no amount here", text)
            self.assertNotIn("$", text)
            self.setUp()

    def test_G7_6_a_price_list_from_long_ago_says_how_old_it_is(self):
        fuel = self.fuel([reply(T0 + 86400, "a", inp=M)])
        read = time.mktime(time.strptime(READ_ON, "%Y-%m-%d"))
        for days, said in ((10, False), (d.PRICES_OLD_DAYS + 20, True)):
            now = read + days * 86400 + 3600 * 12
            text = "\n".join(d.draw(dict(self.snap(fuel), at=now), "compact", 220, now))
            self.assertEqual(f"(list prices of {READ_ON}, {days} days old: newer prices are not in it)" in text, said, text)

    UNSAVED = ("not in these tokens or in the cost: requests an interactive Claude Code session makes and does not save "
               "in its record, so every cost here says at least")

    def test_G7_6_every_cost_figure_says_at_least_and_the_full_size_says_once_why(self):
        """D146: Claude Code's own /usage counts requests that are in no saved record."""
        recs = [reply(T0, "a", inp=M, out=M), reply(T0 + 86400, "b", inp=M)]  # every part has its price
        for size in ("compact", "full"):
            text = self.text(size, recs)
            figures = re.findall(r"(at least )?(\$[0-9][0-9,.]*)", text)
            self.assertEqual(len(figures), 4, (size, figures))  # today, since, a day, a month
            self.assertEqual([f for said, f in figures if not said], [], size)
            self.assertEqual(text.count(self.UNSAVED), 1 if size == "full" else 0, size)
            self.setUp()

    def test_G7_6_the_reason_stays_beside_the_tokens_when_the_cost_could_not_be_read(self):
        bad = os.path.join(tempfile.mkdtemp(), "prices.json")
        with open(bad, "w", encoding="utf-8") as f:
            f.write("{not json")
        self.transcript("-home-me-work", "sid-1", [reply(T0 + 86400, "a", inp=M)])
        fuel = d.read_usage(self.root, ME, self.state, T0 + 86400 + 60, prices=bad).as_dict()
        full = "\n".join(d.draw(self.snap(fuel), "full", 220, T0 + 86400 + 62))
        self.assertIn("cost at API rates could not be read", full)
        self.assertEqual(full.count(self.UNSAVED), 1)

    def at(self, width, records, account=None):
        return "\n".join(d.draw(self.snap(self.fuel(records), account), "full", width, T0 + 86400 + 62))

    PRICED = [reply(T0, "a", inp=M, out=M), reply(T0 + 86400, "b", inp=M)]
    REASONS = [reply(T0 + 86400, "a", cw=M), reply(T0 + 86400 + 1, "b", model="claude-new-9", inp=M),
               reply(T0 + 86400 + 2, "c", inp=M, speed="fast"),
               reply(T0 + 86400 + 3, "d", inp=M, service_tier="priority")]

    def test_G7_6_at_80_and_160_columns_the_full_size_says_why_every_cost_is_at_least_whole_under_fuel(self):
        """D146, found 2026-12-18 in a release-walk dress: at 160 columns or fewer the why went to the page."""
        for width in (80, 160):
            said_whole(self, self.at(width, self.PRICED), self.UNSAVED, "Fuel", width)
            self.setUp()

    def test_G7_6_a_word_wider_than_the_room_goes_on_and_nothing_of_it_is_lost(self):
        word = "x" * 75
        dr = d._Drawing(80, True)
        dr.add("", [d.Sentence(f"a {word} b")])
        lines = dr.lines({"at": T0}, T0, d.INTERVAL)
        self.assertEqual("".join("".join(lines).split()), f"a{word}b")
        self.assertTrue(all(len(ln) <= 80 for ln in lines), lines)
        dr = d._Drawing(160, True)
        dr.add("", [d.Sentence(f"a {word} b")])
        self.assertEqual(dr.lines({"at": T0}, T0, d.INTERVAL), [f"          a {word} b"])

    def test_G7_6_at_80_and_160_columns_the_full_size_says_the_figures_are_not_a_bill_whole_under_cost(self):
        for width in (80, 160):
            said_whole(self, self.at(width, self.PRICED), d.COST_NOT_A_BILL, "Cost", width)
            self.setUp()

    def reason_whole(self, key):
        for width in (80, 160):
            said_whole(self, self.at(width, self.REASONS), "at least: " + d.COST_WHY[key], "Cost", width)
            self.setUp()

    def test_G7_6_at_80_and_160_columns_the_cache_writes_reason_of_at_least_is_said_whole_under_cost(self):
        self.reason_whole("unsplit")

    def test_G7_6_at_80_and_160_columns_the_dearer_reason_of_at_least_is_said_whole_under_cost(self):
        self.reason_whole("dearer")

    def test_G7_6_at_80_and_160_columns_the_unpriced_word_reason_of_at_least_is_said_whole_under_cost(self):
        self.reason_whole("no word")

    def test_G7_6_at_80_and_160_columns_the_unpriced_model_reason_of_at_least_is_said_whole_under_cost(self):
        self.reason_whole("no price")

    def test_G7_6_at_80_and_160_columns_the_older_records_sentence_is_said_whole_under_cost(self):
        first = T0 - 200 * 86400
        account = {"answer": d.VALUE, "at": T0, "why": "", "value": {
            "plan": {"answer": d.VALUE, "value": "Max", "why": "", "at": T0},
            "first_start": {"answer": d.VALUE, "value": first, "why": "", "at": T0}}}
        sentence = (f"Claude Code was first started here on {day(first)}; this dashboard found no record older than "
                    f"{day(T0)} on this machine")
        for width in (80, 160):
            said_whole(self, self.at(width, [reply(T0, "a", inp=M)], account), sentence, "Cost", width)
            self.setUp()

    def test_G7_6_web_searches_are_said_only_when_there_were_some(self):
        none = self.text("full", [reply(T0 + 86400, "a", inp=M)])
        self.assertNotIn("web search", none)
        self.setUp()
        some = self.text("full", [reply(T0 + 86400, "a", inp=M, server_tool_use={"web_search_requests": 2})])
        self.assertIn("2 web searches, charged apart", some)

    def test_G7_6_the_plan_and_the_first_start_are_plain_facts_and_older_records_are_said_as_read(self):
        first = T0 - 200 * 86400
        account = {"answer": d.VALUE, "at": T0, "why": "", "value": {
            "plan": {"answer": d.VALUE, "value": "Max", "why": "", "at": T0},
            "first_start": {"answer": d.VALUE, "value": first, "why": "", "at": T0}}}
        full = self.text("full", [reply(T0, "a", inp=M)], account)
        self.assertIn(f"plan Max · first start {day(first)}", full)
        self.assertIn(f"Claude Code was first started here on {day(first)}; this dashboard found no record older "
                      f"than {day(T0)} on this machine", full)
        self.assertNotIn("no longer", full)
        self.assertNotIn("%", [x for x in full.split("\n") if "plan Max" in x][0])  # no plan arithmetic

    def test_G7_6_a_plan_or_a_first_start_that_was_not_read_is_said_and_one_not_there_is_not(self):
        no, lost = ({"answer": k, "value": None, "why": "x", "at": T0} for k in (d.NOT_PRESENT, d.UNREADABLE))
        plan, first = {"answer": d.VALUE, "value": "Max", "why": "", "at": T0}, {"answer": d.VALUE, "value": T0, "why": "", "at": T0}
        both = lambda p, f: {"answer": d.VALUE, "at": T0, "why": "", "value": {"plan": p, "first_start": f}}  # noqa: E731
        for account, said in ((lost, "plan and first start could not be read"), (both(lost, first), f"plan could not be read · first start {day(T0)}"),
                              (both(plan, lost), "plan Max · first start could not be read"), (both(no, no), None), (no, None)):
            full = self.text("full", [reply(T0, "a", inp=M)], account)
            if said:
                self.assertIn(said, full)
            else:
                self.assertNotRegex(full, r"\bplan (could|and)|first start")
            self.setUp()

    def test_G7_6_while_history_waits_every_figure_says_still_counting_and_no_average_or_older_sentence(self):
        d.USAGE_BYTES_PER_RUN, kept = 4000, d.USAGE_BYTES_PER_RUN
        self.addCleanup(setattr, d, "USAGE_BYTES_PER_RUN", kept)
        first = T0 - 200 * 86400
        account = {"answer": d.VALUE, "at": T0, "why": "", "value": {
            "plan": {"answer": d.VALUE, "value": "Max", "why": "", "at": T0},
            "first_start": {"answer": d.VALUE, "value": first, "why": "", "at": T0}}}
        for i in range(12):
            self.transcript("-home-me-work", f"sid-{i}", [reply(T0 + 86400 + i, f"r{i}-{k}", inp=M) for k in range(4)])
        now = T0 + 86400 + 60
        fuel = d.read_usage(self.root, ME, self.state, now).as_dict()
        self.assertGreater(fuel["value"]["behind_bytes"], 0)
        self.assertRegex("\n".join(d.draw(self.snap(dict(fuel, value=dict(fuel["value"], today_waits=0)), account), "compact",
                                          400, now + 2)), r"today at least \$[0-9.,]+ · ")  # today is whole: its figure stands
        fuel["value"]["today_waits"] = 1
        for size in ("compact", "full"):
            text = "\n".join(d.draw(self.snap(fuel, account), size, 400, now + 2))
            line = [x for x in text.split("\n") if x.startswith("Cost")][0]
            self.assertRegex(line, r"today at least \$[0-9.,]+ \(still counting\)")
            self.assertIn("older days are still being read; their sum comes when it is whole", line)
            self.assertNotIn("the oldest record this dashboard has read", line)  # a sum half read says nothing true
            self.assertNotIn("on average", text)
            self.assertNotIn("this dashboard found no record older", text)
        while fuel["value"]["behind_bytes"]:
            now += 1
            fuel = d.read_usage(self.root, ME, self.state, now).as_dict()
        text = "\n".join(d.draw(self.snap(fuel, account), "full", 400, now + 2))
        self.assertNotIn("still being read", text)
        self.assertIn("the oldest record this dashboard has read: at least $", text)
        self.assertNotIn("still counting", text)
        self.assertIn("a month on average", text)
        self.assertIn(f"Claude Code was first started here on {day(first)}; this dashboard found no record older "
                      f"than {day(T0 + 86400)} on this machine", text)

    def test_G7_6_the_full_size_says_once_that_the_figures_are_not_a_bill(self):
        recs = [reply(T0 + 86400, "a", inp=M)]
        full = self.text("full", recs)
        sentence = ("These figures are list prices times the tokens counted on this machine. They are not a bill; "
                    "a subscription plan is billed differently.")
        self.assertEqual(full.count(sentence), 1)
        self.setUp()
        self.assertNotIn("not a bill", self.text("compact", recs))
        for word in ("owe", "you pay", "charged to you"):
            self.assertNotIn(word, full.lower())

    def test_G7_6_a_cost_that_could_not_be_read_is_said_and_the_tokens_stay(self):
        bad = os.path.join(tempfile.mkdtemp(), "prices.json")
        with open(bad, "w", encoding="utf-8") as f:
            f.write("{not json")
        self.transcript("-home-me-work", "sid-1", [reply(T0 + 86400, "a", inp=M)])
        fuel = d.read_usage(self.root, ME, self.state, T0 + 86400 + 60, prices=bad).as_dict()
        compact = "\n".join(d.draw(self.snap(fuel), "compact", 220, T0 + 86400 + 62))
        self.assertIn("cost at API rates could not be read (the price table does not read)", compact)
        self.assertIn("today 1.0 M tokens in", compact)


if __name__ == "__main__":
    import finish
    finish.main()
