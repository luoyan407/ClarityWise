"""Read and update editable DOCX body text using only the Python standard library."""

from collections import defaultdict
from difflib import SequenceMatcher
from hashlib import sha256
from io import BytesIO
import re
from xml.dom import Node, minidom
from xml.parsers.expat import ExpatError
from zipfile import BadZipFile, ZipFile

from multipath import Sentence, clean

WORD = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
DOC = "word/document.xml"
XML = "http://www.w3.org/XML/1998/namespace"
LINK = re.compile("\ue000([^\ue000\ue001]*)\ue001")
MAX_XML = 32 * 1024 * 1024
MAX_PACKAGE = 256 * 1024 * 1024
SKIP = {
    "ins",
    "del",
    "moveFrom",
    "moveTo",
    "fldSimple",
    "fldChar",
    "instrText",
    "delText",
    "drawing",
    "object",
    "pict",
    "txbxContent",
    "sdt",
    "ruby",
    "sym",
    "commentReference",
    "commentRangeStart",
    "commentRangeEnd",
    "footnoteReference",
    "endnoteReference",
    "vanish",
    "webHidden",
    "smartTag",
    "customXml",
    "br",
    "cr",
    "tab",
    "noBreakHyphen",
    "softHyphen",
    "rPrChange",
    "pPrChange",
}
TOKEN = re.compile(r"\w+|\s+|[^\w\s]", re.UNICODE)


def elements(parent):
    return (child for child in parent.childNodes if child.nodeType == Node.ELEMENT_NODE)


def local(node):
    return node.localName if node.namespaceURI == WORD else ""


def inside(node, names):
    while node is not None:
        if local(node) in names:
            return True
        node = node.parentNode
    return False


def text_of(node):
    return "".join(c.data for c in node.childNodes if c.nodeType == Node.TEXT_NODE)


def xml_part(package, name):
    if package.getinfo(name).file_size > MAX_XML:
        raise ValueError("This Word XML part exceeds the 32 MiB review limit.")
    raw = package.read(name)
    if b"<!DOCTYPE" in raw.replace(b"\0", b"").upper():
        raise ValueError("Word XML with a document type declaration is unsupported.")
    return minidom.parseString(raw)


def style_names(package):
    if "word/styles.xml" not in package.namelist():
        return {}
    with xml_part(package, "word/styles.xml") as styles:
        result = {}
        for style in styles.getElementsByTagNameNS(WORD, "style"):
            for child in elements(style):
                if local(child) == "name":
                    result[style.getAttributeNS(WORD, "styleId")] = child.getAttributeNS(
                        WORD, "val"
                    )
        return result


def para_style(p, styles):
    for child in elements(p):
        if local(child) != "pPr":
            continue
        for prop in elements(child):
            if local(prop) == "pStyle":
                key = prop.getAttributeNS(WORD, "val")
                return styles.get(key, key)
    return ""


def get_text(p):
    """Map text offsets to individual w:t elements, keeping links indivisible."""
    chunks = []
    spans = []
    cursor = 0
    for child in elements(p):
        tag = local(child)
        if tag == "hyperlink":
            value = "".join(text_of(n) for n in child.getElementsByTagNameNS(WORD, "t"))
            if "\ue000" in value or "\ue001" in value:
                return None
            chunks.append("\ue000" + value + "\ue001")
            cursor += len(value) + 2
        elif tag == "r":
            for node in elements(child):
                if local(node) in {"rPr", "lastRenderedPageBreak"}:
                    continue
                if local(node) != "t" or any(c.nodeType != Node.TEXT_NODE for c in node.childNodes):
                    return None
                value = text_of(node)
                if "\ue000" in value or "\ue001" in value:
                    return None
                if value:
                    spans.append((cursor, cursor + len(value), node))
                    chunks.append(value)
                    cursor += len(value)
        elif tag not in {"pPr", "proofErr", "bookmarkStart", "bookmarkEnd", "permStart", "permEnd"}:
            return None
    return "".join(chunks), spans


def set_text(node, value):
    if value != value.strip():
        node.setAttributeNS(XML, "xml:space", "preserve")
    node.firstChild.data = value


def splice(spans, start, end, replacement):
    """Change only runs touched by the edit. Keep original run properties."""
    if start == end:
        # Insertions at a boundary inherit the run of the following word.
        choices = [item for item in spans if item[0] <= start <= item[1]]
        if not choices:
            raise ValueError("The change touches a protected Word element.")
        left, right, node = choices[-1]
        value = text_of(node)
        i = start - left
        set_text(node, value[:i] + replacement + value[i:])
        return
    used = 0
    for a, b, node in spans:
        lo = max(start, a)
        hi = min(end, b)
        if lo >= hi:
            continue
        value = text_of(node)
        set_text(node, value[: lo - a] + (replacement if not used else "") + value[hi - a :])
        used += hi - lo
    if used != end - start:
        raise ValueError("Keep the Word hyperlink in place or edit this sentence in Word.")


def plain_edits(before, after, offset):
    if before == after:
        return
    if max(len(before), len(after)) > 5000:
        raise ValueError("This Word edit exceeds the 5,000 character limit.")
    x = TOKEN.findall(before)
    y = TOKEN.findall(after)
    offsets = [offset]
    for word in x:
        offsets.append(offsets[-1] + len(word))
    for op, i, j, k, l in SequenceMatcher(None, x, y, autojunk=False).get_opcodes():
        if op != "equal":
            yield offsets[i], offsets[j], "".join(y[k:l])


def edits(before, after, offset):
    # Never diff the text of links against the surrounding prose.
    old = LINK.split(before)
    new = LINK.split(after)
    if old[1::2] != new[1::2]:
        raise ValueError("Keep the Word hyperlinks in order.")
    for i in range(0, len(old), 2):
        yield from plain_edits(old[i], new[i], offset)
        offset += len(old[i])
        if i + 1 < len(old):
            offset += len(old[i + 1]) + 2


class WordDocument:
    def __init__(self, raw):
        self.raw = raw
        self.paragraphs = {}
        self.skipped = 0
        self.stamp = sha256(raw).hexdigest()
        try:
            with ZipFile(BytesIO(raw)) as package:
                names = package.namelist()
                if (
                    len(names) != len(set(names))
                    or DOC not in names
                    or "[Content_Types].xml" not in names
                ):
                    raise ValueError("Choose a valid Word .docx file.")
                if any(
                    n.lower().startswith("_xmlsignatures/") or n.lower().endswith("vbaproject.bin")
                    for n in names
                ):
                    raise ValueError("Choose an unsigned, macro-free Word document.")
                if sum(i.file_size for i in package.infolist()) > MAX_PACKAGE:
                    raise ValueError("This Word document exceeds 256 MiB uncompressed.")
                if any(i.flag_bits & 1 for i in package.infolist()):
                    raise ValueError("Password-protected documents cannot be reviewed.")
                self.tree = xml_part(package, DOC)
                self.styles = style_names(package)
                if "word/settings.xml" in names:
                    with xml_part(package, "word/settings.xml") as settings:
                        for name in ("trackRevisions", "documentProtection", "writeProtection"):
                            for flag in settings.getElementsByTagNameNS(WORD, name):
                                attr = "enforcement" if name == "documentProtection" else "val"
                                if flag.getAttributeNS(WORD, attr) not in ("0", "off", "false"):
                                    raise ValueError(
                                        "Save an editable copy with Track Changes and editing restrictions turned off."
                                    )
        except (BadZipFile, ExpatError, NotImplementedError, KeyError) as e:
            raise ValueError(
                "Unable to read this DOCX. Save a fresh, unencrypted .docx copy in Word."
            ) from e
        if not self.tree.getElementsByTagNameNS(WORD, "body"):
            raise ValueError("Save this document in the standard Word Document (.docx) format.")

    def rows(self, name, split):
        section = "Main text"
        field_depth = 0
        for index, p in enumerate(self.tree.getElementsByTagNameNS(WORD, "p"), 1):
            nodes = p.getElementsByTagName("*")
            skip = field_depth > 0 or inside(
                p.parentNode,
                {"sdt", "txbxContent", "del", "ins", "moveFrom", "moveTo", "customXml"},
            )
            for node in nodes:
                tag = local(node)
                if tag == "fldChar":
                    kind = node.getAttributeNS(WORD, "fldCharType")
                    if kind == "begin":
                        field_depth += 1
                    elif kind == "end":
                        field_depth = max(0, field_depth - 1)
                if tag in SKIP or node.localName in ("oMath", "oMathPara", "AlternateContent"):
                    skip = True
            data = None if skip else get_text(p)
            if data is None:
                if p.getElementsByTagNameNS(WORD, "t"):
                    self.skipped += 1
                continue
            text, spans = data
            if not text.strip():
                continue
            style = para_style(p, self.styles)
            if re.fullmatch(r"(?:title|subtitle|heading\s*\d+)", style, re.I):
                section = clean(LINK.sub(r"\1", text))[:150]
                continue
            if style.lower().startswith("toc"):
                self.skipped += 1
                continue
            sub = (
                "Table cell"
                if inside(p, {"tc"})
                else "Caption" if style.lower() == "caption" else ""
            )
            self.paragraphs[index] = (p, text, spans)
            masked = LINK.sub(lambda m: "@" * len(m[0]), text)
            for start, end in split(masked):
                value = text[start:end]
                if "⟦" in value or "⟧" in value:
                    continue
                yield Sentence(name, section, sub, index, start, end, value)

    def rewrite(self, rows, choices, restore):
        changes = defaultdict(list)
        removals = defaultdict(set)
        for row in rows:
            choice = choices.get(row.key, {})
            action = choice.get("action")
            if action not in ("accept", "delete"):
                continue
            _, source, _ = self.paragraphs[row.paragraph]
            a, b = row.start, row.end
            if source[a:b] != row.raw:
                raise ValueError("Word text changed. Refresh the document.")
            if action == "delete":
                if LINK.search(row.raw):
                    raise ValueError(
                        "Delete sentences containing hyperlinks in Word to preserve the link."
                    )
                changes[row.paragraph].append((a, b, None))
            else:
                removed = choice.get("removed")
                value = restore(choice["text"], row.raw, removed)
                if removed:
                    for i, link in enumerate(LINK.finditer(row.raw)):
                        if f"⟦{i}⟧" in removed:
                            removals[row.paragraph].add(a + link.start())
                changes[row.paragraph].append((a, b, value))
        for index, items in changes.items():
            paragraph, text, spans = self.paragraphs[index]
            if index in removals:
                # Match by original offset, since different links may have identical labels.
                links = [child for child in elements(paragraph) if local(child) == "hyperlink"]
                targets = []
                for match, link in zip(LINK.finditer(text), links):
                    if match.start() in removals[index]:
                        if any(local(n) != "r" for n in elements(link)) or any(
                            local(n) not in ("rPr", "t") for run in elements(link) for n in elements(run)
                        ):
                            raise ValueError("Remove this complex hyperlink in Word.")
                        targets.append(match)
                        paragraph.removeChild(link)
                if len(targets) != len(removals[index]):
                    raise ValueError("Could not identify the selected Word hyperlinks.")

                def shifted(pos):
                    return pos - sum(len(m[0]) for m in targets if m.end() <= pos)

                items = [(shifted(a), shifted(b), value) for a, b, value in items]
                text, spans = get_text(paragraph)
            expected = text
            # Splice in reverse order so subsequent offsets remain valid.
            for start, end, value in sorted(items, reverse=True):
                if value is None:
                    # Consume adjacent whitespace once, even for consecutive deletions.
                    while end < len(text) and text[end] == " " and end < len(expected):
                        end += 1
                    if end == len(expected):
                        while start and text[start - 1] == " ":
                            start -= 1
                    splice(spans, start, end, "")
                else:
                    for args in reversed(list(edits(text[start:end], value, start))):
                        splice(spans, *args)
                expected = expected[:start] + (value or "") + expected[end:]
            if get_text(paragraph)[0] != expected:
                raise ValueError("Could not preserve the Word paragraph. No changes were applied.")
        if not changes:
            return None
        output = BytesIO()
        with ZipFile(BytesIO(self.raw)) as src, ZipFile(output, "w") as dest:
            dest.comment = src.comment
            for member in src.infolist():
                content = (
                    self.tree.toxml(encoding="UTF-8")
                    if member.filename == DOC
                    else src.read(member)
                )
                dest.writestr(member, content)
        return output.getvalue()
