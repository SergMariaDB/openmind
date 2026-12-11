import importlib.util
from contextlib import nullcontext
import subprocess
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

root = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('upstream_server', root / 'script/upstream_server.py')


class UpstreamTest(unittest.TestCase):
    def setUp(self):
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        self.ns = vars(module)
        self.ns.update(owner="SergMariaDB", checkout=nullcontext)
        self.pr = dict(number=42, html_url="https://github.com/ohhmm/openmind/pull/42",
                       state="open", commits=1, title="Change",
                       head=dict(ref="feature", sha="abc", repo=dict(full_name="SergMariaDB/openmind")),
                       base=dict(ref="main", repo=dict(full_name="ohhmm/openmind")))
        self.request = self.ns["api"]
        self.api = self.ns["api"] = Mock()

    def test_project_gh_wrapper(self):
        with patch("subprocess.check_output", return_value=b"{}") as run:
            self.request("user")
            run.assert_called_once_with([str(root / "gh.sh"), "api", "--hostname", "github.com", "user"])

    def test_publication_and_retry(self):
        pushed = []
        def git(command, *args, **kwargs):
            if command == "ls-remote":
                return "abc refs/heads/feature" if pushed else ""
            if command == "push":
                pushed.append(args)
            return {"rev-list": "1", "rev-parse": "abc", "show": "abc", "log": "Change"}.get(command, "")

        self.ns["git"] = git
        account = dict(login="SergMariaDB")
        self.api.side_effect = [account, [], self.pr, self.pr, account, [self.pr], self.pr]
        for _ in range(2):
            self.assertEqual(self.ns["publish"](b"diff --git", "feature"), self.pr["html_url"])
        self.assertEqual(len(pushed), 1)
        self.assertEqual(sum(bool(call.kwargs) for call in self.api.call_args_list), 1)

    def test_auth_failure_before_checkout(self):
        self.api.side_effect = subprocess.CalledProcessError(1, "gh")
        git = self.ns["git"] = Mock()
        with self.assertRaisesRegex(ValueError, "login"):
            self.ns["publish"](b"diff", "feature")
        git.assert_called_once_with("check-ref-format", "refs/heads/feature")

    def test_create_and_verify(self):
        self.api.side_effect = [[], self.pr, self.pr]
        self.assertEqual(self.ns["upstream"]("abc", "Change", "Body", "feature"), self.pr["html_url"])
        self.assertEqual(self.api.call_args_list[1].kwargs,
                         dict(head="SergMariaDB:feature", base="main", title="Change", body="Body"))

    def test_retry(self):
        self.api.side_effect = [[self.pr], self.pr]
        self.assertEqual(self.ns["upstream"]("abc", "Change", "", "feature"), self.pr["html_url"])
        self.assertEqual(self.api.call_count, 2)

    def test_wrong_revision(self):
        self.api.side_effect = [[self.pr], self.pr]
        with self.assertRaises(ValueError):
            self.ns["upstream"]("other", "Change", "", "feature")

    def test_duplicate(self):
        self.api.return_value = [dict(self.pr, head=self.pr["base"])]
        with self.assertRaises(ValueError):
            self.ns["upstream"]("abc", "Change", "", "feature")
        self.api.assert_called_once()

    def test_wrong_base_or_count(self):
        for changes in (dict(commits=2), dict(state="closed"), dict(base=self.pr["head"])):
            self.api.side_effect = [[], self.pr, dict(self.pr, **changes)]
            with self.assertRaises(ValueError):
                self.ns["upstream"]("abc", "Change", "", "feature")


if __name__ == "__main__":
    unittest.main()
