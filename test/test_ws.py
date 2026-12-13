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
            (src / ".gitignore").write_text(".setup-done\n.env\n")  # setup output and secrets are ignored, as in a real repo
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
    local_files: [.env]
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

    def test_manifest_parser_reads_the_supported_subset(self):
        data = load_ws().parse_manifest("""
requires:
- node            # list items at the key's indentation
- docker
repos:
  api:
    url: git@github.com:your-org/api.git
    port: 3000
    test: "echo a #b"   # a quoted hash is not a comment
    env: {}
    tags: ["a, b", c]
  worker: ~
guard:
  local_only: [DATABASE_URL, API_URL]
""")
        self.assertEqual(data["requires"], ["node", "docker"])
        api = data["repos"]["api"]
        self.assertEqual(api["url"], "git@github.com:your-org/api.git")
        self.assertEqual(api["port"], 3000)
        self.assertEqual(api["test"], "echo a #b")
        self.assertEqual(api["env"], {})
        self.assertEqual(api["tags"], ["a, b", "c"])
        self.assertIsNone(data["repos"]["worker"])
        self.assertEqual(data["guard"]["local_only"], ["DATABASE_URL", "API_URL"])

    def test_the_template_manifest_parses(self):
        data = load_ws().parse_manifest((TEMPLATE / "workspace.yaml").read_text())
        self.assertTrue(data["repos"])

    def test_local_override_can_drop_a_repo(self):
        (self.root / "workspace.local.yaml").write_text("repos:\n  worker: ~\n")
        self.ws("sync")
        self.assertFalse((self.root / "apps" / "worker").exists())
        self.assertTrue((self.root / "apps" / "api").exists())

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

        ws = load_ws()
        ws.ROOT, ws.TASKS = self.root, self.root / ".worktrees"
        env = ws.environment(ws.parse_manifest((self.root / "workspace.yaml").read_text()), "web", "delivery-date")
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

    def test_dev_records_the_stack_when_ps_is_not_available(self):
        self.ws("sync")
        tools = self.tmp / "tools"  # a PATH with everything dev needs except ps, as in a sandbox
        tools.mkdir()
        for name in ("sh", "git", "python3"):
            (tools / name).symlink_to(shutil.which(name))
        self.ws("dev", "start", env={"PATH": str(tools)})
        self.assertTrue((self.root / ".ws" / "run" / "main" / "api.pid").is_file())
        for _ in range(50):
            try:
                socket.create_connection(("127.0.0.1", self.api_port), timeout=0.2).close()
                break
            except OSError:
                time.sleep(0.1)
        else:
            self.fail("api did not start")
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

    def test_guard_refuses_before_starting_or_testing_any_repo(self):
        self.ws("sync")
        (self.root / "workspace.local.yaml").write_text(
            "repos:\n  web:\n    dev: exec python3 -m http.server $PORT --bind 127.0.0.1\n")
        remote = {"DATABASE_URL": "postgres://db.prod.example.com/store"}  # api's own value is local; web inherits this one
        refused = self.ws("dev", "start", check=False, env=remote)
        self.assertNotEqual(refused.returncode, 0)
        self.assertNotIn("started", refused.stdout)
        self.assertFalse((self.root / ".ws" / "run" / "main" / "api.pid").exists())
        refused = self.ws("test", check=False, env=remote)
        self.assertNotEqual(refused.returncode, 0)
        self.assertNotIn("--- api", refused.stdout)

    def test_doctor_says_a_secret_is_set_without_printing_it(self):
        self.ws("sync")
        (self.root / "apps" / "api" / ".env").write_text("X=1\n")
        out = self.ws("doctor", env={"PAYMENTS_TEST_KEY": "s3cr3t-value"}).stdout
        self.assertIn("PAYMENTS_TEST_KEY is set", out)
        self.assertNotIn("s3cr3t-value", out)

    def test_a_task_gets_a_copy_of_the_local_files(self):
        self.ws("sync")
        (self.root / "apps" / "api" / ".env").write_text("PAYMENTS_TEST_KEY=s3cr3t\n")
        out = self.ws("task", "create", "t1", "api").stdout
        self.assertIn("copied .env", out)
        self.assertNotIn("s3cr3t", out)
        self.assertEqual((self.root / ".worktrees" / "t1" / "api" / ".env").read_text(), "PAYMENTS_TEST_KEY=s3cr3t\n")

    def test_a_local_file_git_would_track_is_refused_and_the_task_undone(self):
        self.ws("sync")
        (self.root / "workspace.local.yaml").write_text("repos:\n  api:\n    local_files: [README.md]\n")
        refused = self.ws("task", "create", "t1", "api", check=False)
        self.assertNotEqual(refused.returncode, 0)
        self.assertIn("does not ignore README.md", refused.stderr)
        self.assertFalse((self.root / ".worktrees" / "t1").exists())
        branches = subprocess.run(["git", "-C", str(self.root / "apps" / "api"), "branch", "--list", "task/t1"],
                                  capture_output=True, text=True).stdout
        self.assertEqual(branches.strip(), "")

    def test_doctor_names_a_missing_local_file(self):
        self.ws("sync")
        out = self.ws("doctor", check=False).stdout
        self.assertIn("FAIL api: .env is in apps/api", out)
        (self.root / "apps" / "api" / ".env").write_text("X=1\n")
        self.assertIn("ok   api: .env is in apps/api", self.ws("doctor", check=False).stdout)

    def test_an_unusable_task_name_is_refused_and_deletes_nothing(self):
        self.ws("sync")
        self.ws("task", "create", "shipping", "web")
        work = self.root / ".worktrees" / "shipping" / "web" / "work.txt"
        work.write_text("uncommitted")
        self.assertNotEqual(self.ws("task", "create", "配送日", "api", check=False).returncode, 0)
        self.assertNotEqual(self.ws("task", "remove", "配送日", check=False).returncode, 0)
        self.assertTrue(work.exists())

    def test_a_reused_task_name_is_refused_before_creating_anything(self):
        self.ws("sync")
        self.ws("task", "create", "t1", "api")
        self.ws("task", "remove", "t1")
        again = self.ws("task", "create", "t1", "api", check=False)
        self.assertNotEqual(again.returncode, 0)
        self.assertIn("already exists in api", again.stderr)
        self.assertFalse((self.root / ".worktrees" / "t1").exists())

    def test_remove_can_delete_a_merged_task_branch(self):
        self.ws("sync")
        self.ws("task", "create", "t2", "api")
        out = self.ws("task", "remove", "t2", "--delete-branch").stdout
        self.assertIn("deleted", out)
        self.ws("task", "create", "t2", "api")

    def test_a_reused_process_id_is_never_killed(self):
        stranger = subprocess.Popen(["sleep", "30"], start_new_session=True)
        try:
            self.ws("sync")
            record = self.root / ".ws" / "run" / "main" / "api.pid"
            record.parent.mkdir(parents=True)
            record.write_text(f"{stranger.pid}\nMon Jan  1 00:00:00 2001\n")
            self.assertIn("stopped", self.ws("dev", "status").stdout)
            self.ws("dev", "stop")
            self.assertIsNone(stranger.poll())
        finally:
            stranger.kill()
            stranger.wait()

    def test_dev_stop_also_stops_programs_the_dev_command_left_behind(self):
        (self.root / "workspace.local.yaml").write_text(
            "repos:\n  api:\n    dev: python3 -m http.server $PORT --bind 127.0.0.1 >/dev/null 2>&1 & sleep 1\n")
        self.ws("sync")
        self.ws("dev", "start")
        time.sleep(2)  # the shell has exited; the server keeps running in its group
        socket.create_connection(("127.0.0.1", self.api_port), timeout=1).close()
        self.ws("dev", "stop")
        time.sleep(0.5)
        with self.assertRaises(OSError):
            socket.create_connection(("127.0.0.1", self.api_port), timeout=0.2).close()

    def test_dev_refuses_a_port_already_in_use(self):
        self.ws("sync")
        with socket.socket() as busy:
            busy.bind(("127.0.0.1", self.api_port))
            busy.listen()
            refused = self.ws("dev", "start", check=False)
        self.assertNotEqual(refused.returncode, 0)
        self.assertIn("already in use", refused.stderr)

    def test_guard_catches_hosts_without_a_scheme_and_in_each(self):
        self.ws("sync")
        for value in ("db.prod.example.com:5432/store", "postgres://localhost/x?host=db.prod.example.com",
                      "host=db.prod.example.com dbname=store"):
            (self.root / "workspace.local.yaml").write_text(
                f"repos:\n  api:\n    env:\n      DATABASE_URL: '{value}'\n")
            self.assertIn("refused", self.ws("test", "api", check=False).stderr, value)
        (self.root / "workspace.local.yaml").unlink()
        refused = self.ws("each", "--", "true", check=False,
                          env={"DATABASE_URL": "postgres://db.prod.example.com/store"})
        self.assertIn("refused", refused.stderr)

    def test_test_fails_when_nothing_ran(self):
        self.ws("sync")
        self.ws("task", "create", "t3", "api")
        nothing = self.ws("test", "--task", "t3", "worker", check=False)
        self.assertNotEqual(nothing.returncode, 0)
        self.assertIn("nothing to test", nothing.stderr)


if __name__ == "__main__":
    unittest.main()
