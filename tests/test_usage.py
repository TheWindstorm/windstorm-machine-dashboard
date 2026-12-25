"""G7.2, G7.4: the transcripts' numbers. From each transcript under the person's Claude Code folder the collector
takes the usage numbers, the model's id and the time, and nothing else; no message text enters the index, the
snapshot or a view. It reads only what was added since its last run, a bounded amount per run."""
import contextlib
import json
import os
import re
import sys
import tempfile
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import machine_guard  # noqa: E402,F401  first, so no test here reaches this machine
import marks  # noqa: E402  G14.12: a test that cannot run on Windows says so

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import dashboard as d  # noqa: E402

ME = 4242
HOME = "/home/me"
# G15.1: a planted Linux machine is read its own way on any system, Windows too: the platform named and its user
# number planted (the maintainer's ruling of 2026-12-04). It proves the Linux reading, never Windows'.
PLANTED = {"platform": "linux", "uid": ME}
MARK = "PLANTED-TEXT-91c2"
T0 = 1_800_000_000.0


def stamp(t):
    return time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime(t))


def assistant(t, model="claude-opus-5-5", inp=10, out=20, cw=300, cr=4000, sid="sid-1", mid=None):
    return {"type": "assistant", "timestamp": stamp(t), "sessionId": sid, "cwd": f"/home/me/{MARK}",
            "message": {"model": model, "role": "assistant", "id": mid or f"msg_{MARK}_{t}_{out}_{sid}",
                        "content": [{"type": "text", "text": MARK}],
                        "usage": {"input_tokens": inp, "output_tokens": out, "cache_creation_input_tokens": cw,
                                  "cache_read_input_tokens": cr, "service_tier": MARK}}}


def user(t, sid="sid-1"):
    return {"type": "user", "timestamp": stamp(t), "sessionId": sid, "message": {"role": "user", "content": MARK}}



def said_whole(test, text, sentence, label, width):
    """G8.3 (row D146's cure): a fixed sentence of the full size stands whole, its words in order over lines of their
    own under the label column, in its section's label; no line is wider than the width, and no line of its own says
    "+N more on the page" for it."""
    lines = text.split("\n")
    for ln in lines:
        test.assertLessEqual(d.cells(ln), width, (width, ln))
        test.assertIsNone(re.fullmatch(r" *\+[0-9]+ more on the page", ln), (width, sentence))
    words, pad = sentence.split(" "), " " * 10
    for i in range(len(lines)):
        got, j = [], i
        while (j < len(lines) and len(got) < len(words) and lines[j].startswith(pad)
               and lines[j][10:11] not in ("", " ")):
            got += lines[j][10:].split(" ")
            j += 1
        if got == words:
            heads = [x for x in lines[:i] if x[:1] not in ("", " ")]
            test.assertTrue(heads and heads[-1].startswith(label), (width, label, heads[-1:]))
            return
    test.fail(f"not whole at {width} columns under {label}: {sentence!r}")

class Planted(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.state = os.path.join(tempfile.mkdtemp(), "state")
        os.makedirs(self.state, mode=0o700)
        os.makedirs(os.path.join(self.root, "etc"))
        with open(os.path.join(self.root, "etc/passwd"), "w", encoding="utf-8") as f:
            f.write(f"me:x:{ME}:{ME}::{HOME}:/bin/bash\n")

    def transcript(self, project, sid, records, append=False, raw_tail=""):
        folder = os.path.join(self.root, HOME.lstrip("/"), ".claude", "projects", project)
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, f"{sid}.jsonl")
        with open(path, "a" if append else "w", encoding="utf-8") as f:
            for r in records:
                f.write(json.dumps(r) + "\n")
            f.write(raw_tail)
        return path

    def read(self, now=T0 + 60):
        return d.read_usage(self.root, ME, self.state, now)


class Usage(Planted):
    def test_G7_2_a_planted_transcripts_marked_text_is_not_in_the_index(self):
        self.transcript("-home-me-work", "sid-1", [user(T0), assistant(T0 + 1), user(T0 + 2), assistant(T0 + 3)])
        a = self.read()
        self.assertEqual(a.kind, d.VALUE, a.why)
        names = [os.path.join(w, n) for w, _, ns in os.walk(self.state) for n in ns]
        self.assertGreaterEqual(len(names), 3)  # the answer, the index, one folder's reply ids
        for n in names:
            with open(n, encoding="utf-8") as f:
                self.assertNotIn(MARK, f.read(), n)
        self.assertNotIn(MARK, json.dumps(a.as_dict()))

    def test_G7_4_the_numbers_of_each_session_and_of_each_day(self):
        self.transcript("-home-me-work", "sid-1", [assistant(T0, inp=1, out=2, cw=3, cr=4),
                                                   assistant(T0 + 10, inp=5, out=6, cw=7, cr=8000)])
        self.transcript("-home-me-other", "sid-2", [assistant(T0 + 5, model="claude-sonnet-5-5", inp=100, out=1,
                                                              cw=0, cr=0, sid="sid-2")])
        v = self.read().value
        s1 = v["sessions"]["sid-1"]
        self.assertEqual((s1["model"], s1["context_tokens"], s1["at"]), ("claude-opus-5-5", 5 + 7 + 8000, T0 + 10))
        day = time.strftime("%Y-%m-%d", time.localtime(T0))
        self.assertEqual(v["days"][day]["claude-opus-5-5"], {"input": 6, "output": 8, "cache_write": 10,
                                                              "cache_read": 8004})
        self.assertEqual(v["days"][day]["claude-sonnet-5-5"]["input"], 100)
        self.assertEqual(v["first_at"], T0)
        self.assertEqual(v["behind_bytes"], 0)

    def test_G7_4_only_what_was_added_is_read_and_a_half_written_line_waits(self):
        path = self.transcript("-p", "sid-1", [assistant(T0, out=1)], raw_tail='{"type": "assistant", "timest')
        v = self.read().value
        day = time.strftime("%Y-%m-%d", time.localtime(T0))
        self.assertEqual(v["days"][day]["claude-opus-5-5"]["output"], 1)
        with open(path, "a", encoding="utf-8") as f:  # the line is finished, and one more is added
            f.write(json.dumps(assistant(T0 + 1, out=10))[len('{"type": "assistant", "timest'):] + "\n")
            f.write(json.dumps(assistant(T0 + 2, out=100)) + "\n")
        v = self.read(now=T0 + 120).value
        self.assertEqual(v["days"][day]["claude-opus-5-5"]["output"], 111)  # nothing counted twice
        v = self.read(now=T0 + 180).value
        self.assertEqual(v["days"][day]["claude-opus-5-5"]["output"], 111)

    def test_G7_4_a_run_reads_a_bounded_amount_and_says_how_far_behind_it_is(self):
        recs = [assistant(T0 + i, out=1) for i in range(400)]
        self.transcript("-p", "sid-1", recs)
        d.USAGE_BYTES_PER_RUN, kept = 20_000, d.USAGE_BYTES_PER_RUN
        self.addCleanup(setattr, d, "USAGE_BYTES_PER_RUN", kept)
        v = self.read().value
        self.assertGreater(v["behind_bytes"], 0)
        day = time.strftime("%Y-%m-%d", time.localtime(T0))
        first = v["days"][day]["claude-opus-5-5"]["output"]
        self.assertLess(first, 400)
        for i in range(40):
            v = self.read(now=T0 + 120 + 60 * i).value
            if not v["behind_bytes"]:
                break
        self.assertEqual(v["days"][day]["claude-opus-5-5"]["output"], 400)

    def test_G7_4_a_rewritten_transcript_is_read_again_from_its_start(self):
        path = self.transcript("-p", "sid-1", [assistant(T0 + i, out=5) for i in range(3)])
        self.read()
        self.transcript("-p", "sid-1", [assistant(T0, out=7)])  # shorter than what was read: rewritten
        v = self.read(now=T0 + 120).value
        day = time.strftime("%Y-%m-%d", time.localtime(T0))
        self.assertEqual(v["days"][day]["claude-opus-5-5"]["output"], 7)
        self.assertTrue(os.path.exists(path))

    def test_G7_4_a_message_written_as_several_lines_is_counted_once(self):
        """Claude Code writes one line per part of a message (its thinking, its text, a tool call), each with the
        message's id and the same usage: counted once by that id, kept only as a hash."""
        parts = [assistant(T0, out=50, mid=f"msg_{MARK}_a") for _ in range(3)] + [assistant(T0 + 1, out=5, mid="msg_b")]
        self.transcript("-p", "sid-1", parts)
        v = self.read().value
        day = time.strftime("%Y-%m-%d", time.localtime(T0))
        self.assertEqual(v["days"][day]["claude-opus-5-5"]["output"], 55)
        self.transcript("-p", "sid-1", [assistant(T0, out=50, mid=f"msg_{MARK}_a")], append=True)  # a later run
        v = self.read(now=T0 + 120).value
        self.assertEqual(v["days"][day]["claude-opus-5-5"]["output"], 55)

    def test_G7_4_a_subagents_numbers_count_in_the_day_but_not_in_the_sessions_context(self):
        self.transcript("-p", "sid-1", [assistant(T0, cr=100)])
        self.transcript("-p/sid-1/subagents", "agent-1", [assistant(T0 + 5, out=7, cr=900000)])
        self.transcript("-p", "sid-1b", [dict(assistant(T0 + 6, out=3, cr=800000, sid="sid-1"), isSidechain=True)])
        v = self.read().value
        day = time.strftime("%Y-%m-%d", time.localtime(T0))
        self.assertEqual(v["days"][day]["claude-opus-5-5"]["output"], 20 + 7 + 3)
        self.assertEqual(v["sessions"]["sid-1"]["context_tokens"], 10 + 300 + 100)
        self.assertEqual(sorted(v["sessions"]), ["sid-1"])

    def test_G7_4_a_line_longer_than_a_runs_reading_is_read_whole_and_one_past_the_cap_is_counted_unread(self):
        big = assistant(T0, out=9)
        big["message"]["content"][0]["text"] = "x" * 50_000
        self.transcript("-p", "sid-1", [big, assistant(T0 + 1, out=1)])
        d.USAGE_BYTES_PER_RUN, kept = 1000, d.USAGE_BYTES_PER_RUN
        self.addCleanup(setattr, d, "USAGE_BYTES_PER_RUN", kept)
        day = time.strftime("%Y-%m-%d", time.localtime(T0))
        for i in range(5):
            v = self.read(now=T0 + 60 + 60 * i).value
        self.assertEqual((v["days"][day]["claude-opus-5-5"]["output"], v["not_read_lines"], v["behind_bytes"]), (10, 0, 0))
        d.USAGE_LINE_CAP, cap = 20_000, d.USAGE_LINE_CAP
        self.addCleanup(setattr, d, "USAGE_LINE_CAP", cap)
        self.transcript("-p", "sid-2", [big, assistant(T0 + 2, out=100, sid="sid-2")])
        for i in range(80):  # the rest of the long line is passed over a run's reading at a time
            v = self.read(now=T0 + 600 + 60 * i).value
            if not v["behind_bytes"] and i:
                break
        self.assertEqual((v["days"][day]["claude-opus-5-5"]["output"], v["not_read_lines"], v["behind_bytes"]), (110, 1, 0))

    def test_G7_4_the_transcripts_are_looked_at_most_every_30_seconds(self):
        path = self.transcript("-p", "sid-1", [assistant(T0, out=1)])
        self.read(now=T0 + 60)
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(assistant(T0 + 61, out=10)) + "\n")
        del OPENED[:]
        WATCH[0] = True
        try:
            a = self.read(now=T0 + 60 + d.USAGE_EVERY_S - 1)
        finally:
            WATCH[0] = False
        day = time.strftime("%Y-%m-%d", time.localtime(T0))
        self.assertEqual((a.value["days"][day]["claude-opus-5-5"]["output"], a.at), (1, T0 + 60))
        self.assertEqual([p for p in OPENED if ".claude" in p], [])
        self.assertEqual(self.read(now=T0 + 60 + d.USAGE_EVERY_S).value["days"][day]["claude-opus-5-5"]["output"], 11)
        self.assertEqual(d.USAGE_EVERY_S, 30.0)

    def test_G7_4_the_answer_holds_the_last_35_days_and_the_index_keeps_the_rest(self):
        self.transcript("-p", "sid-1", [assistant(T0 - 40 * 86400, out=3), assistant(T0 - 20 * 86400, out=4),
                                        assistant(T0, out=5)])
        v = self.read().value
        self.assertEqual(sorted(v["days"]), [time.strftime("%Y-%m-%d", time.localtime(T0 - k * 86400)) for k in (20, 0)])
        self.assertEqual(v["first_at"], T0 - 40 * 86400)
        with open(os.path.join(self.state, d.USAGE_INDEX), encoding="utf-8") as f:
            kept = json.load(f)["files"]["-p/sid-1.jsonl"]["days"]
        self.assertEqual(len(kept), 3)

    def test_G7_4_only_a_line_naming_a_replys_usage_is_parsed_and_one_that_does_not_parse_is_counted(self):
        broken = '{"type": "assistant", "message": {"usage": {"output_tokens": "' + MARK + '"\n'
        self.transcript("-p", "sid-1", [assistant(T0, out=1), {"type": "summary", "summary": MARK}, user(T0)],
                        raw_tail="not json\n" + broken)
        parsed = []
        real = d._usage_record
        d._usage_record = lambda line: parsed.append(line) or real(line)
        self.addCleanup(setattr, d, "_usage_record", real)
        v = self.read().value
        self.assertEqual(len(parsed), 2)  # the reply and the broken usage line; the summary, the user and "not json" never
        self.assertEqual(v["not_read_lines"], 1)
        self.assertNotIn(MARK, json.dumps(v))

    def test_G7_4_a_reply_in_two_files_of_one_folder_counts_once_and_a_rewritten_file_counts_its_lines_again(self):
        history = [assistant(T0 + i, out=10, mid=f"msg_h{i}") for i in range(3)]
        self.transcript("-p", "sid-1", history)
        self.transcript("-p", "sid-2", history + [assistant(T0 + 9, out=1, mid="msg_new", sid="sid-2")])  # carried
        self.transcript("-q", "sid-3", history)  # another folder: its own count
        day = time.strftime("%Y-%m-%d", time.localtime(T0))
        v = self.read().value
        self.assertEqual(v["days"][day]["claude-opus-5-5"]["output"], 30 + 1 + 30)
        self.transcript("-p", "sid-1", history[:2])  # sid-1 rewritten shorter, with the same ids
        v = self.read(now=T0 + 600).value
        self.assertEqual(v["days"][day]["claude-opus-5-5"]["output"], 30 + 1 + 30)  # msg_h2 still counted, by sid-2
        self.transcript("-p", "sid-2", [assistant(T0 + 9, out=1, mid="msg_new", sid="sid-2")])
        v = self.read(now=T0 + 1200).value
        self.assertEqual(v["days"][day]["claude-opus-5-5"]["output"], 20 + 1 + 30)

    def test_G7_4_between_looks_only_the_small_answer_is_read_and_while_history_waits_every_run_looks(self):
        self.transcript("-p", "sid-1", [assistant(T0 + i, out=1) for i in range(300)])
        d.USAGE_BYTES_PER_RUN, kept = 30_000, d.USAGE_BYTES_PER_RUN
        self.addCleanup(setattr, d, "USAGE_BYTES_PER_RUN", kept)
        v = self.read(now=T0 + 60).value
        self.assertGreater(v["behind_bytes"], 0)
        v2 = self.read(now=T0 + 65).value  # 5 s later: history waits, so this run looks again
        self.assertLess(v2["behind_bytes"], v["behind_bytes"])
        for i in range(30):
            v = self.read(now=T0 + 70 + 5 * i).value
            if not v["behind_bytes"]:
                break
        self.assertEqual(v["behind_bytes"], 0)
        del OPENED[:]
        WATCH[0] = True
        try:
            self.read(now=T0 + 70 + 5 * i + 5)
        finally:
            WATCH[0] = False
        self.assertEqual(sorted({os.path.basename(p) for p in OPENED} - {"state"}), ["passwd", d.USAGE_ANSWER])
        # the state folder is listed for a cut run's litter; the index and the transcripts are not opened

    def test_G7_4_a_look_stops_at_its_time_limit_and_says_what_waits(self):
        self.transcript("-p", "sid-1", [assistant(T0, out=1)])
        d.USAGE_SECONDS_PER_LOOK, kept = 0.0, d.USAGE_SECONDS_PER_LOOK
        self.addCleanup(setattr, d, "USAGE_SECONDS_PER_LOOK", kept)
        v = self.read().value
        self.assertEqual(v["days"], {})
        self.assertGreater(v["behind_bytes"], 0)
        self.assertEqual(kept, 0.25)

    def test_G7_4_a_look_loads_a_bounded_number_of_folders(self):
        for p in ("-a", "-b", "-c"):
            self.transcript(p, f"sid{p}", [assistant(T0, out=1, sid=f"sid{p}")])
        d.USAGE_FOLDERS_PER_LOOK, kept = 2, d.USAGE_FOLDERS_PER_LOOK
        self.addCleanup(setattr, d, "USAGE_FOLDERS_PER_LOOK", kept)
        day = time.strftime("%Y-%m-%d", time.localtime(T0))
        v = self.read().value
        self.assertEqual(v["days"][day]["claude-opus-5-5"]["output"], 2)
        self.assertGreater(v["behind_bytes"], 0)
        self.assertEqual(len(os.listdir(os.path.join(self.state, d.USAGE_IDS))), 2)
        v = self.read(now=T0 + 65).value
        self.assertEqual((v["days"][day]["claude-opus-5-5"]["output"], v["behind_bytes"]), (3, 0))
        self.assertEqual(kept, 100)

    def test_G7_4_what_was_counted_from_a_file_that_is_gone_stays_counted(self):
        day = time.strftime("%Y-%m-%d", time.localtime(T0))
        out = lambda v: v["days"][day]["claude-opus-5-5"]["output"]
        a = self.transcript("-p", "sid-a", [assistant(T0, out=200, mid="msg_a"), assistant(T0 + 1, out=7, mid="msg_x")])
        b = self.transcript("-p", "sid-b", [assistant(T0 + 2, out=20, mid="msg_b"), assistant(T0 + 1, out=7, mid="msg_x")])
        self.assertEqual(out(self.read().value), 227)
        os.remove(a)  # Claude Code removed an old transcript: what was counted from it stays
        self.assertEqual(out(self.read(now=T0 + 600).value), 227)
        self.transcript("-p", "sid-b", [assistant(T0 + 1, out=7, mid="msg_x")])  # b rewritten: its folder is recounted
        self.assertEqual(out(self.read(now=T0 + 1200).value), 207)  # a's 200 and msg_x once; b's msg_b gone with b's text
        self.transcript("-p", "sid-b", [assistant(T0 + 3, out=1, mid="msg_c")], append=True)
        self.assertEqual(out(self.read(now=T0 + 1800).value), 208)
        self.assertTrue(os.path.exists(b))

    def test_G7_4_the_same_file_under_a_new_file_number_is_not_counted_again(self):
        """A home restored or moved to another disk: every transcript gets a new file number, the same bytes."""
        p = self.transcript("-p", "sid-1", [assistant(T0 + i, out=1, mid=f"m{i}") for i in range(5)])
        self.read()
        with open(p, "rb") as f:
            data = f.read()
        ino = os.stat(p).st_ino
        with open(p + ".new", "wb") as f:  # written while the old one still holds its number
            f.write(data)
        os.replace(p + ".new", p)
        self.assertNotEqual(os.stat(p).st_ino, ino)
        parsed = []
        real = d._usage_record
        d._usage_record = lambda line: parsed.append(line) or real(line)
        self.addCleanup(setattr, d, "_usage_record", real)
        v = self.read(now=T0 + 600).value
        day = time.strftime("%Y-%m-%d", time.localtime(T0))
        self.assertEqual((v["days"][day]["claude-opus-5-5"]["output"], len(parsed)), (5, 0))
        # the new number is kept, so the next look is quiet
        with open(os.path.join(self.state, d.USAGE_INDEX), encoding="utf-8") as f:
            self.assertEqual(json.load(f)["files"]["-p/sid-1.jsonl"]["ino"], os.stat(p).st_ino)

    def test_G7_4_a_look_ended_at_any_write_loses_no_reply(self):
        day = time.strftime("%Y-%m-%d", time.localtime(T0))

        def world(fail_at):
            self.setUp()
            self.transcript("-p", "sid-1", [assistant(T0 + i, out=1, mid=f"m{i}") for i in range(50)])
            self.transcript("-q", "sid-2", [assistant(T0 + i, out=10, mid=f"n{i}", sid="sid-2") for i in range(5)])
            self.read()
            self.transcript("-p", "sid-1", [assistant(T0 + 100 + i, out=1, mid=f"k{i}") for i in range(150)], append=True)
            calls, real = [0], d.write_whole

            def failing(path, data):
                calls[0] += 1
                if calls[0] == fail_at:
                    raise OSError("ended here")  # a stand-in for the process ended between its writes
                return real(path, data)
            d.write_whole = failing
            try:
                self.read(now=T0 + 600)
            except OSError:
                pass
            finally:
                d.write_whole = real
            v = self.read(now=T0 + 1200).value
            v = self.read(now=T0 + 1800).value
            return v["days"][day]["claude-opus-5-5"]["output"], calls[0]
        want, writes = world(0)
        self.assertEqual(want, 50 + 150 + 50)
        self.assertGreaterEqual(writes, 3)  # the index, an id file, the answer
        for k in range(1, writes + 1):
            self.assertEqual(world(k)[0], want, f"ended at write {k} of {writes}")

    def _bounded(self, n_bytes):
        d.USAGE_BYTES_PER_RUN, kept = n_bytes, d.USAGE_BYTES_PER_RUN
        self.addCleanup(setattr, d, "USAGE_BYTES_PER_RUN", kept)

    def _parsed(self):
        parsed, real = [], d._usage_record
        d._usage_record = lambda line: parsed.append(line) or real(line)
        self.addCleanup(setattr, d, "_usage_record", real)
        return parsed

    def _until_caught_up(self, start, looks=60):
        for i in range(looks):
            v = self.read(now=start + 5 * i).value
            if not v["behind_bytes"]:
                return v, i + 1
        return v, None

    def _plant_interleaved(self):
        """Three folders of four transcripts, two replies each, the files' times interleaved across the folders."""
        paths, k = [], 0
        for f in range(4):
            for p in ("-a", "-b", "-c"):
                sid = f"sid{p}{f}"
                path = self.transcript(p, sid, [assistant(T0 + k, out=10, mid=f"m{p}{f}x", sid=sid),
                                                assistant(T0 + k + 1, out=10, mid=f"m{p}{f}y", sid=sid)])
                os.utime(path, (T0 + k, T0 + k))
                paths.append(path)
                k += 2
        return paths

    def test_G7_4_a_first_catch_up_over_several_looks_ends_with_the_whole_total(self):
        day = time.strftime("%Y-%m-%d", time.localtime(T0))
        paths = self._plant_interleaved()
        self._bounded(int(os.path.getsize(paths[0]) * 2.5))  # a look reads about two and a half files
        parsed = self._parsed()
        v, looks = self._until_caught_up(T0 + 2 * 86400)  # two days on: history, not today
        self.assertIsNotNone(looks, "the first catch-up did not end")
        self.assertGreater(looks, 3)
        self.assertEqual(v["days"][day]["claude-opus-5-5"]["output"], 240)
        self.assertEqual(len(parsed), 24)  # every reply's line parsed once: no look read a file again

    def test_G7_4_a_recount_larger_than_one_look_goes_on_where_it_was_and_ends(self):
        day = time.strftime("%Y-%m-%d", time.localtime(T0))
        paths = self._plant_interleaved()
        self.assertEqual(self.read().value["days"][day]["claude-opus-5-5"]["output"], 240)
        self.transcript("-a", "sid-a0", [assistant(T0, out=10, mid="m-a0x", sid="sid-a0")])  # one reply shorter
        self._bounded(int(os.path.getsize(paths[1]) * 1.5))  # a look reads less than the folder
        parsed = self._parsed()
        v, looks = self._until_caught_up(T0 + 2 * 86400)
        self.assertIsNotNone(looks, "the recount did not end")
        self.assertGreater(looks, 2)
        self.assertEqual(v["days"][day]["claude-opus-5-5"]["output"], 230)
        self.assertEqual(len(parsed), 7)  # the folder's seven replies, each parsed once

    def test_G7_4_a_recount_ended_after_the_index_write_over_several_looks_loses_no_reply(self):
        day = time.strftime("%Y-%m-%d", time.localtime(T0))
        paths = self._plant_interleaved()
        self.read()
        self.transcript("-a", "sid-a0", [assistant(T0, out=10, mid="m-a0x", sid="sid-a0")])
        self._bounded(int(os.path.getsize(paths[1]) * 1.5))
        calls, real = [0], d.write_whole

        def failing(path, data):
            calls[0] += 1
            if calls[0] == 2:
                raise OSError("ended here")  # the index written, the folder's ids not
            return real(path, data)
        d.write_whole = failing
        try:
            self.read(now=T0 + 600)
        except OSError:
            pass
        finally:
            d.write_whole = real
        v, looks = self._until_caught_up(T0 + 1200)
        self.assertIsNotNone(looks)
        self.assertEqual(v["days"][day]["claude-opus-5-5"]["output"], 230)

    def _today_first(self, jump=2000, seconds=60.0):
        for k, v in (("USAGE_TODAY_JUMP", jump), ("USAGE_TODAY_SECONDS", seconds)):
            self.addCleanup(setattr, d, k, getattr(d, k))
            setattr(d, k, v)

    def test_G7_4_today_is_whole_at_the_first_look_while_weeks_before_it_still_wait(self):
        """Order of 2026-12-24: on a machine really used the transcripts written to today were more than ten times today's part.
        Read from their beginnings, today's figure took hours to be right."""
        self._today_first()
        now = time.mktime((2026, 11, 20, 15, 0, 0, 0, 0, -1))
        today, old = time.strftime("%Y-%m-%d", time.localtime(now)), now - 9 * 86400
        for k in range(3):
            sid = f"sid-{k}"
            path = self.transcript("-p", sid, [assistant(old + i, out=1, mid=f"o{k}-{i}", sid=sid) for i in range(300)]
                                   + [assistant(now - 3600 + i, out=100, mid=f"t{k}-{i}", sid=sid) for i in range(5)])
            os.utime(path, (now - 60, now - 60))
        self._bounded(20_000)
        parsed = self._parsed()
        v = self.read(now=now).value
        self.assertEqual((v["days"][today]["claude-opus-5-5"]["output"], v["today_waits"]), (1500, 0))
        self.assertGreater(v["behind_bytes"], 0)
        self.assertEqual(sorted(v["sessions"]), ["sid-0", "sid-1", "sid-2"])  # and each session's context is there at once
        self.transcript("-p", "sid-1", [assistant(now + 1, out=7, mid="late", sid="sid-1")], append=True)
        v = self.read(now=now + 5).value  # what is added meanwhile is counted at the next look
        self.assertEqual(v["days"][today]["claude-opus-5-5"]["output"], 1507)
        v, looks = self._until_caught_up(now + 10)
        self.assertIsNotNone(looks, "the history did not end")
        self.assertEqual(v["all"]["claude-opus-5-5"]["output"], 1507 + 900)
        self.assertEqual(len(parsed), 916)  # every reply's line parsed once, whichever part it stood in

    def test_G7_4_today_first_counts_what_one_look_over_all_counts_whatever_the_limits(self):
        """Made histories, copies of replies among them, read under many small limits while they grow, against the plain
        count: each reply id once."""
        import random
        now = time.mktime((2026, 11, 20, 15, 0, 0, 0, 0, -1))
        for seed in range(25):
            r = random.Random(seed)
            self.tearDown_state()
            self._today_first(jump=r.choice((0, 500, 3000)), seconds=r.choice((60.0, 0.002)))
            made, seen = {}, {}

            def grow(at, n):
                f = r.randrange(4)
                sid, recs = f"s{f}", []
                for i in range(n):
                    if seen and r.random() < 0.1:
                        recs.append(r.choice(list(seen.values())))  # a reply written again, here or in another file
                        continue
                    mid = f"m{len(seen)}"
                    seen[mid] = assistant(at + i, out=r.randrange(1, 50), mid=mid, sid=sid)
                    recs.append(seen[mid])
                made[sid] = self.transcript("-p", sid, recs, append=True)
            for back in range(6, -1, -1):
                for _ in range(3):
                    grow(now - back * 86400 - 7200 + r.randrange(3000), r.randrange(1, 60))
            for path in made.values():
                os.utime(path, (now, now))
            d.USAGE_BYTES_PER_RUN = r.choice((1500, 6000, 40_000))
            for k in range(4):
                self.read(now=now + 5 * k)
                grow(now + 5 * k, r.randrange(1, 9))
            v, looks = self._until_caught_up(now + 60, 400)
            self.assertIsNotNone(looks, seed)
            self.assertEqual(sum(m["output"] for m in v["all"].values()),
                             sum(x["message"]["usage"]["output_tokens"] for x in seen.values()), seed)

    def tearDown_state(self):
        """The next made history: another home and another state folder, the limits as they were."""
        self.doCleanups()
        self.setUp()
        self.addCleanup(setattr, d, "USAGE_BYTES_PER_RUN", d.USAGE_BYTES_PER_RUN)

    def test_G7_4_a_file_seen_empty_that_grows_recounts_nothing(self):
        day = time.strftime("%Y-%m-%d", time.localtime(T0))
        self.transcript("-p", "sid-a", [assistant(T0, out=10, mid="ma"), assistant(T0 + 1, out=10, mid="mb")])
        self.transcript("-p", "sid-b", [])
        self.assertEqual(self.read().value["days"][day]["claude-opus-5-5"]["output"], 20)
        parsed = self._parsed()
        self.transcript("-p", "sid-b", [assistant(T0 + 2, out=1, mid="mc", sid="sid-b"),
                                        assistant(T0 + 3, out=1, mid="md", sid="sid-b")], append=True)
        v = self.read(now=T0 + 600).value
        self.assertEqual((v["days"][day]["claude-opus-5-5"]["output"], len(parsed)), (22, 2))

    def _plant_grouped(self):
        """Three folders of four transcripts, two replies each, each folder's files together in time."""
        paths, k = [], 0
        for p in ("-a", "-b", "-c"):
            for f in range(4):
                sid = f"sid{p}{f}"
                path = self.transcript(p, sid, [assistant(T0 + k, out=10, mid=f"m{p}{f}x", sid=sid),
                                                assistant(T0 + k + 1, out=10, mid=f"m{p}{f}y", sid=sid)])
                os.utime(path, (T0 + k, T0 + k))
                paths.append(path)
                k += 2
        return paths

    def _index_lost_then_bounded(self, lose):
        day = time.strftime("%Y-%m-%d", time.localtime(T0))
        paths = self._plant_grouped()
        self.assertEqual(self.read().value["days"][day]["claude-opus-5-5"]["output"], 240)
        lose(os.path.join(self.state, d.USAGE_INDEX))
        self._bounded(int(os.path.getsize(paths[0]) * 2.5))
        v, looks = self._until_caught_up(T0 + 2 * 86400)
        self.assertIsNotNone(looks)
        self.assertGreater(looks, 2)
        return v["days"][day]["claude-opus-5-5"]["output"]

    def test_G7_4_an_index_that_is_gone_counts_everything_again_though_the_ids_stay(self):
        self.assertEqual(self._index_lost_then_bounded(os.remove), 240)

    def test_G7_4_an_index_that_does_not_parse_counts_everything_again(self):
        def damage(path):
            with open(path, "w", encoding="utf-8") as f:
                f.write("{not json")
        self.assertEqual(self._index_lost_then_bounded(damage), 240)

    def test_G7_4_the_ids_removed_with_a_lost_index_are_only_the_tools_own_files_in_a_real_folder(self):
        self.transcript("-p", "sid-1", [assistant(T0, out=10, mid="m1")])
        self.read()
        ids = os.path.join(self.state, d.USAGE_IDS)
        (own,) = os.listdir(ids)
        self.assertRegex(own, r"^[0-9a-f]{16}$")
        foreign = os.path.join(ids, "notes.txt")
        with open(foreign, "w", encoding="utf-8") as f:
            f.write("not the tool's")
        os.remove(os.path.join(self.state, d.USAGE_INDEX))
        self.read(now=T0 + 600)
        self.assertTrue(os.path.exists(foreign))  # a name not of the tool's form stays
        # a usage-ids that is a link is never walked: what it points at stays whole
        elsewhere = tempfile.mkdtemp()
        kept = os.path.join(elsewhere, "0123456789abcdef")
        with open(kept, "w", encoding="utf-8") as f:
            f.write("keep")
        os.remove(foreign)
        for n in os.listdir(ids):
            os.remove(os.path.join(ids, n))
        os.rmdir(ids)
        marks.link(elsewhere, ids)
        os.remove(os.path.join(self.state, d.USAGE_INDEX))
        self.read(now=T0 + 1200)
        self.assertTrue(os.path.exists(kept))

    def test_G7_4_a_usage_ids_that_is_a_link_is_never_written_through_and_the_count_starts_over(self):
        day = time.strftime("%Y-%m-%d", time.localtime(T0))
        self.transcript("-p", "sid-1", [assistant(T0, out=10, mid="m1"), assistant(T0 + 1, out=5, mid="m2")])
        self.read()
        ids = os.path.join(self.state, d.USAGE_IDS)
        for n in os.listdir(ids):
            os.remove(os.path.join(ids, n))
        os.rmdir(ids)
        elsewhere = tempfile.mkdtemp()
        marks.link(elsewhere, ids)
        self.transcript("-p", "sid-1", [assistant(T0 + 2, out=1, mid="m3")], append=True)
        v = self.read(now=T0 + 600).value
        self.assertEqual(os.listdir(elsewhere), [])  # nothing written where the link pointed
        self.assertFalse(os.path.islink(ids))
        self.assertEqual(v["days"][day]["claude-opus-5-5"]["output"], 16)  # counted again from the start, once

    def junction_world(self, lost_index):
        """D156: usage-ids with a person's files in it, the folder a junction would lead to; the count's own files
        taken out first. Returns the folder and the person's files by name with their text."""
        self.transcript("-p", "sid-1", [assistant(T0, out=10, mid="m1"), assistant(T0 + 1, out=5, mid="m2")])
        self.read()
        ids = os.path.join(self.state, d.USAGE_IDS)
        for n in os.listdir(ids):
            os.remove(os.path.join(ids, n))
        theirs = {"0123456789abcdef": "a person's file whose name has the count's form", "notes.txt": "keep these"}
        for n, text in theirs.items():
            with open(os.path.join(ids, n), "w", encoding="utf-8") as f:
                f.write(text)
        if lost_index:
            os.remove(os.path.join(self.state, d.USAGE_INDEX))
        self.transcript("-p", "sid-1", [assistant(T0 + 2, out=1, mid="m3")], append=True)
        return ids, theirs

    def test_G15_2_a_usage_ids_that_is_a_junction_is_never_written_through_and_the_count_starts_over(self):
        """D156: Windows gives a junction a reparse tag that is a name surrogate, and os.path.islink says no to it.
        Here usage-ids is a real folder whose lstat carries a junction's marks; taking a junction away removes its
        entry and leaves the folder it led to whole, which a rename stands for here."""
        junction = 0xA0000003  # IO_REPARSE_TAG_MOUNT_POINT
        for lost_index in (False, True):
            with self.subTest(lost_index=lost_index):
                self.state = os.path.join(tempfile.mkdtemp(), "state")
                os.makedirs(self.state, mode=0o700)
                ids, theirs = self.junction_world(lost_index)
                led_to = os.path.join(tempfile.mkdtemp(), "where-it-led")
                real_lstat, real_unlink, key = os.lstat, os.unlink, os.path.normcase(ids)

                class St:
                    def __init__(self, st):
                        self._st = st

                    def __getattr__(self, name):
                        if name == "st_file_attributes":
                            return getattr(self._st, name, 0) | d.FILE_ATTRIBUTE_REPARSE_POINT
                        if name == "st_reparse_tag":
                            return junction
                        return getattr(self._st, name)

                def lstat(path, *a, **k):
                    st = real_lstat(path, *a, **k)
                    return St(st) if os.path.normcase(os.fspath(path)) == key else st

                def unlink(path, *a, **k):  # a junction's own removal: the entry goes, what it led to stays
                    if os.path.normcase(os.fspath(path)) == key and os.path.isdir(path):
                        return os.rename(path, led_to)
                    return real_unlink(path, *a, **k)
                with mock.patch("os.lstat", lstat), mock.patch("os.unlink", unlink):
                    v = self.read(now=T0 + 600).value
                self.assertTrue(os.path.isdir(led_to), "the junction was not taken away")
                left = {}
                for n in os.listdir(led_to):
                    with open(os.path.join(led_to, n), encoding="utf-8") as f:
                        left[n] = f.read()
                self.assertEqual(left, theirs)  # nothing written there, nothing taken away
                day = time.strftime("%Y-%m-%d", time.localtime(T0))
                self.assertEqual(v["days"][day]["claude-opus-5-5"]["output"], 16)  # counted again from the start, once

    @marks.windows_only("a directory junction is made by Windows' own call, which no other system has",
                        "a real directory junction (no privilege needed)",
                        unix_twin="test_G15_2_a_usage_ids_that_is_a_junction_is_never_written_through_and_the_count_starts_over")
    def test_G15_2_a_real_junction_at_usage_ids_is_taken_away_and_what_it_leads_to_stays_whole(self):
        """D156, on Windows itself: usage-ids made a real junction, as any standard account may."""
        import _winapi
        for lost_index in (False, True):
            with self.subTest(lost_index=lost_index):
                self.state = os.path.join(tempfile.mkdtemp(), "state")
                os.makedirs(self.state, mode=0o700)
                ids, theirs = self.junction_world(lost_index)
                led_to = os.path.join(tempfile.mkdtemp(), "where-it-led")
                os.rename(ids, led_to)
                _winapi.CreateJunction(led_to, ids)
                v = self.read(now=T0 + 600).value
                self.assertFalse(os.path.lexists(ids) and d._reparse(os.lstat(ids)), "the junction is still there")
                left = {}
                for n in os.listdir(led_to):
                    with open(os.path.join(led_to, n), encoding="utf-8") as f:
                        left[n] = f.read()
                self.assertEqual(left, theirs)
                day = time.strftime("%Y-%m-%d", time.localtime(T0))
                self.assertEqual(v["days"][day]["claude-opus-5-5"]["output"], 16)

    def test_G7_4_an_index_there_that_could_not_be_read_counts_nothing_and_writes_nothing(self):
        self.transcript("-p", "sid-1", [assistant(T0, out=10, mid="m1")])
        self.read()
        index = os.path.join(self.state, d.USAGE_INDEX)
        os.remove(index)
        os.mkdir(index)  # there, and its read fails
        self.transcript("-p", "sid-1", [assistant(T0 + 1, out=5, mid="m2")], append=True)
        before = {n: os.stat(os.path.join(w, n)).st_mtime_ns for w, _, ns in os.walk(self.state) for n in ns}
        a = self.read(now=T0 + 600)
        self.assertEqual(a.kind, d.UNREADABLE)
        self.assertEqual(a.why, "the index of the transcripts could not be read")
        after = {n: os.stat(os.path.join(w, n)).st_mtime_ns for w, _, ns in os.walk(self.state) for n in ns}
        self.assertEqual(after, before)
        self.assertTrue(os.path.isdir(index))

    def test_G7_4_a_sessions_context_is_its_own_files_last_reply_even_when_counted_elsewhere(self):
        history = [assistant(T0 + i, out=10, cr=1000 * (i + 1), mid=f"h{i}") for i in range(3)]
        self.transcript("-p", "sid-1", history)
        self.transcript("-p", "sid-2", [dict(r, sessionId="sid-2") for r in history])  # only replies counted in sid-1
        v = self.read().value
        self.assertEqual(sorted(v["sessions"]), ["sid-1", "sid-2"])
        self.assertEqual(v["sessions"]["sid-2"]["context_tokens"], 10 + 300 + 3000)

    def one_look_reads_them_all(self):
        """For a test of counts over many files, not of the look's time limit (its own tests hold that): the look
        may take all the time it needs. Seen 2026-12-11 on a Windows 11 laptop: in a whole-suite run one of 61
        files waited past the 0.25 s limit, and the counts came out one short; alone the same tests passed 3 of 3."""
        d.USAGE_SECONDS_PER_LOOK, kept = 60.0, d.USAGE_SECONDS_PER_LOOK
        self.addCleanup(setattr, d, "USAGE_SECONDS_PER_LOOK", kept)

    def test_G7_4_past_fifty_sessions_the_answer_says_how_many_more(self):
        self.one_look_reads_them_all()
        for i in range(53):
            self.transcript("-p", f"sid-{i}", [assistant(T0 + i, sid=f"sid-{i}")])
        v = self.read().value
        self.assertEqual((len(v["sessions"]), v["sessions_more"]), (50, 3))
        self.assertNotIn("sid-0", v["sessions"])  # the oldest are the ones left out

    def test_G7_4_a_running_session_quiet_for_days_keeps_its_context_in_the_answer(self):
        self.one_look_reads_them_all()
        self.transcript("-p", "sid-quiet", [assistant(T0 - 5 * 86400, sid="sid-quiet")])
        for i in range(60):
            self.transcript("-p", f"sid-{i}", [assistant(T0 + i, sid=f"sid-{i}")])
        v = d.read_usage(self.root, ME, self.state, T0 + 60, ["sid-quiet", "sid-59", "not-in-transcripts"]).value
        self.assertIn("sid-quiet", v["sessions"])
        self.assertEqual((len(v["sessions"]), v["sessions_more"]), (51, 10))
        self.assertNotIn("not-in-transcripts", v["sessions"])

    def test_G7_3_no_read_opens_a_secret_file(self):
        self.transcript("-p", "sid-1", [assistant(T0)])
        for name in (".credentials.json", "settings.json"):
            p = os.path.join(self.root, HOME.lstrip("/"), ".claude", name)
            with open(p, "w", encoding="utf-8") as f:
                f.write(MARK)
            os.chmod(p, 0)  # opened, it would raise
        del OPENED[:]
        WATCH[0] = True
        try:
            a = self.read()
        finally:
            WATCH[0] = False
        self.assertEqual(a.kind, d.VALUE, a.why)
        self.assertTrue(OPENED, "the hook saw no open at all")
        self.assertEqual([p for p in OPENED if p.endswith((".credentials.json", "settings.json"))], [])


class Views(Planted):
    """G7.5: panel 5's rows in the words the maintainer ruled (2026-11-28)."""

    def snap(self, fuel, agents=None):
        a = {"answer": d.VALUE, "at": T0, "why": "", "value": agents or {
            "sessions": [{"name": "alpha", "status": "idle", "window": True, "folder": "/home/me/a", "started_at": None,
                          "updated_at": None, "session_id": "sid-1"},
                         {"name": "", "status": "idle", "window": True, "folder": "/home/me/b", "started_at": None,
                          "updated_at": None, "session_id": "sid-2"}],
            "down": [], "counts": {"running": 2}, "answered_by": d.BY_OWN, "census_at": None, "census_why": ""}}
        return {"tool": d.NAME, "format": d.FORMAT, "at": T0 + 60,
                "panels": {"agents": {"claude_code": a}, "fuel": {"claude_code": fuel}}}

    def planted(self):
        now = T0 + 60
        self.transcript("-p", "sid-1", [assistant(T0 - 3 * 86400, inp=1000, out=2000, cw=0, cr=0, mid="old"),
                                        assistant(T0, inp=100_000, out=52_000, cw=100_000, cr=3_900_000, mid="a")])
        self.transcript("-p", "sid-2", [assistant(T0 + 5, inp=1_000, out=400, cw=0, cr=40_000, sid="sid-2", mid="b")])
        self.transcript("-p", "sid-3", [assistant(T0 + 6, inp=9, out=9, cw=0, cr=999_000, sid="sid-3", mid="c")])  # ended
        return d.read_usage(self.root, ME, self.state, now).as_dict()

    UNREAD = "tokens could not be read (Claude Code may have changed its files)"

    def drawn(self, records, now=T0 + 60):
        """Every size, of a day whose only transcript holds these records."""
        path = self.transcript("-p", "sid-1", records)
        os.utime(path, (T0 + 10, T0 + 10))  # an answer whose own time does not read is of the day the file was written
        fuel = d.read_usage(self.root, ME, self.state, now).as_dict()
        self.assertNotIn(MARK, json.dumps(fuel))
        return {size: " ".join("\n".join(d.draw(self.snap(fuel), size, 300, now + 2)).split())
                for size in ("line", "compact", "full", "short")}

    def changed(self):
        """An answer as Claude Code writes it, with one thing where this version does not look for it."""
        def usage(r):
            r["message"]["tokens"] = r["message"].pop("usage")

        def counts(r):
            u = r["message"]["usage"]
            u["input"], u["output"] = u.pop("input_tokens"), u.pop("output_tokens")

        def words(r):
            r["message"]["usage"]["input_tokens"] = "10"

        def when(r):
            r["at"] = r.pop("timestamp")

        def kind(r):
            r["type"] = "model"
        for f in (usage, counts, words, when, kind):
            r = assistant(T0 + 1)
            f(r)
            yield f.__name__, r

    def test_G7_9_an_answer_whose_count_is_not_found_is_never_a_zero(self):
        for name, r in self.changed():
            with self.subTest(changed=name):
                self.setUp()
                got = self.drawn([user(T0), r, user(T0 + 2)])
                for size, text in got.items():
                    self.assertIn(self.UNREAD, text, size)
                    self.assertNotRegex(text, r"\b0 (tokens )?(in|out)\b", size)
                for size in ("compact", "full", "short"):
                    self.assertIn("today's cost could not be read", got[size], size)
                    self.assertNotIn("$", got[size], size)

    def test_G7_9_a_quiet_day_stays_a_zero(self):
        """No answer today: a question alone, Claude Code's own stand-in message, a record that only names the word, and
        an answer that used nothing."""
        own = assistant(T0 + 1, model="<synthetic>", inp=0, out=0, cw=0, cr=0)
        del own["message"]["usage"]
        blob = {"type": "api-request-blob", "timestamp": stamp(T0), "message": {"role": "assistant"}}
        nothing = assistant(T0 + 1, inp=0, out=0, cw=0, cr=0)
        for name, records in (("a question", [user(T0)]), ("its own message", [user(T0), own]), ("another record", [blob]),
                              ("nothing used", [nothing]), ("yesterday's answer", [assistant(T0 - 86400), user(T0)])):
            with self.subTest(day=name):
                self.setUp()
                got = self.drawn(records)
                for size, text in got.items():
                    self.assertNotIn("tokens could not be read", text, size)
                    self.assertNotIn("a part could not be read", text, size)
                self.assertIn("today 0 tokens in · 0 out", got["compact"])

    def test_G7_9_a_change_in_the_middle_of_a_day_is_said_beside_the_figure(self):
        for name, r in self.changed():
            with self.subTest(changed=name):
                self.setUp()
                priced = assistant(T0, inp=1000, out=70, cw=0, cr=0)
                priced["message"]["usage"]["service_tier"] = "standard"
                got = self.drawn([priced, r])
                for size, text in got.items():
                    self.assertIn("70 out (a part could not be read)", text, size)
                self.assertRegex(got["compact"], r"\$[0-9.]+ \(a part could not be read\)")

    def test_G7_9_an_old_change_does_not_touch_today(self):
        r = assistant(T0 - 86400)
        del r["message"]["usage"]
        got = self.drawn([r, assistant(T0, inp=1000, out=70, cw=0, cr=0)])
        self.assertRegex(got["compact"], r"today 1\.0 k tokens in · 70 out(?! \()")

    def test_G7_5_the_band_says_what_is_counted_on_both_sides(self):
        line = d.draw(self.snap(self.planted()), "line", 300, T0 + 62)[0]
        self.assertIn("tokens today 5.1 M in · 52 k out", line)

    def test_G7_5_compact_today_and_the_context_at_last_reply_of_running_sessions(self):
        text = "\n".join(d.draw(self.snap(self.planted()), "compact", 200, T0 + 62))
        self.assertIn("Fuel      today 5.1 M tokens in · 52 k out · 96% of the input read from cache · most: claude-opus-5-5", text)
        self.assertIn("context at last reply: alpha 4.1 M · no name 41 k", text)  # the largest first; names from panel 4
        self.assertNotIn("999", text)  # sid-3 is not running: not drawn
        self.assertNotIn("sid-", text)
        self.assertNotIn("%", text.split("context at last reply")[1].split("\n")[0])  # tokens only, no percent

    def test_G7_5_full_adds_the_days_the_models_all_days_and_the_fixed_words(self):
        text = "\n".join(d.draw(self.snap(self.planted()), "full", 200, T0 + 62))
        first = time.strftime("%Y-%m-%d", time.localtime(T0 - 3 * 86400))
        self.assertIn(f"all days 5.1 M in · 54 k out, counted since {first}, the oldest transcript kept here", text)
        self.assertIn(time.strftime("%a", time.localtime(T0 - 3 * 86400)) + "  1.0 k in · 2.0 k out", text)
        self.assertIn("today by model: claude-opus-5-5 5.1 M in · 52 k out", text)
        self.assertIn("Tokens as Claude Code wrote them in its transcripts on this machine; use on another machine or on "
                      "the web is not here.", text)
        self.assertIn("quota left: not readable without your login token; this tool does not read it", text)

    def test_G7_5_at_80_and_160_columns_where_the_tokens_come_from_is_said_whole_under_fuel(self):
        for width in (80, 160):
            text = "\n".join(d.draw(self.snap(self.planted()), "full", width, T0 + 62))
            said_whole(self, text, d.FUEL_SAID, "Fuel", width)

    def test_G7_5_at_80_and_160_columns_the_quota_line_is_said_whole_under_fuel(self):
        for width in (80, 160):
            text = "\n".join(d.draw(self.snap(self.planted()), "full", width, T0 + 62))
            said_whole(self, text, d.QUOTA_SAID, "Fuel", width)

    def test_G7_5_full_says_what_waits_what_was_not_read_and_what_is_not_shown(self):
        v = self.planted()
        v["value"].update(behind_bytes=3 * 2 ** 30 // 2, not_read_lines=12, sessions_more=3)
        text = "\n".join(d.draw(self.snap(v), "full", 200, T0 + 62))
        self.assertIn("reading earlier transcripts: 1.5 GiB to go", text)
        self.assertIn("12 lines not read", text)
        self.assertIn("+3 more sessions in the transcripts not shown", text)

    def test_G7_5_a_session_with_a_record_in_two_folders_is_said(self):
        """D147: a record copied or moved into another project's folder is counted there too, and the screen says so."""
        def look(now):
            v = d.read_usage(self.root, ME, self.state, now).as_dict()
            return v, "\n".join(d.draw(self.snap(v), "full", 200, now + 2))
        one = [assistant(T0, inp=1000, out=10, cw=0, cr=0, mid="a"), assistant(T0 + 1, inp=1000, out=10, cw=0, cr=0, mid="b")]
        two = [assistant(T0 + 2, inp=500, out=10, cw=0, cr=0, sid="sid-2", mid="c")]
        first = self.transcript("-home-me-work", "sid-1", one)
        self.transcript("-home-me-work", "sid-2", two)
        v, full = look(T0 + 60)
        self.assertEqual(v["value"]["two_folders"], 0)
        self.assertNotIn("project folder", full)
        self.transcript("-home-me-other", "sid-1", one)  # copied: the old file stays
        v, full = look(T0 + 120)
        self.assertEqual(v["value"]["all"]["claude-opus-5-5"]["input"], 4500)  # 2500, and the copy's 2000 again
        self.assertEqual(v["value"]["two_folders"], 1)
        self.assertIn("1 session has its record in more than one project folder: a reply that stands in both is counted twice", full)
        os.unlink(first)  # moved: what was counted from a file that is gone stays counted
        self.transcript("-home-me-other", "sid-2", two)
        v, full = look(T0 + 180)
        self.assertIn("2 sessions have their records in more than one project folder: a reply that stands in both is counted twice", full)
        del v["value"]["two_folders"]  # the kept answer of an older version: nothing is said, nothing breaks
        self.assertNotIn("project folder", "\n".join(d.draw(self.snap(v), "full", 200, T0 + 182)))

    def test_G7_5_no_transcripts_lays_out_nothing_and_could_not_be_read_is_said(self):
        none = {"answer": d.NOT_PRESENT, "value": None, "why": "no Claude Code transcripts here", "at": T0}
        self.assertNotIn("Fuel", "\n".join(d.draw(self.snap(none), "full", 200, T0 + 62)))
        bad = {"answer": d.UNREADABLE, "value": None, "why": "the read failed (OSError)", "at": T0}
        self.assertIn("fuel could not be read\n          (the read failed (OSError))",  # D110: the reason under
                      "\n".join(d.draw(self.snap(bad), "full", 200, T0 + 62)))

    def hundred(self):
        sessions = [{"name": f"s{i:03d}", "status": "idle", "window": True, "folder": "/home/me/a", "started_at": None,
                     "updated_at": None, "session_id": f"sid-{i}"} for i in range(100)]
        fuel = {"answer": d.VALUE, "at": T0, "why": "", "value": {
            "sessions": {f"sid-{i}": {"model": "m", "context_tokens": 1000 * (i + 1), "at": T0} for i in range(97)},
            "sessions_more": 0, "days": {}, "all": {}, "first_at": None, "behind_bytes": 0, "not_read_lines": 0}}
        return self.snap(fuel, {"sessions": sessions, "down": [], "counts": {"running": 100}, "answered_by": d.BY_OWN,
                                "census_at": None, "census_why": ""})

    def test_G7_5_a_hundred_running_sessions_the_largest_that_fit_then_how_many_more(self):
        snap = self.hundred()
        for size, width in (("compact", 80), ("compact", 200), ("full", 200), ("full", 2000)):
            text = " ".join("\n".join(d.draw(snap, size, width, T0 + 62)).split())
            self.assertEqual(text.count("context at last reply: "), 1, (size, width))
            names = re.findall(r"\bs[0-9]{3}\b", text.split("context at last reply: ")[1])
            self.assertEqual(names, [f"s{i:03d}" for i in range(96, 96 - len(names), -1)])  # the largest first
            self.assertEqual(len(names), 3 if size == "compact" else 10)
            self.assertIn(f"+{97 - len(names)} more sessions", text)  # counted, and said what they are
        self.assertEqual(len(d.views(snap, T0 + 62)["compact"][-1]["items"]), 4)  # the snapshot carries four items, not 97
        full = "\n".join(d.draw(snap, "full", 200, T0 + 62))
        self.assertIn("3 running sessions with no context figure yet", full)
        snap["panels"]["fuel"]["claude_code"]["value"]["sessions"].update(
            {f"sid-{i}": {"model": "m", "context_tokens": 1, "at": T0} for i in (97, 98)})
        self.assertIn("1 running session with no context figure yet", "\n".join(d.draw(snap, "full", 200, T0 + 62)))
        self.assertNotIn("no context figure", "\n".join(d.draw(snap, "compact", 200, T0 + 62)))

    def test_G7_5_a_token_figure_while_history_waits_says_so_at_every_size(self):
        v = self.planted()
        v["value"].update(behind_bytes=2 ** 30, today_waits=0)
        for size in ("line", "compact", "full"):  # weeks of history wait, today is whole: today's own figure stands
            self.assertNotIn("out (still counting)", "\n".join(d.draw(self.snap(v), size, 300, T0 + 62)), size)
        v["value"]["today_waits"] = 3
        snap = self.snap(v)
        self.assertIn("tokens today 5.1 M in · 52 k out (still counting)", d.draw(snap, "line", 300, T0 + 62)[0])
        for size in ("compact", "full"):
            self.assertIn("today 5.1 M tokens in · 52 k out (still counting) ·",
                          "\n".join(d.draw(snap, size, 300, T0 + 62)), size)
        v["value"].update(behind_bytes=0, today_waits=0)
        for size in ("line", "compact", "full"):
            self.assertNotIn("still counting", "\n".join(d.draw(self.snap(v), size, 300, T0 + 62)), size)

    def test_G7_4_the_answer_holds_every_days_total(self):
        v = self.planted()["value"]
        self.assertEqual(v["all"]["claude-opus-5-5"]["output"], 2000 + 52_000 + 400 + 9)


OPENED = []
WATCH = [False]


def _hook(event, args):
    if WATCH[0] and event in ("open", "os.listdir", "os.scandir") and args and isinstance(args[0], str):
        OPENED.append(args[0])


sys.addaudithook(_hook)


def tearDownModule():
    machine_guard.check()  # G14.3: a test that reached this machine fails the run


class Account(Planted):
    """G7.1: from Claude Code's account file only the plan's name and the first-start time."""

    def account(self, doc, raw=None):
        path = os.path.join(self.root, HOME.lstrip("/"), ".claude.json")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(raw if raw is not None else json.dumps(doc))
        return path

    def test_G7_1_a_planted_account_file_leaves_only_plan_and_start(self):
        self.account({"firstStartTime": "2026-03-01T12:00:00.000Z", "userID": MARK, "numStartups": 7,
                      "projects": {f"/home/me/{MARK}": {"history": [MARK]}},
                      "oauthAccount": {"emailAddress": f"{MARK}@example.org", "accountUuid": MARK,
                                       "organizationName": MARK, "displayName": MARK, "billingType": MARK,
                                       "planDisplayName": "Max"}})
        a = d.read_account(self.root, ME, self.state, T0)
        self.assertEqual(a.kind, d.VALUE, a.why)
        self.assertEqual(a.value["plan"]["answer"], d.VALUE)
        self.assertEqual(a.value["plan"]["value"], "Max")
        self.assertEqual(a.value["first_start"]["value"], 1772366400.0)
        self.assertEqual(sorted(a.value), ["first_start", "plan"])
        self.assertNotIn(MARK, json.dumps(a.as_dict()))
        for w, _, ns in os.walk(self.state):
            for n in ns:
                with open(os.path.join(w, n), encoding="utf-8") as f:
                    self.assertNotIn(MARK, f.read(), n)
        # the whole collector: the snapshot carries the two and nothing else of the file
        os.makedirs(os.path.join(self.root, "proc"), exist_ok=True)
        with open(os.path.join(self.root, "proc/uptime"), "w", encoding="utf-8") as f:
            f.write("5.0 1.0\n")
        # collect() reads as the planted account
        folder = os.path.join(tempfile.mkdtemp(), "state")
        self.assertEqual(d.collect(self.root, folder, now=T0, path="", **PLANTED), "written")
        with open(os.path.join(folder, "snapshot.json"), encoding="utf-8") as f:
            raw = f.read()
        self.assertNotIn(MARK, raw)
        self.assertEqual(json.loads(raw)["panels"]["fuel"]["account"]["value"]["plan"]["value"], "Max")

    def test_G7_1_each_of_the_two_has_three_answers(self):
        a = d.read_account(self.root, ME, self.state, T0)
        self.assertEqual((a.kind, a.why), (d.NOT_PRESENT, "no Claude Code account file here"))
        self.account({"firstStartTime": "2026-03-01T12:00:00.000Z"})  # never signed in
        v = d.read_account(self.root, ME, self.state, T0).value
        self.assertEqual((v["plan"]["answer"], v["plan"]["why"]), (d.NOT_PRESENT, "no account signed in"))
        self.assertEqual(v["first_start"]["answer"], d.VALUE)
        self.account({"firstStartTime": 12, "oauthAccount": {"planDisplayName": ["Max"]}})
        v = d.read_account(self.root, ME, os.path.join(tempfile.mkdtemp()), T0).value
        self.assertEqual(v["plan"]["answer"], d.UNREADABLE)
        self.assertEqual(v["first_start"]["answer"], d.UNREADABLE)
        self.account(None, raw="{not json")
        a = d.read_account(self.root, ME, os.path.join(tempfile.mkdtemp()), T0)
        self.assertEqual(a.kind, d.UNREADABLE)
        self.assertNotIn("not json", a.why)

    def test_G7_1_the_file_is_read_again_only_when_it_changed_and_at_most_every_five_minutes(self):
        p = self.account({"oauthAccount": {"planDisplayName": "Pro"}})
        self.assertEqual(d.read_account(self.root, ME, self.state, T0).value["plan"]["value"], "Pro")
        self.account({"oauthAccount": {"planDisplayName": "Max"}})
        os.utime(p, (T0 + 1, T0 + 1))
        self.assertEqual(d.read_account(self.root, ME, self.state, T0 + 60).value["plan"]["value"], "Pro")
        self.assertEqual(d.read_account(self.root, ME, self.state, T0 + d.ACCOUNT_EVERY_S).value["plan"]["value"], "Max")
        self.assertEqual(d.ACCOUNT_EVERY_S, 300)
        # a read that FAILED is paced as a good one: a file too long or not JSON is not read again at every run
        state = os.path.join(tempfile.mkdtemp(), "state")
        os.makedirs(state, mode=0o700)
        self.account(None, raw="{not json")
        os.utime(p, (T0, T0))
        self.assertEqual(d.read_account(self.root, ME, state, T0).kind, d.UNREADABLE)
        self.account({"oauthAccount": {"planDisplayName": "Max"}})
        os.utime(p, (T0 + 1, T0 + 1))
        again = d.read_account(self.root, ME, state, T0 + 60)
        self.assertEqual((again.kind, again.why), (d.UNREADABLE, "the account file is not JSON"))
        self.assertEqual(d.read_account(self.root, ME, state, T0 + d.ACCOUNT_EVERY_S).value["plan"]["value"], "Max")

    def refused_read_is_believed_inside_the_window_only(self, refuse):
        """A failure that is not a fact of the bytes (a refused read) is believed inside the window only, never by
        the file's size and time alone: put right with the same size and time, it is read again after five minutes."""
        p = self.account({"oauthAccount": {"planDisplayName": "Max"}})
        state = os.path.join(tempfile.mkdtemp(), "state")
        os.makedirs(state, mode=0o700)
        os.utime(p, (T0 + 2, T0 + 2))
        with refuse(p):
            self.assertIn("permission refused", d.read_account(self.root, ME, state, T0).why)
        self.assertIn("permission refused", d.read_account(self.root, ME, state, T0 + 60).why)
        self.assertEqual(d.read_account(self.root, ME, state, T0 + d.ACCOUNT_EVERY_S).value["plan"]["value"], "Max")

    @marks.unix_only("a file's 0 mode is a POSIX refusal; on Windows os.chmod sets the read-only flag alone, so the "
                     "file stays readable",
                     "a refused read by a file's 0 mode",
                     windows_twin="test_G15_1_a_refused_read_of_the_account_file_is_believed_inside_the_window_only")
    def test_G7_1_a_refused_read_of_the_account_file_is_believed_inside_the_window_only(self):
        if os.getuid() == 0:
            self.skipTest("root reads a file of mode 0: the refusal cannot be made as root")

        @contextlib.contextmanager
        def refuse(p):
            os.chmod(p, 0)
            try:
                yield
            finally:
                os.chmod(p, 0o600)
        self.refused_read_is_believed_inside_the_window_only(refuse)

    def test_G15_1_a_refused_read_of_the_account_file_is_believed_inside_the_window_only(self):
        """The same, on every system: the refusal is a stand-in at the reader's open, as Windows refuses a read."""
        real = open

        @contextlib.contextmanager
        def refuse(p):
            def opener(path, *a, **k):
                if os.path.normcase(os.path.abspath(path)) == os.path.normcase(os.path.abspath(p)):
                    raise PermissionError(13, "Access is denied")
                return real(path, *a, **k)
            with mock.patch.object(d, "open", opener, create=True):
                yield
        self.refused_read_is_believed_inside_the_window_only(refuse)

if __name__ == "__main__":
    import finish
    finish.main()
