#!/usr/bin/env python3
"""ClarityWise sentence review with optional CLI suggestions. Python 3.9+, standard library."""
import html
import sys
import cli_suggestions
import argparse, json, os, re, secrets, shutil, subprocess, tempfile, time, webbrowser, threading
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from documents import Document, entry_path
from multipath import clean, printed, lookups
from suggestions import suggest, validate

HERE = Path(__file__).resolve().parent
LOCK = threading.RLock()
NONCE = secrets.token_hex(20)


def atomic(p, content):
    with tempfile.NamedTemporaryFile(dir=p.parent, delete=False) as f:
        f.write(content)
        f.flush()
        os.fsync(f.fileno())
    try:
        if p.exists():
            shutil.copymode(p, f.name)
        os.replace(f.name, p)
    finally:
        Path(f.name).unlink(missing_ok=True)


def load_json(path):
    return json.loads(path.read_text()) if path.is_file() else {}


def save_json(path, value):
    atomic(path, json.dumps(value, ensure_ascii=False, indent=2).encode())


def build(doc, draft, changes):
    assets = {
        ".tex",
        ".sty",
        ".cls",
        ".clo",
        ".bst",
        ".bib",
        ".bbx",
        ".cbx",
        ".def",
        ".cfg",
        ".eps",
        ".jpg",
        ".png",
        ".jpeg",
        ".pdf",
        ".csv",
        ".tsv",
        ".dat",
        ".tikz",
        ".otf",
        ".ttf",
        ".bbl",
    }
    for here, dirs, files in os.walk(doc.root):
        folder = Path(here)
        dirs[:] = [
            d
            for d in dirs
            if d not in ("node_modules", "venv", "__pycache__", "build", "reviews")
            and not d.startswith(".")
            and not (folder / d).is_symlink()
            and folder / d != draft
        ]
        for f in files:
            src = folder / f
            if (
                src.suffix.lower() not in assets
                or src == doc.pdf
                or src.is_symlink()
                or not src.is_file()
            ):
                continue
            dest = draft / src.relative_to(doc.root)
            dest.parent.mkdir(exist_ok=True, parents=True)
            shutil.copy2(src, dest)
    for name, text in changes.items():
        (draft / doc.relative(name)).write_bytes(text.encode())
    env = dict(os.environ)
    env["PATH"] = "/opt/homebrew/bin:/Library/TeX/texbin:/usr/local/bin:" + env.get("PATH", "")
    env.update(openout_any="p", openin_any="p", shell_escape="f")
    if not shutil.which("latexmk", path=env["PATH"]):
        raise ValueError("Install latexmk with pdfLaTeX or select source-only mode.")
    args = [
        "latexmk",
        "-norc",
        "-pdf",
        "-interaction=nonstopmode",
        "-halt-on-error",
        "-file-line-error",
        "-latexoption=-no-shell-escape",
        "./" + doc.entry.name,
    ]
    run = subprocess.run(
        args, cwd=draft, env=env, capture_output=True, text=True, errors="replace", timeout=120
    )
    if run.returncode or not (draft / doc.pdf.name).exists():
        raise ValueError(
            "The test build failed. No files were changed.\n" + (run.stdout + run.stderr)[-1600:]
        )
    log = (draft / doc.entry.with_suffix(".log").name).read_text(errors="replace")
    if re.search(
        "undefined (?:references|citations)|Undefined value|Citation .+ undefined|Reference .+ undefined",
        log,
        re.I,
    ):
        raise ValueError(
            "Unresolved citations or values in the test build. No changes were applied."
        )
    aux = draft / doc.entry.with_suffix(".aux").name
    return (draft / doc.pdf.name).read_bytes(), aux.read_bytes() if aux.exists() else None


class Review:
    def __init__(self, doc, storage):
        self.doc = doc
        self.dir = storage / doc.id
        self.dir.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.path = self.dir / "progress.json"
        self.bank = self.dir / "suggestions.json"
        self.reload()

    def reload(self):
        doc = self.doc
        self.files, self.rows, self.stamp = doc.snapshot()
        if not self.rows:
            if doc.word:
                raise ValueError(
                    "No editable Word paragraphs found. Try a copy with plain body text and resolved changes."
                )
            raise ValueError("No editable prose found. Choose a file with body text.")
        self.version = secrets.token_hex(12)
        aux = self.dir / (self.stamp + ".aux")
        lut = (
            lookups(doc.root, aux if aux.exists() else None)
            if doc.legacy
            else {"~": "\u00a0", "--": "–", r"\%": "%", r"\&": "&"}
        )
        bank = load_json(self.bank)
        self.index = {}
        self.items = []
        for r in self.rows:
            key = r.key
            if key in self.index:
                raise ValueError(
                    "Repeated sentence in the imported manuscript. Please check " + r.file
                )
            self.index[key] = r
            original, tags = doc.tokens(r.raw)
            if doc.word:
                tags = [v[1:-1] for v in tags]
            text, why, optional = bank.get(key) or suggest(original)
            self.items.append(
                dict(
                    id=key,
                    section=r.section,
                    sub=r.sub,
                    para=r.paragraph,
                    file=doc.relative(r.file),
                    line=(
                        r.paragraph if doc.word else self.files[r.file].count("\n", 0, r.start) + 1
                    ),
                    linked=bool(doc.word and tags),
                    original=original,
                    tokens=[printed(t, lut) if doc.tex else t for t in tags],
                    commands=tags,
                    suggestion=text,
                    why=why,
                    optional=optional,
                )
            )
        self.saved = load_json(self.path)
        self.decisions = {k: v for k, v in self.saved.items() if k in self.index}

    def save(self, decisions):
        if load_json(self.path) != self.saved:
            raise ValueError("Another ClarityWise session saved changes. Please reload.")
        saved = {k: v for k, v in self.saved.items() if k not in self.index}
        saved.update(decisions)
        save_json(self.path, saved)
        self.saved = saved
        self.decisions = decisions
        self.version = secrets.token_hex(12)

    def response(self):
        d = self.doc
        return dict(
            rows=self.items,
            decisions=self.decisions,
            version=self.version,
            token=NONCE,
            project=d.id,
            name=d.name,
            entry=str(d.entry),
            pdf=d.pdf.name if d.pdf else None,
            format=d.entry.suffix.lower().lstrip("."),
            skipped=d.skipped,
        )

    def can_suggest(self, key):
        return self.decisions.get(key, {}).get("action") in (None, "applied")

    def batch(self, ids):
        if (
            not isinstance(ids, list)
            or not 1 <= len(ids) <= 25
            or not all(isinstance(i, str) for i in ids)
            or len(set(ids)) != len(ids)
        ):
            raise ValueError("Select 1 to 25 different sentences.")
        requested = set(ids)
        rows = [r for r in self.items if r["id"] in requested and self.can_suggest(r["id"])]
        if len(rows) != len(ids) or len({r["section"] for r in rows}) != 1:
            raise ValueError("Choose unreviewed or applied sentences from a single section.")
        if self.doc.snapshot()[2] != self.stamp or load_json(self.path) != self.saved:
            raise ValueError("The review changed. Click Refresh and check the selection.")
        return rows

    def import_suggestions(self, items):
        suggestions = validate(self.doc, self.index, items)
        suggestions = {k: v for k, v in suggestions.items() if self.can_suggest(k)}
        if not suggestions:
            raise ValueError("No new suggestions for unreviewed or applied sentences.")
        bank = load_json(self.bank)
        bank.update(suggestions)
        save_json(self.bank, bank)
        self.reload()
        return dict(self.response(), imported=len(suggestions))

    def decide(self, data):
        k = data["id"]
        if k not in self.index:
            raise ValueError("Refresh to load the current manuscript.")
        d = self.decisions.copy()
        act = data["action"]
        old = d.get(k, {})
        # The applied text is the current source. Subsequent choices only stage edits.
        from_applied = old.get("action") == "applied" or old.get("from_applied", False)
        if act == "delete" and self.doc.word and self.doc.tokens(self.index[k].raw)[1]:
            raise ValueError("Delete sentences containing hyperlinks in Word.")
        if act == "delete":
            if old.get("action") != "delete":
                d[k] = dict(action=act, previous=old)
                if "text" in old:
                    d[k]["text"] = old["text"]
        elif act == "restore":
            if old.get("action") != "delete":
                raise ValueError("This sentence is not marked for deletion.")
            if old.get("previous"):
                d[k] = old["previous"]
            else:
                d.pop(k, None)
        elif act == "applied" and old.get("from_applied"):
            # Undo a new choice on an applied sentence without changing its source.
            d[k] = {"action": "applied"}
        elif act == "clear":
            if from_applied:
                d[k] = {"action": "applied"}
            else:
                d.pop(k, None)
        elif act == "keep":
            d[k] = dict(action=act)
        elif act in ("accept", "draft"):
            r = self.index[k]
            text = clean(data["text"])
            if len(text) > 5000:
                raise ValueError("This edit is too long.")
            removed = data.get("removed")
            choice = dict(action=act, text=text)
            if removed:
                choice["removed"] = removed
            if act == "draft":
                self.doc.restore(text, r.raw, removed)
            else:
                # Validate the same marker permissions again when applying the saved choice.
                self.doc.rewrite(self.files, [r], {k: choice})
            d[k] = choice
        else:
            raise ValueError("Unknown action.")
        if from_applied and act in ("accept", "draft", "keep"):
            d[k]["from_applied"] = True
        self.save(d)
        return dict(version=self.version, choice=d.get(k))

    def apply(self, rebuild=True):
        doc = self.doc
        doc.check_writable()
        changes = doc.rewrite(self.files, self.rows, self.decisions)
        if not changes:
            raise ValueError("There are no pending changes.")
        message = "Files changed on disk. Reload before continuing. Nothing was overwritten."
        if doc.snapshot()[2] != self.stamp:
            raise ValueError(message)
        pdf = doc.pdf if rebuild else None
        writes = {doc.path(n): doc.encoded(t) for n, t in changes.items()}
        originals = {doc.path(n): doc.encoded(self.files[n]) for n in changes}
        new_aux = None
        if pdf:
            if pdf.is_symlink():
                raise ValueError("Cannot replace a PDF symlink.")
            originals[pdf] = pdf.read_bytes() if pdf.exists() else None
            with tempfile.TemporaryDirectory(prefix="clarity-build-") as folder:
                writes[pdf], new_aux = build(doc, Path(folder).resolve(), changes)
        if doc.snapshot()[2] != self.stamp:
            raise ValueError(message)
        _, after, new_stamp = doc.snapshot(changes)
        keys = {r.key for r in after}
        if not keys:
            raise ValueError(
                "At least one reviewable sentence must remain. Restore a deletion before applying."
            )
        if len(keys) != len(after):
            raise ValueError("Duplicate sentences in this manuscript. Check the wording.")
        backup = self.dir / (
            "backup-" + time.strftime("%Y%m%d-%H%M%S") + "-" + secrets.token_hex(2)
        )
        backup.mkdir(mode=0o700)

        def check(p, old):
            if p.resolve() != p or (p.read_bytes() if p.exists() else None) != old:
                raise ValueError(message)

        for p, old in originals.items():
            check(p, old)
            if old is not None:
                dest = backup / p.relative_to(doc.root)
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(old)
        save_json(backup / "review.json", self.saved)
        decisions = {
            k: v
            for k, v in self.decisions.items()
            if k in keys and v["action"] not in ("accept", "delete")
        }
        # Repeated sentences can acquire different IDs. Leave them for review.
        existing = {(r.file, clean(r.raw)) for r in self.rows}
        for r in after:
            if (r.file, clean(r.raw)) not in existing:
                decisions[r.key] = {"action": "applied"}
        done = []
        try:
            doc.check_writable()
            for p, new in writes.items():
                check(p, originals[p])
                atomic(p, new)
                done.append(p)
            if new_aux and doc.legacy:
                atomic(self.dir / (new_stamp + ".aux"), new_aux)
            self.save(decisions)
        except Exception:
            for p in reversed(done):
                if p.exists() and p.read_bytes() == writes[p]:
                    if originals[p] is None:
                        p.unlink()
                    else:
                        atomic(p, originals[p])
            raise
        self.reload()
        return dict(self.response(), backup=str(backup), rebuilt=bool(pdf))


class Library:
    def __init__(self, storage):
        self.storage = storage.resolve()
        self.storage.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.path = self.storage / "projects.json"
        self.projects = load_json(self.path)
        self.active = {}

    def _read(self, doc):
        # Build the entire snapshot before replacing a working review. Reading
        # decisions and the suggestion bank never writes back to either file.
        fresh = Review(doc, self.storage)
        old = self.active.get(doc.id)
        if (
            old
            and old.stamp == fresh.stamp
            and old.saved == fresh.saved
            and old.items == fresh.items
            and old.doc.encoding == doc.encoding
        ):
            fresh.version = old.version
        self.active[doc.id] = fresh
        return fresh

    def refresh(self, project):
        config = self.projects[project]
        doc = Document(config["entry"], config.get("legacy", False))
        if doc.id != project:
            raise ValueError("The file path has changed. Open the file as a new project.")
        return self._read(doc)

    def open(self, path):
        entry = entry_path(path)
        doc = Document(entry)
        if self.projects.get(doc.id, {}).get("legacy"):
            doc = Document(entry, True)
        r = self._read(doc)
        self.projects.pop(doc.id, None)
        self.projects[doc.id] = dict(name=doc.name, entry=str(entry), legacy=doc.legacy)
        save_json(self.path, self.projects)
        return r


# Only these bundled files are available through the guide.
GUIDE_FILES = {
    "examples/Shade.md": "text/plain",
    "docs/screenshots/compare.png": "image/png",
    "docs/screenshots/context.png": "image/png",
    "docs/screenshots/edit.png": "image/png",
    "docs/screenshots/review.png": "image/png",
}


def guide():
    """Render the bundled how-to using headings, lists, code blocks, links and screenshots."""
    parts = [
        '<!doctype html><html lang="en"><head><meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width,initial-scale=1">',
        '<title>How to use ClarityWise</title><link rel="stylesheet" href="/style.css">',
        '</head><body><article class="guide"><a href="/">Open ClarityWise</a>',
    ]
    group = ""
    for line in (HERE / "README.md").read_text(encoding="utf-8").splitlines() + [""]:
        kind = (
            "pre"
            if line.startswith("    ")
            else "ul" if line.startswith("- ") else "ol" if re.match(r"^\d+\. ", line) else ""
        )
        if group != kind:
            if group:
                parts.append(f"</{group}>")
            if kind:
                parts.append(f"<{kind}>")
            group = kind
        if not line.strip():
            continue
        if kind == "pre":
            parts.append(html.escape(line[4:]) + "\n")
            continue
        image = re.fullmatch(r"!\[([^\]]+)\]\(([^)]+)\)", line)
        if image and GUIDE_FILES.get(image[2]) == "image/png":
            parts.append(
                f'<a href="/{image[2]}" target="_blank" rel="noopener">'
                f'<img src="/{image[2]}" alt="{html.escape(image[1])}"></a>'
            )
            continue
        tag = "li" if kind else "p"
        if line.startswith("#"):
            tag = "h" + str(len(line.split()[0]))
        value = html.escape(re.sub(r"^(?:#+|\d+\.|-) ", "", line))
        value = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", value)
        value = re.sub(
            r"\[([^\]]+)\]\((https://[^\s)]+)\)", r'<a href="\2" rel="noreferrer">\1</a>', value
        )
        value = value.replace(
            "[Shade.md](examples/Shade.md)",
            '<a href="/examples/Shade.md" download="Shade.md">Shade.md</a>',
        )
        anchor = ' id="ai-options"' if line == "## ChatGPT and Claude" else ""
        if line == "## Walk through a review":
            anchor = ' id="walkthrough"'
        parts.append(f"<{tag}{anchor}>{value}</{tag}>")
    return ("".join(parts) + "</article></body></html>").encode("utf-8")


class Server(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def respond(self, value, code=200, typ="application/json"):
        if typ == "application/json":
            value = json.dumps(value, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", typ if typ == "image/png" else typ + "; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; frame-ancestors 'none'; object-src 'none'; base-uri 'none'; style-src 'self' 'unsafe-inline'; img-src 'self' data:",
        )
        self.send_header("Content-Length", str(len(value)))
        self.end_headers()
        self.wfile.write(value)

    def do_GET(self):
        if self.headers.get("Host") != self.server.address:
            return self.respond({}, 403)
        static = {
            "/": ("index.html", "text/html"),
            "/README.md": ("README.md", "text/plain"),
            "/app.js": ("app.js", "application/javascript"),
            "/style.css": ("style.css", "text/css"),
        }
        for name, mime in GUIDE_FILES.items():
            if self.path == "/" + name:
                asset = HERE / name
                if asset.is_file() and asset.resolve() == asset:
                    return self.respond(asset.read_bytes(), typ=mime)
                return self.respond({}, 404)
        if self.path == "/help":
            return self.respond(guide(), typ="text/html")
        if self.path in static:
            f, typ = static[self.path]
            return self.respond((HERE / f).read_bytes(), typ=typ)
        if self.path == "/health":
            return self.respond({"app": "ClarityWise", "storage": str(self.server.library.storage)})
        if self.path == "/projects":
            with LOCK:
                return self.respond(
                    dict(
                        token=NONCE,
                        projects=self.server.library.projects,
                        browse=bool(shutil.which("osascript")),
                        terminalLogin=sys.platform == "darwin",
                    )
                )
        return self.respond({}, 404)

    def generate(self, data):
        # A slow CLI request must not block navigation or other reviews.
        def current():
            review = self.server.library.active.get(data.get("project"))
            if not review or review.version != data.get("version"):
                raise ValueError("The review changed. Click Refresh and try again.")
            return review

        with LOCK:
            rows = current().batch(data["ids"])
        items = cli_suggestions.generate(data["provider"], rows)
        with LOCK:
            review = current()
            review.batch(data["ids"])
            # Do not lose a valid proposal because another failed a protected-marker check.
            safe = []
            rejected = 0
            for item in items:
                try:
                    if validate(review.doc, review.index, [item]):
                        safe.append(item)
                except ValueError:
                    rejected += 1
            return dict(items=safe, rejected=rejected)

    def do_POST(self):
        if (
            self.headers.get("Host") != self.server.address
            or self.headers.get("Origin") != "http://" + self.server.address
            or self.headers.get("X-Clarity") != NONCE
            or self.headers.get("Content-Type") != "application/json"
        ):
            return self.respond({}, 403)
        try:
            n = int(self.headers.get("Content-Length", 0))
            if not 0 < n < 500000:
                raise ValueError("Invalid request.")
            data = json.loads(self.rfile.read(n))
            if self.path == "/cli-status":
                return self.respond(cli_suggestions.status(data["provider"]))
            if self.path == "/cli-login":
                return self.respond(cli_suggestions.open_login(data["provider"]))
            if self.path == "/generate":
                return self.respond(self.generate(data))
            if self.path == "/browse":
                picked = subprocess.run(
                    [
                        "osascript",
                        "-e",
                        'POSIX path of (choose file with prompt "Choose a TXT, DOCX, TeX or Markdown file")',
                    ],
                    capture_output=True,
                    text=True,
                    timeout=180,
                )
                return self.respond(dict(path=picked.stdout.strip()))
            with LOCK:
                library = self.server.library
                if self.path == "/open":
                    path = data.get("path") or library.projects[data["project"]]["entry"]
                    return self.respond(library.open(path).response())
                if self.path == "/refresh":
                    return self.respond(library.refresh(data["project"]).response())
                r = library.active.get(data.get("project"))
                if not r or data["version"] != r.version:
                    raise ValueError("Review changed in another window. Reload before continuing.")
                if self.path == "/choice":
                    return self.respond(r.decide(data))
                if self.path == "/suggestions":
                    if "generated_ids" in data:
                        r.batch(data["generated_ids"])
                        if any(i["id"] not in data["generated_ids"] for i in data["items"]):
                            raise ValueError("A suggestion did not match the selected sentences.")
                    return self.respond(r.import_suggestions(data["items"]))
                if self.path == "/apply" and data.get("confirm") is True:
                    return self.respond(r.apply(data.get("rebuild") is True))
                return self.respond({}, 404)
        except Exception as e:
            return self.respond({"error": str(e)}, 409)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="ClarityWise — AI suggests. You decide.")
    p.add_argument("--root", type=Path)
    p.add_argument("--storage", type=Path, default=HERE / "reviews")
    p.add_argument("--port", type=int, default=8766)
    p.add_argument("--open", action="store_true")
    args = p.parse_args()
    host = "127.0.0.1"
    base = f"http://{host}:{args.port}"
    if args.root:
        import urllib.parse

        fragment = "#open=" + urllib.parse.quote(str(args.root.expanduser().absolute()))
    else:
        fragment = ""
    try:
        server = ThreadingHTTPServer((host, args.port), Server)
    except OSError:
        import urllib.request

        with urllib.request.urlopen(base + "/health", timeout=2) as existing:
            info = json.load(existing)
        # Recognize an older server still running against the same review library.
        if (
            isinstance(info, dict)
            and info.get("app") in ("ClarityWise", "Clarity")
            and info.get("storage") == str(args.storage.resolve())
        ):
            if args.open:
                webbrowser.open(base + "/" + fragment)
            print(info["app"], "is already running at", base + "/" + fragment)
            raise SystemExit
        raise
    server.address = f"{host}:{server.server_port}"
    server.library = Library(args.storage)
    if args.root:
        server.library.open(args.root.expanduser().absolute())
    url = "http://" + server.address + "/" + fragment
    print("ClarityWise is running at", url, " • Stop with Control+C", flush=True)
    if args.open:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
