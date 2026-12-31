"""Small synthetic documents. No Word installation or third-party modules required."""

from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from xml.dom import minidom
from zipfile import ZipFile, ZIP_DEFLATED

from editor import Library
from word_document import DOC, WORD


def fixture(body, settings=""):
    data = BytesIO()
    with ZipFile(data, "w", compression=ZIP_DEFLATED) as f:
        f.writestr(
            "[Content_Types].xml",
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>',
        )
        f.writestr(
            DOC,
            f'<w:document xmlns:w="{WORD}" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><w:body>{body}</w:body></w:document>',
        )
        f.writestr("word/settings.xml", f'<w:settings xmlns:w="{WORD}">{settings}</w:settings>')
        f.writestr("word/media/photo.png", b"test image bytes")
        f.writestr(
            "word/header1.xml",
            f'<w:hdr xmlns:w="{WORD}"><w:p><w:r><w:t>Header.</w:t></w:r></w:p></w:hdr>',
        )
        f.writestr("word/_rels/document.xml.rels", b"<Relationships/>")
    return data.getvalue()


def paragraph(t):
    return f"<w:p><w:r><w:t>{t}</w:t></w:r></w:p>"


def contents(path):
    with ZipFile(path) as package:
        assert package.testzip() is None
        with minidom.parseString(package.read(DOC)) as doc:
            return [
                "".join(
                    t.firstChild.data if t.firstChild else ""
                    for t in p.getElementsByTagNameNS(WORD, "t")
                )
                for p in doc.getElementsByTagNameNS(WORD, "p")
            ]


class Formats(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.data = self.root / "storage"
        self.lib = Library(self.data)
        self.word = self.root / "A test.DOCX"

    def open_word(self, body):
        self.word.write_bytes(fixture(body))
        return self.lib.open(self.word)

    def test_edit_and_preserve(self):
        r = self.open_word(
            """<w:p><w:pPr><w:pStyle w:val="Heading1"/></w:pPr><w:r><w:t>Findings</w:t></w:r></w:p>
        <w:p><w:r><w:t>We util</w:t></w:r><w:r><w:t>ized </w:t></w:r><w:r><w:rPr><w:b/></w:rPr><w:t>three</w:t></w:r><w:r><w:t> tests. Remove me. Stay here.</w:t></w:r></w:p>
        <w:tbl><w:tr><w:tc><w:p><w:r><w:rPr><w:i/></w:rPr><w:t>We utilized data.</w:t></w:r></w:p></w:tc></w:tr></w:tbl>"""
        )
        before = self.word.read_bytes()
        self.assertEqual(len(r.rows), 4)
        self.assertEqual(r.items[0]["section"], "Findings")
        self.assertEqual(r.items[0]["line"], 2)
        self.assertEqual(r.items[3]["sub"], "Table cell")
        for i in [0, 3]:
            r.decide(dict(id=r.rows[i].key, action="accept", text=r.items[i]["suggestion"]))
        r.decide(dict(id=r.rows[1].key, action="delete"))
        r = Library(self.data).open(self.word)
        self.assertEqual(self.word.read_bytes(), before)
        backup = Path(r.apply()["backup"]) / self.word.name
        self.assertEqual(backup.read_bytes(), before)
        self.assertEqual(
            contents(self.word), ["Findings", "We used three tests. Stay here.", "We used data."]
        )
        with ZipFile(self.word) as new, ZipFile(backup) as old:
            self.assertEqual(new.namelist(), old.namelist())
            for name in new.namelist():
                if name != DOC:
                    self.assertEqual(new.read(name), old.read(name))
            self.assertIn(b"<w:b/></w:rPr><w:t>three</w:t>", new.read(DOC))
            self.assertIn(b"<w:i/></w:rPr><w:t>We used data.", new.read(DOC))
        self.assertFalse(any(c["action"] in ("accept", "delete") for c in r.decisions.values()))

    def test_safe_word_features(self):
        r = self.open_word(
            """<w:p><w:r><w:t>We utilized </w:t></w:r><w:hyperlink r:id="rId4"><w:r><w:t>these data</w:t></w:r></w:hyperlink><w:r><w:t> here.</w:t></w:r></w:p>
        <w:p><w:ins><w:r><w:t>Tracked edit.</w:t></w:r></w:ins></w:p>
        <w:p><w:r><w:fldChar w:fldCharType="begin"/><w:t>Field.</w:t></w:r></w:p>
        <w:p><w:r><w:t>Inside field.</w:t><w:fldChar w:fldCharType="end"/></w:r></w:p>"""
            + paragraph("After.")
        )
        self.assertEqual(len(r.rows), 2)
        self.assertEqual(r.response()["skipped"], 3)
        item = r.items[0]
        self.assertEqual(item["tokens"], ["these data"])
        self.assertTrue(item["linked"])
        for action in ("accept", "delete"):
            with self.assertRaises(ValueError):
                r.decide(dict(id=item["id"], action=action, text="Without link."))
        r.decide(dict(id=item["id"], action="accept", text="We used ⟦0⟧ & more."))
        r.apply()
        self.assertEqual(
            contents(self.word),
            ["We used these data & more.", "Tracked edit.", "Field.", "Inside field.", "After."],
        )
        with ZipFile(self.word) as src:
            self.assertIn(b'r:id="rId4"', src.read(DOC))

    def test_repeats(self):
        r = self.open_word(paragraph("Same text. Same text.") + paragraph("Same text."))
        self.assertEqual(len(r.index), 3)
        r.decide(dict(id=r.rows[1].key, action="delete"))
        r.decide(dict(id=r.rows[2].key, action="accept", text="Third sentence."))
        r.apply()
        self.assertEqual(contents(self.word), ["Same text.", "Third sentence."])

    def test_many_changes_in_one_run(self):
        r = self.open_word(
            paragraph("First sentence. Second sentence. Third sentence. Last sentence.")
        )
        r.decide(dict(id=r.rows[0].key, action="accept", text="Start now."))
        r.decide(
            dict(id=r.rows[1].key, action="accept", text="The next sentence contains extra words.")
        )
        for row in r.rows[2:]:
            r.decide(dict(id=row.key, action="delete"))
        r.apply()
        self.assertEqual(
            contents(self.word), ["Start now. The next sentence contains extra words."]
        )

    def test_caption_and_markers(self):
        r = self.open_word(
            paragraph("Table 1. Descriptive statistics.") + paragraph("Price $5 &amp; tax.")
        )
        self.assertEqual(len(r.rows), 2)
        r.decide(dict(id=r.rows[1].key, action="accept", text="Cost < $5 & tax."))
        r.apply()
        self.assertEqual(
            contents(self.word), ["Table 1. Descriptive statistics.", "Cost < $5 & tax."]
        )

    def test_conflict_and_lock(self):
        r = self.open_word(paragraph("First. Keep."))
        r.decide(dict(id=r.rows[0].key, action="delete"))
        lock = self.root / ("~$" + self.word.name)
        lock.touch()
        with self.assertRaisesRegex(ValueError, "Close"):
            r.apply()
        lock.unlink()
        new = fixture(paragraph("First. Keep."), '<w:zoom w:percent="80"/>')
        self.word.write_bytes(new)
        with self.assertRaisesRegex(ValueError, "changed"):
            r.apply()
        self.assertEqual(self.word.read_bytes(), new)

    def test_invalid_documents(self):
        for bad in (
            b"bad zip",
            fixture(paragraph("Test."), "<w:trackRevisions/>"),
            fixture(paragraph("Test."), '<w:documentProtection w:enforcement="1"/>'),
        ):
            self.word.write_bytes(bad)
            with self.assertRaises(ValueError):
                self.lib.open(self.word)
            self.assertEqual(self.word.read_bytes(), bad)

    def test_text_encodings(self):
        for enc in ("utf-8", "utf-16-le", "utf-16-be"):
            p = self.root / (enc + ".txt")
            text = "\ufeffDr. Lee utilized a\r\n  café. Values were 3.5%.\r\n\r\nSame text. Same text.\r\n"
            p.write_bytes(text.encode(enc))
            r = self.lib.open(p)
            self.assertEqual(len(r.rows), 4)
            self.assertEqual(r.items[1]["line"], 2)
            r.decide(dict(id=r.rows[0].key, action="accept", text=r.items[0]["suggestion"]))
            r.apply()
            self.assertEqual(p.read_bytes(), text.replace("utilized", "used").encode(enc))

    def test_tex_snippet(self):
        p = self.root / "sample.tex"
        p.write_text(
            r"""% We utilized a test.
\section{Aims}
We utilized \emph{a test} and $x_{i}$ in Fig.~\ref{fig:1}. A second sentence.
\begin{equation} a=1 \end{equation}"""
        )
        r = self.lib.open(p)
        self.assertEqual(len(r.rows), 2)
        self.assertEqual(r.items[0]["section"], "Aims")
        self.assertIsNone(r.doc.pdf)
        r.decide(dict(id=r.rows[0].key, action="accept", text=r.items[0]["suggestion"]))
        previous = p.read_text()
        r.apply()
        self.assertEqual(p.read_text(), previous.replace("utilized \\emph", "used \\emph"))


if __name__ == "__main__":
    unittest.main()
