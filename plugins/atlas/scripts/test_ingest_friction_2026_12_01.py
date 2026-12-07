"""ingest-c: what Atlas counts and scores (Nov 2026 audit).

1. a user-role transcript entry is a prompt only when a person typed it;
2. the correction detector catches ordinary corrections and not ordinary talk;
3. the turn scorer trims a long reply to its head and tail and folds one read per atom;
4. the closing tally counts the run's dispatches from the DB, not board rows.
"""

import _test_isolation  # noqa: F401,E402  (redirects ~/.atlas to a tempdir)
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import atlas_db  # noqa: E402
import atlas_todo  # noqa: E402
import session_ingest  # noqa: E402
import turn_scoring  # noqa: E402

SID = "ingest-c-sess"


def _entry(uuid, content, **extra):
    obj = {
        "type": "user",
        "uuid": uuid,
        "sessionId": SID,
        "cwd": "/repo/app",
        "timestamp": "2026-12-01T12:00:00Z",
        "message": {"role": "user", "content": content},
    }
    obj.update(extra)
    return json.dumps(obj)


# (uuid, content, is_human_prompt)
SHAPES = [
    ("n1", "Stop hook feedback:\n[atlas] 2 open todo items", False),
    ("n2", "PreToolUse:Bash hook blocking error from command: x", False),
    ("n3", "<task-notification>\n<task-id>a1</task-id></task-notification>", False),
    ("n4", "<system-reminder>\nfoo\n</system-reminder>", False),
    ("n5", "[SYSTEM NOTIFICATION - background task finished]", False),
    ("n6", "This session is being continued from a previous conversation that ran out", False),
    ("n7", [{"type": "tool_result", "tool_use_id": "t1", "content": "ok"}], False),
    ("n8", "<local-command-stdout>done</local-command-stdout>", False),
    ("n9", "<command-name>/clear</command-name>", False),
    ("n10", '<wake kind="task" from="subagent">report attached</wake>', False),
    ("n11", '<teammate-message from="implementer-1">done</teammate-message>', False),
    ("h1", "Please wire the callback endpoint.", True),
    (
        "h2",
        "the Stop hook feedback: [atlas] says 2 open items but I closed them, why?",
        True,
    ),
    ("h3", '<wake from="human">please continue with the plan</wake>', True),
    ("h4", "the [atlas] plugin is slow to start", True),
]


class PromptCounts(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.tpath = os.path.join(self.tmp, f"{SID}.jsonl")
        with open(self.tpath, "w") as f:
            f.write("\n".join(_entry(u, c) for u, c, _ in SHAPES) + "\n")
        self.conn = atlas_db.connect(os.path.join(self.tmp, "atlas.db"))
        atlas_db.init(self.conn)

    def test_only_typed_prompts_are_counted(self):
        stats = session_ingest.ingest_transcript(
            self.tpath, conn=self.conn, session_id=SID
        )
        got = sorted(
            r[0] for r in self.conn.execute("SELECT uuid FROM user_prompts")
        )
        want = sorted(u for u, _, human in SHAPES if human)
        self.assertEqual(got, want)
        self.assertEqual(stats["prompts"], len(want))

    def test_sidechain_user_entry_is_not_a_prompt(self):
        with open(self.tpath, "w") as f:
            f.write(_entry("s1", "Explore the auth path", isSidechain=True) + "\n")
        session_ingest.ingest_transcript(self.tpath, conn=self.conn, session_id=SID)
        self.assertEqual(
            self.conn.execute("SELECT COUNT(*) FROM user_prompts").fetchone()[0], 0
        )


POSITIVE = [
    "no, I said X",
    "that's not what I asked",
    "you didn't do what I asked",
    "I already told you",
    "that's wrong",
    "stop doing that",
    "why did you change X",
    "don't do that again",
    "again, I want the table",
    "you missed X",
    "not like that",
]
NEGATIVE = [
    "no problem",
    "don't worry about it",
    "no rush",
    "that's not a problem",
    "why does X work this way?",
    "thanks, looks good",
    "please add a test",
]


def _is_correction(text):
    return any(s[0] == "user_correction" for s in session_ingest.detect_signals("user", text))


class CorrectionDetector(unittest.TestCase):
    def test_positives_are_corrections(self):
        missed = [t for t in POSITIVE if not _is_correction(t)]
        self.assertEqual(missed, [])

    def test_negatives_are_not(self):
        flagged = [t for t in NEGATIVE if _is_correction(t)]
        self.assertEqual(flagged, [])

    def test_precision_recall_on_fixtures(self):
        tp = sum(_is_correction(t) for t in POSITIVE)
        fp = sum(_is_correction(t) for t in NEGATIVE)
        self.assertEqual((tp, fp), (len(POSITIVE), 0))


class ScorerTrim(unittest.TestCase):
    def test_long_reply_keeps_first_and_last_line(self):
        lines = ["FIRST answer line"] + [f"filler line {i} " * 8 for i in range(400)] + ["LAST line"]
        reply = "\n".join(lines)
        state = {
            "request": "do it",
            "reply": reply,
            "earlier_user_messages": [],
        }
        out = turn_scoring._enforce_budget(state, 2000)
        self.assertLessEqual(turn_scoring._state_chars(out), 2000)
        self.assertTrue(out["reply"].startswith("FIRST answer line"))
        self.assertTrue(out["reply"].endswith("LAST line"))
        self.assertIn(turn_scoring.CUT_MARK, out["reply"])

    def test_tail_within_keeps_head_of_an_oversized_block(self):
        block = "HEAD\n" + "x" * 5000 + "\nTAIL"
        out = turn_scoring._tail_within([block], 500)
        self.assertLessEqual(len(out), 500)
        self.assertTrue(out.startswith("HEAD"))
        self.assertTrue(out.endswith("TAIL"))
        self.assertIn(turn_scoring.CUT_MARK, out)

    def test_short_reply_is_untouched(self):
        self.assertEqual(turn_scoring._tail_within(["a", "b"], 500), "a\n\nb")

    def test_literal_ask_is_the_single_covers_read_and_stable(self):
        def fold(covers):
            return turn_scoring._fold_answers(
                {
                    "literal_ask_delivered__covers_named_deliverable": {
                        "type": "noul",
                        "noul": covers,
                    }
                }
            )["literal_ask_delivered"]["noul"]

        self.assertEqual(fold(0.93), 0.93)
        self.assertEqual(fold(0.93), fold(0.93))
        qs = turn_scoring._questions_for({"request": "r", "reply": "p"})
        self.assertFalse([q for q in qs if q.startswith("literal_ask_delivered__")][1:])


class ClosingTally(unittest.TestCase):
    def test_counts_dispatches_from_db_with_empty_board(self):
        conn = atlas_db.connect()
        atlas_db.init(conn)
        sid = "tally-sess-1"
        pid = atlas_db.register_project(conn, tempfile.mkdtemp())
        rid = atlas_db.start_run(conn, pid, sid)
        for _ in range(4):
            atlas_db.log_dispatch(conn, rid, "atlas:implementer")
        conn.commit()
        conn.close()
        c = atlas_todo.counts({"items": []}, sid)
        self.assertEqual(c["dispatches"], 4)
        self.assertIn("4 dispatch rows", c["summary"])

    def test_no_run_falls_back_to_board_rows(self):
        board = {"items": [{"origin": "dispatch", "session_id": "nope-sess", "status": "pending", "content": "x"}]}
        self.assertEqual(atlas_todo.counts(board, "nope-sess")["dispatches"], 1)


if __name__ == "__main__":
    unittest.main()
