"""Tests for bin/ws. Run: python3 -m unittest discover -s test

Each test builds a throwaway workspace with three small local repositories
(api, web, worker) and runs the real CLI against it.
"""

import importlib.machinery
import importlib.util
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

TEMPLATE = Path(__file__).resolve().parent.parent


def load_ws():
    loader = importlib.machinery.SourceFileLoader("ws", str(TEMPLATE / "bin" / "ws"))
    spec = importlib.util.spec_from_loader("ws", loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def sh(*args, cwd=None):
    subprocess.run(args, cwd=cwd, check=True, capture_output=True)


class Workspace(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.root = self.tmp / "workspace"
        (self.root / "bin").mkdir(parents=True)
        shutil.copy(TEMPLATE / "bin" / "ws", self.root / "bin" / "ws")
        remotes = self.tmp / "remotes"
        for name in ("api", "web", "worker"):
            src = self.tmp / "src" / name
            src.mkdir(parents=True)
            (src / "README.md").write_text(name)
            sh("git", "init", "-q", "-b", "main", cwd=src)
            sh("git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "init", cwd=src)
            sh("git", "add", ".", cwd=src)
            sh("git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "readme", cwd=src)
            sh("git", "clone", "-q", "--bare", str(src), str(remotes / f"{name}.git"))
        self.api_port = free_port()
        (self.root / "workspace.yaml").write_text(f"""
repos:
  api:
    url: {remotes / 'api.git'}
    port: {self.api_port}
    setup: echo "$DATABASE_URL" > .setup-done
    dev: exec python3 -m http.server $PORT --bind 127.0.0.1
    test: python3 -c "import sys; sys.exit(0)"
    env:
      DATABASE_URL: postgres://localhost:5432/store_api_{{db}}
    secrets: [PAYMENTS_TEST_KEY]
  web:
    url: {remotes / 'web.git'}
    port: {free_port()}
    test: python3 -c "import sys; sys.exit(0)"
    env:
      API_URL: http://localhost:{{api.port}}
  worker:
    url: {remotes / 'worker.git'}
guard:
  local_only: [DATABASE_URL, API_URL]
""")

    def tearDown(self):
        self.ws("dev", "stop", check=False)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def ws(self, *args, check=True, env=None):
        result = subprocess.run([sys.executable, str(self.root / "bin" / "ws"), *args],
                                capture_output=True, text=True, env={**os.environ, **(env or {})})
        if check and result.returncode != 0:
            self.fail(f"ws {' '.join(args)} failed:\n{result.stdout}{result.stderr}")
        return result

    def test_manifest_parser_reads_the_template_without_pyyaml(self):
        saved = sys.modules.get("yaml")
        sys.modules["yaml"] = None  # force the built-in parser
        try:
            data = load_ws().parse_yaml((TEMPLATE / "workspace.yaml").read_text())
        finally:
            sys.modules.pop("yaml")
            if saved is not None:
                sys.modules["yaml"] = saved
        self.assertEqual(list(data["repos"]), ["api", "web", "worker"])
        self.assertEqual(data["repos"]["api"]["port"], 3000)
        self.assertEqual(data["repos"]["api"]["url"], "git@github.com:your-org/store-api.git")
        self.assertEqual(data["repos"]["web"]["env"]["API_URL"], "http://localhost:{api.port}")
        self.assertEqual(data["requires"], ["node", "docker"])
        self.assertEqual(data["guard"]["local_only"], ["DATABASE_URL", "API_URL"])

    def test_sync_clones_and_never_touches_local_changes(self):
        self.ws("sync")
        for name in ("api", "web", "worker"):
            self.assertTrue((self.root / "apps" / name / "README.md").exists())
        (self.root / "apps" / "api" / "README.md").write_text("changed")
        out = self.ws("sync", "api").stdout
        self.assertIn("left alone", out)
        self.assertEqual((self.root / "apps" / "api" / "README.md").read_text(), "changed")
        self.assertIn("dirty", self.ws("status", "api").stdout)

    def test_task_gets_worktrees_ports_and_its_own_database(self):
        self.ws("sync")
        self.ws("task", "create", "Delivery date", "api", "web")
        task = self.root / ".worktrees" / "delivery-date"
        self.assertTrue((task / "api" / ".git").exists())
        self.assertTrue((task / "web" / ".git").exists())
        self.assertFalse((task / "worker").exists())
        branch = subprocess.run(["git", "-C", str(task / "api"), "branch", "--show-current"],
                                capture_output=True, text=True).stdout.strip()
        self.assertEqual(branch, "task/delivery-date")
        self.assertEqual((task / "api" / ".setup-done").read_text().strip(),
                         "postgres://localhost:5432/store_api_delivery_date")
        self.assertIn("delivery-date", self.ws("task", "list").stdout)

        sys.modules["yaml"] = None
        try:
            ws = load_ws()
            ws.ROOT, ws.TASKS = self.root, self.root / ".worktrees"
            env = ws.environment(ws.parse_yaml((self.root / "workspace.yaml").read_text()), "web", "delivery-date")
        finally:
            sys.modules.pop("yaml")
        self.assertEqual(env["API_URL"], f"http://localhost:{self.api_port + 100}")

    def test_task_remove_refuses_uncommitted_work(self):
        self.ws("sync")
        self.ws("task", "create", "t1", "api")
        (self.root / ".worktrees" / "t1" / "api" / "new.txt").write_text("work")
        refused = self.ws("task", "remove", "t1", check=False)
        self.assertNotEqual(refused.returncode, 0)
        self.assertIn("uncommitted changes in api", refused.stderr)
        self.assertTrue((self.root / ".worktrees" / "t1" / "api" / "new.txt").exists())
        self.ws("task", "remove", "t1", "--force")
        self.assertFalse((self.root / ".worktrees" / "t1").exists())

    def test_dev_starts_and_stops_the_stack(self):
        self.ws("sync")
        self.ws("dev", "start")
        for _ in range(50):
            try:
                socket.create_connection(("127.0.0.1", self.api_port), timeout=0.2).close()
                break
            except OSError:
                time.sleep(0.1)
        else:
            self.fail("api did not start")
        self.assertIn("running", self.ws("dev", "status").stdout)
        self.ws("dev", "stop")
        time.sleep(0.5)
        with self.assertRaises(OSError):
            socket.create_connection(("127.0.0.1", self.api_port), timeout=0.2).close()

    def test_test_runs_every_repo_and_reports_failures(self):
        self.ws("sync")
        self.assertIn("api          pass", self.ws("test").stdout)
        (self.root / "workspace.local.yaml").write_text(
            'repos:\n  web:\n    test: python3 -c "import sys; sys.exit(1)"\n')
        failed = self.ws("test", check=False)
        self.assertEqual(failed.returncode, 1)
        self.assertIn("web          FAIL", failed.stdout)

    def test_guard_refuses_a_database_that_is_not_local(self):
        self.ws("sync")
        (self.root / "workspace.local.yaml").write_text(
            "repos:\n  api:\n    env:\n      DATABASE_URL: postgres://db.prod.example.com/store\n")
        refused = self.ws("test", "api", check=False)
        self.assertNotEqual(refused.returncode, 0)
        self.assertIn("refused", refused.stderr)
        self.assertIn("db.prod.example.com", refused.stderr)

    def test_doctor_says_a_secret_is_set_without_printing_it(self):
        self.ws("sync")
        out = self.ws("doctor", env={"PAYMENTS_TEST_KEY": "s3cr3t-value"}).stdout
        self.assertIn("PAYMENTS_TEST_KEY is set", out)
        self.assertNotIn("s3cr3t-value", out)


if __name__ == "__main__":
    unittest.main()
