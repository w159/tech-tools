#!/usr/bin/env python3
"""atlas_todo audit A-054..A-057: corrupt registry fails closed, atomic join, probes outside locks,
unknown (None) pane liveness counts as live."""

import _test_isolation  # noqa: F401,E402  (redirects ~/.atlas to a tempdir)
import contextlib
import io
import json
import os
import tempfile
import time
import unittest
from unittest import mock

import atlas_faults
import atlas_launch
import atlas_todo as T


class Project(unittest.TestCase):
    def setUp(self):
        env = mock.patch.dict(os.environ)
        env.start()
        self.addCleanup(env.stop)
        for k in ("ATLAS_PROJECT_ROOT", "ATLAS_LEAD_NAME", "ATLAS_WORKER_NAME", "ATLAS_CHANNEL"):
            os.environ.pop(k, None)
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = os.path.realpath(self._tmp.name)
        os.makedirs(os.path.join(self.root, ".atlas", ".run"))
        getattr(T, "_REG_FAULTED", set()).clear()  # one fault per distinct corrupt content

    def write_registry(self, text):
        T._channels_path(self.root).write_text(text, encoding="utf-8")

    def write_board(self, items):
        T.board_path(self.root).write_text(
            json.dumps({"version": 1, "root": self.root, "updated_at": time.time(), "items": items}),
            encoding="utf-8",
        )

    def lock_depth_probe(self):
        """Patch _file_lock to count held locks; returns a list that probes append their depth to."""
        depth = [0]
        real = T._file_lock

        @contextlib.contextmanager
        def counting(*a, **kw):
            with real(*a, **kw):
                depth[0] += 1
                try:
                    yield
                finally:
                    depth[0] -= 1

        p = mock.patch.object(T, "_file_lock", counting)
        p.start()
        self.addCleanup(p.stop)
        return depth


class CorruptRegistryFailsClosed(Project):
    def test_reader_records_a_fault_and_may_post_denies(self):
        T.ensure_main(self.root)
        self.write_registry("{not json")
        with mock.patch.object(atlas_faults, "record") as rec:
            self.assertFalse(T.may_post(self.root, "proj@main/lead-a", "stranger"))
            T._reg_read(self.root)  # second read of the same content: still one fault
        self.assertEqual(rec.call_count, 1)
        self.assertEqual(rec.call_args.args[0], "atlas_todo.registry_corrupt")

    @unittest.skipIf(getattr(os, "geteuid", lambda: 0)() == 0, "needs a non-root user")
    def test_permission_error_is_unreadable_once_and_makes_no_copy(self):
        T.open_lead_channel(self.root, "lead-a", ["w1"])
        path = T._channels_path(self.root)
        path.chmod(0)
        self.addCleanup(path.chmod, 0o644)
        with mock.patch.object(atlas_faults, "record") as rec:
            T._reg_read(self.root)
            self.assertEqual(T.mark_finished(self.root, "w1", 0), 0)
            T.reap_channels(self.root)
            T.register_member(self.root, "w2")
            with self.assertRaises(T.ChannelRegistryUnreadable):
                T.open_lead_channel(self.root, "lead-b", [])
        self.assertEqual([c.args[0] for c in rec.call_args_list], ["atlas_todo.registry_unreadable"])
        self.assertIn("is unreadable", str(rec.call_args.args[1]))
        self.assertEqual(list(path.parent.glob("channels.json.corrupt-*")), [])

    def test_missing_registry_still_admits_unregistered_channels(self):
        self.assertTrue(T.may_post(self.root, "proj@main", "anyone"))

    def test_sweep_keeps_an_owned_item_when_the_registry_is_unreadable(self):
        old = time.time() - 10 * 86400
        self.write_board(
            [
                {
                    "id": "t1",
                    "content": "owned work",
                    "status": "pending",
                    "origin": "manual",
                    "owner": "worker-a",
                    "created_at": old,
                    "updated_at": old,
                }
            ]
        )
        self.write_registry("[1, 2")
        with mock.patch.object(atlas_faults, "record"):
            self.assertEqual(T.sweep(self.root, ttl_s=86400), 0)
        self.assertFalse(T.load(self.root)["items"][0].get("archived"))


class RegisterMemberIsAtomic(Project):
    def test_lookup_and_join_happen_under_the_registry_lock(self):
        T.open_lead_channel(self.root, "lead-a", [])
        chan = next(iter(c for c in T._reg_read(self.root)["channels"] if c.endswith("/lead-a")))
        real = T._reg_read
        modes = []

        def spy(root, strict=False):
            modes.append(strict)
            return real(root, strict)

        with mock.patch.object(T, "_reg_read", spy):
            self.assertEqual(T.register_member(self.root, "w1", channel=chan), chan)
        self.assertEqual(modes, [True])  # only _reg_update's strict read: no unlocked lookup
        self.assertIn("w1", [m["name"] for m in T.get_channel(self.root, chan)["members"]])

    def test_malformed_channel_is_not_treated_as_missing(self):
        T.open_lead_channel(self.root, "lead-a", [])
        reg = json.loads(T._channels_path(self.root).read_text())
        chan = next(n for n in reg["channels"] if n.endswith("/lead-a"))
        del reg["channels"][chan]["members"]
        self.write_registry(json.dumps(reg))
        with mock.patch.object(atlas_faults, "record") as rec:
            self.assertEqual(T.register_member(self.root, "w1", channel=chan), chan)
        self.assertEqual(rec.call_args.args[0], "atlas_todo.register_worker")
        after = json.loads(T._channels_path(self.root).read_text())["channels"]
        self.assertEqual(sorted(after), sorted(reg["channels"]))  # no replacement lead channel

    def test_failing_fault_log_is_reported_on_stderr(self):
        T.open_lead_channel(self.root, "lead-a", [])
        reg = json.loads(T._channels_path(self.root).read_text())
        chan = next(n for n in reg["channels"] if n.endswith("/lead-a"))
        del reg["channels"][chan]["members"]
        self.write_registry(json.dumps(reg))
        err = io.StringIO()
        with mock.patch.object(atlas_faults, "record", side_effect=OSError("disk full")):
            with contextlib.redirect_stderr(err):
                T.register_member(self.root, "w1", channel=chan)
        self.assertIn("disk full", err.getvalue())

    def test_missing_channel_opens_a_lead_channel(self):
        name = T.register_member(self.root, "w1", channel="gone", lead="lead-b")
        self.assertTrue(name.endswith("/lead-b"))
        self.assertIn("w1", [m["name"] for m in T.get_channel(self.root, name)["members"]])


class ProbesRunOutsideLocks(Project):
    def launch_item(self):
        old = time.time() - 10 * 86400
        return {
            "id": "t1",
            "content": "launched",
            "status": "in_progress",
            "origin": "dispatch",
            "owner": "w1",
            "launch": {"target": "herdr:p1"},
            "created_at": old,
            "updated_at": old,
        }

    def test_sweep_probes_launch_before_the_board_lock(self):
        self.write_board([self.launch_item()])
        depth = self.lock_depth_probe()
        seen = []
        with mock.patch.object(atlas_launch, "is_live", lambda t: seen.append(depth[0]) or True):
            T.sweep(self.root, ttl_s=1)
        self.assertEqual(seen, [0])

    def test_carry_over_probes_launch_before_the_board_lock(self):
        self.write_board([self.launch_item()])
        depth = self.lock_depth_probe()
        seen = []
        with mock.patch.object(atlas_launch, "is_live", lambda t: seen.append(depth[0]) or True):
            T.carry_over(self.root, "s-new")
        self.assertEqual(seen, [0])

    def test_reap_probes_pids_and_panes_before_the_registry_lock(self):
        T.open_lead_channel(self.root, "lead-a", [])

        def mark(reg):
            for c in reg["channels"].values():
                if c.get("kind") == "lead":
                    c["members"] = [{"name": "seat", "role": "subagent", "pid": 4242, "pane_id": "%7"}]

        T._reg_update(self.root, mark)
        depth = self.lock_depth_probe()
        seen = []
        with mock.patch.object(T, "_pid_probe", lambda pid: seen.append(("pid", depth[0])) or T._GONE):
            T.reap_channels(self.root, pane_live=lambda p: seen.append(("pane", depth[0])) or False)
        self.assertEqual(seen, [("pid", 0), ("pane", 0)])


class UnknownLivenessCountsAsLive(Project):
    def test_reap_keeps_a_channel_whose_pane_probe_is_unknown(self):
        T.open_lead_channel(self.root, "lead-a", [])

        def mark(reg):
            for c in reg["channels"].values():
                if c.get("kind") == "lead":
                    c["last_activity"] = 0
                    c["members"] = [{"name": "seat", "role": "subagent", "pane_id": "%7"}]

        T._reg_update(self.root, mark)
        self.assertEqual(T.reap_channels(self.root, pane_live=lambda p: None)["reaped"], 0)
        self.assertEqual(T.reap_channels(self.root, pane_live=lambda p: False)["reaped"], 1)

    def test_sweep_and_carry_over_keep_a_launch_whose_probe_is_unknown(self):
        old = time.time() - 400 * 86400
        item = {
            "id": "t1",
            "content": "launched",
            "status": "in_progress",
            "origin": "dispatch",
            "owner": "w1",
            "launch": {"target": "herdr:p1"},
            "session_id": "s-old",
            "created_at": old,
            "updated_at": old,
        }
        self.write_board([item])
        with mock.patch.object(atlas_launch, "is_live", lambda t: None):
            self.assertEqual(T.sweep(self.root, ttl_s=1), 0)
            T.carry_over(self.root, "s-new")
        kept = T.load(self.root)["items"][0]
        self.assertFalse(kept.get("archived"))


if __name__ == "__main__":
    unittest.main()
