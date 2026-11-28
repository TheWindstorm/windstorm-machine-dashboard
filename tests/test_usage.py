"""G7.2, G7.4: the transcripts' numbers. From each transcript under the person's Claude Code folder the collector
takes the usage numbers, the model's id and the time, and nothing else; no message text enters the index, the
snapshot or a view. It reads only what was added since its last run, a bounded amount per run."""
import json
import os
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import machine_guard  # noqa: E402,F401  first, so no test here reaches this machine

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import dashboard as d  # noqa: E402

ME = 4242
HOME = "/home/me"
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


class Planted(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.state = os.path.join(tempfile.mkdtemp(), "state")
        os.makedirs(self.state, mode=0o700)
        os.makedirs(os.path.join(self.root, "etc"))
        with open(os.path.join(self.root, "etc/passwd"), "w") as f:
            f.write(f"me:x:{ME}:{ME}::{HOME}:/bin/bash\n")

    def transcript(self, project, sid, records, append=False, raw_tail=""):
        folder = os.path.join(self.root, HOME.lstrip("/"), ".claude", "projects", project)
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, f"{sid}.jsonl")
        with open(path, "a" if append else "w") as f:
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
            with open(n) as f:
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
        with open(path, "a") as f:  # the line is finished, and one more is added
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
        with open(path, "a") as f:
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
        with open(os.path.join(self.state, "usage.json")) as f:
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
        self.assertEqual(sorted({os.path.basename(p) for p in OPENED} - {"state"}), ["passwd", "usage-answer.json"])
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
        self.assertEqual(len(os.listdir(os.path.join(self.state, "usage-ids"))), 2)
        v = self.read(now=T0 + 65).value
        self.assertEqual((v["days"][day]["claude-opus-5-5"]["output"], v["behind_bytes"]), (3, 0))
        self.assertEqual(kept, 100)

    def test_G7_4_past_fifty_sessions_the_answer_says_how_many_more(self):
        for i in range(53):
            self.transcript("-p", f"sid-{i}", [assistant(T0 + i, sid=f"sid-{i}")])
        v = self.read().value
        self.assertEqual((len(v["sessions"]), v["sessions_more"]), (50, 3))
        self.assertNotIn("sid-0", v["sessions"])  # the oldest are the ones left out

    def test_G7_3_no_read_opens_a_secret_file(self):
        self.transcript("-p", "sid-1", [assistant(T0)])
        for name in (".credentials.json", "settings.json"):
            p = os.path.join(self.root, HOME.lstrip("/"), ".claude", name)
            with open(p, "w") as f:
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


OPENED = []
WATCH = [False]


def _hook(event, args):
    if WATCH[0] and event in ("open", "os.listdir", "os.scandir") and args and isinstance(args[0], str):
        OPENED.append(args[0])


sys.addaudithook(_hook)


def tearDownModule():
    machine_guard.check()  # G14.3: a test that reached this machine fails the run


if __name__ == "__main__":
    import finish
    finish.main()
