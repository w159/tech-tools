#!/usr/bin/env python3
"""Atlas Hindsight retain hook: send new project memory, findings and lessons to Hindsight.

Runs inside stop_tail after memory_capture, so the entries memory_capture just wrote
go out in the same Stop. Each Stop sends at most ATLAS_HINDSIGHT_SYNC_MAX changed items
(async on the server side), and a cursor in <root>/.atlas/.run/hindsight_sync.json keeps
already-sent items from going again. See scripts/atlas_hindsight.py.

Quiet and fail-open: does nothing unless Hindsight is enabled for Atlas, does nothing
for 120 s after the server was found down, never writes stdout.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
import atlas_env  # noqa: E402
import atlas_hook_guard  # noqa: E402
import atlas_paths  # noqa: E402

SYNC_WINDOW_SECONDS = 30  # at most one sync per 30 s per session


def main():
    import atlas_hindsight

    if not atlas_hindsight.enabled() or atlas_hindsight.is_marked_down():
        return 0  # cheapest exit first: off or known down costs no payload parse or file scan
    payload = atlas_hook_guard.read_payload()
    payload = payload if isinstance(payload, dict) else {}
    cwd = payload.get("cwd") or ""
    if not cwd or not payload.get("session_id"):
        return 0
    if not atlas_hook_guard.should_run(
        payload, "hindsight_sync", window_seconds=SYNC_WINDOW_SECONDS, kind="capture"
    ):
        return 0
    root = atlas_paths.project_root(cwd)
    if atlas_paths._is_non_project(root):
        return 0
    res = atlas_hindsight.stop_sync(root)
    if res.get("skipped") and res.get("skipped") != "off or down":
        atlas_hook_guard.fault("hindsight_sync", "retain skipped: %s" % res["skipped"], cwd)
    return 0


if __name__ == "__main__":
    atlas_env.apply_store_env()
    try:
        main()
    except Exception as exc:  # fail-open like every Stop hook
        atlas_hook_guard.fault("hindsight_sync", "hindsight_sync failed: %s" % exc)
    sys.exit(0)
