"""Read active main-text prose and leave all TeX markup outside editable spans."""

import re, hashlib
from pathlib import Path
from dataclasses import dataclass


def digest(s):
    return hashlib.sha256(s.encode()).hexdigest()


def clean(s):
    return " ".join(s.split())


FILES = {
    "abstract": "Abstract",
    "intro_revised": "Introduction",
    "results_revised": "Results",
    "discussion": "Discussion",
    "methods_revised": "Methods",
    "methods_mee": "Methods",
    "availability": "Availability",
    **{"fig" + str(i): "Figure " + str(i) for i in range(1, 7)},
}


@dataclass
class Sentence:
    file: str
    section: str
    sub: str
    paragraph: int
    start: int
    end: int
    raw: str
    uid: str = ""

    @property
    def key(self):
        return self.uid or self.file + "-" + digest(clean(self.raw))[:20]


def extract(name, text):
    # Keep offsets into the unmodified source, including text wrapped across lines.
    mask = list(text)
    exclude = r"(?m)^[ \t]*%[^\n]*|(?<!\\)%[^\n]*|\\(?:begin|end)\{(?:figure|samepage)\}(?:\[t\])?|\\(?:mainfigure|label|input)\{[^}]*\}|\\FloatBarrier|\\caption(?:\[[^\n]*?\])?\{"

    def blank(a, b):
        mask[a:b] = " " * (b - a)

    for m in re.finditer(exclude, text):
        blank(*m.span())
    heads = [(0, "")]
    for m in re.finditer(r"\\(?:sub)?section\*?\{([^}]+)\}", text):
        heads.append((m.start(), m[1]))
        blank(*m.span())
    if name.startswith("fig"):
        for m in re.finditer(r"\\textbf\{([^{}\n]*(?:\\val\{[^}]+\}[^{}\n]*)*)\}(,)?", text):
            if m[2]:
                blank(*m.span())
                heads.append((m.start(), "Panel " + m[1].replace("--", "–")))
            else:
                blank(m.start(), m.start(1))
                blank(m.end(1), m.end())
                heads.append((m.start(), "Caption title"))
        i = text.rfind("}\\label{fig:")
        if i >= 0:
            blank(i, i + 1)
    # Hide punctuation in macros and math before splitting.
    for m in re.finditer(
        r"\\begin\{equation\}.*?\\end\{equation\}|\$[^$]*\$|\\[A-Za-z]+\{[^{}]*\}",
        "".join(mask),
        re.S,
    ):
        mask[m.start() : m.end()] = "@" * (m.end() - m.start())
    # A display equation can complete a sentence (e.g. the gradient definition).
    for m in re.finditer(r"\\begin\{equation\}.*?\\end\{equation\}", text, re.S):
        if re.search(r"\.\s*\\label", m[0]):
            mask[m.end() - 1] = "."
    masked = "".join(mask)
    last = 0
    par = 0
    for m in re.finditer(r"(?<=[.!?])(?=\s|$)|\n[ \t]*\n|\Z", masked):
        if m.start() <= last:
            continue
        block = masked[last : m.start()]
        if re.search(r"\b(?:Figs?|Sim|vs|Eq|e\.g|i\.e)\.$", block):
            continue
        a = last + len(block) - len(block.lstrip())
        b = last + len(block.rstrip())
        if a < b:
            raw = text[a:b]
            if "%" in re.sub(r"\\%", "", raw) or "\\input{" in raw:
                raise ValueError(raw)
            if raw == r"\centering":
                last = m.start()
                continue
            yield Sentence(
                name,
                FILES[name],
                max((h for h in heads if h[0] <= a), key=lambda x: x[0])[1],
                par,
                a,
                b,
                raw,
            )
        last = m.start()
        if m[0].startswith("\n"):
            par += 1


def corpus(files):
    rows = []
    for name, text in files.items():
        part = list(extract(name, text))
        if name == "methods_mee":
            pos = next(
                (
                    i
                    for i, r in enumerate(rows)
                    if r.file == "methods_revised"
                    and r.sub not in ("Study design", "Datasets and cohorts")
                ),
                len(rows),
            )
            rows[pos:pos] = part
        else:
            rows.extend(part)
    return rows


def sources(root):
    return {n: (root / "sec" / "nmi" / (n + ".tex")).read_text() for n in FILES}


# Protect exact source, including equations and commands, while resolving their printed values.
TOKEN = re.compile(
    r"\\begin\{equation\}.*?\\end\{equation\}|\$[^$]*\$|\\[a-zA-Z]+\{[^{}]*\}|\\[%&_$#]|~|--", re.S
)


def tokenize(text):
    bits = TOKEN.split(text)
    tags = TOKEN.findall(text)
    parts = []
    for i, bit in enumerate(bits):
        parts.append(bit)
        if i < len(tags):
            parts.append("⟦" + str(i) + "⟧")
    return clean("".join(parts)), tags


if __name__ == "__main__":
    import sys

    rows = corpus(sources(Path(sys.argv[1])))
    for i, r in enumerate(rows):
        print(i, r.file[:3], tokenize(r.raw)[0])


def lookups(root, aux=None):
    result = {"~": "\u00a0", "--": "–", r"\%": "%", r"\&": "&"}
    for path in [
        "analysis/out/numbers.tex",
        "sec/nmi/figure_values.tex",
        "analysis/out/si_refs.tex",
    ]:
        for kind, key, value in re.findall(
            r"\\@namedef\{llmsurv@(\w+)@([^}]+)\}\{(.*)\}", (root / path).read_text()
        ):
            if kind == "val":
                result[r"\val{" + key + "}"] = value
            else:
                typ, word = (
                    ("SItab", "Supplementary Table ")
                    if kind == "sitab"
                    else ("SIfig", "Supplementary Fig. ")
                )
                result["\\" + typ + "{" + key + "}"] = word + value
                result["\\" + typ + "n{" + key + "}"] = value
    if aux is None:
        aux = root / "build" / "main.aux"
    if aux.exists():
        for tag, key, n in re.findall(
            r"\\(bibcite|newlabel)\{([^}]+)\}\{\{([^}]+)\}", aux.read_text()
        ):
            result[("cite:" if tag == "bibcite" else "ref:") + key] = n
    return result


def printed(tag, lut):
    cmd, _, key = tag.partition("{")
    key = key[:-1]
    if cmd == r"\begin":
        lbl = re.search(r"\\label\{([^}]+)\}", tag)
        return "[Equation " + lut.get("ref:" + lbl[1], lbl[1]) + "]" if lbl else "[Equation]"
    if cmd == r"\cite":
        return " [" + ", ".join(lut.get("cite:" + k, k) for k in key.split(",")) + "]"
    if cmd in (r"\ref", r"\eqref"):
        v = lut.get("ref:" + key, key)
        return "(" + v + ")" if cmd == r"\eqref" else v
    if cmd == r"\todo":
        return "[Author note]"
    if cmd in (r"\textit", r"\url"):
        return key
    val = lut.get(tag, tag)
    val = re.sub(r"\\val\{[^}]+\}", lambda m: lut.get(m[0], m[0]), val)
    for a, b in [
        ("\\%", "%"),
        ("--", "–"),
        ("$-$", "−"),
        ("$", ""),
        (r"\pm", "±"),
        (r"\rho", "ρ"),
        (r"\alpha", "α"),
        (r"\times", "×"),
        (r"\,", " "),
        (r"\le", "≤"),
        (r"\ge", "≥"),
        (r"\textit{P}", "P"),
        (r"\mathrm{P}", "P"),
        (r"\dots", "…"),
        (r"\tau", "τ"),
        (r"\mid", "|"),
    ]:
        val = val.replace(a, b)
    return clean(val) if val.strip() else val


MARKER = re.compile(r"⟦([0-9]+)⟧")


def check_markers(text, tags, removed=None):
    """Only an explicitly confirmed subset may be absent. Keep original indices."""
    expected = [f"⟦{i}⟧" for i in range(len(tags))]
    kept = [m[0] for m in MARKER.finditer(text)]
    present = set(kept)
    if kept != [key for key in expected if key in present] or re.search(r"[⟦⟧]", MARKER.sub("", text)):
        raise ValueError("Keep highlighted items in order. Use Reset to restore them.")
    if removed is None:
        removed = []
    if removed != [key for key in expected if key not in present]:
        raise ValueError("Confirm exactly which highlighted items to remove in Edit.")


def restore(template, raw, removed=None):
    base, tags = tokenize(raw)
    if not isinstance(template, str) or not template.strip() or len(template) > 5000:
        raise ValueError("Enter a sentence of up to 5,000 characters.")
    template = clean(template)
    check_markers(template, tags, removed)
    if base == template:
        return raw
    plain = re.sub(r"⟦\d+⟧", "", template)
    if re.search(r"[⟦⟧{}\\$#~^_\x00-\x1f]", plain.replace(r"\,", "")):
        raise ValueError("Enter plain text only. LaTeX commands remain protected.")
    if not re.search("[a-zA-Z]", plain):
        raise ValueError("Enter a sentence.")
    template = (
        template.replace("%", r"\%")
        .replace("&", r"\&")
        .replace("–", "--")
        .replace("’", "'")
        .replace("‘", "`")
    )
    result = re.sub(r"⟦(\d+)⟧", lambda m: tags[int(m[1])], template)
    # Distinguish the optional caption title from the caption body.
    if re.search(r"\\(?!,|%|&)", TOKEN.sub("", result)):
        raise ValueError("Unrecognized LaTeX command.")
    return result


def deletion_spans(text, rows, deleted):
    """Keep adjoining text and paragraph breaks. Drop orphan caption labels."""
    spans = []
    for r in rows:
        if r.key not in deleted:
            continue
        a, b = r.start, r.end
        if r.sub == "Caption title":
            title = re.search(r"\\caption(\[[^\n]*\])\{", text)
            if not title or not text[:a].endswith(r"\textbf{") or text[b : b + 1] != "}":
                raise ValueError("Could not safely remove this caption title.")
            # Removing an optional short title lets LaTeX use the remaining caption.
            spans.append(title.span(1))
            a -= len(r"\textbf{")
            b += 1
        elif r.sub.startswith("Panel "):
            marker = re.search(r"\\textbf\{[^{}]+\},\s*$", text[:a])
            if marker and all(x.key in deleted for x in rows if x.sub == r.sub):
                a = marker.start()
        if spans and not text[spans[-1][1] : a].strip() and "\n\n" not in text[spans[-1][1] : a]:
            a = spans.pop()[0]
        spans.append((a, b))
    for a, b in spans:
        left = text.rfind("\n", 0, a) + 1
        tail = re.match(r"[ \t]*(\n|$)", text[b:])
        if text[b:].startswith(r"}\label{fig:"):
            a = len(text[:a].rstrip())
        elif tail and not text[left:a].strip():
            a, b = left, b + tail.end()
        elif tail:
            a = len(text[:a].rstrip(" \t"))
        else:
            b += re.match(r"[ \t]*", text[b:]).end()
            if not text[left:a].strip():
                a = left
        yield a, b, ""


def rewrite(files, rows, decisions):
    edits = {}
    deleted = {k for k, d in decisions.items() if d.get("action") == "delete"}
    for name in {r.file for r in rows if r.key in deleted}:
        section = [r for r in rows if r.file == name]
        edits[name] = list(deletion_spans(files[name], section, deleted))
    for r in rows:
        choice = decisions.get(r.key, {})
        if choice.get("action") != "accept":
            continue
        new = restore(choice["text"], r.raw, choice.get("removed"))
        if new == r.raw:
            raise ValueError("This revision matches the original. Choose Keep original.")
        group = edits.setdefault(r.file, [])
        group.append((r.start, r.end, new))
        if r.sub == "Caption title":
            m = re.search(r"\\caption\[([^\n]*)\]\{", files[r.file])
            if not m or clean(m[1]) != clean(r.raw).rstrip("."):
                raise ValueError("This short caption differs from its title. Check the source.")
            if "]" in new or "[" in new:
                raise ValueError("Avoid square brackets in a caption title.")
            group.append((m.start(1), m.end(1), new.rstrip(".")))
    out = {}
    for name, changes in edits.items():
        text = files[name]
        for a, b, value in sorted(changes, reverse=True):
            text = text[:a] + value + text[b:]
        out[name] = text
    return out
