"""API tests use sample sentences and a fake HTTPS connection."""

import io
import json
import sys
import unittest
from unittest.mock import patch
import ai_suggestions as ai


class ProviderTests(unittest.TestCase):
    prompt = 'Review these sentences for clarity and concision.\n[{"id":"draft.txt-123","text":"Test ⟦0⟧."}]'
    answer = '[{"id":"1","revision":"A test ⟦0⟧.","reason":"Clearer."}]'

    def test_mapping_and_validation(self):
        outgoing, mapping = ai.prepare(self.prompt)
        self.assertNotIn("draft.txt", outgoing)
        self.assertIn("⟦0⟧", outgoing)
        for text in ["other clipboard data", self.prompt.replace('"text"', '"file"')]:
            with self.assertRaises(ValueError):
                ai.prepare(text)
        for answer in [
            self.answer.replace('"1"', '"2"'),
            json.dumps(json.loads(self.answer) * 2),
            "Error",
        ]:
            with self.assertRaises(ValueError):
                ai.restore_ids(answer, mapping)
        self.assertEqual(ai.restore_ids(self.answer, mapping)[0]["id"], "draft.txt-123")

    @patch("ai_suggestions.http.client.HTTPSConnection")
    def test_provider_protocols(self, connect):
        conn = connect.return_value
        response = conn.getresponse.return_value
        response.status = 200
        for provider in ["openai", "anthropic"]:
            with self.subTest(provider=provider):
                if provider == "openai":
                    data = dict(
                        status="completed",
                        output=[
                            dict(type="reasoning"),
                            dict(
                                type="message", content=[dict(type="output_text", text=self.answer)]
                            ),
                        ],
                    )
                else:
                    data = dict(
                        stop_reason="end_turn", content=[dict(type="text", text=self.answer)]
                    )
                response.read.return_value = json.dumps(data).encode()
                outgoing, _ = ai.prepare(self.prompt)
                self.assertEqual(ai.generate(provider, "model", "fake", outgoing), self.answer)
                _, _, host, path = ai.PROVIDERS[provider]
                connect.assert_called_with(host, timeout=120)
                method, endpoint, raw, headers = conn.request.call_args.args
                self.assertEqual((method, endpoint), ("POST", path))
                body = json.loads(raw)
                self.assertNotIn(b"draft.txt", raw)
                if provider == "openai":
                    self.assertEqual(headers["Authorization"], "Bearer fake")
                    self.assertFalse(body["store"])
                    self.assertEqual(body["input"], outgoing)
                else:
                    self.assertEqual(headers["x-api-key"], "fake")
                    self.assertEqual(body["messages"][0]["content"], outgoing)
        response.status = 401
        with self.assertRaisesRegex(ValueError, "401"):
            ai.generate("openai", "model", "fake", outgoing)

    @patch("ai_suggestions.generate")
    def test_clipboard(self, generate):
        generate.return_value = self.answer
        for answer in ["n", "y"]:
            with (
                patch.object(sys, "platform", "darwin"),
                patch.object(sys, "argv", ["ai_suggestions.py", "openai"]),
                patch.object(sys, "stderr", io.StringIO()),
                patch.object(sys.stdin, "isatty", return_value=True),
                patch.dict(ai.os.environ, {"OPENAI_API_KEY": "fake"}),
                patch("builtins.input", return_value=answer),
                patch.object(ai.subprocess, "check_output", return_value=self.prompt.encode()),
                patch.object(ai.subprocess, "run") as copy,
            ):
                ai.main()
                if answer == "n":
                    generate.assert_not_called()
                    copy.assert_not_called()
                else:
                    generate.assert_called_once()
                    self.assertEqual(
                        json.loads(copy.call_args.kwargs["input"])[0]["id"], "draft.txt-123"
                    )
