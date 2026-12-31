"""Exercise subscription routing without touching sign-ins or contacting providers."""

import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import cli_suggestions as cli
from editor import Library, Server

AUTH = {
    "codex": (0, "", "Logged in using ChatGPT\n"),
    "claude": (
        0,
        json.dumps(dict(loggedIn=True, authMethod="claude.ai", apiProvider="firstParty")),
        "",
    ),
}
BATCH = [dict(id="secret.tex-line", original="We utilized 3 pencils.")]
ITEM = dict(id="1", revision="We used 3 pencils.", reason="Shorter.")


class CLITests(unittest.TestCase):
    @patch("cli_suggestions.shutil.which", return_value="/fake/cli")
    def test_login_and_generation(self, which):
        for provider in ("codex", "claude"):

            def run(cmd, folder, env, prompt=None, timeout=0):
                self.assertNotIn("OPENAI_API_KEY", env)
                self.assertNotIn("ANTHROPIC_API_KEY", env)
                self.assertNotIn("CLAUDE_CODE_OAUTH_TOKEN", env)
                if not prompt:
                    return AUTH[provider]
                self.assertNotIn("secret.tex", prompt)
                self.assertIn("We utilized 3 pencils.", prompt)
                self.assertNotIn("pencils", repr(cmd))
                result = dict(suggestions=[ITEM])
                if provider == "claude":
                    self.assertEqual(cmd[cmd.index("--tools") + 1], "")
                    self.assertIn("--restricted", cmd)
                    self.assertIn("--strict-mcp-config", cmd)
                    self.assertNotIn("--bare", cmd)
                    result = dict(structured_output=result, is_error=False)
                else:
                    self.assertIn("--ephemeral", cmd)
                    self.assertIn("read-only", cmd)
                    schema = Path(cmd[cmd.index("--output-schema") + 1])
                    self.assertEqual(json.loads(schema.read_text()), cli.SCHEMA)
                return 0, json.dumps(result), ""

            with (
                self.subTest(provider=provider),
                patch.object(cli, "run", side_effect=run),
                patch.dict(
                    os.environ,
                    OPENAI_API_KEY="test",
                    ANTHROPIC_API_KEY="test",
                    CLAUDE_CODE_OAUTH_TOKEN="test",
                ),
            ):
                self.assertEqual(cli.generate(provider, BATCH), [dict(ITEM, id=BATCH[0]["id"])])

    @patch("cli_suggestions.shutil.which", return_value="/fake/cli")
    def test_auth_failure_blocks_request(self, which):
        for provider, out in [
            ("codex", "Logged in using an API key"),
            ("claude", '{"loggedIn":true,"authMethod":"apiKey"}'),
            ("claude", '{"loggedIn":false}'),
        ]:
            with patch.object(cli, "run", return_value=(0, out, "")) as run:
                with self.assertRaisesRegex(ValueError, "login"):
                    cli.generate(provider, BATCH)
                self.assertEqual(run.call_count, 1)
        with self.assertRaises(ValueError):
            cli.status("anything")
        with self.assertRaises(ValueError):
            cli.open_login("codex; anything")

    @patch("cli_suggestions.subprocess.run")
    @patch("cli_suggestions.shutil.which", return_value="/fake/cli")
    @patch("cli_suggestions.sys.platform", "darwin")
    def test_login_commands(self, which, run):
        for provider in cli.NAMES:
            self.assertTrue(cli.open_login(provider)["opened"])
            self.assertTrue(run.call_args.args[0][-1].endswith(cli.LOGIN[provider]))

    def test_claude_result_wrapper(self):
        text = json.dumps({"result": json.dumps({"suggestions": [ITEM]}), "is_error": False})
        self.assertEqual(cli.decode("claude", 0, text, ""), [ITEM])

    def test_invalid_results(self):
        for code, text in [
            (0, "private text"),
            (1, "private text"),
            (0, '{"is_error":true,"result":"private text"}'),
        ]:
            with self.assertRaises(ValueError) as err:
                cli.decode("claude", code, text, "private text")
            self.assertNotIn("private text", str(err.exception))
        self.assertEqual(cli.decode("codex", 0, '{"suggestions":[]}', ""), [])

    def test_deadline(self):
        with (
            patch.object(subprocess, "Popen") as popen,
            patch.object(cli.os, "killpg", create=True),
        ):
            process = popen.return_value.__enter__.return_value
            process.communicate.side_effect = [subprocess.TimeoutExpired("cmd", 1), (b"", b"")]
            with self.assertRaisesRegex(ValueError, "timed out"):
                cli.run(["cmd"], ".", {})


class SelectionTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name).resolve()
        self.path = root / "notes.txt"
        self.path.write_text("We utilized 3 pencils. We measured 4 objects.")
        lib = Library(root / "storage")
        self.r = lib.open(self.path)
        self.ids = [r.key for r in self.r.rows]
        self.req = dict(
            project=self.r.doc.id, provider="codex", version=self.r.version, ids=self.ids
        )
        self.handler = SimpleNamespace(server=SimpleNamespace(library=lib))

    def test_validated_batch(self):
        ok = dict(ITEM, id=self.ids[0])
        bad = dict(ITEM, id=self.ids[1])
        with patch.object(cli, "generate", return_value=[ok, bad]):
            self.assertEqual(Server.generate(self.handler, self.req), dict(items=[ok], rejected=1))
        self.assertFalse(self.r.bank.exists())
        self.assertFalse(self.r.path.exists())

    def test_reject_bad_scope(self):
        for ids in [[], ["fake"], self.ids * 2, ["fake"] * 26]:
            with self.assertRaises(ValueError):
                self.r.batch(ids)
        self.r.decide(dict(id=self.ids[0], action="keep"))
        with self.assertRaises(ValueError):
            self.r.batch(self.ids)

    def test_stale_generation(self):
        def changed(*args):
            self.path.write_text("New manuscript.")
            return []

        with patch.object(cli, "generate", side_effect=changed):
            with self.assertRaisesRegex(ValueError, "Refresh"):
                Server.generate(self.handler, self.req)
        with patch.object(cli, "generate") as generate:
            with self.assertRaisesRegex(ValueError, "Refresh"):
                Server.generate(self.handler, self.req)
            generate.assert_not_called()
