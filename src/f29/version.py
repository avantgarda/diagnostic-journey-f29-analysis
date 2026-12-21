"""Code identity from a verified source bundle, Git, or the installed source digest."""
import hashlib
import json
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
VERSION_FILE = HERE.parent.parent / "VERSION.json"

# Modules that only draw figures and tables from finished results. A redraw may use newer
# versions of these; any other change to the package means the analysis must be re-run.
DRAWING_MODULES = ("book.py", "catalogue.py", "figures.py", "present.py")
NOTEBOOK_MODULES = ()


def source_hashes(folder=HERE):
    """SHA-256 of every module in the package, by file name."""
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(Path(folder).glob("*.py"))}


SOURCE_HASHES = source_hashes()


def analysis_hashes(hashes=None):
    """The hashes of every module except the drawing modules and the run notebook's module."""
    hashes = SOURCE_HASHES if hashes is None else hashes
    return {k: v for k, v in hashes.items() if k not in DRAWING_MODULES + NOTEBOOK_MODULES}


def _from_snapshot(info):
    sha, ref = info.get("commit"), info.get("ref")
    short = sha[:7] if sha else info.get("id", "unknown")
    expected = info.get("files", {})
    edited = bool(expected) and expected != SOURCE_HASHES
    text = short + (f" ({ref})" if ref else "") + (f", {info['source']}" if not sha and info.get("source") else "")
    if edited:
        return text + " + edits made after download", short + "-edited"
    return text, short


def _from_git():
    def git(*args):
        return subprocess.run(["git", "-C", str(HERE), *args], capture_output=True, text=True,
                              timeout=10, check=True).stdout.strip()
    git("ls-files", "--error-unmatch", "version.py")
    sha = git("rev-parse", "--short=7", "HEAD")
    if git("status", "--porcelain", "--", "."):
        return f"{sha} + uncommitted edits", f"{sha}-edited"
    return sha, sha


def _describe():
    if VERSION_FILE.exists() and HERE.parent.name == "src":
        try:
            return _from_snapshot(json.loads(VERSION_FILE.read_text(encoding="utf-8")))
        except (ValueError, OSError):
            return "unknown (unreadable VERSION.json)", "unknown"
    try:
        return _from_git()
    except Exception:                                    # noqa: BLE001  (no git, or not a checkout)
        ident = hashlib.sha256(json.dumps(SOURCE_HASHES, sort_keys=True).encode()).hexdigest()[:12]
        return "source " + ident, ident


# CODE_VERSION is for people ("1a2b3c4 (main)"); CODE_ID is safe in a folder name ("1a2b3c4").
CODE_VERSION, CODE_ID = _describe()
