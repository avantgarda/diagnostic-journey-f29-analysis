"""
Builds the presentation outputs from the catalogue (catalogue.py), in the order of the
paper's story:

    00_START_HERE_results_guide.html   one self-contained page: the story, a map of every
                                       output, a glossary, and each output with who is
                                       included, what it shows, how to read it, key
                                       numbers and notes
    Paper1_tables.xlsx                 every table, formatted, with contents and glossary
    main/  supplementary/  checks/     figures (PNG) and tables (CSV), numbered as in the paper

Raw machine-readable tables stay in technical/ (written by run.py).
"""
import base64
import csv
import datetime
import html
import inspect
import os
import re
import tempfile
import zipfile
from pathlib import Path

from . import figures, present
from .catalogue import GLOSSARY, OUTPUTS, SECTIONS, START_WITH, STORY
from .config import CFG, RUN
from .report import log, note, notice_block
from .version import CODE_VERSION

GUIDE = "00_START_HERE_results_guide.html"
WORKBOOK = "Paper1_tables.xlsx"
PAPER_ARCHIVE = "Paper1_paper_outputs.zip"
TIER_NAME = {"main": "Main paper", "supplementary": "Supplement", "checks": "Data check (not for publication)"}
NA = "[not available]"


class _Safe(dict):
    def __missing__(self, key):
        return NA


def fill(text, F):
    try:
        return str(text).format_map(_Safe(F))
    except (ValueError, IndexError):
        return str(text)


def _spec(o, F):
    s = dict(o)
    for k in ("title", "question", "who", "shows"):
        s[k] = fill(o.get(k, ""), F)
    for k in ("read", "notes", "keys"):
        s[k] = [x for x in (fill(t, F) for t in o.get(k, [])) if NA not in x or k != "keys"]
    return s


def build(ctx):
    """Make every output in the catalogue; one failure never stops the others."""
    F = present.facts(ctx)
    built = []
    for o in OUTPUTS:
        s = _spec(o, F)
        try:
            if s["make"].startswith("fig_"):
                s["path"] = getattr(figures, s["make"])(ctx, s)
                if s["path"] is None:
                    if s["make"] == "fig_subgroups":
                        folder = Path(CFG.OUT_DIR) / s["tier"]
                        for ext in {"png", "pdf", *CFG.FIGURE_FORMATS}:
                            (folder / f"{s['file']}.{ext}").unlink(missing_ok=True)
                    continue
            else:
                fn = getattr(present, s["make"])
                s["blocks"] = fn(ctx["res"], ctx) if len(inspect.signature(fn).parameters) > 1 else fn(ctx["res"])
                if not s["blocks"]:
                    continue
                s["path"] = _write_csv(s)
        except Exception as e:                                            # noqa: BLE001
            note(f"{s['id']} not produced: {type(e).__name__}: {e}")
            s["error"] = f"{type(e).__name__}: {e}"
        built.append(s)
    order = [k for k, _, _ in SECTIONS]
    rank = {"main": 0, "supplementary": 1, "checks": 2}
    built.sort(key=lambda s: (order.index(s["section"]), rank[s["tier"]]))       # stable: catalogue order within
    flags = present.disclosure_flags(ctx)
    try:
        _write_excel(built, F, flags)
    except Exception as e:                                                # noqa: BLE001
        note(f"{WORKBOOK} not written ({type(e).__name__}: {e})")
    _write_html(built, F, flags)
    log(f"\nResults guide: {os.path.join(CFG.OUT_DIR, GUIDE)}  (open this first)")
    return built


def paper_archive(ctx, built):
    """Package only this build's paper files. The checklist and raw outputs stay local."""
    directory = Path(CFG.OUT_DIR)
    files = [s for s in built if s["tier"] in ("main", "supplementary")]
    issues = present.disclosure_issues(ctx)
    issues.extend(f"{s['id']} could not be produced." for s in files if s.get("error"))
    produced = {s["id"] for s in files}
    for spec in OUTPUTS:
        if spec["tier"] in ("main", "supplementary") and spec["id"] not in produced:
            if spec["make"] == "fig_subgroups" and not figures.subgroup_panels(ctx["res"]["_primary_counts"]):
                continue
            issues.append(f"{spec['id']} has no output for this run.")
    if issues:
        notice_block("Paper archive withheld", issues)
        return None
    archive = directory / PAPER_ARCHIVE
    with tempfile.NamedTemporaryFile(dir=directory, delete=False, suffix=".tmp") as temp:
        tmp = Path(temp.name)
    try:
        with zipfile.ZipFile(tmp, "w", compression=zipfile.ZIP_DEFLATED) as bundle:
            bundle.comment = code_text().encode("utf-8")
            for spec in files:
                path = Path(spec["path"])
                # A figure that writes its own set of files (Figure S4: PNG and PDF, with and
                # without CI bands) lists them; the others follow CFG.FIGURE_FORMATS.
                paths = ([Path(p) for p in spec["files"]] if spec.get("files") else
                         [path.with_suffix("." + ext) for ext in CFG.FIGURE_FORMATS]
                         if spec["make"].startswith("fig_") else [path])
                for source in paths:
                    bundle.write(source, arcname=source.relative_to(directory))
        tmp.replace(archive)
    finally:
        tmp.unlink(missing_ok=True)
    return str(archive)


# ---- CSV ---------------------------------------------------------------------------------
def _cells(df):
    cols = [c for c in df.columns if c != "_kind"]
    kinds = df["_kind"] if "_kind" in df else ["row"] * len(df)
    return cols, [(k, [str(v) for v in r]) for k, r in zip(kinds, df[cols].values.tolist())]


def _write_csv(s):
    folder = os.path.join(CFG.OUT_DIR, s["tier"])
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, s["file"] + ".csv")
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        if CFG.DATA_LABEL:
            w.writerow([CFG.DATA_LABEL])
        w.writerow([f"{s['id']}. {s['title']}"])
        w.writerow([f"Who is included: {s['who']}"])
        if s.get("front_read"):
            w.writerows([line] for line in s["read"])
        for sub, df in s["blocks"]:
            w.writerow([])
            if sub:
                w.writerow([sub])
            cols, rows = _cells(df)
            w.writerow([c.replace("\n", " ") for c in cols])
            for k, r in rows:
                w.writerow([("    " + r[0]) if k == "level" else r[0]] + r[1:])
        if s["notes"]:
            w.writerow([])
            w.writerow(["Notes"])
            for i, n in enumerate(s["notes"], start=1):
                w.writerow([f"{i}. {n}"])
        if s["tier"] in ("main", "supplementary"):
            w.writerow([f"Version: {code_text()}"])
    return path


# ---- Excel -------------------------------------------------------------------------------
def _write_excel(built, F, flags):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter
    base = Font(name="Arial", size=10)
    bold = Font(name="Arial", size=10, bold=True)
    title = Font(name="Arial", size=13, bold=True)
    grey = Font(name="Arial", size=10, italic=True, color="52514E")
    red = Font(name="Arial", size=11, bold=True, color="B3261E")
    hfill, sfill = PatternFill("solid", fgColor="EDECE8"), PatternFill("solid", fgColor="F6F5F2")
    line = Border(bottom=Side(style="thin", color="8A8984"))
    wrap = Alignment(wrap_text=True, vertical="top")

    wb = Workbook()
    ws = wb.active
    ws.title = "Contents"
    r = 1
    if CFG.DATA_LABEL:
        ws.cell(r, 1, CFG.DATA_LABEL).font = red
        r += 1
    ws.cell(r, 1, "Paper 1: unspecified psychosis (F29) diagnostic trajectories in SLaM - all tables").font = title
    ws.cell(r + 1, 1, f"Data {F['start']} to {F['end']}. Generated {datetime.date.today():%d %B %Y} ({code_text()}). "
                      f"Counts of 1-9 are shown as <10. Figures are PNG files in the main/ and supplementary/ folders; the results guide "
                      f"({GUIDE}) explains every output.").font = grey
    r += 3
    for j, h in enumerate(["Output", "Title", "Where it goes", "Story part", "Sheet / file"], start=1):
        c = ws.cell(r, j, h)
        c.font, c.fill, c.border = bold, hfill, line
    sec = {k: t for k, t, _ in SECTIONS}
    for s in built:
        r += 1
        is_tab = "blocks" in s
        vals = [s["id"], s["title"], TIER_NAME[s["tier"]], sec.get(s["section"], ""),
                (s["id"] if is_tab else f"{s['tier']}/{s['file']}.png") + (" (FAILED - see run notes)" if "error" in s else "")]
        for j, v in enumerate(vals, start=1):
            c = ws.cell(r, j, v)
            c.font, c.alignment = base, wrap
            if j == 5 and is_tab and "error" not in s:
                c.hyperlink = f"#'{s['id']}'!A1"
                c.font = Font(name="Arial", size=10, color="1C5CAB", underline="single")
    for j, wdt in enumerate([12, 80, 26, 46, 44], start=1):
        ws.column_dimensions[get_column_letter(j)].width = wdt

    for s in built:
        if "blocks" not in s or "error" in s:
            continue
        ws = wb.create_sheet(s["id"][:31])
        r = 1
        if CFG.DATA_LABEL:
            ws.cell(r, 1, CFG.DATA_LABEL).font = red
            r += 1
        ws.cell(r, 1, f"{s['id']}. {s['title']}").font = title
        r += 1
        for lab, txt in (("Who is included", s["who"]), ("What it shows", s["shows"])):
            c = ws.cell(r, 1, f"{lab}: {txt}")
            c.font, c.alignment = grey, Alignment(wrap_text=False)
            r += 1
        if s.get("front_read"):
            for instruction in s["read"]:
                ws.cell(r, 1, instruction).font = base
                r += 1
        ncol = 1
        widths = {}
        for sub, df in s["blocks"]:
            r += 1
            if sub:
                ws.cell(r, 1, sub).font = Font(name="Arial", size=11, bold=True)
                r += 1
            cols, rows = _cells(df)
            ncol = max(ncol, len(cols))
            for j, h in enumerate(cols, start=1):
                c = ws.cell(r, j, h.replace("\n", " "))
                c.font, c.fill, c.border = bold, hfill, line
                c.alignment = Alignment(wrap_text=True, vertical="bottom", horizontal="left" if j == 1 else "right")
                widths[j] = max(widths.get(j, 0), min(len(h), 30))
            for k, vals in rows:
                r += 1
                for j, v in enumerate(vals, start=1):
                    c = ws.cell(r, j, v)
                    c.font = bold if k == "head" else base
                    c.alignment = Alignment(wrap_text=True, vertical="top", indent=2 if (k == "level" and j == 1) else 0,
                                            horizontal="left" if j == 1 else "right")
                    if k == "head":
                        c.fill = sfill
                    widths[j] = max(widths.get(j, 0), min(len(v), 60 if j == 1 else 28))
        if s["notes"]:
            r += 2
            ws.cell(r, 1, "Notes").font = bold
            for i, n in enumerate(s["notes"], start=1):
                r += 1
                ws.cell(r, 1, f"{i}. {n}").font = base
        for j in range(1, ncol + 1):
            ws.column_dimensions[get_column_letter(j)].width = max(12, widths.get(j, 12) + 2)
        ws.sheet_view.showGridLines = False

    ws = wb.create_sheet("Glossary")
    ws.cell(1, 1, "Key terms").font = title
    for i, (term, txt) in enumerate(GLOSSARY, start=3):
        ws.cell(i, 1, term).font = bold
        c = ws.cell(i, 2, fill(txt, F))
        c.font, c.alignment = base, wrap
    ws.column_dimensions["A"].width, ws.column_dimensions["B"].width = 34, 110
    ws = wb.create_sheet("Disclosure checklist")
    ws.cell(1, 1, "Check before any output leaves CRIS").font = title
    for i, f in enumerate(flags, start=3):
        c = ws.cell(i, 1, f"{i - 2}. {f}")
        c.font, c.alignment = base, wrap
    ws.column_dimensions["A"].width = 140
    for ws in wb.worksheets:                                   # print: landscape, one page wide
        ws.page_setup.orientation = "landscape"
        ws.sheet_properties.pageSetUpPr.fitToPage = True
        ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = 1, 0
    wb.save(os.path.join(CFG.OUT_DIR, WORKBOOK))


# ---- HTML --------------------------------------------------------------------------------
CSS = """
:root{--ink:#0b0b0b;--ink2:#52514e;--muted:#8a8984;--line:#e4e3df;--bg:#fcfcfb;--card:#fff;--blue:#2a78d6;
--red:#e34948;--amber:#b26b00}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.55 system-ui,-apple-system,
"Segoe UI",Roboto,Arial,sans-serif}main{max-width:1280px;margin:0 auto;padding:28px 28px 80px}
h1{font-size:28px;margin:0 0 4px}h2{font-size:22px;margin:48px 0 6px;padding-top:12px;border-top:2px solid var(--ink)}
h3{font-size:18px;margin:0 0 6px}h4{font-size:15px;margin:18px 0 6px}.sub{color:var(--ink2)}a{color:#1c5cab}
.banner{background:#fbe9e8;color:#8c1d16;font-weight:700;padding:10px 14px;border-radius:8px;margin:12px 0}
.box{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:18px 22px;margin:16px 0}
.story li{margin:6px 0}.story .where{color:var(--ink2);font-size:13px;white-space:nowrap}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:22px 26px;margin:22px 0}
.badge{display:inline-block;font-size:12px;font-weight:700;padding:2px 9px;border-radius:99px;margin-right:6px}
.b-main{background:#e3eefb;color:#1c5cab}.b-supplementary{background:#efeeea;color:#52514e}
.b-checks{background:#fdf0dc;color:#8a5200}.meta{font-size:13px;color:var(--ink2);margin-bottom:12px}
dl.info{display:grid;grid-template-columns:170px 1fr;gap:6px 16px;margin:10px 0 14px}dl.info dt{font-weight:700;
color:var(--ink2)}dl.info dd{margin:0}dl.info ul{margin:0;padding-left:18px}
.keys{background:#f3f7fd;border-left:4px solid var(--blue);padding:10px 16px;border-radius:6px;margin:12px 0}
.keys ul{margin:4px 0 0;padding-left:18px}img{max-width:100%;border:1px solid var(--line);border-radius:6px;
background:#fff}.notes{font-size:13px;color:var(--ink2);margin-top:10px}.notes ol{padding-left:20px;margin:4px 0}
.scroll{overflow-x:auto;margin:6px 0 4px}table.t{border-collapse:collapse;font-size:13px;min-width:60%;
font-variant-numeric:tabular-nums}table.t th{background:#edece8;text-align:right;padding:6px 9px;vertical-align:bottom;
border-bottom:1px solid var(--muted);white-space:pre-line}table.t th:first-child{text-align:left}
table.t td{padding:4px 9px;border-bottom:1px solid var(--line);text-align:right;vertical-align:top;white-space:nowrap}
table.t td:first-child{text-align:left;min-width:250px;max-width:460px;white-space:normal}tr.head td{font-weight:700;background:#f6f5f2}
tr.level td:first-child{padding-left:26px}table.wide{font-size:12px}table.wide td,table.wide th{padding:4px 6px}
table.wide td:first-child{min-width:210px}table.map{border-collapse:collapse;width:100%;font-size:14px}
table.map td,table.map th{padding:6px 8px;border-bottom:1px solid var(--line);text-align:left;vertical-align:top}
table.map th{background:#edece8}table.map td:first-child{white-space:nowrap}table.map tr.sec td{background:#f6f5f2;font-weight:700}
details summary{cursor:pointer;font-weight:700}dl.gloss dt{font-weight:700;margin-top:8px}dl.gloss dd{margin:0 0 0 0}
.err{color:#8c1d16;font-weight:700}.top{font-size:13px;float:right}
@media print{.card{break-inside:avoid-page}main{max-width:none}}
"""


def _e(x):
    return html.escape(str(x))


def _slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def _table_html(df):
    cols, rows = _cells(df)
    out = [f"<div class='scroll'><table class='t{' wide' if len(cols) > 7 else ''}'><thead><tr>"] + [f"<th>{_e(c)}</th>" for c in cols] + \
          ["</tr></thead><tbody>"]
    for k, vals in rows:
        out.append(f"<tr class='{k}'>" + "".join(f"<td>{_e(v)}</td>" for v in vals) + "</tr>")
    out.append("</tbody></table></div>")
    return "".join(out)


def _card(s):
    rel = os.path.relpath(s.get("path", ""), CFG.OUT_DIR) if s.get("path") else ""
    h = [f"<section class='card' id='{_slug(s['id'])}'><a class='top' href='#top'>back to top</a>",
         f"<div class='meta'><span class='badge b-{s['tier']}'>{_e(TIER_NAME[s['tier']])}</span>"
         f"{_e(s['paper'])}" + (f" &middot; file: <code>{_e(rel)}</code>" if rel else "") + "</div>",
         f"<h3>{_e(s['id'])}. {_e(s['title'])}</h3>",
         "<dl class='info'>",
         f"<dt>Question it answers</dt><dd>{_e(s['question'])}</dd>",
         f"<dt>Who is included</dt><dd>{_e(s['who'])}</dd>",
         f"<dt>What it shows</dt><dd>{_e(s['shows'])}</dd>"]
    if s["read"]:
        h.append("<dt>How to read it</dt><dd><ul>" + "".join(f"<li>{_e(x)}</li>" for x in s["read"]) + "</ul></dd>")
    h.append("</dl>")
    if s.get("keys"):
        h.append("<div class='keys'><b>Key numbers</b><ul>" + "".join(f"<li>{_e(x)}</li>" for x in s["keys"]) +
                 "</ul></div>")
    if "error" in s:
        h.append(f"<p class='err'>This output could not be produced: {_e(s['error'])}</p>")
    elif "blocks" in s:
        for sub, df in s["blocks"]:
            if sub:
                h.append(f"<h4>{_e(sub)}</h4>")
            h.append(_table_html(df))
    elif s.get("path"):
        with open(s["path"], "rb") as f:
            h.append(f"<img alt='{_e(s['title'])}' src='data:image/png;base64,{base64.b64encode(f.read()).decode()}'>")
    if s["notes"] and "blocks" in s:
        h.append("<div class='notes'><b>Notes</b><ol>" + "".join(f"<li>{_e(n)}</li>" for n in s["notes"]) + "</ol></div>")
    elif s["notes"] and not CFG.FIGURE_TEXT:
        h.append("<div class='notes'><b>Notes</b><ol>" + "".join(f"<li>{_e(n)}</li>" for n in s["notes"]) + "</ol></div>")
    h.append("</section>")
    return "".join(h)


def code_text():
    """Which code made these outputs, for the guide's opening line."""
    ran = RUN.code_version or "unknown"
    return f"code {ran}" if ran == CODE_VERSION else f"analysis code {ran}, drawn with {CODE_VERSION}"


def _write_html(built, F, flags):
    by_id = {s["id"]: s for s in built}
    link = lambda i: f"<a href='#{_slug(i)}'>{_e(i)}</a>" if i in by_id else _e(i)  # noqa: E731
    h = ["<!DOCTYPE html><html lang='en'><head><meta charset='utf-8'>",
         "<meta name='viewport' content='width=device-width,initial-scale=1'>",
         "<title>Paper 1 results guide: unspecified psychosis (F29) in SLaM</title>", f"<style>{CSS}</style></head><body>",
         "<main id='top'>"]
    if CFG.DATA_LABEL:
        h.append(f"<div class='banner'>{_e(CFG.DATA_LABEL)}</div>")
    h += ["<h1>Results guide: what happens after an unspecified psychosis (F29) diagnosis</h1>",
          f"<p class='sub'>{_e(CFG.STUDY_LABEL)} &middot; South London and Maudsley NHS Foundation Trust &middot; "
          f"data {_e(F['start'])} to {_e(F['end'])} &middot; generated {datetime.date.today():%d %B %Y} &middot; "
          f"{_e(code_text())}. All counts of 1-9 are shown as &lt;10.</p>"]
    # start here
    h.append("<div class='box'><h3>Start here: the main findings in seven lines</h3><ol class='story'>")
    for _, text, where in STORY:
        t = fill(text, F)
        if NA in t:
            continue
        refs = ", ".join(link(x.strip()) for x in where.split(","))
        h.append(f"<li>{_e(t)} <span class='where'>&rarr; {refs}</span></li>")
    h.append("</ol><p><b>The four central outputs:</b> " + ", ".join(link(i) for i in START_WITH) +
             ". Everything else supports them.</p>"
             "<p class='sub'>Every output below says which people it includes, what it shows and how to read it. "
             "Main = planned for the paper; Supplement = online supplement; Data check = not for publication. Tables "
             "are also in <code>" + WORKBOOK + "</code>; figures and CSV files are in the <code>main/</code>, "
             "<code>supplementary/</code> and <code>checks/</code> folders; raw machine-readable results are in "
             "<code>technical/</code>.</p></div>")
    # map
    h.append("<div class='box'><h3>Map of all outputs, in story order</h3><table class='map'><thead><tr><th>Output</th>"
             "<th>What it is</th><th>Who is included</th><th>Where it goes</th></tr></thead><tbody>")
    for key, title, _ in SECTIONS:
        items = [s for s in built if s["section"] == key and (s["tier"] != "checks" or key == "checks")]
        if not items:
            continue
        h.append(f"<tr class='sec'><td colspan='4'>{_e(title)}</td></tr>")
        for s in items:
            who = s["who"] if len(s["who"]) < 140 else s["who"][:137] + "..."
            h.append(f"<tr><td>{link(s['id'])}</td><td>{_e(s['title'])}</td><td>{_e(who)}</td>"
                     f"<td><span class='badge b-{s['tier']}'>{_e(TIER_NAME[s['tier']])}</span></td></tr>")
    h.append("</tbody></table></div>")
    # glossary
    h.append("<div class='box'><details><summary>Key terms (glossary)</summary><dl class='gloss'>" +
             "".join(f"<dt>{_e(t)}</dt><dd>{_e(fill(x, F))}</dd>" for t, x in GLOSSARY) + "</dl></details></div>")
    # sections
    for key, title, intro in SECTIONS:
        items = [s for s in built if s["section"] == key]
        if key != "checks":
            items = [s for s in items if s["tier"] != "checks"]
        if not items and key != "checks":
            continue
        h.append(f"<h2 id='{_slug(title)}'>{_e(title)}</h2><p class='sub'>{_e(intro)}</p>")
        mains = [s for s in items if s["tier"] == "main"]
        sups = [s for s in items if s["tier"] == "supplementary"]
        for s in mains:
            h.append(_card(s))
        if sups and key != "checks":
            h.append("<h4 class='sub'>Supporting outputs for this part (supplement)</h4>")
        for s in sups + [s for s in items if s["tier"] == "checks"]:
            h.append(_card(s))
        if key == "checks":
            h.append("<section class='card' id='disclosure'><h3>Disclosure checklist</h3><p>Check these before any output "
                     "leaves CRIS.</p><ol>" + "".join(f"<li>{_e(f)}</li>" for f in flags) + "</ol></section>")
    h.append("</main></body></html>")
    with open(os.path.join(CFG.OUT_DIR, GUIDE), "w", encoding="utf-8") as f:
        f.write("".join(h))
