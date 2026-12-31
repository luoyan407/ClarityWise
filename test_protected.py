"""Manual removal permissions never extend to other tokens or imported suggestions."""
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import multipath
from documents import Document
from editor import Library, Review
from test_formats import DOC, contents, fixture, paragraph


class ProtectedRemoval(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.lib = Library(self.root / "reviews")

    def open_sample(self):
        path = self.root / "study.tex"
        path.write_text(r"Results were $x$ and $y$ in Fig.~\ref{fig:x}. Another sentence.")
        return self.lib.open(path)

    def test_only_exact_confirmations_and_original_order(self):
        r = self.open_sample()
        key = r.rows[0].key
        for act in ["draft", "accept"]:
            for text, removed in [
                ("See ⟦2⟧⟦3⟧.", None),
                ("See ⟦2⟧⟦3⟧.", ["⟦0⟧"]),
                ("See ⟦2⟧⟦3⟧.", ["⟦0⟧", "⟦2⟧"]),
                ("See ⟦2⟧⟦3⟧.", True),
                ("See ⟦3⟧⟦2⟧.", ["⟦0⟧", "⟦1⟧"]),
                ("See ⟦2⟧⟦2⟧⟦3⟧.", ["⟦0⟧", "⟦1⟧"]),
                ("See ⟦2⟧⟦3⟧⟦4⟧.", ["⟦0⟧", "⟦1⟧"]),
                ("See ⟦2⟧⟦3⟧⟦.", ["⟦0⟧", "⟦1⟧"]),
                (r"See \ref{fig:y}⟦2⟧⟦3⟧.", ["⟦0⟧", "⟦1⟧"]),
            ]:
                with self.subTest(act=act, text=text, removed=removed), self.assertRaises(ValueError):
                    r.decide(dict(id=key, action=act, text=text, removed=removed))
        self.assertFalse(r.decisions)
        # The literal digits alone would satisfy the numeric check on AI proposals.
        with self.assertRaises(ValueError):
            r.import_suggestions([dict(id=key, revision="See 0 and 1 in Fig.⟦2⟧⟦3⟧.")])

    def test_draft_adopt_restore_refresh_and_apply(self):
        r = self.open_sample()
        original = r.doc.entry.read_bytes()
        key = r.rows[0].key
        data = dict(id=key, text="See Fig.⟦2⟧⟦3⟧.", removed=["⟦0⟧", "⟦1⟧"])
        r.decide(dict(action="draft", **data))
        r = self.lib.refresh(r.doc.id)
        with self.assertRaises(ValueError):
            r.decide(dict(id=key, action="accept", text=data["text"]))
        r.decide(dict(action="accept", **data))
        r.decide(dict(action="delete", id=key))
        r.decide(dict(action="restore", id=key))
        r = self.lib.refresh(r.doc.id)
        self.assertEqual(r.doc.entry.read_bytes(), original)
        self.assertEqual(r.decisions[key]["removed"], data["removed"])
        result = r.apply(False)
        self.assertEqual(r.doc.entry.read_text(), r"See Fig.~\ref{fig:x}. Another sentence.")
        self.assertEqual((Path(result["backup"]) / "study.tex").read_bytes(), original)

    def test_multipath_value_and_reference(self):
        main = self.root / "main.tex"
        raw = r"Non-linear MultipathSurv had the highest mean Brier skill (\val{score}, Extended Data Fig.~\ref{fig:results})."
        for path in ["main.tex", "analysis/out/si_refs.tex", "sn-bibliography.bib",
                     "sec/nmi/figure_values.tex", *["sec/nmi/" + k + ".tex" for k in multipath.FILES]]:
            file = self.root / path
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text("")
        (self.root / "analysis/out/numbers.tex").write_text(r"\@namedef{llmsurv@val@score}{−0.057}")
        file = self.root / "sec/nmi/results_revised.tex"
        file.write_text(raw)
        r = Review(Document(main, True), self.lib.storage)
        item = r.items[0]
        self.assertEqual(item["tokens"][0], "−0.057")
        revision = item["original"].replace("⟦0⟧, ", "")
        with self.assertRaises(ValueError):
            multipath.restore(revision, raw)
        r.decide(dict(id=item["id"], action="accept", text=revision, removed=["⟦0⟧"]))
        self.assertEqual(file.read_text(), raw)
        r.apply(False)
        self.assertEqual(file.read_text(), raw.replace(r"\val{score}, ", ""))

    def test_apply_rechecks_confirmation(self):
        r = self.open_sample()
        k = r.rows[0].key
        r.decide(dict(id=k, action="accept", text="See ⟦1⟧⟦2⟧⟦3⟧.", removed=["⟦0⟧"]))
        r.decisions[k]["text"] = "Different text."
        with self.assertRaisesRegex(ValueError, "Confirm"):
            r.apply(False)

    def test_remove_all_markdown(self):
        path = self.root / "study.md"
        path.write_text("Read [a link](https://example.org) and $x$. More text.")
        r = self.lib.open(path)
        r.decide(dict(id=r.rows[0].key, action="accept", text="Read this.", removed=["⟦0⟧","⟦1⟧"]))
        r.apply(False)
        self.assertEqual(path.read_text(), "Read this. More text.")

    def test_word_identical_labels(self):
        path = self.root / "study.docx"
        def link(i):
            return f'<w:hyperlink r:id="rId{i}"><w:r><w:t>data</w:t></w:r></w:hyperlink>'
        path.write_bytes(fixture('<w:p><w:r><w:t>See </w:t></w:r>'+link(1)+
                                 '<w:r><w:t> and </w:t></w:r>'+link(2)+
                                 '<w:r><w:t> here.</w:t></w:r></w:p>'+paragraph("Other text.")))
        r = self.lib.open(path)
        r.decide(dict(id=r.rows[0].key, action="accept", text="Read ⟦1⟧ here.", removed=["⟦0⟧"]))
        r.apply(False)
        self.assertEqual(contents(path), ["Read data here.", "Other text."])
        with ZipFile(path) as archive:
            xml = archive.read(DOC)
            self.assertIn(b'r:id="rId2"', xml)
            self.assertNotIn(b'r:id="rId1"', xml)
