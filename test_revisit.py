"""Regressions for editing and suggesting against the current applied wording."""

from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from editor import Library, Server
from test_formats import fixture, paragraph, contents


class RevisitTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.lib = Library(self.root / "storage")

    def applied(self, suffix=".txt"):
        path = self.root / ("test" + suffix)
        sample = "We utilized 3 pencils. Another sentence."
        path.write_bytes(fixture(paragraph(sample)) if suffix == ".docx" else sample.encode())
        r = self.lib.open(path)
        r.decide(dict(id=r.rows[0].key, action="accept", text="We used 3 pencils."))
        r.apply(False)
        self.assertEqual(r.decisions[r.rows[0].key], dict(action="applied"))
        return r

    def test_new_suggestion_and_second_apply(self):
        for suffix in [".docx", ".txt", ".tex", ".md"]:
            with self.subTest(suffix=suffix):
                r = self.applied(suffix)
                path = r.doc.entry
                before = path.read_bytes()
                saved = r.path.read_bytes()
                key = r.rows[0].key
                revision = "We chose 3 pencils."
                data = dict(project=r.doc.id, version=r.version, provider="codex", ids=[key])
                handler = SimpleNamespace(server=SimpleNamespace(library=self.lib))
                with patch(
                    "editor.cli_suggestions.generate",
                    return_value=[dict(id=key, revision=revision)],
                ) as mock:
                    result = Server.generate(handler, data)
                    self.assertEqual(mock.call_args.args[1][0]["original"], "We used 3 pencils.")
                self.assertEqual(r.import_suggestions(result["items"])["imported"], 1)
                r = self.lib.refresh(r.doc.id)
                self.assertEqual(r.path.read_bytes(), saved)
                self.assertEqual(r.items[0]["suggestion"], revision)
                self.assertEqual(r.batch([key])[0]["original"], "We used 3 pencils.")
                r.decide(dict(id=key, action="accept", text=revision))
                self.assertEqual(path.read_bytes(), before)
                response = r.apply(False)
                self.assertEqual((Path(response["backup"]) / path.name).read_bytes(), before)
                self.assertEqual(r.decisions[r.rows[0].key], dict(action="applied"))
                self.assertEqual(r.items[0]["original"], revision)
                text = contents(path)[0] if suffix == ".docx" else path.read_text()
                self.assertEqual(text, revision + " Another sentence.")

    def test_undo_and_protect_pending(self):
        r = self.applied()
        key = r.rows[0].key
        before = r.doc.entry.read_bytes()
        for action in ["draft", "accept", "keep", "delete"]:
            r.decide(dict(id=key, action=action, text="We selected 3 pencils."))
            r = self.lib.refresh(r.doc.id)
            with self.assertRaises(ValueError):
                r.batch([key])
            with self.assertRaises(ValueError):
                r.import_suggestions([dict(id=key, revision="We bought 3 pencils.")])
            r.decide(dict(id=key, action="restore" if action == "delete" else "applied"))
            self.assertEqual(r.decisions[key], dict(action="applied"))
        with self.assertRaises(ValueError):
            r.decide(dict(id=r.rows[1].key, action="applied"))
        self.assertEqual(r.doc.entry.read_bytes(), before)

    def test_manual_proposal_and_protected_numbers(self):
        r = self.applied()
        key = r.rows[0].key
        r.import_suggestions([dict(id=key, revision="We chose 3 pencils.")])
        with self.assertRaises(ValueError):
            r.import_suggestions([dict(id=key, revision="We chose 4 pencils.")])
        r.import_suggestions([dict(id=key, revision="We selected 3 pencils.")])
        self.assertEqual(r.items[0]["suggestion"], "We selected 3 pencils.")
        self.assertEqual(r.decisions[key], dict(action="applied"))
