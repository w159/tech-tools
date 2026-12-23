"""Invented repos only. Never names or copies another project."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

import bench_projects as bp  # noqa: E402
import bench_task_mining as bm  # noqa: E402

SANDBOX = shutil.which("sandbox-exec") is not None

PROBE_TESTS = """
import os, socket, unittest
from pathlib import Path

class T(unittest.TestCase):
    def test_no_token(self):
        self.assertNotIn("INVENTED_TOKEN", os.environ)

    def test_network(self):
        socket.create_connection(("127.0.0.1", PORT), timeout=2).close()

    def test_write_outside(self):
        Path(OUTSIDE).write_text("changed")

    def test_read_source_repo(self):
        Path(SOURCE).read_text()
"""


def git(repo, *args):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false",
                    "-c", "core.hooksPath=/dev/null", *args], cwd=repo, check=True, capture_output=True)


def commit(repo, files, message):
    for rel, text in files.items():
        path = repo / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    git(repo, "add", "-f", *files)
    git(repo, "commit", "-qm", message)
    return subprocess.run(["git", "rev-parse", "HEAD"], cwd=repo, capture_output=True, text=True).stdout.strip()


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name).resolve()
        self.repo = self.tmp / "shop"
        self.repo.mkdir()
        git(self.repo, "init", "-q")


class TaskFileTests(Base):
    def test_load_without_local_file_fills_defaults(self):
        stored = self.tmp / "repo.json"
        stored.write_text(json.dumps({"tasks": [{"id": "a"}]}))
        with mock.patch.object(bp, "LOCAL_TASKS", self.tmp / "absent.json"):
            (task,) = bp.load_tasks(stored)
        self.assertEqual((task["repo"], task["area"], task["kind"], task["runner"], task["workdir"], task["deps"]),
                         ("self", "atlas_core", "bugfix", "pytest", ".", []))

    def test_local_file_is_disableable_and_ids_unique(self):
        stored, local = self.tmp / "repo.json", self.tmp / "bench" / "tasks.json"
        stored.write_text(json.dumps({"tasks": [{"id": "a"}]}))
        local.parent.mkdir()
        local.write_text(json.dumps({"tasks": [{"id": "project-a-1", "repo": str(self.repo)}]}))
        with mock.patch.object(bp, "LOCAL_TASKS", local):
            self.assertEqual([t["id"] for t in bp.load_tasks(stored)], ["a", "project-a-1"])
            self.assertEqual([t["id"] for t in bp.load_tasks(stored, "none")], ["a"])
        with self.assertRaises(ValueError):
            bp.load_tasks(stored, stored)


class SnapshotTests(Base):
    def task(self, files, **extra):
        sha = commit(self.repo, files, "add the shop")
        return {"id": "project-a-1", "repo": str(self.repo), "parent": sha, "commit": sha, **extra}

    def test_secrets_are_removed_by_path(self):
        task = self.task({".env": "A=1", "web/.env.local": "B=2", ".env.example": "A=", "certs/tls.pem": "x",
                          "gcp-service-account.json": "{}", "src/credentials.py": "pass"})
        dest = bp.snapshot(task, self.tmp / "snap")
        self.assertEqual(bp.drop_secrets(dest),
                         [".env", "certs/tls.pem", "gcp-service-account.json", "web/.env.local"])
        self.assertTrue((dest / ".env.example").exists() and (dest / "src/credentials.py").exists())
        self.assertTrue((self.repo / ".env").exists())

    def test_writes_in_the_snapshot_leave_the_source_dependencies_alone(self):
        task = self.task({"a.py": "1"}, deps=["node_modules"])
        lib = self.repo / "node_modules" / "lib"
        lib.mkdir(parents=True)
        (lib / "index.js").write_text("original")
        (self.repo / "node_modules" / "linked").symlink_to(lib)  # absolute, as some installers write
        dest = bp.snapshot(task, self.tmp / "snap")
        bp.prepare_deps(task, dest)
        self.assertFalse((dest / "node_modules").is_symlink())
        for name in ("lib", "linked"):
            (dest / "node_modules" / name / "index.js").write_text("changed by " + name)
        self.assertEqual((lib / "index.js").read_text(), "original")


@unittest.skipUnless(SANDBOX, "sandbox-exec is macOS only")
class SandboxTests(Base):
    def test_no_token_no_network_no_writes_or_reads_outside(self):
        import socket

        server = socket.create_server(("127.0.0.1", 0))  # reachable without the sandbox, so a failure is the sandbox
        self.addCleanup(server.close)
        outside, source = self.tmp / "outside.txt", self.repo / "kept.txt"
        outside.write_text("original")
        source.write_text("private")
        body = (PROBE_TESTS.replace("PORT", str(server.getsockname()[1]))
                .replace("OUTSIDE", repr(str(outside))).replace("SOURCE", repr(str(source))))
        root = self.tmp / "snap"
        (root / "tests").mkdir(parents=True)
        (root / "tests" / "test_probe.py").write_text(body)
        with mock.patch.dict(os.environ, {"INVENTED_TOKEN": "s3cret"}):
            got = bp.run_tests({"repo": str(self.repo), "runner": "pytest"}, root, ["tests/test_probe.py"], 60)
        outcomes = {k.split("::")[-1]: v for k, v in got["outcomes"].items()}
        self.assertEqual(outcomes, {"test_no_token": "PASSED", "test_network": "FAILED",
                                    "test_write_outside": "FAILED", "test_read_source_repo": "FAILED"}, got["tail"])
        self.assertEqual(outside.read_text(), "original")

    def test_refuses_without_a_sandbox(self):
        with mock.patch.object(bp.shutil, "which", return_value=None):
            with self.assertRaises(bp.SandboxUnavailable):
                bp.run_tests({"repo": str(self.repo), "runner": "pytest"}, self.tmp, [], 5)


class MiningTests(Base):
    def test_areas_kinds_and_a_mined_feature_that_adds_its_source(self):
        self.assertEqual(bm.task_area(["app/db/migrations/1.py", "ui/a.tsx"]), "database")
        self.assertEqual(bm.task_area(["ui/a.tsx"]), "frontend")
        self.assertEqual(bm.task_area(["app/api.py"]), "backend")
        commit(self.repo, {"pyproject.toml": "[project]\nname='x'\n"}, "start")
        (self.repo / ".venv" / "bin").mkdir(parents=True)
        (self.repo / ".venv" / "bin" / "python").symlink_to(sys.executable)
        sha = commit(self.repo, {"cart.py": "def total():\n    return 0\n",
                                 "tests/test_cart.py": "def test_total():\n    pass\n"}, "feat: cart total")
        (found,) = bm.mine_project(self.repo)
        self.assertEqual((found["commit"], found["kind"], found["area"], found["runner"], found["deps"]),
                         (sha, "feature", "backend", "pytest", [".venv"]))


class ReportTests(unittest.TestCase):
    def test_json_report_outcomes(self):
        root = Path(os.path.realpath(tempfile.gettempdir()))
        data = {"testResults": [
            {"name": str(root / "a.test.ts"), "status": "failed", "assertionResults": [
                {"fullName": "a adds", "status": "passed"}, {"fullName": "a drops", "status": "failed"}]},
            {"name": str(root / "b.test.ts"), "status": "failed", "assertionResults": []},
        ]}
        self.assertEqual(bp.parse_json_report(data, root),
                         {"a.test.ts::a adds": "PASSED", "a.test.ts::a drops": "FAILED", "b.test.ts": "ERROR"})


if __name__ == "__main__":
    unittest.main()
