"""
Figures, each fully annotated so it can be read on its own: a title, who is included,
labelled areas/lines, a numbers-at-risk table where relevant, and numbered notes.
Set CFG.FIGURE_TEXT = False for journal versions (no title/notes on the image).

Disclosure: curves stop when fewer than MIN_CELL patients remain at risk. Figures 3 and 4
share protected risk counts with Table 2A. Year bars use the published cells, including masks.

Each fig_* function takes (ctx, spec): ctx holds the results and analysis data, spec is
the catalogue entry (title, who, notes, file name). It returns the path of the PNG.
"""
import os
import textwrap

import numpy as np
import pandas as pd

from . import models, primary
from .catalogue import GROUP_LABEL, SENS_LABEL
from .config import (CFG, COVARS, DX_GROUP, DX_GROUP_ORDER, DX_LABEL, LEVEL_PLAIN, LEVELS, RUN,
                     VAR_LABELS, VAR_PLAIN)
from .descriptives import MISSING_ITEMS
from .present import annual_diagnosis_counts
from .report import FLOW, FLOW_CHAINS, flow_masks, flow_removals, masked_label, small

INK, INK2, MUTED, GRID, SURFACE = "#0b0b0b", "#52514e", "#8a8984", "#e6e5e1", "#ffffff"
# Fixed colours for the seven diagnosis groups: a validated categorical palette, in an order
# that keeps adjacent stacked segments distinguishable with colour-vision deficiency.
GROUP_COLOUR = {"F29": "#e34948", "Other non-specific": "#eda100", "Schizophrenia": "#2a78d6",
                "Schizoaffective": "#1baf7a", "Bipolar": "#6250d6", "Psychotic depression": "#e87ba4",
                "Other specific": "#008300"}
DEST_COLOUR = {"Schizophrenia (F20)": GROUP_COLOUR["Schizophrenia"],
               "Schizoaffective disorder (F25)": GROUP_COLOUR["Schizoaffective"],
               "Bipolar disorder (F30/F31)": GROUP_COLOUR["Bipolar"],
               "Psychotic depression (F32.3/F33.3)": GROUP_COLOUR["Psychotic depression"],
               "Other specific (F21/F22/F24)": GROUP_COLOUR["Other specific"]}
# Outcome states after a first F29 diagnosis (Figure 3)
STATE_COLOUR = {"specific": "#2a78d6", "died": "#52514e", "discharged": "#c3c2b7", "still": "#f7d4d3"}
# Figure S3's Kaplan-Meier curve (no specific diagnosis yet) and its 95% CI band
KM_COLOUR, KM_BAND_ALPHA = STATE_COLOUR["specific"], 0.18
# Figure S4 (Kaplan-Meier beside Aalen-Johansen), drawn to the manuscript's specification: black and
# grey only, the outcomes told apart by line type: (colour, line width, dash pattern, band opacity)
JOURNAL_STYLE = {1: ("#000000", 1.7, "solid", 0.16), 2: ("#7a7a7a", 1.1, (0, (7, 3)), 0.22),
                 3: ("#000000", 1.1, (0, (1, 1.6)), 0.12)}
JOURNAL_LABEL = {1: "Specific diagnosis", 2: "Discharge", 3: "Death"}
JOURNAL_WIDTH_IN = 17 / 2.54          # two-column journal page
JOURNAL_MIN_AT_RISK = 20              # curves stop where fewer remain (at least CFG.MIN_CELL)
JOURNAL_RISK_TIMES = (0, 1, 2, 4, 6, 8, 10)
SMALL = f"<{CFG.MIN_CELL}"
WITHHELD_HATCH = "////"
# Every curve and band is drawn as an image (300 dpi), also inside a PDF, whose axes and text stay
# vector. A vector step function keeps its exact coordinates: from the size of each step a reader
# could count the events at each time, deaths included, though the tables mask them (14 Dec 2026).
RASTER = True


# ---- layout helpers -------------------------------------------------------------------
def _plt():
    import matplotlib
    matplotlib.use("Agg", force=False)
    import matplotlib.pyplot as plt
    plt.rcParams.update({
        "font.size": 9, "axes.edgecolor": MUTED, "axes.labelcolor": INK2, "axes.labelsize": 9,
        "xtick.color": INK2, "ytick.color": INK2, "xtick.labelsize": 8.5, "ytick.labelsize": 8.5,
        "axes.spines.top": False, "axes.spines.right": False, "axes.titlesize": 10, "axes.titleweight": "bold",
        "axes.titlelocation": "left", "axes.titlecolor": INK, "legend.frameon": False, "savefig.facecolor": "white",
        "lines.solid_capstyle": "round"})
    return plt


def _wrap(text, width_in, size, indent="", margin=0.6):
    chars = max(12, int((width_in - margin) / (0.6 * size / 72)))
    return textwrap.wrap(text, chars, subsequent_indent=indent, break_on_hyphens=False) or [""]


class Canvas:
    """A figure laid out in inches: header (data label, title, who is included), a body
    in which axes are placed with ax(left, bottom, width, height), and a footer of notes."""

    def __init__(self, width, body_h, spec):
        plt = _plt()
        text = CFG.FIGURE_TEXT and spec is not None
        title = _wrap(f"{spec['id']}. {spec['title']}", width, 12) if text else []
        who = _wrap("Who is included: " + spec["who"], width, 9) if text else []
        notes = []
        if text:
            for i, n in enumerate(spec.get("notes", []), start=1):
                notes += _wrap(f"{i}. {n}", width, 7.6, indent="    ")
        label = bool(CFG.DATA_LABEL)
        head = 0.12 + (0.28 if label else 0) + 0.23 * len(title) + 0.17 * len(who) + (0.12 if text else 0)
        foot = 0.12 + 0.135 * len(notes) + (0.1 if notes else 0)
        self.w, self.h, self.foot = width, head + body_h + foot, foot
        self.fig = fig = plt.figure(figsize=(width, self.h))
        y = self.h - 0.12
        if label:
            fig.text(0.3 / width, y / self.h, CFG.DATA_LABEL, size=10, weight="bold", color="#b3261e", va="top")
            y -= 0.28
        for ln in title:
            fig.text(0.3 / width, y / self.h, ln, size=12, weight="bold", color=INK, va="top")
            y -= 0.23
        for ln in who:
            fig.text(0.3 / width, y / self.h, ln, size=9, color=INK2, va="top")
            y -= 0.17
        y = foot - 0.1
        if notes:
            fig.add_artist(plt.Line2D([0.3 / width, 1 - 0.3 / width], [(foot - 0.03) / self.h] * 2,
                                      color=GRID, lw=0.8))
        for ln in notes:
            fig.text(0.3 / width, y / self.h, ln, size=7.6, color=INK2, va="top")
            y -= 0.135

    def ax(self, left, bottom, width, height, **kw):
        return self.fig.add_axes([left / self.w, (self.foot + bottom) / self.h, width / self.w, height / self.h], **kw)

    def save(self, spec):
        plt = _plt()
        folder = os.path.join(CFG.OUT_DIR, spec["tier"])
        os.makedirs(folder, exist_ok=True)
        paths = []
        for ext in CFG.FIGURE_FORMATS:
            p = os.path.join(folder, f"{spec['file']}.{ext}")
            self.fig.savefig(p, dpi=300)              # in a PDF, the resolution of the curves (RASTER)
            paths.append(p)
        plt.close(self.fig)
        return paths[0]


def _pct_axis(ax, top=1.0, step=None):
    import matplotlib.ticker as mt
    ax.set_ylim(0, top)
    step = step or (0.2 if top > 0.5 else 0.05 if top > 0.15 else 0.02)
    ax.yaxis.set_major_locator(mt.MultipleLocator(step))
    ax.yaxis.set_major_formatter(mt.FuncFormatter(lambda v, _: f"{100 * v:.0f}%"))
    ax.grid(axis="y", color=GRID, lw=0.7)
    ax.set_axisbelow(True)


def _stop_time(time):
    """Follow-up time beyond which fewer than MIN_CELL patients remain at risk."""
    t = np.sort(np.asarray(time, float))
    return float(t[-CFG.MIN_CELL]) if len(t) > CFG.MIN_CELL else 0.0


def _xmax(time):
    return min(CFG.FIGURE_MAX_YEARS, _stop_time(time))


def _grid_times(xmax):
    return [float(t) for t in np.arange(0, np.floor(xmax) + 1)] if xmax >= 2 else [0, .25, .5, .75, 1][:int(xmax * 4) + 1]


def _fmt(v):
    if isinstance(v, str):
        return "(s)" if v == "suppressed" else v
    return f"{int(v):,d}"


def risk_counts(res):
    """The published numbers at risk for Figures 3–4 and Table 2A: {time: count}, masked as one
    set with Figure 3's outcome rows and Table 2 (primary.risk_table)."""
    return res["04_primary_risk_table"]["at_risk"].to_dict()


# Rows of the table of numbers under Figure 3: (label, column of primary.risk_table, colour key)
NUMBER_ROWS = [("At risk (no outcome yet)", "at_risk", "still"),
               ("Specific diagnosis", "specific", "specific"),
               ("Discharged", "discharged", "discharged"),
               ("Died", "died", "died")]
RISK_ROW_H = 0.19


def _risk_height(rows=1):
    return 0.22 + RISK_ROW_H * rows


def _draw_risk(cv, left, width, xmax, times, res, rows=None, title=None):
    """Draw the table of numbers below the time axis: by default the shared at-risk row
    (Figure 4); Figure 3 passes NUMBER_ROWS, one row per outcome, each with the swatch of its
    area in the chart; Figure S3 passes rows without a colour, labelled left of the axis."""
    import matplotlib.patches as mp
    ax = cv.ax(left, 0, width, _risk_height(len(rows or [1])))
    ax.set_xlim(0, xmax)
    ax.set_ylim(len(rows or [1]) - 0.5, -1.2)
    ax.axis("off")
    tr = ax.get_yaxis_transform()
    x0 = (0.3 - left) / width                                   # the figure's left text margin
    title = title or ("Number of people at risk, and outcomes so far" if rows else "People still followed without an outcome")
    ax.text(x0, -1.0, title, transform=tr, ha="left", va="center", size=8, weight="bold", color=INK)
    table = res["04_primary_risk_table"]
    for i, (label, col, colour) in enumerate(rows or [("At risk", "at_risk", None)]):
        if colour:
            ax.add_patch(mp.Rectangle((x0, i - 0.32), 0.13 / width, 0.64, transform=tr, clip_on=False, lw=0.6,
                                      facecolor=STATE_COLOUR[colour],
                                      ec=MUTED if colour == "still" else STATE_COLOUR[colour]))
            ax.text(x0 + 0.2 / width, i, label, transform=tr, ha="left", va="center", size=7.8, color=INK2)
        else:
            ax.text(-0.06, i, label, transform=tr, ha="right", va="center", size=7.8, color=INK2)
        for t in times:
            ax.text(t, i, table.loc[t, col], ha="center", va="center", size=7.8, color=INK)


def _value_panel(cv, left, bottom, width, height, items, cols, title):
    """A legend that doubles as a small table: swatch | name | values at chosen times."""
    import matplotlib.patches as mp
    ax = cv.ax(left, bottom, width, height)
    ax.axis("off")
    ax.set_xlim(0, width)
    ax.set_ylim(0, height)
    y = height - 0.05
    ax.text(0, y, title, size=8.5, weight="bold", color=INK, va="top")
    y -= 0.3
    xcols = [width - 0.5 * (len(cols) - i) + 0.25 for i in range(len(cols))]
    for x, c in zip(xcols, cols):
        ax.text(x, y, c, size=7.8, color=INK2, ha="center", va="bottom", weight="bold")
    y -= 0.08
    namew = (xcols[0] - 0.3 if cols else width) - 0.25
    for name, colour, vals, style in items:
        lines = _wrap(name, namew, 7.8, margin=0)
        hh = 0.15 * len(lines) + 0.1
        if style == "line":
            ax.plot([0, 0.18], [y - 0.1] * 2, color=colour, lw=2)
        else:
            ax.add_patch(mp.Rectangle((0, y - 0.17), 0.16, 0.14, facecolor=colour, lw=0.6,
                                      hatch=WITHHELD_HATCH if style == "hatched" else None,
                                      ec=MUTED if colour in (STATE_COLOUR["still"], "#ffffff") else colour))
        for k, ln in enumerate(lines):
            ax.text(0.25, y - 0.04 - 0.15 * k, ln, size=7.8, color=INK, va="top")
        for x, v in zip(xcols, vals):
            ax.text(x, y - 0.04, v, size=7.8, color=INK, ha="center", va="top")
        y -= hh
    return ax


def _pct(v, d=1):
    return "-" if v is None or not np.isfinite(v) else f"{100 * v:.{d}f}%"


def _at(curves, col, t):
    up = curves.loc[:t]
    return float(up[col].iloc[-1]) if col in up and len(up) else 0.0


# ---- Figure 1: flow diagram -----------------------------------------------------------
def _box(ax, x, y, w, h, text, fc="#ffffff", ec=MUTED, lw=1.0, size=8.5, weight="normal", align="center", sub=None):
    """Rounded box; `text` in `weight`, optional `sub` text below it in normal weight."""
    import matplotlib.patches as mp
    ax.add_patch(mp.FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=0.06", fc=fc, ec=ec, lw=lw))
    tx = x + w / 2 if align == "center" else x + 0.12
    if sub is None:
        ax.text(tx, y + h / 2, text, ha=align, va="center", size=size, color=INK, weight=weight, linespacing=1.35)
        return
    n1, n2 = text.count("\n") + 1, sub.count("\n") + 1
    lh = size * 1.35 / 72
    top = y + h / 2 + (n1 + n2) * lh / 2
    ax.text(tx, top, text, ha=align, va="top", size=size, color=INK, weight=weight, linespacing=1.35)
    ax.text(tx, top - n1 * lh - 0.03, sub, ha=align, va="top", size=size - 0.5, color=INK2, linespacing=1.35)


def _arrow(ax, x0, y0, x1, y1):
    ax.annotate("", xy=(x1, y1), xytext=(x0, y0), arrowprops=dict(arrowstyle="-|>", color=INK2, lw=1, shrinkA=0, shrinkB=0))


def _removals(chain, labels):
    """[(reason, n)]: the patients removed between the steps the cohort flow shows, with the
    reasons of any masked steps merged, exactly as in the flow table (report.flow_masks), so the
    two can't be combined to recover a count of 1-9."""
    out = []
    for keys, k in flow_removals(FLOW, chain):
        names = [labels[x] for x in keys if x in labels]
        if k and names:
            out.append((names[0] + "".join(f"; or {s[0].lower() + s[1:]}" for s in names[1:]), k))
    return out


def _share_of(k, total):
    """' (12.3%)' after a count shown in the flow diagram; nothing if either count is hidden, so a
    percentage never reveals a count that is not printed."""
    if total is None or not k or not total or small(k) or small(total):
        return ""
    return f" ({100 * k / total:.1f}%)"


def fig_flow(ctx, spec):
    pat = ctx["pat"]
    n = {r["key"]: int(r["n_patients"]) for r in FLOW if r.get("key")}
    hidden = flow_masks(FLOW)
    end = RUN.admin_end.strftime("%d %b %Y")
    reasons = _removals(FLOW_CHAINS[0], {
        "legacy": "Diagnosis dated before 2007 (legacy record)",
        "admin_end": f"First diagnosis after the end of usable data ({end})",
        "oasis": "Only ever seen by the OASIS at-risk service",
        "oasis_any": "A diagnosis recorded by OASIS, though also seen by other teams",
        "symptom": "Bipolar or unspecified mood diagnosis with no psychotic symptom ever recorded",
        "death": "Death recorded before the diagnosis (data error)"})
    excl1 = n["extract"] - n["cohort"]
    n_extract = masked_label(n["extract"]) if "extract" in hidden else f"{n['extract']:,d}"
    of_extract = None if "extract" in hidden else n["extract"]
    n_f29 = int((pat["first_dx"] == CFG.INDEX_DX).sum())
    n_spec = int(pat["first_specific"].sum())
    n_ons = len(pat) - n_f29 - n_spec
    days = CFG.MIN_CARE_DAYS
    unusable = "First diagnosis on or after the end of usable data" + (
        "" if CFG.INCLUDE_IMMEDIATE_DISCHARGES else ", or left out as an immediate discharge")
    r2 = _removals(FLOW_CHAINS[1], {
        "prior_bipolar": "Earlier bipolar diagnosis that did not meet the symptom rule",
        "same_day": "Specific diagnosis recorded on the same day as F29",
        "everyone": unusable,
        "late_index": f"Diagnosed less than {days} days before the end of the data",
        "primary": f"SLaM care ended (discharge or death) within {days} days of diagnosis" if "everyone" in n else unusable})
    excl2 = n["f29"] - n["primary"]
    immediate = n.get("not_active", 0) + n.get("discharged_at_index", 0)

    sm = lambda k: f"{k:,d}{_share_of(k, n_f29)}" if k >= CFG.MIN_CELL or k == 0 else SMALL  # noqa: E731
    txt = f"Excluded: n = {sm(excl2)}" + "".join(
        "\n" + "\n   ".join(_wrap(f"\u2022 {r}: {sm(k)}", 3.4, 7.6, margin=0)) for r, k in r2)
    bh = 0.2 + 0.16 * (txt.count("\n") + 1)
    # The F29 exclusions sit between the three groups and the primary box, 1 unit apart. With
    # more reasons than fit (the one-month rule adds two), the primary box moves down.
    drop = max(0.0, bh - 0.9)

    W, H = 10.0, 6.3
    cv = Canvas(W, H + drop, spec)
    ax = cv.ax(0, 0, W, H + drop)
    ax.set_xlim(0, W)
    ax.set_ylim(-drop, H)
    ax.axis("off")
    mx, mw = 0.6, 4.6
    cx = mx + mw / 2
    _box(ax, mx, 5.45, mw, 0.8, f"People in the CRIS extract with at least one psychosis-spectrum\n"
         f"or affective diagnosis recorded in SLaM\nn = {n_extract}")
    reasons = [(f"{r}: {k:,d}{_share_of(k, of_extract)}") for r, k in reasons]
    lines = sum(len(_wrap(f"- {r}", 3.9, 7.8, margin=0)) for r in reasons)
    eh = 0.34 + 0.17 * lines
    ex = "\n".join("\n   ".join(_wrap(f"\u2022 {r}", 3.9, 7.8, margin=0)) for r in reasons)
    _box(ax, 5.6, 4.75 - eh / 2, 4.2, eh, f"Excluded: n = {excl1:,d}{_share_of(excl1, of_extract)}\n" + ex
         if excl1 >= CFG.MIN_CELL or excl1 == 0 else f"Excluded: n = {SMALL}", fc="#f7f7f5", size=7.8, align="left")
    _arrow(ax, cx, 5.45, cx, 4.0)
    ax.plot([cx, 5.6], [4.75, 4.75], color=INK2, lw=1)
    _box(ax, mx, 3.2, mw, 0.8, "STUDY COHORT", weight="bold", fc="#f3f2ee",
         sub=f"first psychosis-spectrum disorder, or affective disorder with psychotic\nsymptoms, "
             f"recorded {pd.Timestamp(CFG.OBS_START):%d %b %Y} to {end}: n = {len(pat):,d}{_share_of(len(pat), of_extract)}")
    xs = [0.2, 3.5, 6.8]
    ax.plot([cx, cx], [3.2, 2.95], color=INK2, lw=1)
    ax.plot([xs[0] + 1.5, xs[2] + 1.5], [2.95, 2.95], color=INK2, lw=1)
    boxes = [("First diagnosis F29", f"(unspecified non-organic psychosis)\nn = {n_f29:,d}{_share_of(n_f29, len(pat))}",
              GROUP_COLOUR["F29"]),
             ("First diagnosis other non-specific", f"(F23, F28, F39, F1x.5)\nn = {n_ons:,d}{_share_of(n_ons, len(pat))}",
              GROUP_COLOUR["Other non-specific"]),
             ("First diagnosis specific", f"(F20-F22, F24, F25, F30/F31, F32.3/F33.3)\n"
              f"n = {n_spec:,d}{_share_of(n_spec, len(pat))}", GROUP_COLOUR["Schizophrenia"])]
    for x, (t1, t2, c) in zip(xs, boxes):
        _arrow(ax, x + 1.5, 2.95, x + 1.5, 2.7)
        _box(ax, x, 1.95, 3.0, 0.75, t1, sub=t2, ec=c, lw=2, weight="bold")
    ax.text(xs[-1] + 1.5, 1.8, "The three groups are compared in\nTable S1A, Figure 2 and Table 3", size=7.8,
            color=INK2, ha="center", va="top")
    _arrow(ax, 1.7, 1.95, 1.7, 0.95 - drop)
    mid = 1.45 - drop / 2
    ax.plot([1.7, 2.3], [mid, mid], color=INK2, lw=1)
    _box(ax, 2.3, mid - bh / 2, 3.8, bh, txt, fc="#f7f7f5", size=7.6, align="left")
    imm = f"{immediate:,d}{_share_of(immediate, n['primary'])}" if immediate >= CFG.MIN_CELL or immediate == 0 else SMALL
    if "everyone" in n:              # the one-month rule (CFG.MIN_CARE_DAYS)
        sub = (f"still under SLaM care {days} days after the first F29 diagnosis, followed from the diagnosis;\n"
               f"sensitivity analysis S8 includes everyone who could be followed (n = {n['everyone']:,d})")
    else:
        sub = (f"followed from the date of the first F29 diagnosis; includes {imm} people with no\n"
               f"follow-up (discharged on the day of diagnosis, or not under SLaM care at the time)")
    _box(ax, 0.2, -drop, 5.7, 0.95, f"PRIMARY ANALYSIS (Table 1, Figures 3-5, Table 2): n = {n['primary']:,d}"
         f"{_share_of(n['primary'], n_f29)}", ec=GROUP_COLOUR["F29"], lw=2, weight="bold", fc="#fdf1f1", sub=sub)
    return cv.save(spec)


# ---- Figure 2: trends --------------------------------------------------------------------
def _year_groups(counts, totals):
    """Colour each published diagnosis count. All withheld or unrecorded cases share the remainder."""
    n = pd.to_numeric(totals, errors="coerce")
    n = n[n >= CFG.MIN_CELL]
    counts = counts.reindex(n.index).apply(pd.to_numeric, errors="coerce")
    shares = pd.DataFrame(0.0, index=n.index, columns=DX_GROUP_ORDER)
    for group in DX_GROUP_ORDER:
        cols = [DX_LABEL[c] for c in DX_GROUP if DX_GROUP[c] == group and DX_LABEL[c] in counts]
        if cols:
            shares[group] = counts[cols].sum(axis=1) / n
    remainder = (1 - shares.sum(axis=1)).round(12).clip(lower=0)
    return shares, remainder


def _stacked_years(ax, sh, hidden, label_years):
    years = sh.index.values
    bottom = np.zeros(len(years))
    for g in DX_GROUP_ORDER:
        ax.bar(years, sh[g].values, bottom=bottom, width=0.78, color=GROUP_COLOUR[g], edgecolor=SURFACE, lw=0.8)
        if g == "F29":
            for yr in label_years:
                i = list(years).index(yr)
                v = sh[g].values[i]
                if v >= 0.05:
                    ax.text(yr, v / 2, f"{100 * v:.0f}%", ha="center", va="center", size=7.6, color="white",
                            weight="bold")
        bottom += sh[g].values
    if hidden.sum() > 0:
        ax.bar(years, hidden.values, bottom=bottom, width=0.78, color="#ffffff", edgecolor=MUTED, hatch=WITHHELD_HATCH, lw=0.5)
    _pct_axis(ax, 1.0, 0.2)
    ax.set_xlim(years.min() - 0.6, years.max() + 0.6)
    ax.set_xticks(years)
    ax.set_xticklabels([str(y) for y in years], size=8)
    ax.tick_params(axis="x", length=0)


def _n_row(ax, years, ns, label):
    tr = ax.get_xaxis_transform()
    ax.text(years.min() - 0.6, -0.13, label, transform=tr, ha="right", va="center", size=7.6, color=INK2)
    for yr, k in zip(years, ns):
        ax.text(yr, -0.13, k if isinstance(k, str) else f"{k:,d}", transform=tr, ha="center", va="center", size=7,
                color=INK)


def fig_trends(ctx, spec):
    res = ctx["res"]
    s2, s3 = annual_diagnosis_counts(res)
    sh, hid = _year_groups(s2, s2["All"])
    shb, hidb = _year_groups(s3, s3["All"])
    W = 11.0
    ph = 2.7
    body = ph * 2 + 1.6
    cv = Canvas(W, body, spec)
    L, PW = 1.35, 7.0
    axa = cv.ax(L, ph + 1.25, PW, ph)
    yrs = sh.index.to_numpy(dtype=int)
    if len(yrs):
        _stacked_years(axa, sh, hid, [yrs.min(), yrs[len(yrs) // 2], yrs.max()])
        _n_row(axa, yrs, s2.loc[yrs, "All"], "Newly diagnosed:")
    axa.set_title("A. First diagnosis given to people newly diagnosed in each year", pad=8)
    axa.set_ylabel("% of newly diagnosed people")
    if len(shb):
        axb = cv.ax(L, 0.45, PW, ph)
        yb = shb.index.values
        _stacked_years(axb, shb, hidb, [yb.min(), yb[len(yb) // 2], yb.max()])
        axb.set_title("B. Year-end snapshot: diagnosis held on 31 December by everyone under SLaM care that month", pad=8)
        axb.set_ylabel("% of people under care on 31 December")
        _n_row(axb, yb, s3.loc[yb, "All"], "Under care:")
    # shared legend, top-to-bottom in the same order as the stack
    items = [(GROUP_LABEL[g], GROUP_COLOUR[g], [], "box") for g in DX_GROUP_ORDER[::-1]]
    if hid.sum() > 0 or hidb.sum() > 0:
        items = [("Withheld counts or unrecorded diagnoses", "#ffffff", [], "hatched")] + items
    _value_panel(cv, L + PW + 0.35, ph + 0.2, 2.2, ph + 0.9, items, [], "Diagnosis group\n(published counts only)")
    return cv.save(spec)


# ---- Figure 3: competing outcomes after a first F29 diagnosis -------------------------
def fig_outcomes(ctx, spec):
    d, c = ctx["d"], ctx["res"]["_curves_primary"]
    xmax = _xmax(d["time"])
    c = c[c.index <= xmax]
    t = np.r_[0, c.index.values, xmax]
    get = lambda k: np.r_[0, c[f"est_{k}"].values, c[f"est_{k}"].values[-1]] if f"est_{k}" in c else np.zeros(len(t))  # noqa
    spec_, disc, died = get(1), get(2), get(3)
    still = 1 - spec_ - disc - died
    layers = [("specific", spec_), ("died", died), ("discharged", disc), ("still", still)]

    W = 10.6
    times = _grid_times(xmax)
    th = _risk_height(len(NUMBER_ROWS))
    PH = 3.9
    cv = Canvas(W, PH + th + 0.75, spec)
    L, PW = 2.05, 5.3
    ax = cv.ax(L, th + 0.6, PW, PH)
    ax.stackplot(t, *[y for _, y in layers], step="post", colors=[STATE_COLOUR[k] for k, _ in layers],
                 edgecolor=SURFACE, lw=0.6, rasterized=RASTER)
    ax.set_xlim(0, xmax)
    _pct_axis(ax, 1.0, 0.2)
    ax.grid(False)
    ax.set_ylabel("Percentage of people")
    ax.set_xlabel("Years since first F29 diagnosis")
    ax.xaxis.set_major_locator(__import__("matplotlib").ticker.FixedLocator(times))
    lm = [y for y in (1, 4) if y <= xmax]
    _landmark_lines(ax, lm)
    # names inside the bands, where each band is thickest
    names = {"specific": "Received a specific diagnosis", "discharged": "Discharged from SLaM care,\ndiagnosis still non-specific",
             "still": "Still under SLaM care,\ndiagnosis still non-specific"}
    cum = np.cumsum([y for _, y in layers], axis=0)
    lo_all = np.vstack([np.zeros(len(t)), cum[:-1]])
    for i, (k, y) in enumerate(layers):
        if k in names:
            _band_label(ax, t, lo_all[i], cum[i], names[k], xmax, PW, "white" if k == "specific" else INK,
                        "bold" if k == "still" else "normal")
    if died.max() > 0:
        x = 0.86 * xmax
        j = np.searchsorted(t, x, side="right") - 1
        ymid = spec_[j] + died[j] / 2
        ax.annotate("Died", xy=(x, ymid), xytext=(x, ymid + 0.09), ha="center", size=8, color=INK,
                    arrowprops=dict(arrowstyle="-", color=INK, lw=0.8))
    # value panel: estimated % in each state at the landmarks
    vals = {k: [_pct(_at(c, f"est_{code}", y)) for y in lm] for k, code in (("specific", 1), ("discharged", 2), ("died", 3))}
    vals["still"] = [_pct(1 - sum(_at(c, f"est_{code}", y) for code in (1, 2, 3))) for y in lm]
    items = [("Still under SLaM care, diagnosis still non-specific", STATE_COLOUR["still"], vals["still"], "box"),
             ("Discharged from SLaM care, diagnosis still non-specific", STATE_COLOUR["discharged"], vals["discharged"], "box"),
             ("Died", STATE_COLOUR["died"], vals["died"], "box"),
             ("Received a specific diagnosis", STATE_COLOUR["specific"], vals["specific"], "box")]
    _value_panel(cv, L + PW + 0.3, th + 0.6 + PH - 2.6, 2.9, 2.6, items, [f"{y} yr" for y in lm],
                 "Estimated % of people at")
    _draw_risk(cv, L, PW, xmax, times, ctx["res"], NUMBER_ROWS)
    return cv.save(spec)


def _landmark_lines(ax, years):
    for y in years:
        ax.axvline(y, color=INK, lw=0.8, ls=(0, (2, 2)))
        ax.text(y, 1.01, f"{y} year{'s' if y > 1 else ''}", ha="center", va="bottom", size=7.8, color=INK2,
                transform=ax.get_xaxis_transform())


def _band_label(ax, t, lower, upper, text, xmax, width_in, colour, weight):
    """Put `text` inside a stacked band where the band has the most vertical room for the
    whole width of the text (trying a narrower 3-line version too). If the band is too
    thin everywhere, point to it from outside with a leader line."""
    words = text.replace("\n", " ").split()
    for lines in (text.split("\n"), textwrap.wrap(" ".join(words), 18)):
        w = max(len(ln) for ln in lines) * 0.6 * 8.2 / 72 / width_in * xmax * 1.05
        h = 0.045 * len(lines) + 0.02
        best = None
        for x0 in np.linspace(0.02 * xmax, max(0.02 * xmax, 0.97 * xmax - w), 60):
            k = (t >= x0 - 1e-9) & (t <= x0 + w)
            k[max(np.searchsorted(t, x0, side="right") - 1, 0)] = True
            room = upper[k].min() - lower[k].max()
            if best is None or room > best[0]:
                best = (room, x0, (upper[k].min() + lower[k].max()) / 2)
        if best and best[0] >= h:
            ax.text(best[1], best[2], "\n".join(lines), ha="left", va="center", size=8.2, color=colour, weight=weight)
            return
    thick = upper - lower
    ok = t > 0.05 * xmax
    if ok.any() and thick[ok].max() > 0.005:
        j = np.argmax(np.where(ok, thick, -1))
        ax.annotate(" ".join(words), xy=(t[j], lower[j] + thick[j] / 2), xytext=(0.45 * xmax, 0.5 * (lower[j] + upper[j])
                    - 0.12 if upper[j] > 0.5 else upper[j] + 0.12), size=8.2, color=INK, weight=weight, ha="left",
                    va="center", arrowprops=dict(arrowstyle="-", color=INK, lw=0.8))


# ---- Figure 4: which specific diagnosis --------------------------------------------------
def _dest_status(d):
    dests = [g for g, n in primary.destination_counts(d).items() if isinstance(n, int) and n >= CFG.MIN_CELL]
    code = d["dest"].map({g: i + 1 for i, g in enumerate(dests)})
    status = np.where(d["status"] == 1, code.fillna(len(dests) + 1), np.where(d["status"] > 1, len(dests) + 2, 0))
    return dests, status.astype(int)


def fig_destinations(ctx, spec):
    d = ctx["d"]
    xmax = _xmax(d["time"])
    dests, status = _dest_status(d)
    c = models.cif_curves(d["time"], status)
    c = c[c.index <= xmax]
    times = _grid_times(xmax)
    th = 0.41
    W, PH = 10.6, 3.6
    cv = Canvas(W, PH + th + 0.75, spec)
    L, PW = 2.05, 5.3
    ax = cv.ax(L, th + 0.6, PW, PH)
    top = 0
    lm = [y for y in (1, 4) if y <= xmax]
    items = []
    for i, g in enumerate(dests, start=1):
        if f"est_{i}" not in c:
            continue
        x = np.r_[0, c.index.values, xmax]
        y = np.r_[0, c[f"est_{i}"].values, c[f"est_{i}"].values[-1]]
        lo = np.r_[0, c[f"lo_{i}"].fillna(0).values, c[f"lo_{i}"].fillna(0).values[-1]]
        hi = np.r_[0, c[f"hi_{i}"].fillna(0).values, c[f"hi_{i}"].fillna(0).values[-1]]
        ax.fill_between(x, lo, hi, step="post", color=DEST_COLOUR.get(g, MUTED), alpha=0.13, lw=0, rasterized=RASTER)
        ax.step(x, y, where="post", color=DEST_COLOUR.get(g, MUTED), lw=2, rasterized=RASTER)
        top = max(top, np.nanmax(hi))
        items.append((g, DEST_COLOUR.get(g, MUTED), [_pct(_at(c, f"est_{i}", yy)) for yy in lm], "line"))
    step = 0.02 if top <= 0.16 else 0.05
    _pct_axis(ax, max(step, np.ceil(top * 1.08 / step) * step), step)
    ax.set_xlim(0, xmax)
    ax.xaxis.set_major_locator(__import__("matplotlib").ticker.FixedLocator(times))
    ax.set_ylabel("Percentage of people")
    ax.set_xlabel("Years since first F29 diagnosis")
    _landmark_lines(ax, lm)
    _value_panel(cv, L + PW + 0.3, th + 0.6 + PH - 2.5, 2.9, 2.5, items, [f"{y} yr" for y in lm],
                 "Estimated % who had received\neach diagnosis by")
    _draw_risk(cv, L, PW, xmax, times, ctx["res"])
    return cv.save(spec)


# ---- Figure S3: Kaplan-Meier time to a specific diagnosis ------------------------------------
KM_ROWS = [("At risk", "at_risk", None), ("Censored so far", "censored", None)]


def fig_km(ctx, spec):
    """The probability of no specific diagnosis yet (Kaplan-Meier: discharge, death and the data
    end censored), with its 95% CI shaded, and the numbers at risk and censored underneath."""
    import matplotlib.ticker as mt
    d, km = ctx["d"], ctx["res"].get("_km_primary")
    if km is None or not len(km):
        return None
    xmax = _xmax(d["time"])
    km = km[km.index <= xmax]
    if km.index[0] > 0:                                   # the curve starts at 1 at time 0
        km = pd.concat([pd.DataFrame({"est": [1.0], "lo": [1.0], "hi": [1.0]}, index=[0.0]), km])
    x = np.r_[km.index.values, xmax]
    ext = lambda col: np.r_[km[col].values, km[col].values[-1]]  # noqa: E731
    times = _grid_times(xmax)
    th = _risk_height(len(KM_ROWS))
    W, PH = 9.0, 3.9
    cv = Canvas(W, PH + th + 0.75, spec)
    L, PW = 1.9, 6.7
    ax = cv.ax(L, th + 0.6, PW, PH)
    ax.fill_between(x, ext("lo"), ext("hi"), step="post", color=KM_COLOUR, alpha=KM_BAND_ALPHA, lw=0,
                    label="95% confidence interval", rasterized=RASTER)
    ax.step(x, ext("est"), where="post", color=KM_COLOUR, lw=2, label="Kaplan-Meier estimate", rasterized=RASTER)
    ax.set_xlim(0, xmax)
    ax.set_ylim(0, 1.0)
    ax.yaxis.set_major_locator(mt.MultipleLocator(0.2))
    ax.yaxis.set_major_formatter(mt.FormatStrFormatter("%.1f"))
    ax.grid(axis="y", color=GRID, lw=0.7)
    ax.set_axisbelow(True)
    ax.set_ylabel("Probability of no specific diagnosis yet")
    ax.set_xlabel("Years since first F29 diagnosis")
    ax.xaxis.set_major_locator(mt.FixedLocator(times))
    ax.legend(loc="upper right", fontsize=8)
    _draw_risk(cv, L, PW, xmax, times, ctx["res"], KM_ROWS, "Number at risk, and number censored so far")
    return cv.save(spec)


# ---- Figure S4: Kaplan-Meier beside Aalen-Johansen (manuscript Figure 1) --------------------------
def journal_stop(time):
    """Where Figure S4's curves stop: the last follow-up time at which at least JOURNAL_MIN_AT_RISK
    people (and never fewer than MIN_CELL) remain at risk. All its curves share one risk set."""
    k = max(JOURNAL_MIN_AT_RISK, CFG.MIN_CELL)
    t = np.sort(np.asarray(time, float))
    return float(t[-k]) if len(t) >= k else 0.0


def journal_curves(res, d):
    """{outcome code: (time, estimate, CI low, CI high)} for each panel of Figure S4, up to
    journal_stop and starting at 0: 'km' is 1 minus the Kaplan-Meier estimate with the other two
    outcomes censored, 'aj' the Aalen-Johansen cumulative incidence."""
    stop = journal_stop(d["time"])
    out = {"km": {}, "aj": {}}
    for k, km in res.get("_km_outcomes_primary", {}).items():
        if k in JOURNAL_LABEL and len(km):
            km = km[km.index <= stop]
            out["km"][k] = (km.index.values, 1 - km["est"].values, 1 - km["hi"].values, 1 - km["lo"].values)
    aj = res["_curves_primary"]
    aj = aj[aj.index <= stop]
    for k in JOURNAL_LABEL:
        if f"est_{k}" in aj:
            out["aj"][k] = (aj.index.values, aj[f"est_{k}"].values, aj[f"lo_{k}"].fillna(0).values,
                            aj[f"hi_{k}"].fillna(0).values)
    for panel in out.values():
        for k, (t, *ys) in panel.items():                    # start at 0 and run on to the stop
            panel[k] = (np.r_[0, t, stop], *[np.r_[0, y, y[-1] if len(y) else 0] for y in ys])
    return out, stop


def _journal_panel(ax, curves, xmax, title, letter, with_ci, legend):
    import matplotlib.ticker as mt
    from matplotlib.lines import Line2D
    for k, (t, y, lo, hi) in curves.items():
        colour, lw, dash, alpha = JOURNAL_STYLE[k]
        if with_ci:
            ax.fill_between(t, lo, hi, step="post", color=colour, alpha=alpha, lw=0, rasterized=RASTER)
        ax.step(t, y, where="post", color=colour, lw=lw, ls=dash, rasterized=RASTER, solid_joinstyle="miter")
    for y in (1, 4):
        if y <= xmax:
            ax.axvline(y, color="#000000", lw=0.6, ls=(0, (1, 2)))
    ax.set_xlim(0, xmax)
    ax.set_ylim(0, 1)
    ax.yaxis.set_major_locator(mt.MultipleLocator(0.1))
    ax.yaxis.set_major_formatter(mt.FormatStrFormatter("%.1f"))
    ax.xaxis.set_major_locator(mt.MultipleLocator(1 if xmax <= 12 else 2))
    ax.grid(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color("#000000")
        ax.spines[side].set_linewidth(0.7)
    ax.tick_params(colors="#000000", labelsize=7, width=0.7, length=3)
    ax.set_xlabel("Years since first F29 diagnosis", size=7.5, color="#000000", labelpad=2)
    ax.set_ylabel("Cumulative incidence proportion", size=7.5, color="#000000")
    ax.set_title(title, size=8.5, weight="normal", loc="center", color="#000000", pad=4)
    ax.text(-0.2, 1.04, letter, transform=ax.transAxes, size=11, weight="bold", color="#000000",
            ha="left", va="bottom")
    if legend:
        handles = [Line2D([], [], color=JOURNAL_STYLE[k][0], lw=JOURNAL_STYLE[k][1], ls=JOURNAL_STYLE[k][2])
                   for k in JOURNAL_LABEL]
        ax.legend(handles, list(JOURNAL_LABEL.values()), loc="upper left", fontsize=7, frameon=False,
                  handlelength=3.2, borderaxespad=0.3, labelspacing=0.3)


def _journal_risk(cv, left, width, xmax, risk):
    ax = cv.ax(left, 0, width, 0.3)
    ax.set_xlim(0, xmax)
    ax.set_ylim(0, 1)
    ax.axis("off")
    ax.text(0, 0.68, "Number at risk", size=7, weight="bold", color="#000000", ha="left", va="center")
    for t in JOURNAL_RISK_TIMES:
        if t <= xmax:
            ax.text(t, 0.18, risk.get(t, "-"), size=6.6, color="#000000", ha="center", va="center")


def fig_km_vs_aj(ctx, spec):
    """Manuscript Figure 1, to its specification: A, 1 minus the Kaplan-Meier estimate for each outcome
    with the other two censored; B, the Aalen-Johansen cumulative incidence with the three competing.
    Black and grey only, no gridlines, no text but the panels' own, 17 cm wide, PNG (300 dpi) and PDF,
    without and with 95% CI bands. The numbers at risk are Figure 3's (masked with Table 2)."""
    res, d = ctx["res"], ctx["d"]
    curves, stop = journal_curves(res, d)
    if not curves["km"] or not curves["aj"]:
        return None
    t = np.sort(d["time"].to_numpy(float))
    xmax = float(CFG.FIGURE_MAX_YEARS) if t[-1] >= CFG.FIGURE_MAX_YEARS else max(1.0, float(np.ceil(t[-1])))
    risk = risk_counts(res)
    plt = _plt()
    folder = os.path.join(CFG.OUT_DIR, spec["tier"])
    os.makedirs(folder, exist_ok=True)
    W, PH, L, GAP, R = JOURNAL_WIDTH_IN, 2.55, 0.62, 0.62, 0.2
    PW = (W - L - GAP - R) / 2
    paths = []
    for suffix, with_ci in (("", False), ("_with_CI", True)):
        cv = Canvas(W, PH + 0.85, None)                   # no title or notes: the caption is the manuscript's
        for i, (key, title) in enumerate((("km", "Kaplan–Meier estimator"), ("aj", "Aalen–Johansen estimator"))):
            left = L + i * (PW + GAP)
            ax = cv.ax(left, 0.62, PW, PH)
            _journal_panel(ax, curves[key], xmax, title, "AB"[i], with_ci, legend=i == 0)
            _journal_risk(cv, left, PW, xmax, risk)
        for ext in ("png", "pdf"):
            p = os.path.join(folder, f"{spec['file']}{suffix}.{ext}")
            cv.fig.savefig(p, dpi=300)
            paths.append(p)
        plt.close(cv.fig)
    spec["files"] = paths
    return paths[0]


# ---- Figure 5: forest plot with its numbers -----------------------------------------------
def _recorded_age(counts, measure):
    """Show a subtotal only when the shared age-band counts and their complement are visible."""
    bands = [counts.get((measure, "age_group", lv), 0) for lv in LEVELS["age_group"]]
    missing = counts[measure, "age_group", "Missing"]
    if isinstance(missing, str) or any(isinstance(n, str) for n in bands):
        return "(s)"
    return _fmt(sum(bands))


def forest_rows(res, d):
    """Rows of the forest plot / Table S5: one per covariate level, with patient and
    event counts and unadjusted and adjusted hazard ratios."""
    adj, una = res.get("03_primary_cox_adjusted"), res.get("03_primary_cox_unadjusted")

    def hr(tab, term):
        if tab is None:
            return None
        r = tab[tab["term"] == term]
        return None if r.empty or not np.isfinite(r["estimate"].iloc[0]) else r.iloc[0]

    def cnt(x):
        return f"{x:,d}" if x == 0 or x >= CFG.MIN_CELL else SMALL

    rows = []
    for v in COVARS:
        lab = VAR_PLAIN.get(v, v)
        if v in LEVELS:
            levels = list(LEVELS[v])
            rows.append({"kind": "head", "label": lab})
            for k, lv in enumerate(levels):
                x = d[d[v].astype(object) == lv]
                term = f"{VAR_LABELS[v]}: {lv} vs {levels[0]}"
                rows.append({"kind": "level", "label": LEVEL_PLAIN.get(lv, lv) + (" (reference)" if k == 0 else ""),
                             "n": _fmt(res["_primary_counts"].get(("patients", v, lv), 0)),
                             "events": _fmt(res["_primary_counts"].get(("transitions", v, lv), 0)), "ref": k == 0,
                             "una": hr(una, term), "adj": hr(adj, term)})
        elif v == "age10" and d[v].isna().any():
            counts = res["_primary_counts"]
            rows.append({"kind": "cont", "label": lab, "n": _recorded_age(counts, "patients"),
                         "events": _recorded_age(counts, "transitions"),
                         "una": hr(una, VAR_LABELS[v]), "adj": hr(adj, VAR_LABELS[v])})
        else:
            # Recorded and not recorded come from Table 1's linked 'not recorded' item
            # (descriptives.MISSING_ITEMS), masked with Table 1's F29 column.
            x = d[d[v].notna()]
            item = MISSING_ITEMS.get(v)
            counts = res["_primary_counts"]
            linked = lambda measure, own: (_fmt(counts[measure, item, "No"])  # noqa: E731
                                           if (measure, item, "No") in counts else cnt(own))
            rows.append({"kind": "cont", "label": lab, "n": linked("patients", len(x)),
                         "events": linked("transitions", int(x["event"].sum())),
                         "una": hr(una, VAR_LABELS[v]), "adj": hr(adj, VAR_LABELS[v])})
        miss = int(d[v].isna().sum())
        if miss:
            key = (("patients", "age_group", "Missing") if v == "age10" else
                   ("patients", MISSING_ITEMS[v], "Yes") if v in MISSING_ITEMS else ("patients", v, "Missing"))
            rows.append({"kind": "level", "label": "Not recorded (not in adjusted model)",
                         "n": _fmt(res["_primary_counts"].get(key, cnt(miss))), "events": "",
                         "una": None, "adj": None, "missing": True})
    return rows


def _excludes_one(r):
    """95% CI excludes 1 as printed (2 decimals), so bold never sits on '...-1.00'."""
    return r is not None and (round(r["CI_low"], 2) > 1 or round(r["CI_high"], 2) < 1)


def _hr_text(r, ref=False):
    if ref:
        return "1 (reference)"
    if r is None:
        return ""
    return f"{r['estimate']:.2f} ({r['CI_low']:.2f}\u2013{r['CI_high']:.2f})"


def fig_forest(ctx, spec):
    import matplotlib.ticker as mt
    res, d = ctx["res"], ctx["d"]
    rows = [r for r in forest_rows(res, d) if not r.get("missing")]
    rh = 0.25
    W = 8.3
    body = rh * (len(rows) + 1) + 1.0
    cv = Canvas(W, body, spec)
    cols = [("Characteristic", 0.3, "left"), ("Adjusted HR (95% CI)", 4.35, "center")]
    tab = cv.ax(0, 0.8, W, rh * (len(rows) + 1))
    tab.set_xlim(0, W)
    tab.set_ylim(len(rows) + 0.5, -0.9)
    tab.axis("off")
    for name, x, ha in cols:
        tab.text(x, -0.35, name, ha=ha, va="center", size=8, weight="bold", color=INK, linespacing=1.1)
    tab.plot([0.3, W - 0.3], [0.45, 0.45], color=MUTED, lw=0.8)
    PL, PW = 5.55, 2.45
    ax = cv.ax(PL, 0.8, PW, rh * (len(rows) + 1))
    ax.set_ylim(len(rows) + 0.5, -0.9)
    ests = [r["adj"] for r in rows if r.get("adj") is not None]
    lo = min([e["CI_low"] for e in ests] + [0.6])
    hi = max([e["CI_high"] for e in ests] + [1.6])
    lo, hi = max(lo / 1.1, 0.1), min(hi * 1.1, 10)
    ax.set_xscale("log")
    ax.set_xlim(lo, hi)
    ticks = [t for t in (0.1, 0.2, 0.25, 0.33, 0.5, 0.67, 1, 1.5, 2, 3, 4, 5, 10) if lo <= t <= hi]
    ax.xaxis.set_major_locator(mt.FixedLocator(ticks))
    ax.xaxis.set_major_formatter(mt.FuncFormatter(lambda v, _: f"{v:g}"))
    ax.xaxis.set_minor_formatter(mt.NullFormatter())
    ax.xaxis.set_minor_locator(mt.NullLocator())
    ax.spines["left"].set_visible(False)
    ax.set_yticks([])
    ax.axvline(1, color=INK2, lw=0.9)
    ax.grid(axis="x", color=GRID, lw=0.6)
    for i, r in enumerate(rows, start=1):
        y = i
        if r["kind"] == "head":
            tab.text(0.3, y, r["label"], ha="left", va="center", size=8.3, weight="bold", color=INK)
            continue
        indent = 0.5 if r["kind"] == "level" else 0.3
        bold = "bold" if r["kind"] == "cont" else "normal"
        tab.text(indent, y, r["label"], ha="left", va="center", size=9, color=INK, weight=bold)
        e = r.get("adj")
        tab.text(4.35, y, _hr_text(e, r.get("ref")) or "Unavailable", ha="center", va="center", size=9, color=INK,
                 weight="bold" if _excludes_one(e) else "normal")
        if r.get("ref"):
            ax.plot([1], [y], marker="D", ms=4.5, color=INK2, ls="none")
        elif e is not None:
            ax.plot([e["CI_low"], e["CI_high"]], [y, y], color=STATE_COLOUR["specific"], lw=1.4)
            ax.plot(e["estimate"], y, marker="s", ms=5.5, color=STATE_COLOUR["specific"])
    tr = ax.get_xaxis_transform()
    ax.set_xlabel("Hazard ratio (log scale)", size=8.2)
    ax.text(lo * 1.03, -0.085, "← Lower rate", transform=tr, ha="left", va="top", size=7.4,
            color=INK2)
    ax.text(hi / 1.03, -0.085, "Higher rate →", transform=tr, ha="right", va="top", size=7.4,
            color=INK2)
    return cv.save(spec)


# ---- Figure S1: transition by subgroup ----------------------------------------------------
def subgroup_panels(counts):
    panels = {}
    for v in ("sex", "age_group", "ethnicity", "sud", "service_entry", "period"):
        levels = [lv for lv in LEVELS[v] if all(isinstance(counts.get((measure, v, lv), 0), (int, np.integer))
                  and counts.get((measure, v, lv), 0) >= CFG.MIN_CELL for measure in ("patients", "transitions"))]
        if len(levels) >= 2:
            panels[v] = levels
    return panels


def fig_subgroups(ctx, spec):
    d = ctx["d"]
    panels = subgroup_panels(ctx["res"]["_primary_counts"])
    if not panels:
        return None
    palette = ["#2a78d6", "#eb6834", "#1baf7a", "#6250d6", "#e87ba4"]   # validated categorical order
    ncol = min(2, len(panels))
    nrow = int(np.ceil(len(panels) / ncol))
    pw, ph = 4.1, 2.5
    W = 0.6 + ncol * (pw + 0.9)
    cv = Canvas(W, nrow * (ph + 0.85), spec)
    xmax_all = _xmax(d["time"])
    for k, (v, levels) in enumerate(panels.items()):
        r, col = divmod(k, ncol)
        ax = cv.ax(0.75 + col * (pw + 0.9), (nrow - 1 - r) * (ph + 0.85) + 0.5, pw, ph)
        top = 0.05
        leg = []
        for j, lv in enumerate(levels):
            x = d[d[v].astype(object) == lv]
            published_n = ctx["res"]["_primary_counts"].get(("patients", v, lv), 0)
            c = models.cif_curves(x["time"], x["status"])
            if "est_1" not in c:
                continue
            xm = min(_xmax(x["time"]), xmax_all)
            c = c[c.index <= xm]
            colr = palette[j % len(palette)]
            ax.step(np.r_[0, c.index.values, xm], np.r_[0, c["est_1"].values, c["est_1"].values[-1]], where="post",
                    rasterized=RASTER,
                    color=colr, lw=1.8)
            top = max(top, c["est_1"].max())
            v4 = f"{100 * _at(c, 'est_1', 4):.0f}% by 4 yrs" if xm >= 4 else "follow-up <4 yrs"
            leg.append((colr, f"{LEVEL_PLAIN.get(lv, lv)} (n={published_n:,d}): {v4}"))
        step = 0.05 if top < 0.3 else 0.1
        _pct_axis(ax, np.ceil(top * 1.1 / step) * step, step)
        ax.set_xlim(0, xmax_all)
        ax.set_title(VAR_PLAIN.get(v, v).replace(" (per 10 years older)", ""), size=9, pad=4)
        if col == 0:
            ax.set_ylabel("% with a specific diagnosis", size=8)
        ax.set_xlabel("Years since first F29 diagnosis", size=8)
        from matplotlib.lines import Line2D
        if leg:
            ax.legend([Line2D([], [], color=cl, lw=2) for cl, _ in leg], [tx for _, tx in leg], loc="lower right",
                      fontsize=7.2, frameon=True, facecolor="white", edgecolor=GRID, framealpha=1, handlelength=1.6,
                      borderpad=0.5, labelspacing=0.35)
    return cv.save(spec)


# ---- Figure S2: sensitivity analyses ------------------------------------------------------
def _sens_name(label):
    key = str(label).split()[0].rstrip(":")
    if str(label).startswith("S8 everyone"):
        return SENS_LABEL["S8 everyone"].format(days=CFG.MIN_CARE_DAYS)
    return SENS_LABEL.get(key, SENS_LABEL.get(str(label).split(":")[0], str(label)))


def fig_sensitivity(ctx, spec):
    res = ctx["res"]
    cif = res.get("13_sensitivity_cumulative_incidence")
    summ = res.get("13_sensitivity_summary")
    cox = res.get("13_sensitivity_cox")
    if cif is None or summ is None:
        return None
    c4 = cif[(cif["outcome"].str.startswith("Transition")) & (cif["years"] == 4)].set_index("group")
    analyses = [a for a in summ["analysis"] if a in c4.index]
    prim = cox[cox["model"] == "Primary: adjusted"] if cox is not None else pd.DataFrame()
    key_terms = []
    if len(prim):
        sig = prim[(prim["CI_low"] > 1) | (prim["CI_high"] < 1)].copy()
        sig["dist"] = np.abs(np.log(sig["estimate"]))
        key_terms = list(sig.sort_values("dist", ascending=False)["term"][:3])
    models_ = [m for m in (cox["model"].unique() if cox is not None else [])]
    rows = analyses + [m for m in models_ if m.startswith("MICE")]
    rh = 0.3
    W = max(9.0, 3.3 + 2.4 + 2.0 * max(1, len(key_terms)) + 0.4)
    cv = Canvas(W, rh * (len(rows) + 1) + 1.05, spec)
    lab = cv.ax(0, 0.7, 3.2, rh * (len(rows) + 1))
    lab.axis("off")
    lab.set_ylim(len(rows) + 0.5, -0.5)
    lab.set_xlim(0, 3.2)
    n_by = ctx["res"]["_sensitivity_counts"]
    for i, a in enumerate(rows, start=1):
        nm = _sens_name(a)
        lab.text(0.3, i, "\n".join(_wrap(nm, 3.0, 7.8)), va="center", size=7.8, color=INK, linespacing=1.0,
                 weight="bold" if a == "Primary" else "normal")
        n = n_by.get(a, ("", ""))[0]
        lab.text(3.15, i, f"n={_fmt(n)}" if n != "" else "", va="center", ha="right", size=7.4,
                 color=INK2)
    ax = cv.ax(3.4, 0.7, 2.1, rh * (len(rows) + 1))
    ax.set_ylim(len(rows) + 0.5, -0.5)
    ax.set_yticks([])
    ax.spines["left"].set_visible(False)
    for i, a in enumerate(rows, start=1):
        if a in c4.index:
            r = c4.loc[a]
            ax.plot([r["CI_low"] / 100, r["CI_high"] / 100], [i, i], color=STATE_COLOUR["specific"], lw=1.4)
            ax.plot([r["cum_incidence_pct"] / 100], [i], "s", ms=5, color=STATE_COLOUR["specific"])
    if "Primary" in c4.index:
        ax.axvline(c4.loc["Primary", "cum_incidence_pct"] / 100, color=INK2, lw=0.8, ls=(0, (2, 2)))
    import matplotlib.ticker as mt
    ax.xaxis.set_major_formatter(mt.FuncFormatter(lambda v, _: f"{100 * v:.0f}%"))
    ax.set_title("A. % with a specific\ndiagnosis by 4 years", size=8.5)
    ax.set_xlabel("Estimate (95% CI)", size=8)
    ax.grid(axis="x", color=GRID, lw=0.6)
    for k, term in enumerate(key_terms):
        axk = cv.ax(5.85 + 2.0 * k, 0.7, 1.75, rh * (len(rows) + 1))
        axk.set_ylim(len(rows) + 0.5, -0.5)
        axk.set_yticks([])
        axk.spines["left"].set_visible(False)
        axk.set_xscale("log")
        vals = []
        for i, a in enumerate(rows, start=1):
            mname = a if a.startswith("MICE") else f"{a}: adjusted"
            r = cox[(cox["model"] == mname) & (cox["term"] == term)]
            if r.empty or not np.isfinite(r["estimate"].iloc[0]):
                continue
            r = r.iloc[0]
            vals += [r["CI_low"], r["CI_high"]]
            axk.plot([r["CI_low"], r["CI_high"]], [i, i], color=INK2, lw=1.3)
            axk.plot([r["estimate"]], [i], "s", ms=4.5, color=INK)
        axk.axvline(1, color=INK2, lw=0.8)
        if vals:
            axk.set_xlim(min(vals + [0.8]) / 1.1, max(vals + [1.25]) * 1.1)
        axk.xaxis.set_major_locator(mt.FixedLocator([t for t in (0.25, 0.5, 0.75, 1, 1.5, 2, 3) ]))
        axk.xaxis.set_major_formatter(mt.FuncFormatter(lambda v, _: f"{v:g}"))
        axk.xaxis.set_minor_locator(mt.NullLocator())
        axk.set_title(f"{'BCD'[k]}. " + "\n".join(_wrap(_plain_term(term), 1.9, 8, margin=0)), size=8)
        axk.set_xlabel("Adjusted HR (95% CI)", size=8)
        axk.grid(axis="x", color=GRID, lw=0.6)
    return cv.save(spec)


def _plain_term(term):
    """'Service entry: Inpatient vs Community' -> 'Route into care at diagnosis: Inpatient ward vs Community team'."""
    inv = {v: k for k, v in VAR_LABELS.items()}
    if ":" in term:
        var, rest = term.split(":", 1)
        v = inv.get(var.strip())
        lv = [LEVEL_PLAIN.get(x.strip(), x.strip()) for x in rest.split(" vs ")]
        return f"{VAR_PLAIN.get(v, var).replace('Year of first F29 diagnosis', 'Diagnosed')}: {' vs '.join(lv)}"
    return VAR_PLAIN.get(inv.get(term, term), term)
