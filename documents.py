"""Project entry points, protected markup and offset-based prose editing."""

import re
from collections import Counter
from pathlib import Path
import multipath
from word_document import WordDocument, LINK
from multipath import Sentence, clean, digest

EXT = {".docx", ".tex", ".md", ".markdown", ".txt"}
MARKER = multipath.MARKER
MATH = r"\$\$.*?\$\$|\$(?:\\.|[^$\n])+?\$|\\\(.*?\\\)|\\\[.*?\\\]"
TEX = re.compile(
    MATH + r"|\\(?:[a-zA-Z@]+\*?(?:\[[^\]]*\])*(?:\{(?:[^{}]|\{[^{}]*\})*\})*|.)|~|--", re.S
)
MD = re.compile(
    r"`+[^`\n]+`+|!?\[[^\]]*\]\([^\n]*?\)|https?://[^\s]+[\w/]|<[^>\n]+>|\*\*[^*\n]+\*\*|(?<!\w)[*_][^*_\n]+[*_](?!\w)|"
    + MATH,
    re.S,
)
ABBR = re.compile(
    r"\b(?:Figs?|Nos?|Eqs?|Drs?|Mr|Mrs|Ms|Prof|Sr|Jr|St|vs|et al|e\.g|i\.e|(?-i:[A-Z]))\.$", re.I
)
END = re.compile(r'[.!?]+[”’"\')\]]*(?=\s|$)|\r?\n[ \t]*\r?\n|\Z')
BLOCK = re.compile(
    r"""(?sx)
    (?<!\\)%[^\n]* |
    \\begin\{(?P<env>verbatim\*?|lstlisting|minted|table\*?|tabular\*?|longtable|thebibliography|comment|tikzpicture|equation\*?|align\*?|gather\*?|displaymath|math|matrix|multline\*?)\}.*?\\end\{(?P=env)\} |
    \\(?P<cmd>chapter|section|subsection|subsubsection|paragraph|input|include|begin|end|label|includegraphics|bibliography|bibliographystyle|title|author|date|usepackage|documentclass|addbibresource)\*?\s*(?:\[[^\]]*\]\s*)?\{(?P<arg>(?:[^{}]|\{[^{}]*\})*)\}(?:\[[^\]]*\])? |
    \\(?:newcommand|renewcommand|providecommand|def|newenvironment|setlength|DeclareMathOperator)\b[^\n]* |
    \\(?:item|maketitle|centering|noindent|par|clearpage|newpage|tableofcontents|printbibliography|FloatBarrier|appendix|smallskip|bigskip|medskip)\b(?:\[[^\]]*\])? |
    \\(?P<wrap>caption|abstract)\*?(?:\[[^\]]*\])?\{
"""
)
MD_BLOCK = re.compile(
    r"(?ms)\A---\r?\n.*?^---[ \t]*\r?$|^(?P<fence>[ \t]*(?:```+|~~~+))[^\n]*\n.*?(?:^(?P=fence)[ \t]*\r?$|\Z)|<!--.*?-->|^(?P<head>#{1,6})[ \t]+(?P<title>[^\n]+)|^[ \t]*(?:\|[^\n]*|\[[^\]]+\]:[^\n]*|(?:[-+*>]|\d+[.)])[ \t]+)|^ {4}[^\n]+"
)


def entry_path(value):
    path = Path(str(value).strip().strip("\"'")).expanduser()
    if not path.is_absolute():
        raise ValueError("Use a full path, starting with / or ~/")
    if path.is_dir():
        candidates = [
            p
            for p in path.iterdir()
            if not p.name.startswith((".", "~$")) and p.is_file() and p.suffix.lower() in EXT
        ]
        if (path / "main.tex").is_file():
            path = path / "main.tex"
        elif len(candidates) == 1:
            path = candidates[0]
        else:
            raise ValueError(
                "Paste the full path to one .txt, .docx, .tex or Markdown file in this folder."
            )
    if not path.is_file() or path.suffix.lower() not in EXT:
        raise ValueError("Choose an existing .txt, .docx, .tex or Markdown file.")
    if path.name.startswith("~$"):
        raise ValueError("Select the Word document, not its temporary lock file.")
    return path.resolve()


def read(path):
    try:
        return path.read_bytes().decode("utf-8")
    except UnicodeDecodeError as e:
        raise ValueError(f"Save {path.name} as UTF-8 text and reopen it.") from e


def sentence_spans(masked):
    """Offsets into the original string, including mixed line endings."""
    last = 0
    for match in END.finditer(masked):
        cut = match.start() if match[0].startswith(("\r", "\n")) else match.end()
        chunk = masked[last:cut]
        if (
            match[0] == "."
            and cut < len(masked)
            and (
                ABBR.search(chunk)
                or re.fullmatch(r"\s*(?:Table|Figure|Box|Section)\s+\d+\.", chunk, re.I)
            )
            and not re.match(r"[ \t]*\r?\n[ \t]*\r?\n", masked[cut : cut + 128])
        ):
            continue
        left = last + len(chunk) - len(chunk.lstrip())
        right = last + len(chunk.rstrip())
        last = match.end()
        if left < right and any(ch.isalpha() for ch in chunk):
            yield left, right


def preserve_breaks(raw, result):
    """Reuse existing soft line breaks near the same word when editing a wrapped sentence."""
    from difflib import SequenceMatcher

    old = list(re.finditer(r"\S+", raw))
    new = list(re.finditer(r"\S+", result))
    if max(len(old), len(new)) > 2500:
        return result
    matcher = SequenceMatcher(None, [m[0] for m in old], [m[0] for m in new])
    mapping = {i + k: j + k for i, j, n in matcher.get_matching_blocks() for k in range(n)}
    inserts = {}
    for i in range(1, len(old)):
        whitespace = raw[old[i - 1].end() : old[i].start()]
        if "\n" not in whitespace:
            continue
        j = mapping.get(i, mapping.get(i - 1, -1) + 1)
        if 0 < j < len(new) and result[new[j - 1].end() : new[j].start()] == " ":
            inserts[new[j].start()] = whitespace
    for pos, whitespace in sorted(inserts.items(), reverse=True):
        result = result[: pos - 1] + whitespace + result[pos:]
    return result


def closing(text, start, end):
    depth = 1
    for m in re.compile(r"\\.|%[^\n]*|[{}]").finditer(text, start, end):
        if m[0] == "{":
            depth += 1
        if m[0] == "}":
            depth -= 1
        if depth == 0:
            return m.start()
    raise ValueError("Unbalanced caption or abstract. Check the LaTeX source.")


class Document:
    def __init__(self, entry, legacy=False):
        self.entry = entry_path(entry)
        self.root = self.entry.parent
        self.legacy = legacy
        self.name = (
            "MultipathSurv"
            if legacy
            else self.root.name if self.entry.name == "main.tex" else self.entry.stem
        )
        self.tex = self.entry.suffix.lower() == ".tex"
        self.word = self.entry.suffix.lower() == ".docx"
        self.pattern = {".docx": LINK, ".tex": TEX, ".md": MD, ".markdown": MD}.get(
            self.entry.suffix.lower()
        )
        self.skipped = 0
        self.encoding = "utf-8"
        if self.entry.suffix.lower() == ".txt":
            with self.entry.open("rb") as source:
                bom = source.read(4)
            if bom.startswith(b"\xff\xfe"):
                self.encoding = "utf-16-le"
            elif bom.startswith(b"\xfe\xff"):
                self.encoding = "utf-16-be"
        self.pdf = None
        self.id = digest(str(self.entry))[:16]

    def relative(self, key):
        return "sec/nmi/" + key + ".tex" if self.legacy else key

    def path(self, key):
        p = self.root / self.relative(key)
        if p.resolve() != p or self.root not in p.resolve().parents:
            raise ValueError("Only regular files in this project can be edited.")
        return p

    def encoded(self, value):
        return value if isinstance(value, bytes) else value.encode(self.encoding)

    def check_writable(self):
        if self.word:
            name = self.entry.name
            if any(
                (self.root / lock).exists()
                for lock in ("~$" + name, "~$" + name[2:], ".~lock." + name + "#")
            ):
                raise ValueError("Close this document in Word or LibreOffice, then apply again.")

    def snapshot(self, overrides=None):
        overrides = overrides or {}
        if self.word:
            name = self.entry.name
            raw = overrides[name] if name in overrides else self.path(name).read_bytes()
            word = WordDocument(raw)
            rows = list(word.rows(name, sentence_spans))
            self.skipped = word.skipped
            keys = Counter(r.key for r in rows)
            for row in rows:
                if keys[row.key] > 1:
                    row.uid = f"{row.key}-{row.paragraph}-{row.start}-{word.stamp[:10]}"
            return {name: raw}, rows, word.stamp
        if self.legacy:
            files = {k: read(self.path(k)) for k in multipath.FILES}
            files.update(overrides)
            extras = [
                "main.tex",
                "analysis/out/numbers.tex",
                "analysis/out/si_refs.tex",
                "sec/nmi/figure_values.tex",
                "sn-bibliography.bib",
            ]
            self.pdf = self.entry.with_suffix(".pdf")
            return (
                files,
                multipath.corpus(files),
                digest(repr(files) + repr([read(self.root / f) for f in extras])),
            )
        files = {}
        rows = []
        section = self.entry.stem.replace("_", " ").capitalize() if not self.tex else "Main text"
        sub = ""
        count = 0

        def visit(name):
            nonlocal section, sub, count
            if name in files:
                return
            path = self.path(name)
            if name in overrides:
                text = overrides[name]
            elif self.encoding != "utf-8":
                text = path.read_bytes().decode(self.encoding)
            else:
                text = read(path)
            if "\x00" in text:
                raise ValueError("Use a UTF-8 text file.")
            files[name] = text
            lo = int(text.startswith("\ufeff"))
            hi = len(text)
            if self.tex:
                stripped = re.sub(r"(?<!\\)%[^\n]*", lambda m: " " * len(m[0]), text)
                start = re.search(r"\\begin\{document\}", stripped)
                if start:
                    lo = start.end()
                    if name == self.entry.name:
                        self.pdf = self.entry.with_suffix(".pdf")
                end = stripped.find(r"\end{document}", lo)
                if end >= 0:
                    hi = end

            def prose(a, b):
                nonlocal count
                part = text[a:b]
                if not part.strip():
                    return
                masked = self.pattern.sub(lambda m: "@" * len(m[0]), part) if self.pattern else part
                count += 1
                for left, right in sentence_spans(masked):
                    chunk = masked[left:right]
                    raw = part[left:right]
                    if self.tex and re.search(r"[{}%$#^_&\\]", chunk):
                        continue
                    if "⟦" in raw or "⟧" in raw:
                        continue
                    rows.append(Sentence(name, section, sub, count, a + left, a + right, raw))

            def scan(a, b):
                nonlocal section, sub
                pattern = BLOCK if self.tex else MD_BLOCK if self.pattern else None
                if not pattern:
                    return prose(a, b)
                while a < b:
                    m = pattern.search(text, a, b)
                    if not m:
                        break
                    prose(a, m.start())
                    a = m.end()
                    if not self.tex:
                        if m["head"]:
                            section = clean(m["title"]).strip("# ")
                        continue
                    cmd, arg = m["cmd"], m["arg"]
                    if cmd in ("chapter", "section"):
                        section, sub = clean(arg), ""
                    elif cmd in ("subsection", "subsubsection", "paragraph"):
                        sub = clean(arg)
                    elif cmd in ("include", "input") and not re.search(r"[\\#{}]", arg):
                        rel = Path(arg.strip())
                        if not rel.suffix:
                            rel = rel.with_suffix(".tex")
                        if rel.suffix.lower() != ".tex" or rel.is_absolute():
                            continue
                        child = self.root / rel
                        if not child.is_file():
                            child = path.parent / rel
                        if child.is_symlink() or self.root not in child.resolve().parents:
                            raise ValueError("An included file is outside the project folder.")
                        if child.is_file():
                            visit(str(child.resolve().relative_to(self.root)))
                    elif m["wrap"]:
                        old = section, sub
                        section, sub = ("Captions" if m["wrap"] == "caption" else "Abstract"), ""
                        end = closing(text, a, b)
                        scan(a, end)
                        a = end + 1
                        section, sub = old
                    elif cmd == "begin" and arg == "abstract":
                        section, sub = "Abstract", ""
                    elif cmd == "end" and arg == "abstract":
                        section, sub = "Main text", ""
                prose(a, b)

            scan(lo, hi)

        self.pdf = None
        visit(self.entry.name)
        # Repeated sentences get position-sensitive IDs. Never transfer a pending
        # deletion to a different occurrence after an external edit.
        keys = Counter(row.key for row in rows)
        for r in rows:
            if keys[r.key] > 1:
                r.uid = r.key + "-" + str(r.start) + "-" + digest(files[r.file])[:10]
        return files, rows, digest(repr(files))

    def tokens(self, raw):
        if self.legacy:
            return multipath.tokenize(raw)
        tags = []

        def protect(m):
            tags.append(m[0])
            return "⟦" + str(len(tags) - 1) + "⟧"

        return clean(self.pattern.sub(protect, raw) if self.pattern else raw), tags

    def restore(self, value, raw, removed=None):
        if self.legacy:
            return multipath.restore(value, raw, removed)
        base, tags = self.tokens(raw)
        value = clean(value)
        if not value or len(value) > 5000 or value == base:
            raise ValueError("Enter a different sentence of up to 5,000 characters.")
        multipath.check_markers(value, tags, removed)
        plain = MARKER.sub("", value)
        if re.search(r"[⟦⟧\x00-\x1f]", plain):
            raise ValueError("Invalid text or protected item.")
        if self.word and re.search(r"[\ue000\ue001\ufffe\uffff\ud800-\udfff]", plain):
            raise ValueError("This character cannot be written to Word.")
        if self.tex:
            if re.search(r"[{}\\$#~^_]", plain):
                raise ValueError("Use plain text and preserve the highlighted LaTeX.")
            value = value.replace("%", r"\%").replace("&", r"\&").replace("–", "--")
        result = MARKER.sub(lambda m: tags[int(m[1])], value)
        if not self.word and "\n" in raw:
            result = preserve_breaks(raw, result)
        return result

    def rewrite(self, files, rows, choices):
        if self.word:
            name = self.entry.name
            doc = WordDocument(files[name])
            list(doc.rows(name, sentence_spans))
            output = doc.rewrite(rows, choices, self.restore)
            return {name: output} if output is not None else {}
        if self.legacy:
            return multipath.rewrite(files, rows, choices)
        changes = {}
        for r in sorted(rows, key=lambda x: x.start, reverse=True):
            choice = choices.get(r.key, {})
            if choice.get("action") not in ("accept", "delete"):
                continue
            t = changes.get(r.file, files[r.file])
            a, b = r.start, r.end
            if choice["action"] == "delete":
                replacement = ""
                b += re.match("[ \t]*", t[b:]).end()
                if b == len(t) or t[b] in "\r\n":
                    left = t.rfind("\n", 0, a) + 1
                    if (
                        re.fullmatch(r"[ \t]*(?:[-+*>]|\d+[.)])[ \t]+", t[left:a])
                        and self.pattern is MD
                    ):
                        a = left
                    elif t[left:a].strip():
                        a = len(t[:a].rstrip(" \t"))
            else:
                replacement = self.restore(choice["text"], r.raw, choice.get("removed"))
            changes[r.file] = t[:a] + replacement + t[b:]
        return changes
