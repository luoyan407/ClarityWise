"""Refresh must not change source or saved review files."""

import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from editor import Library, save_json
from test_formats import fixture, paragraph


class RefreshTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.lib = Library(self.root / "reviews")

    def test_refresh_preserves_decisions(self):
        for suffix in [".txt", ".md", ".tex", ".docx"]:
            with self.subTest(suffix=suffix):
                path = self.root / ("study" + suffix)

                def write(text):
                    path.write_bytes(
                        fixture(paragraph(text)) if suffix == ".docx" else text.encode()
                    )

                original = "We utilized a test. Results were similar. Another sentence. We conducted interviews."
                write(original)
                r = self.lib.open(path)
                for row, act in zip(r.rows, ["accept", "keep", "delete", "draft"]):
                    r.decide(dict(id=row.key, action=act, text="We used a test."))
                self.assertEqual(len(r.decisions), 4)
                self.assertEqual(self.lib.refresh(r.doc.id).version, r.version)
                before = r.path.read_bytes()
                write("A new sentence. " + original)
                source = path.read_bytes()
                fresh = self.lib.refresh(r.doc.id)
                self.assertNotEqual(fresh.version, r.version)
                self.assertEqual(len(fresh.rows), 5)
                self.assertEqual(fresh.decisions, r.decisions)
                self.assertEqual(path.read_bytes(), source)
                self.assertEqual(r.path.read_bytes(), before)
                write(original.replace("Another sentence.", "A replacement sentence."))
                fresh = self.lib.refresh(r.doc.id)
                self.assertEqual(len(fresh.decisions), 3)
                self.assertNotIn(r.rows[2].key, fresh.decisions)
                self.assertEqual(r.path.read_bytes(), before)
                write(original)
                self.assertEqual(Library(self.lib.storage).refresh(r.doc.id).decisions, r.decisions)

    def test_refresh_external_edits_and_failure(self):
        path = self.root / "study.txt"
        path.write_text("We used a test. We used a test. No change.")
        r = self.lib.open(path)
        r.decide(dict(id=r.rows[0].key, action="delete"))
        path.write_text("A new first sentence. " + path.read_text())
        fresh = self.lib.refresh(r.doc.id)
        self.assertFalse(fresh.decisions)
        self.assertEqual(fresh.saved, r.saved)
        path.write_text("")
        with self.assertRaises(ValueError):
            self.lib.refresh(r.doc.id)
        self.assertIs(self.lib.active[r.doc.id], fresh)

    def test_reload_bank_and_other_session(self):
        path = self.root / "study.txt"
        path.write_text("We used a test. Another sentence.")
        r = self.lib.open(path)
        save_json(r.bank, {r.rows[0].key: ["We tested it.", "Shorter.", False]})
        updated = self.lib.refresh(r.doc.id)
        self.assertNotEqual(updated.version, r.version)
        self.assertEqual(updated.items[0]["suggestion"], "We tested it.")
        other = Library(self.lib.storage).open(path)
        other.decide(dict(id=r.rows[1].key, action="keep"))
        self.assertEqual(self.lib.refresh(r.doc.id).decisions, other.decisions)

    def test_included_tex(self):
        path = self.root / "main.tex"
        path.write_text("\\begin{document}\n\\input{section}\n\\end{document}\n")
        part = self.root / "section.tex"
        part.write_text("We used a test.")
        r = self.lib.open(path)
        r.decide(dict(id=r.rows[0].key, action="keep"))
        part.write_text("We used a test. We added a sentence.")
        fresh = self.lib.refresh(r.doc.id)
        self.assertEqual(fresh.decisions, r.decisions)
        self.assertEqual(len(fresh.rows), 2)
