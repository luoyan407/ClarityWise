from pathlib import Path
from tempfile import TemporaryDirectory
import unittest, shutil
from editor import Library, Review
from documents import Document


class TestClarity(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.data = self.root / "storage"
        self.lib = Library(self.data)
        self.main = self.root / "main.tex"
        self.note = self.root / "note.md"

    def test_markdown(self):
        self.note.write_bytes(
            b"---\r\ntitle: Draft\r\n---\r\n# Methods\r\nWe utilized [a tool](http://a.com) and \x60code\x60. Dr. Jones agreed.\r\n\r\n~~~\r\nIgnore me.\r\n~~~\r\n- First point.\r\n- Second point.\r\n"
        )
        r = self.lib.open(self.root)
        self.assertEqual(len(r.rows), 4)
        self.assertEqual(r.items[0]["section"], "Methods")
        with self.assertRaises(ValueError):
            r.decide(dict(id=r.rows[0].key, action="accept", text="No markers."))
        r.decide(dict(id=r.rows[0].key, action="accept", text=r.items[0]["suggestion"]))
        r.decide(dict(id=r.rows[2].key, action="delete"))
        old = self.note.read_bytes()
        response = r.apply()
        self.assertEqual((Path(response["backup"]) / self.note.name).read_bytes(), old)
        self.assertEqual(
            self.note.read_bytes(),
            old.replace(b"utilized", b"used").replace(b"- First point.", b""),
        )

    def test_isolation_undo(self):
        text = "This is a sentence. This is a sentence. Another sentence."
        for name in ["a.txt", "b.txt"]:
            (self.root / name).write_text(text)
        r = self.lib.open(self.root / "a.txt")
        self.assertEqual(len(r.index), 3)
        key = r.rows[0].key
        r.decide(dict(id=key, action="keep"))
        r.decide(dict(id=key, action="delete"))
        self.assertEqual(self.lib.open(self.root / "b.txt").decisions, {})
        r = Library(self.data).open(self.root / "a.txt")
        r.decide(dict(id=key, action="restore"))
        self.assertEqual(r.decisions[key]["action"], "keep")
        r.decide(dict(id=key, action="delete"))
        r.apply()
        self.assertEqual((self.root / "a.txt").read_text(), "This is a sentence. Another sentence.")
        self.assertEqual((self.root / "b.txt").read_text(), text)

    def test_conflict(self):
        self.note.write_text("Test one. Test two.")
        r = self.lib.open(self.note)
        r.decide(dict(id=r.rows[0].key, action="delete"))
        self.note.write_text("Updated independently.")
        with self.assertRaises(ValueError):
            r.apply()
        self.assertEqual(self.note.read_text(), "Updated independently.")

    def test_latex(self):
        self.main.write_text(
            r"""\documentclass{article}
\title{Ignore this}
\begin{document}
\begin{abstract}An abstract.\end{abstract}
\section{Introduction}
% \input{missing}
\input{sec/one}
\begin{figure}\centering
\caption[Short]{This is a caption. Another sentence.}\label{fig:one}
\end{figure}
\begin{table}Ignore this.\end{table}
\end{document} Nothing."""
        )
        (self.root / "sec").mkdir()
        part = self.root / "sec/one.tex"
        part.write_text(
            r"""We utilized $x = 0.3$ and \citep[see]{a,b}. As shown in Fig. 1, values changed.
\input{sec/two}"""
        )
        (self.root / "sec/two.tex").write_text("Nested prose.")
        r = self.lib.open(self.root)
        self.assertEqual(len(r.rows), 6)
        self.assertEqual(r.items[1]["suggestion"], "We used ⟦0⟧ and ⟦1⟧.")
        self.assertEqual(r.items[3]["file"], "sec/two.tex")
        self.assertEqual(r.items[4]["section"], "Captions")
        r.decide(
            dict(id=r.rows[1].key, action="accept", text="We used ⟦0⟧ and ⟦1⟧ for 50% of cases.")
        )
        r.apply(False)
        self.assertIn(
            r"We used $x = 0.3$ and \citep[see]{a,b} for 50\% of cases.", part.read_text()
        )

    def test_import(self):
        self.note.write_text("We tested 20 samples. Another sentence.")
        r = self.lib.open(self.note)
        key = r.rows[0].key
        with self.assertRaises(ValueError):
            r.import_suggestions([dict(id=key, revision="We studied 21 samples.")])
        r.import_suggestions([dict(id=key, revision="We studied 20 samples.")])
        self.assertFalse(r.decisions)
        self.assertEqual(
            Library(self.data).open(self.note).items[0]["suggestion"], "We studied 20 samples."
        )

    @unittest.skipUnless(shutil.which("latexmk"), "needs latexmk")
    def test_build(self):
        for bad in (True, False):
            self.main.write_text(
                r"\documentclass{article}\begin{document}We utilized a word. Another sentence."
                + (r"\undefinedcommand" if bad else "")
                + r"\end{document}"
            )
            r = Review(Document(self.main), self.data)
            r.decide(dict(id=r.rows[0].key, action="accept", text="We used a word."))
            if bad:
                with self.assertRaises(ValueError):
                    r.apply()
                self.assertIn("utilized", self.main.read_text())
                self.assertFalse(self.main.with_suffix(".pdf").exists())
            else:
                r.apply()
                self.assertIn("We used", self.main.read_text())
                self.assertTrue(self.main.with_suffix(".pdf").read_bytes().startswith(b"%PDF"))


if __name__ == "__main__":
    unittest.main()
