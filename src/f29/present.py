"""
Presentation tables: the raw result tables re-shaped into plain-English, formatted
tables for the paper and the results guide. Nothing is re-estimated here; every number
comes from a raw table that has already been through small-number suppression (or, for
the few counts taken from the analysis data, through the same helpers).

A presentation table is a list of blocks: (subtitle or None, DataFrame). The first
column holds the row labels; an optional "_kind" column marks rows as "head" (a
section heading), "level" (indented under a heading) or "row" (ordinary).

facts(ctx) collects the headline numbers that the guide's text quotes.
"""
import re

import numpy as np
import pandas as pd

from .catalogue import GROUP_LABEL
from .config import (CFG, DX_GROUP, DX_GROUP_ORDER, DX_LABEL, LEVEL_PLAIN, LEVELS, RUN, SERVICE_OUTCOMES,
                     TREATMENTS, VAR_LABELS, VAR_PLAIN)
from .report import FLOW, FLOW_CHAINS, NOTES, flow_removals, published_flow, small

SMALL = f"<{CFG.MIN_CELL}"
DASH = "–"
SHORT_CODE = {"F20": "F20", "F21": "F21", "F22": "F22", "F23": "F23", "F24": "F24", "F25": "F25", "F28": "F28",
              "F29": "F29", "Manic_bipolar": "F30/31", "Affective_psychosis": "F32.3/33.3",
              "Affective_unspecified": "F39", "Substance_psychosis": "F1x.5"}
CODE_OF_LABEL = {v: k for k, v in DX_LABEL.items()}
GROUP_SHORT = {"F29": "F29", "Other non-specific": "Other non-specific", "Schizophrenia": "Schizophrenia",
               "Schizoaffective": "Schizoaffective", "Bipolar": "Bipolar", "Psychotic depression": "Psychotic depression",
               "Other specific": "Other specific", "Overall": "All", "All": "All"}


# ---- formatting helpers ---------------------------------------------------------------
def fmt_n(v):
    """Counts with thousands separators; masked strings pass through."""
    if v is None or (isinstance(v, float) and np.isnan(v)):
        return ""
    if isinstance(v, str):
        s = v.strip()
        return f"{int(s):,d}" if s.isdigit() else s
    return f"{int(v):,d}"


def fmt_ci(est, lo, hi, d=1, pct=False):
    if est is None or not np.isfinite(est):
        return "-"
    u = "%" if pct else ""
    if lo is None or not np.isfinite(lo):
        return f"{est:.{d}f}{u}"
    return f"{est:.{d}f}{u} ({lo:.{d}f}{DASH}{hi:.{d}f})"


def fmt_ratio(r, with_p=False):
    if r is None or not np.isfinite(r.get("estimate", np.nan)):
        return "-"
    s = f"{r['estimate']:.2f} ({r['CI_low']:.2f}{DASH}{r['CI_high']:.2f})"
    return s + ("; " + p_label(r["p"]) if with_p else "")


def p_label(value):
    p = fmt_p(value)
    return ("p" if p.startswith("<") else "p=") + p


def fmt_p(p):
    if p is None or not np.isfinite(p):
        return "-"
    return "<0.001" if p < 0.001 else f"{p:.3f}" if p < 0.01 else f"{p:.2f}"


_NPCT = re.compile(r"^\s*(\d+)\s*\(([\d.]+)%?\)\s*$")
_MEDIQ = re.compile(r"^\s*(-?[\d.]+)\s*[\[(]\s*(-?[\d.]+)\s*[,-]\s*(-?[\d.]+)\s*[\])]\s*$")
_MEANSD = re.compile(r"^\s*(-?[\d.]+)\s*\(\s*([\d.]+)\s*\)\s*$")


def tidy_cell(v, stat="n (%)", d=1):
    """tableone cell -> presentation form: '1234 (50.00)' -> '1,234 (50.0%)',
    '43.1 [35.0,52.7]' -> '43.1 (35.0-52.7)', '17.63 (21.06)' -> '17.6 (21.1)'."""
    if v is None or (isinstance(v, float) and np.isnan(v)):
        return ""
    s = str(v).strip()
    if stat.startswith("n") and (m := _NPCT.match(s)):
        return f"{int(m.group(1)):,d} ({float(m.group(2)):.1f}%)"
    if stat.startswith("median") and (m := _MEDIQ.match(s)):
        return f"{float(m.group(1)):.{d}f} ({float(m.group(2)):.{d}f}{DASH}{float(m.group(3)):.{d}f})"
    if stat.startswith("mean") and (m := _MEANSD.match(s)):
        return f"{float(m.group(1)):.{d}f} ({float(m.group(2)):.{d}f})"
    return fmt_n(s) if s.isdigit() else s


def _split_char(ch):
    """'Age at first SLaM presentation, mean (SD)' -> ('Age at first SLaM presentation', 'mean (SD)')."""
    for suf in (", n (%)", ", mean (SD)", ", median [Q1,Q3]"):
        if ch.endswith(suf):
            return ch[: -len(suf)], suf[2:].replace("[Q1,Q3]", "(IQR)")
    return ch, ""


def block(rows, columns):
    """rows: list of (kind, label, [values]) -> DataFrame with _kind."""
    df = pd.DataFrame([[lab] + list(vals) for _, lab, vals in rows], columns=columns)
    df["_kind"] = [k for k, _, _ in rows]
    return df


# ---- Table 1 style (tableone output) ------------------------------------------------------
T1_PLAIN = {
    "Age at first SLaM presentation": "Age at first contact with SLaM (years)",
    "Age group": "Age group at first contact (years)", "Sex": "Sex", "Ethnicity": "Ethnicity (grouped)",
    "Service entry": "Route into care at first diagnosis", "Calendar period of first diagnosis": "Year of first diagnosis",
    "Comorbid substance-use disorder at/before index": "Substance-use disorder recorded at or before first diagnosis",
    "IMD decile (1 = most deprived)": "Area deprivation: IMD decile (1 = most deprived, 10 = least)",
    "IMD not recorded": "Area deprivation not recorded (no usable address)",
    "Positive psychotic symptom documented at/before index": "Psychotic symptom recorded in notes by the month of first diagnosis",
    "Positive psychotic symptom documented ever": "Psychotic symptom recorded in notes at any time",
    "In active SLaM contact in index month": "Under active SLaM care in the month of first diagnosis",
    "Potential follow-up to administrative end, years": "Time from first diagnosis to the end of the data (years)",
    "Follow-up to the first outcome or the end of the data, years": "Time to the first outcome or the end of the data (years)",
}


# Rows that follow ethnicity in Table 1-style tables (area deprivation sits with the other demographics)
T1_AFTER_ETHNICITY = ("IMD decile (1 = most deprived)", "IMD not recorded")


def _deprivation_after_ethnicity(t):
    """Move the area-deprivation rows up to just after ethnicity, keeping every other row in place."""
    base = t["characteristic"].map(lambda ch: _split_char(ch)[0])
    move = base.isin(T1_AFTER_ETHNICITY).values
    ethnicity = np.flatnonzero((base == "Ethnicity").values)
    if not move.any() or not len(ethnicity):
        return t
    order = [i for i in range(len(t)) if not move[i]]
    at = order.index(ethnicity[-1]) + 1
    order[at:at] = list(np.flatnonzero(move))
    return t.iloc[order]


def _n_with_pct(n, total):
    """A column's size with its share of everyone: '1,200 (20.0%)'. Masked sizes stay as they are."""
    k, all_ = str(n).replace(",", ""), str(total).replace(",", "")
    if not (k.isdigit() and all_.isdigit()) or not int(all_):
        return n
    return f"{n} ({100 * int(k) / int(all_):.1f}%)"


def table1_like(t, groups, col_names, size_label=None):
    """Reformat a descriptives.summary_table output. groups: columns to keep (in order).
    size_label: the first row's label (default: 'Number of people (% of all people)')."""
    groups = [g for g in groups if g in t.columns]
    rows, last = [], None
    multi = t["characteristic"].value_counts()
    n_row = t[t["characteristic"] == "n"]
    ns = {g: fmt_n(n_row[g].iloc[0]) if len(n_row) else "" for g in groups}
    t = _deprivation_after_ethnicity(t)
    for _, r in t.iterrows():
        ch = r["characteristic"]
        if ch == "n":
            continue
        base, stat = _split_char(ch)
        plain = T1_PLAIN.get(base, base)
        lvl = str(r.get("level", "") or "")
        vals = [tidy_cell(r[g], stat, 1 if "follow-up" not in base else 1) for g in groups]
        if stat == "n (%)" and lvl != "" and (multi.get(ch, 0) > 1 or lvl != "Yes"):
            if base != last:
                rows.append(("head", f"{plain}, n (%)", [""] * len(groups)))
                last = base
            rows.append(("level", LEVEL_PLAIN.get(lvl, lvl), vals))
        else:
            last = base
            rows.append(("row", f"{plain}, {stat}", vals))
    cols = ["Characteristic"] + [f"{col_names.get(g, g)}\n(n = {ns[g]})" for g in groups]
    sizes = [ns[g] if g == "Overall" else _n_with_pct(ns[g], ns.get("Overall", "")) for g in groups]
    label = size_label or ("Number of people (% of all people)" if "Overall" in groups else "Number of people")
    return block([("row", label, sizes)] + rows, cols)


# Table 1's columns: everyone in the primary set, then each first outcome (descriptives.F29_OUTCOMES)
F29_OUTCOME_HEADER = {"Overall": "Everyone in the primary analysis set",
                      "Specific diagnosis": "First outcome: a specific diagnosis",
                      "Discharged": "First outcome: discharged, diagnosis still non-specific",
                      "Died": "First outcome: died",
                      "Still under care": "Still under SLaM care at the end of the data, diagnosis still non-specific"}


def table1_f29(res):
    t = res.get("01_table1_f29_by_outcome")
    return [(None, table1_like(t, list(F29_OUTCOME_HEADER), F29_OUTCOME_HEADER,
                               "Number of people (% of the primary analysis set)"))]


def table1_left_out(res):
    t = res.get("01_table1_f29_left_out")
    names = {"Overall": "Everyone first given F29", "Kept": "In the primary analysis set",
             "Left out": "Not in the primary analysis set"}
    return [(None, table1_like(t, ["Overall", "Kept", "Left out"], names,
                               "Number of people (% of everyone first given F29)"))]


def table1_main(res):
    t = res.get("01_table1_main")
    names = {"F29": "First diagnosis F29", "Other non-specific": "Other non-specific first diagnosis",
             "Specific": "Specific first diagnosis", "Overall": "All people"}
    return [(None, table1_like(t, ["F29", "Other non-specific", "Specific", "Overall"], names))]


# Table S1B columns of first diagnoses that qualify only with a recorded psychotic symptom
FIRST_DX_HEADER = {DX_LABEL["Manic_bipolar"]: "Bipolar disorder with a recorded psychotic symptom (F30/F31)",
                   DX_LABEL["Affective_unspecified"]: "Unspecified mood disorder with a recorded psychotic symptom (F39)"}


def table1_by_dx(res):
    t = res.get("01_table1_by_first_dx")
    groups = [c for c in t.columns if c not in ("table", "characteristic", "level", "Missing")]
    order = [g for g in groups if g != "Overall"] + ["Overall"]
    names = {g: FIRST_DX_HEADER.get(g, g) for g in groups}
    names["Overall"] = "All people"
    return [(None, table1_like(t, order, names))]


# ---- Table 2: outcomes after a first F29 diagnosis -------------------------------------------
def _tlabel(t):
    return "6 months" if t == 0.5 else f"{t:g} year" + ("s" if t != 1 else "")


def cif_block(cif, published_risk):
    """Estimated % in each state at each time (with the 'still in care' remainder)."""
    times = sorted(cif["years"].unique())
    get = lambda o, t: cif[(cif["outcome"].str.startswith(o)) & (cif["years"] == t)]  # noqa: E731
    rows = []
    names = [("Transition", "Received a specific diagnosis"), ("Discharge", "Discharged from SLaM, diagnosis still non-specific"),
             ("Death", "Died")]
    est = {}
    for key, lab in names:
        vals = []
        for t in times:
            r = get(key, t)
            if r.empty:
                vals.append("-")
                continue
            r = r.iloc[0]
            est[(key, t)] = r["cum_incidence_pct"]
            vals.append(fmt_ci(r["cum_incidence_pct"], r["CI_low"], r["CI_high"], 1, pct=True))
        rows.append(("row", lab, vals))
    still = [f"{100 - sum(est.get((k, t), 0) for k, _ in names):.1f}%" if all((k, t) in est for k, _ in names) else "-"
             for t in times]
    rows.append(("row", "Still under SLaM care, diagnosis still non-specific", still))
    risk = [published_risk[t] if len(get("Transition", t)) else "-" for t in times]
    rows.append(("row", "People still followed with no outcome yet (number at risk)", risk))
    return block(rows, ["Situation at each time after the first F29 diagnosis"] + [_tlabel(t) for t in times])


def table2(res):
    from .figures import risk_counts
    out = [("A. Estimated percentage of people in each situation, with 95% confidence intervals",
            cif_block(res["04_primary_cumulative_incidence"], risk_counts(res)))]
    ds = res["05_destinations"]
    ds = ds[~ds["destination"].str.startswith("Any specific -")]
    rows = []
    for _, r in ds.iterrows():
        kind = "head" if r["destination"] == "Any specific diagnosis" else "level"
        rows.append((kind, r["destination"], [
            r["n (% of F29 cohort)"], (f"{r['% of transitions']}%" if r["% of transitions"] not in ("-", None) else "-"),
            _ci_dash(r.get("cumulative incidence by 1 year, % (95% CI)", "-")),
            _ci_dash(r.get("cumulative incidence by 4 years, % (95% CI)", "-")),
            _ci_dash(r.get("months to transition, median (IQR)", "-")),
            _ci_dash(r["days to transition, median (IQR)"])]))
    out.append(("B. Which specific diagnosis people received (the first one recorded)", block(rows, [
        "Specific diagnosis", "People, n (% of the primary analysis set)", "Share of all specific diagnoses",
        "Estimated % by 1 year (95% CI)", "Estimated % by 4 years (95% CI)",
        "Months from F29 to this diagnosis, median (IQR), among those who received it",
        "Days from F29 to this diagnosis, median (IQR), among those who received it"])))
    lm = res.get("06_landmark_dx_of_F29")
    ov = res.get("06_landmark_overview")
    if lm is not None and len(lm):
        col = [c for c in lm.columns if c.startswith("diagnosis held")][0]
        labels = list(dict.fromkeys(_order_labels(lm[col].unique())))
        rows = []
        if ov is not None and len(ov):
            f = ov[ov["group"] == "F29"].set_index("landmark")
            rows.append(("row", "People first given F29 whose landmark fell before the end of the data",
                         [fmt_n(f.loc[nm, "N"]) if nm in f.index else "-" for nm in CFG.LANDMARKS_MONTHS]))
            rows.append(("row", "... of whom still under SLaM care at the landmark, n (%)",
                         [f.loc[nm, "in SLaM care at landmark"] if nm in f.index else "-" for nm in CFG.LANDMARKS_MONTHS]))
        rows.append(("head", "Diagnosis held at the landmark (among those under care), n (%)", ["", ""]))
        for lab in labels:
            vals = []
            for nm in CFG.LANDMARKS_MONTHS:
                x = lm[(lm["landmark"] == nm) & (lm[col] == lab)]
                vals.append(_pct_cell(x["n (%)"].iloc[0]) if len(x) else "0")
            rows.append(("level", lab, vals))
        out.append(("C. Diagnosis held 1 and 4 years after the first F29 diagnosis, by people still under SLaM care",
                    block(rows, ["", "At 1 year", "At 4 years"])))
    s = res["03_primary_summary"].iloc[0]
    km = s.get("KM_median_years_to_transition (discharge/death censored; blank = not reached)", np.nan)
    rows = [("row", "People followed", [fmt_n(s["n"])]),
            ("row", "Total follow-up (person-years)", [f"{s['person_years']:,.0f}"]),
            ("row", "Follow-up per person, median (IQR), years", [_spread(s, "followup_years", "median")]),
            ("row", "Follow-up per person, mean (SD), years", [_spread(s, "followup_years", "mean")]),
            ("row", "Time from first F29 diagnosis to the end of the data, median (IQR), years",
             [_spread(s, "potential_followup_years", "median")]),
            ("row", "Time from first F29 diagnosis to the end of the data, mean (SD), years",
             [_spread(s, "potential_followup_years", "mean")]),
            ("row", "Received a specific diagnosis", [fmt_n(s["transition_n"])]),
            ("row", "Discharged with diagnosis still non-specific", [fmt_n(s["discharge_n"])]),
            ("row", "Died before either", [fmt_n(s["death_n"])]),
            ("row", "Still under care with a non-specific diagnosis at the end of the data", [fmt_n(s["admin_censored_n"])]),
            ("row", "Specific diagnoses per 100 person-years of follow-up",
             [f"{s['transition_rate_per_100py']:.1f}" if np.isfinite(s["transition_rate_per_100py"]) else "-"]),
            ("row", "Time by which half would have received a specific diagnosis if no one were discharged or died "
                    "(Kaplan-Meier median, years, 95% CI)",
             [fmt_ci(km, s.get("KM_median_CI_low"), s.get("KM_median_CI_high"), 1) if np.isfinite(km) else "not reached"])]
    out.append(("D. Follow-up in numbers", block(rows, ["", "Value"])))
    ended = censoring_block(res["04_primary_risk_table"])
    if ended is not None:
        out.append(("E. Follow-up that ended without a specific diagnosis by 1 and 4 years, and why", ended))
    return out


def _spread(s, name, kind):
    """'0.45 (0.10-1.80)' (median and IQR) or '1.20 (1.90)' (mean and SD) from the summary columns."""
    if kind == "median":
        v = [s.get(f"{k}_{name}", np.nan) for k in ("median", "q1", "q3")]
        return f"{v[0]:.2f} ({v[1]:.2f}{DASH}{v[2]:.2f})" if np.isfinite(v).all() else "-"
    v = [s.get(f"{k}_{name}", np.nan) for k in ("mean", "sd")]
    return f"{v[0]:.2f} ({v[1]:.2f})" if np.isfinite(v).all() else "-"


def censoring_block(risk):
    """Table 2E: people whose follow-up ended by 1 and 4 years without a specific diagnosis (Figure
    S3's 'censored so far'), split by why it ended: discharged and died are Figure 3's rows, and
    'data ended' is the primary risk table's landmark column, masked with them as one set
    (primary.risk_table). The rows add up to the first wherever all are shown."""
    times = [m / 12 for m in CFG.LANDMARKS_MONTHS.values()]
    if "data_ended" not in risk or not all(t in risk.index for t in times):
        return None
    rows = [("row", "Follow-up ended without a specific diagnosis (censored in the Kaplan-Meier analysis)",
             [fmt_n(risk.loc[t, "censored"]) for t in times]),
            ("level", "Discharged from SLaM", [fmt_n(risk.loc[t, "discharged"]) for t in times]),
            ("level", "Died", [fmt_n(risk.loc[t, "died"]) for t in times]),
            ("level", "Reached the end of the data with no outcome (diagnosed less than that long before it)",
             [fmt_n(risk.loc[t, "data_ended"]) for t in times])]
    return block(rows, ["", *[f"By {_tlabel(t)}" for t in times]])


def km_vs_aj(res, ctx):
    """Table S21: at 1 and 4 years, the Aalen-Johansen cumulative incidence of each outcome, 1 minus
    its Kaplan-Meier estimate (other outcomes censored) and the difference; then 'no outcome yet'
    and the totals (Aalen-Johansen adds up to 100%, Kaplan-Meier need not); and where Figure S4's
    curves stop. Estimates only: no count is printed here."""
    from .figures import JOURNAL_LABEL, JOURNAL_MIN_AT_RISK, journal_stop
    aj, km = res.get("_curves_primary"), res.get("_km_outcomes_primary")
    if aj is None or not km:
        return []
    d = ctx["d"]
    stop = journal_stop(d["time"])
    times = [t for t in (1, 4) if t <= stop]

    def at(frame, col, t):
        up = frame.loc[:t]
        return float(up[col].iloc[-1]) if col in up and len(up) else np.nan

    def pct(est, lo=None, hi=None):
        return fmt_ci(100 * est, None if lo is None else 100 * lo, None if hi is None else 100 * hi, 1, pct=True)

    rows, total_aj, total_km = [], {t: 0.0 for t in times}, {t: 0.0 for t in times}
    for k, name in JOURNAL_LABEL.items():
        cells = []
        for t in times:
            a = at(aj, f"est_{k}", t)
            c = km.get(k, pd.DataFrame())
            s = (at(c, "est", t), at(c, "lo", t), at(c, "hi", t)) if len(c) else (np.nan,) * 3
            total_aj[t] += a
            total_km[t] += 1 - s[0]
            cells += [pct(a, at(aj, f"lo_{k}", t), at(aj, f"hi_{k}", t)), pct(1 - s[0], 1 - s[2], 1 - s[1]),
                      f"{100 * (1 - s[0] - a):+.1f}" if np.isfinite(s[0]) and np.isfinite(a) else "-"]
        rows.append(("row", name, cells))
    anyk = km.get("any", pd.DataFrame())
    none_yet = {t: at(anyk, "est", t) if len(anyk) else np.nan for t in times}
    rows.append(("row", "Total of the three outcomes",
                 [c for t in times for c in (pct(total_aj[t]), pct(total_km[t]), f"{100 * (total_km[t] - total_aj[t]):+.1f}")]))
    rows.append(("row", "No outcome yet (Kaplan-Meier for any outcome)",
                 [c for t in times for c in (pct(none_yet[t], at(anyk, "lo", t), at(anyk, "hi", t)), "", "")]))
    rows.append(("row", "Aalen-Johansen: the three outcomes and no outcome yet together (should be 100%)",
                 [c for t in times for c in (pct(total_aj[t] + none_yet[t]), "", "")]))
    rows.append(("row", "Kaplan-Meier: do the three add up to more than 100%?",
                 [c for t in times for c in ("", "Yes" if total_km[t] > 1 else "No", "")]))
    cols = ["Outcome"] + [c for t in times for c in (
        f"Aalen-Johansen by {_tlabel(t)}, % (95% CI)", f"1 minus Kaplan-Meier by {_tlabel(t)}, % (95% CI)",
        f"Difference by {_tlabel(t)}, percentage points")]
    stop_row = [("row", f"Last time with at least {max(JOURNAL_MIN_AT_RISK, CFG.MIN_CELL)} people at risk, where every "
                        "curve in Figure S4 stops", [f"{stop:.1f}"])]
    return [("A. Estimated percentage with each outcome, by method", block(rows, cols)),
            ("B. Where Figure S4's curves stop", block(stop_row, ["", "Years since first F29 diagnosis"]))]


def _ci_dash(v):
    if pd.isna(v):
        return "-"
    s = str(v)
    return re.sub(r"(\d)-(\d)", rf"\1{DASH}\2", s)


def _pct_cell(v):
    return re.sub(r"\(([\d.]+)%\)", r"(\1%)", str(v))


def _order_labels(labels):
    order = [DX_LABEL[k] for k in sorted(DX_LABEL, key=lambda k: (DX_GROUP_ORDER.index(DX_GROUP[k]), k))]
    return [x for x in order if x in labels] + [x for x in labels if x not in order]


# ---- Table 3: one and four years on, by first diagnosis group ------------------------------
T3_SERVICE = [("Total bed days: any, n (%)", "Any inpatient stay since diagnosis", "n (%)"),
              ("Total bed days per year active, mean (SD)", "Inpatient bed days per year under care, mean (SD)", "mean"),
              ("HTT days: any, n (%)", "Any home treatment team care", "n (%)"),
              ("Section 136 starts: any, n (%)", "Any recorded section 136 start", "n (%)"),
              ("ED liaison contacts: any, n (%)", "Any emergency department liaison contact", "n (%)"),
              ("CMHT contacts per year active, median [Q1,Q3]", "Community team contacts per year under care, median (IQR)",
               "median")]
T3_TREAT = [("Any antipsychotic, n (%)", "Any antipsychotic"), (">=2 distinct antipsychotics, n (%)", "Two or more different antipsychotics"),
            ("Clozapine, n (%)", "Clozapine"), ("Long-acting injectable antipsychotic, n (%)", "Long-acting injectable (depot) antipsychotic"),
            ("Lithium, n (%)", "Lithium"), ("Valproate, n (%)", "Valproate")]
T3_PERCENT_ROWS = {item[1] for item in T3_SERVICE if item[2] == "n (%)"} | {lab for _, lab in T3_TREAT}


def _tab_rows(t, title_prefix, items, groups):
    out = []
    x = t[t["table"].str.startswith(title_prefix)]
    for item in items:
        raw, lab = item[0], item[1]
        stat = item[2] if len(item) > 2 else "n (%)"
        r = x[x["characteristic"] == raw]
        if r.empty:
            continue
        r = r.iloc[0]
        out.append(("level", lab, [tidy_cell(r.get(g, ""), stat, 1) if g in r.index else "-" for g in groups]))
    return out


def _landmark_minimums(rows, care):
    """Minimum percentages for Table 3's F29 and All columns where no percentage is shown.

    rows: [(label, cells)] for Table 3's count rows, cells in its column order (F29 first, All
    last); care: the number under SLaM care at the landmark, in the same columns. Uses printed
    numbers only: a count shown without its percentage (its denominator is hidden) or, for a
    hidden All count, the sum of the printed diagnosis-group counts, divided by everyone under
    care and rounded down. The rows' own denominator is at most everyone under care, so their
    true percentage is at least this. Returns [(label, [F29, All])], with '-' where a percentage
    is already shown or no minimum can be given."""
    def count(value):
        m = re.fullmatch(r"([0-9][0-9,]*)(?: \([0-9.]+%\))?", str(value))
        return int(m[1].replace(",", "")) if m else None

    out = []
    for label, cells in rows:
        minimums = []
        for i in (0, len(cells) - 1):
            known, everyone = count(cells[i]), count(care[i])
            if i == len(cells) - 1 and known is None:
                known = sum(v for v in map(count, cells[:-1]) if v)
            pct = 100 * known // everyone if known and everyone else 0
            minimums.append(f"At least {pct}%" if pct and "%" not in str(cells[i]) else "-")
        if minimums != ["-", "-"]:
            out.append((label, minimums))
    return out


def table3(res):
    ov, su, tr = res.get("06_landmark_overview"), res.get("08_service_use"), res.get("09_treatment_receipt")
    groups = ["F29"] + [g for g in DX_GROUP_ORDER if g != "F29"]
    cols = ["", *[GROUP_SHORT[g] for g in groups], "All"]
    out = []
    for nm, months in CFG.LANDMARKS_MONTHS.items():
        yr = months // 12
        o = ov[ov["landmark"] == nm].set_index("group") if ov is not None else pd.DataFrame()
        g_all = groups + ["All"]
        val = lambda col: [o.loc[g, col] if g in o.index else "-" for g in g_all]  # noqa: E731
        rows = [("head", "Status among all people whose landmark fell within the study", [""] * len(g_all)),
                ("row", f"People whose {yr}-year point fell by the end of the data", [fmt_n(v) for v in val("N")]),
                ("row", f"Discharged from SLaM by {yr} year{'s' if yr > 1 else ''}, n (%)", val("discharged by landmark")),
                ("row", f"Died by {yr} year{'s' if yr > 1 else ''}, n (%)", val("died by landmark")),
                ("row", f"Under SLaM care at {yr} year{'s' if yr > 1 else ''}, n (%)", val("in SLaM care at landmark")),
                ("head", "Diagnosis among people in care in the landmark month", [""] * len(g_all)),
                ("level", "Holding a non-specific diagnosis, n (% of those under care)", val("in care: holding a non-specific dx")),
                ("level", "Holding a specific diagnosis, n (% of those under care)", val("in care: holding a specific dx"))]
        tg = [*groups, "Overall"]
        status_end = len(rows)
        if su is not None:
            rows.append(("head", "Service use since diagnosis among people in care", [""] * len(g_all)))
            rows += _tab_rows(su, f"{nm}, active at landmark, by dx at first presentation", T3_SERVICE, tg)
        if tr is not None:
            rows.append(("head", "Documented doses, including before diagnosis, among people in care", [""] * len(g_all)))
            rows += _tab_rows(tr, f"{nm}, active at landmark, by dx at first presentation", T3_TREAT, tg)
        out.append((f"{'AB'[list(CFG.LANDMARKS_MONTHS).index(nm)]}. {yr} year{'s' if yr > 1 else ''} after the "
                    f"first diagnosis (columns: diagnosis group at first diagnosis)", block(rows, cols)))
        minimums = _landmark_minimums([(lab, cells) for _, lab, cells in rows[status_end:] if lab in T3_PERCENT_ROWS],
                                      val("in SLaM care at landmark"))
        if minimums:
            f29 = any(m[0] != "-" for _, m in minimums)
            out.append((f"Minimum percentages at {yr} year{'s' if yr > 1 else ''}, where the panel above shows none",
                        block([("row", lab, m if f29 else m[1:]) for lab, m in minimums],
                              ["", *(["F29"] if f29 else []), "All"])))
    return out


# ---- supplementary tables ------------------------------------------------------------------
def by_year_first(res):
    t = res["02_first_dx_by_year"]
    if not isinstance(t.columns, pd.MultiIndex):
        return [(None, t.reset_index())]
    n, p = t["n"], t["pct"]
    labels = _order_labels([c for c in n.columns if c != "All"])
    rows = []
    for yr in n.index:                       # the year totals ('All') are masked with the rest
        vals = [_fmt_masked(fmt_n(n.loc[yr, "All"]))]
        for lab in labels:
            v, pc = n.loc[yr, lab], p.loc[yr, lab]
            vals.append(_fmt_masked(v) if isinstance(v, str) else "0" if not v else
                        f"{int(v):,d}" if pd.isna(pc) else f"{int(v):,d} ({pc:.1f}%)")
        rows.append(("row", "All years" if yr == "All" else str(yr), vals))
    return [(None, block(rows, ["Year of first diagnosis", "All newly diagnosed people"] +
                         [f"{SHORT_CODE[CODE_OF_LABEL.get(lab, lab)]}" if lab in CODE_OF_LABEL else lab for lab in labels]))]


def annual_diagnosis_counts(res):
    """Published S2 and S3 counts, aligned by year for Figure 2 and its guide text."""
    first = res["02_first_dx_by_year"]["n"].drop(index="All").sort_index()
    last = RUN.admin_end.year - int((RUN.admin_end.month, RUN.admin_end.day) != (12, 31))
    source = res.get("02_yearend_dx_among_active")
    held = pd.DataFrame(columns=["All"])
    if source is not None and not source.empty:
        held = source.set_index(["year_end", "diagnosis"])["n"].unstack(fill_value=0)
        held["All"] = source.groupby("year_end")["n_active"].first()
    return first.loc[first.index <= last], held.loc[held.index <= last]


def trend_facts(res):
    """Quote each panel's published F29 endpoints, independently of masks on other diagnoses."""
    index_label = DX_LABEL[CFG.INDEX_DX]
    facts = {}
    first, held = annual_diagnosis_counts(res)
    for panel, year_key, table in (("first", "trend", first), ("ye", "ye", held)):
        if index_label not in table:
            continue
        numeric = table.apply(pd.to_numeric, errors="coerce")
        visible = numeric.loc[numeric["All"].ge(CFG.MIN_CELL) & numeric[index_label].notna()]
        if visible.empty:
            continue
        for suffix, year in (("y0", visible.index[0]), ("y1", visible.index[-1])):
            row = visible.loc[year]
            facts[f"{year_key}_{suffix}"] = int(year)
            facts[f"f29_{panel}_{suffix}"] = f"{100 * row[index_label] / row['All']:.0f}%"
            if panel == "first":
                parts = row[[DX_LABEL[c] for c in CFG.NONSPECIFIC if DX_LABEL[c] in row]]
                shown = int(parts.sum())
                if parts.isna().any():
                    # Rounding down keeps the printed minimum within the published share.
                    tenths = 1000 * shown // int(row["All"])
                    facts[f"ns_first_{suffix}"] = f"at least {tenths / 10:g}%"
                else:
                    facts[f"ns_first_{suffix}"] = f"{100 * shown / row['All']:.0f}%"
    return facts


def by_year_end(res):
    t = res["02_yearend_dx_among_active"]
    labels = _order_labels(list(t["diagnosis"].unique()))
    rows = []
    for yr, x in t.groupby("year_end"):
        x = x.set_index("diagnosis")
        vals = [_fmt_masked(fmt_n(x["n_active"].iloc[0]))]
        for lab in labels:
            if lab not in x.index:
                vals.append("0")
            else:
                v, pc = x.loc[lab, "n"], x.loc[lab, "pct"]
                vals.append(_fmt_masked(v) if isinstance(v, str) else
                            f"{int(v):,d}" if pd.isna(pc) else f"{int(v):,d} ({float(pc):.1f}%)")
        rows.append(("row", str(yr), vals))
    return [(None, block(rows, ["Year", "People active in December and alive at year-end"] +
                         [SHORT_CODE.get(CODE_OF_LABEL.get(lab, lab), lab) for lab in labels]))]


def _fmt_masked(v):
    return "(s)" if v == "suppressed" else v


def crosstab_blocks(res, keys, titles):
    out = []
    for k, title in zip(keys, titles):
        t = res.get(k)
        if t is None:
            continue
        t = t.copy()
        if t.index.name or not isinstance(t.index, pd.RangeIndex):
            t = t.reset_index()
        first = t.columns[0]
        rows = []
        cols = _order_labels([c for c in t.columns[1:] if c != "All"]) + (["All"] if "All" in t.columns else [])
        order = _order_labels([x for x in t[first] if x != "All"]) + (["All"] if (t[first] == "All").any() else [])
        t = t.set_index(first).loc[order].reset_index()
        for _, r in t.iterrows():
            lab = r[first]
            rows.append(("row", "All" if lab == "All" else lab, [fmt_n(r[c]) for c in cols]))
        out.append((title, block(rows, ["First diagnosis ↓ / later diagnosis →"] +
                                 ["All" if c == "All" else SHORT_CODE.get(CODE_OF_LABEL.get(c, c), c) for c in cols])))
    return out


def cox_full(res, ctx):
    from .figures import _plain_term, forest_rows
    rows_f = forest_rows(res, ctx["d"])
    strat = res.get("03_primary_cox_age_stratified")
    adj = res.get("03_primary_cox_adjusted")
    rows = []
    for r in rows_f:
        if r["kind"] == "head":
            rows.append(("head", r["label"], [""] * 6))
            continue
        term = None
        for k in ("adj", "una"):
            if r.get(k) is not None:
                term = r[k]["term"]
        ref = r.get("ref")
        st = strat[strat["term"] == term].iloc[0] if term is not None and strat is not None and \
            (strat["term"] == term).any() else None
        ph = adj[adj["term"] == term]["PH_test_p"].iloc[0] if term is not None and adj is not None and \
            (adj["term"] == term).any() else np.nan
        rows.append(("level" if r["kind"] == "level" else "row", r["label"], [
            r.get("n", ""), r.get("events", ""),
            "1 (reference)" if ref else fmt_ratio(r.get("una"), True) if r.get("una") is not None else "",
            "1 (reference)" if ref else fmt_ratio(r.get("adj"), True) if r.get("adj") is not None else "",
            "" if ref or r.get("missing") else fmt_p(ph),
            "1 (reference)" if ref else (fmt_ratio(st, True) if st is not None else
                                         ("stratified on age" if r["label"].startswith("Age") else ""))]))
    panels = [("Full follow-up", block(rows, ["Characteristic", "People", "Specific diagnoses", "Unadjusted HR (95% CI); p",
                                             "Adjusted HR (95% CI); p", "Test of constant HR over time, p",
                                             "Adjusted, stratified by age group: HR (95% CI); p"]))]
    periods = ["First year", "Years 1–4", "After year 4"]
    by_period = res.get("03_primary_cox_by_followup")
    flagged = [] if adj is None else adj.loc[adj["PH_test_p"].lt(0.05), "term"]
    if len(flagged):
        cells = {}
        if by_period is not None:
            for r in by_period.itertuples():
                if np.isfinite([r.estimate, r.CI_low, r.CI_high]).all():
                    cells[r.term, r.period] = fmt_ci(r.estimate, r.CI_low, r.CI_high, 2) + (
                        "; " + p_label(r.p) if np.isfinite(getattr(r, "p", np.nan)) else "")
        rows = [("row", _plain_term(term), [cells.get((term, p), "Unavailable") for p in periods]) for term in flagged]
        panels.append(("Exploratory adjusted HRs (95% CI); p, by time since first F29", block(rows, ["Characteristic", *periods])))
    return panels


def model_count(n, cohort_n):
    """A complete-case count must not reveal a small omitted group by subtraction."""
    return "(s)" if small(cohort_n - n) else fmt_n(n)


def subgroups(res):
    t = res.get("12_subgroups")
    m = res.get("12_subgroup_models")
    var_name = {"sex": "Sex", "ethnicity": "Ethnicity", "age_group": "Age group at first SLaM contact",
                "sud": "Recorded substance-use disorder"}
    rows, last = [], None
    for _, r in t.iterrows():
        sg = r["subgroup"]
        if sg != last:
            rows.append(("head", var_name.get(sg, sg), [""] * 5))
            last = sg
        rows.append(("level", LEVEL_PLAIN.get(r["level"], r["level"]), [
            fmt_n(r["n"]), _ci_dash(r["transitions"]), _ci_dash(r.get("CIF 1y % (95% CI)", "-")),
            _ci_dash(r.get("CIF 4y % (95% CI)", "-")),
            _ci_dash(r["years to transition among transitioners, median (IQR)"])]))
    # Estimates go in their own panel, listing only the subgroups that have one to show: an
    # estimate is withheld with its subgroup's size or event count, which would otherwise leave
    # a pair of '(s)' down most rows.
    out = [("A. People, specific diagnoses and time to diagnosis in each subgroup", block(
        [(kind, label, [v[0], v[1], v[4]]) for kind, label, v in rows],
        ["Subgroup", "People", "Specific diagnoses, n (%)",
         "Years to the specific diagnosis among those who received it, median (IQR)"]))]
    shown, heading = [], None
    for kind, label, values in rows:
        if kind == "head":
            heading = (kind, label, ["", ""])
        elif any(re.match(r"^\d", str(v)) for v in values[2:4]):
            if heading:
                shown.append(heading)
                heading = None
            shown.append((kind, label, values[2:4]))
    if not shown:
        shown = [("row", "No subgroup has an estimate that can be shown", ["-", "-"])]
    out.append(("B. Estimated percentage with a specific diagnosis by 1 and 4 years, where it can be shown",
                block(shown, ["Subgroup", "By 1 year, % (95% CI)", "By 4 years, % (95% CI)"])))
    if m is not None and len(m):
        rows = []
        want = [("Six-month landmark", "Inpatient bed use in complete months", "Inpatient bed use in complete months before the 6-month landmark "
                 "(people still followed and without a specific diagnosis at 6 months)"),
                ("Primary cohort + sud", "Comorbid substance use", "Recorded substance-use disorder"),
                ("Primary cohort + age_group", "Age group", "Age group (instead of age in years)")]
        for model_prefix, term_prefix, lab in want:
            x = m[m["model"].str.startswith(model_prefix) & m["term"].str.startswith(term_prefix)]
            for _, r in x.iterrows():
                rows.append(("row", f"{lab}: {r['term'].split(': ', 1)[-1]}", [fmt_ratio(r, True), model_count(r["n"], len(res["_primary"]))]))
        if rows:
            out.append(("C. Adjusted hazard ratios for the subgroup characteristics (adjusted for all characteristics "
                        "in Figure 5)", block(rows, ["Comparison", "Adjusted HR (95% CI); p", "People in model"])))
    return out


def discharge_times(res):
    t = res["05_time_to_first_discharge"]
    rows = []
    for _, r in t.iterrows():
        g = str(r["group"]).replace("First dx: ", "First diagnosis: ").replace("F29 - sex: ", "F29, sex: ")\
            .replace("F29 - ethnicity: ", "F29, ethnicity: ").replace("All patients", "All people")
        med = r.get("KM_median_years", np.nan)
        q1, q3 = r.get("KM_q1_years", np.nan), r.get("KM_q3_years", np.nan)
        iqr = lambda f, d: (f"{f * q1:.{d}f}{DASH}{f * q3:.{d}f}" if pd.notna(q1) and pd.notna(q3) else  # noqa: E731
                            f"{f * q1:.{d}f}{DASH}not reached" if pd.notna(q1) else "-")
        rows.append(("row", g, [fmt_n(r["n"]), fmt_n(r["events"]),
                                fmt_ci(med, r.get("CI_low"), r.get("CI_high"), 2) if pd.notna(med) else "not reached",
                                iqr(1, 2) if pd.notna(med) else "-",
                                f"{12 * med:.1f} ({iqr(12, 1)})" if pd.notna(med) else "-"]))
    out = [("A. Time to first discharge in each group", block(rows, [
        "Group", "Number", "Discharged during follow-up", "Median time to first discharge, years (95% CI)",
        "Interquartile range, years", "Median (IQR), months"]))]
    tests = res.get("05_time_to_first_discharge_logrank")
    if tests is not None and len(tests):
        names = {"First diagnosis group": "The seven first-diagnosis groups",
                 "F29, by sex": "F29: female and male", "F29, by ethnicity": "F29: the five ethnic groups"}
        rows = [("row", names.get(r["comparison"], r["comparison"]), [fmt_p(r["p"])]) for _, r in tests.iterrows()]
        out.append(("B. Log-rank tests: is the time to first discharge the same in every group?",
                    block(rows, ["Groups compared", "p"])))
    return out


def representation(res):
    t = res["07_representation"].copy()
    t["first_dx_group"] = t["first_dx_group"].map(lambda g: GROUP_LABEL.get(g, "All people" if g == "All" else g))
    rename = {"first_dx_group": "Diagnosis group at first diagnosis", "N": "People",
              "discharged at least once": "Discharged at least once, n (%)",
              "re-presented after first discharge (% of discharged)": "Came back to SLaM care after first discharge, n (% of discharged)",
              "years from discharge to re-presentation among re-presenters, median (IQR)":
                  "Years from discharge to return, median (IQR), among those who returned",
              "months from discharge to re-presentation among re-presenters, median (IQR)":
                  "Months from discharge to return, median (IQR), among those who returned",
              "KM median years to re-presentation (blank = not reached)": "Kaplan-Meier median years to return among all discharged people ('-' = median not reached)",
              "subsequent episodes of care among re-presenters, median (IQR)": "Later episodes of care among those who returned, median (IQR)",
              ">=2 subsequent episodes of care (% of discharged)": "Two or more later episodes of care, n (% of discharged)"}
    t = t.rename(columns=rename)
    for c in t.columns[1:]:
        t[c] = t[c].map(lambda v: _ci_dash(fmt_n(v)) if not isinstance(v, float) else (f"{v:.1f}" if np.isfinite(v) else "-"))
    t["_kind"] = "row"
    return [(None, t)]


def tableone_blocks(res, key, labels_map, groups_title):
    t = res.get(key)
    if t is None:
        return []
    out = []
    groups = ["F29"] + [g for g in DX_GROUP_ORDER if g != "F29"] + ["Overall"]
    for title, x in t.groupby("table", sort=False):
        nrow = x[x["characteristic"] == "n"]
        rows = [("row", "People under SLaM care at the landmark", [fmt_n(nrow[g].iloc[0]) if g in nrow and len(nrow) else "-"
                                                                     for g in groups])]
        for _, r in x.iterrows():
            if r["characteristic"] == "n":
                continue
            base, stat = _split_char(r["characteristic"])
            lab = labels_map.get(base, base)
            rows.append(("level", f"{lab}, {stat}", [tidy_cell(r[g], stat, 2 if stat != "n (%)" else 1) if g in r.index
                                                     else "-" for g in groups]))
        nm, rest = title.split(",", 1)
        yr = CFG.LANDMARKS_MONTHS.get(nm, 12) // 12
        grouping = "diagnosis at first presentation" if "first presentation" in rest else f"diagnosis held at {yr} year{'s' if yr > 1 else ''}"
        out.append((f"{yr} year{'s' if yr > 1 else ''} after first diagnosis; columns: {grouping}",
                    block(rows, [groups_title] + [GROUP_SHORT[g] for g in groups])))
    return out


OUTCOME_PLAIN = {"Total bed days": "Inpatient bed days", "Inpatient admissions (approx.)": "Inpatient admissions (approximate)",
                 "HTT days": "Home treatment team days", "PICU bed days": "Intensive care (PICU) bed days",
                 "ED liaison contacts": "Emergency department liaison contacts",
                 "CMHT contacts": "Community team contacts",
                 ">=2 distinct antipsychotics": "Two or more different antipsychotics",
                 "Long-acting injectable antipsychotic": "Long-acting injectable (depot) antipsychotic"}
SERVICE_PLAIN = {"Years of active SLaM contact": "Years under SLaM care (from diagnosis to landmark)",
                 **{f"{lab} per year active": f"{OUTCOME_PLAIN.get(lab, lab)} per year under care"
                    for lab in SERVICE_OUTCOMES.values()},
                 **{f"{lab}: any": f"{OUTCOME_PLAIN.get(lab, lab)}: any" for lab in SERVICE_OUTCOMES.values()}}
TREAT_PLAIN = {"Exactly one antipsychotic": "Exactly one antipsychotic",
               **{lab: OUTCOME_PLAIN.get(lab, lab) for lab in TREATMENTS.values()}}


def adjusted_comparisons(res):
    t = res.get("10_secondary_models")
    if t is None or t.empty:
        return []
    t = t[t["model"].str.endswith("by dx at first presentation") & t["term"].str.startswith(VAR_LABELS["dxg"])]
    out = []
    groups = [g for g in DX_GROUP_ORDER if g != "F29"]
    for nm, months in CFG.LANDMARKS_MONTHS.items():
        yr = months // 12
        rows = []
        for o, lab in list(SERVICE_OUTCOMES.items()) + list(TREATMENTS.items()):
            x = t[t["model"] == f"{nm} | {lab} | by dx at first presentation"]
            if x.empty:
                continue
            measure = x["measure"].iloc[0]
            vals = []
            for g in groups:
                r = x[x["term"] == f"{VAR_LABELS['dxg']}: {g} vs F29"]
                vals.append(fmt_ratio(r.iloc[0], True) if len(r) else "-")
            rows.append(("row", f"{OUTCOME_PLAIN.get(lab, lab)} ({'rate ratio' if measure == 'IRR' else 'historical dose record, odds ratio'}; 95% CI; p)",
                         vals))
        out.append((f"{'AB'[list(CFG.LANDMARKS_MONTHS).index(nm)]}. Up to {yr} year{'s' if yr > 1 else ''} after first "
                    f"diagnosis, people under SLaM care at that point", block(rows, ["Outcome (vs first diagnosis F29)"] +
                                                                              [GROUP_SHORT[g] for g in groups])))
    return out


def time_to_treatment(res):
    t = res.get("09_time_to_treatment")
    if t is None or t.empty:
        return []
    rows = []
    for drug, x in t.groupby("outcome", sort=False):
        rows.append(("head", drug, [""] * 7))
        for g, y in x.groupby("group", sort=False):
            r1, r4 = y[y["years"] == 1], y[y["years"] == 4]
            f = lambda r: fmt_ci(r["cum_incidence_pct"].iloc[0], r["CI_low"].iloc[0], r["CI_high"].iloc[0], 1, True) \
                if len(r) else "-"  # noqa: E731
            unit = lambda u: _ci_dash(y[f"{u} to first mention among treated, median (IQR)"].iloc[0]  # noqa: E731
                                      if f"{u} to first mention among treated, median (IQR)" in y else "-")
            rows.append(("level", GROUP_LABEL.get(g, "All people" if g == "All" else g), [
                fmt_n(y["n"].iloc[0]), f(r1), f(r4), fmt_n(y["prevalent_users_excluded"].iloc[0]),
                unit("years"), unit("months"), unit("days")]))
    out = [("A. Estimated percentage with a first documented dose, and time to it", block(rows, ["Medicine / diagnosis group at first diagnosis", "Eligible people without a prior occurrence of the endpoint",
                                "Estimated % with a dose recorded by 1 year (95% CI)", "Estimated % with a dose recorded by 4 years (95% CI)",
                                "Prior endpoint or unknown first-dose date (excluded)", "Years to first documented dose, median (IQR), among those with one",
                                "Months, median (IQR)", "Days, median (IQR)"]))]
    cx = res.get("09_time_to_treatment_cox")
    if cx is not None and len(cx):
        groups = [g for g in DX_GROUP_ORDER if g != "F29"]
        rows = []
        for model, x in cx.groupby("model", sort=False):
            vals = []
            for g in groups:
                r = x[x["term"] == f"{VAR_LABELS['dxg']}: {g} vs F29"]
                vals.append(fmt_ratio(r.iloc[0], True) if len(r) else "-")
            rows.append(("row", model.split(" | ")[1], vals + [fmt_n(x["published_n"].iloc[0]),
                                                             fmt_n(x["published_events"].iloc[0])]))
        out.append(("B. Adjusted hazard ratios for a first documented dose, compared with F29: HR (95% CI); p",
                    block(rows, ["Medicine (vs first diagnosis F29)", *[GROUP_SHORT[g] for g in groups],
                                 "People in model", "First doses in model"])))
    return out


def mortality(res):
    rt, cx = res.get("11_mortality_rates"), res.get("11_mortality_cox")
    out = []
    if rt is not None and len(rt):
        rows, last = [], None
        for _, r in rt.iterrows():
            if r["grouping"] != last:
                rows.append(("head", "Grouped by " + str(r["grouping"]).replace("dx", "diagnosis"), [""] * 4))
                last = r["grouping"]
            rows.append(("level", GROUP_LABEL.get(r["group"], r["group"]), [
                fmt_n(r["N"]), fmt_n(r["deaths"]), f"{r['person_years']:,.0f}",
                f"{r['rate per 1000 PY']:.1f}" if pd.notna(r["rate per 1000 PY"]) else "-"]))
        out.append(("A. Deaths and death rates", block(rows, ["Diagnosis group", "People", "Deaths",
                                                               "Person-years of follow-up", "Deaths per 1,000 person-years"])))
    if cx is not None and len(cx):
        x = cx[cx["term"].str.startswith(VAR_LABELS["dxg"])]
        rows = []
        for _, r in x.iterrows():
            n = fmt_n(r["published_n"])
            comparison = f"{r['model'].split('| ')[-1].replace('dx', 'diagnosis')}: {r['term'].split(': ', 1)[-1]}"
            rows.append(("row", comparison, [fmt_ratio(r, True), n, fmt_n(r["published_events"])]))
        out.append(("B. Adjusted hazard ratios for death, compared with F29", block(rows, [
            "Comparison", "Adjusted HR (95% CI); p", "People in model", "Deaths in model"])))
    return out


def _sens_name(label):
    from .figures import _sens_name as f
    return f(label)


def sensitivity_summary(res):
    s, c = res["13_sensitivity_summary"], res["13_sensitivity_cumulative_incidence"]
    rows = []
    for _, r in s.iterrows():
        a = r["analysis"]
        cc = c[(c["group"] == a) & c["outcome"].str.startswith("Transition")]
        f = lambda t: fmt_ci(cc[cc["years"] == t]["cum_incidence_pct"].iloc[0], cc[cc["years"] == t]["CI_low"].iloc[0],
                             cc[cc["years"] == t]["CI_high"].iloc[0], 1, True) if (cc["years"] == t).any() else "-"  # noqa
        km = r.get("KM_median_years_to_transition (discharge/death censored; blank = not reached)", np.nan)
        rows.append(("row", f"{a.split()[0] if a != 'Primary' else 'Main'}: {_sens_name(a)}", [
            *map(fmt_n, res["_sensitivity_counts"][a]), f(1), f(4),
            f"{km:.1f}" if pd.notna(km) else "not reached"]))
    return [(None, block(rows, ["Analysis (who is included)", "People", "Specific diagnoses",
                                "Estimated % by 1 year (95% CI)", "Estimated % by 4 years (95% CI)",
                                "Kaplan-Meier median, years"]))]


def sensitivity_cox(res, ctx):
    cx = res["13_sensitivity_cox"]
    models_ = list(dict.fromkeys(cx["model"]))
    from .figures import forest_rows
    rows, ref = [], None
    for r in forest_rows(res, ctx["d"]):
        if r.get("missing"):
            continue
        if r.get("ref"):
            ref = r["label"].replace(" (reference)", "")
            continue
        if r["kind"] == "head":
            rows.append(("head", r["label"], [""] * len(models_)))
            continue
        term = (r.get("adj") if r.get("adj") is not None else r.get("una"))
        term = term["term"] if term is not None else None
        vals = []
        for m in models_:
            x = cx[(cx["model"] == m) & (cx["term"] == term)]
            vals.append(fmt_ratio(x.iloc[0], True) if len(x) else "-")
        rows.append(("level" if r["kind"] == "level" else "row",
                     r["label"] + ("" if r["kind"] == "cont" else f" (vs {ref})"), vals))
    heads = [m.split()[0] if not m.startswith(("Primary", "MICE")) else ("Main" if m.startswith("Primary") else "MI")
             for m in models_]
    return [(None, block(rows, ["Characteristic (adjusted HR (95% CI); p)"] + heads))]


def equal_window(res, ctx):
    """Table S20: the primary adjusted model beside the same model with every calendar period
    followed for the same window (primary.equal_window_cox). Model-level counts only, as in
    Figure 5; a count that differs from the main model's by 1-9 shows as (s)."""
    win, adj = res.get("03_primary_cox_equal_window"), res.get("03_primary_cox_adjusted")
    if win is None or adj is None or win.empty or adj.empty:
        return []
    from .figures import forest_rows
    d = ctx["d"]
    n_main, ev_main = int(adj["n"].iloc[0]), int(adj["events"].iloc[0])
    rows = [("row", "People in the model", [model_count(n_main, len(d)), model_count(int(win["n"].iloc[0]), n_main)]),
            ("row", "Specific diagnoses in the model", [model_count(ev_main, int(d["event"].sum())),
                                                        model_count(int(win["events"].iloc[0]), ev_main)])]
    groups, ref = [], None
    for r in forest_rows(res, d):
        if r.get("missing"):
            continue
        if r["kind"] == "head":
            groups.append([("head", r["label"], ["", ""])])
            continue
        if r.get("ref"):
            ref = r["label"].replace(" (reference)", "")
            continue
        term = r.get("adj") if r.get("adj") is not None else r.get("una")
        term = term["term"] if term is not None else None
        vals = [fmt_ratio(t[t["term"] == term].iloc[0], True) if (t["term"] == term).any() else "-" for t in (adj, win)]
        row = ("level" if r["kind"] == "level" else "row", r["label"] + ("" if r["kind"] == "cont" else f" (vs {ref})"), vals)
        if r["kind"] == "cont":
            groups.append([row])
        else:
            groups[-1].append(row)
    period = VAR_PLAIN.get("period", "period")
    groups.sort(key=lambda g: g[0][1] != period)                  # the period rows first: they are the question
    rows += [row for g in groups for row in g]
    w = CFG.EQUAL_WINDOW_YEARS
    return [(None, block(rows, ["Characteristic (adjusted HR (95% CI); p)", "Main analysis (Figure 5)",
                                f"Same {w}-year window for every period"]))]


def window_wording(res):
    """Wording for the equal-window check (Table S20, Figure 5 note)."""
    from .figures import _plain_term
    from .primary import window_last
    F = {"window_years": CFG.EQUAL_WINDOW_YEARS, "window_last": long_date(window_last())}
    win, adj = res.get("03_primary_cox_equal_window"), res.get("03_primary_cox_adjusted")
    if win is not None and adj is not None:
        parts = []
        for _, r in adj[adj["term"].str.startswith(VAR_LABELS["period"] + ":")].iterrows():
            w = win[win["term"] == r["term"]]
            parts.append(f"{_plain_term(r['term'])}: HR {fmt_ratio(r)} in the main analysis, "
                         f"{fmt_ratio(w.iloc[0]) if len(w) else 'not estimated'} with the same window")
        if parts:
            F["window_period"] = "; ".join(parts)
    return F


def flow_table(res):
    t = published_flow(FLOW)           # masked so that no step removes 1-9 patients (report.flow_masks)
    rows = [("level" if str(r["step"]).startswith("  ") else "row", str(r["step"]).strip(), [fmt_n(r["n_patients"])])
            for _, r in t.iterrows()]
    return [(None, block(rows, ["Step", "People"]))]


def simple(res, key, rename=None):
    t = res.get(key)
    if t is None:
        return []
    t = t.reset_index() if (t.index.name or isinstance(t.index, pd.MultiIndex)) else t.copy()
    t = t.rename(columns=rename or {})
    t = t.astype(object).where(pd.notna(t), "")
    t["_kind"] = "row"
    return [(None, t)]


def notes_table(_res):
    rows = [("row", f"{i}. {n}", []) for i, n in enumerate(NOTES, start=1)]
    return [(None, block(rows, ["Notes recorded during the run"]))] if rows else []


# ---- facts quoted by the guide's text -----------------------------------------------------
def long_date(ts):
    """'1 January 2010': day without a leading zero. Not strftime('%-d'), which works on
    macOS and Linux but raises 'Invalid format string' on Windows (CRIS)."""
    ts = pd.Timestamp(ts)
    return f"{ts.day} {ts:%B %Y}"


def oasis_wording():
    """The OASIS exclusion and S5 as run (config.OASIS_RULE), for Figure 1, the sensitivity
    tables and Check C6."""
    what = "OASIS is SLaM's service for people at high risk of psychosis."
    if CFG.OASIS_RULE == "only":
        return {"oasis_rule": f"{what} People seen only by OASIS are excluded (protocol).",
                "s5_primary": "S5 leaves out people whose first diagnosis was recorded by OASIS.",
                "s5_landmark": "S5 excludes people whose first diagnosis was recorded in OASIS. At year 4, S5 retains "
                               "OASIS entrants who are active with a recorded study diagnosis carried forward.",
                "landmark_sets": "S1, S3–S7"}
    return {"oasis_rule": f"{what} Anyone with a diagnosis recorded by OASIS is excluded. The protocol excluded only "
                          "people seen by no other team.",
            "s5_primary": "There is no S5 (first diagnosis not made by OASIS): the main analysis already leaves out "
                          "everyone with a diagnosis recorded by OASIS.",
            "s5_landmark": "There is no S5: the main analysis already leaves out everyone with a diagnosis recorded "
                           "by OASIS.",
            "landmark_sets": "S1, S3, S4, S6 and S7"}


def route_wording():
    """How route into care was decided (derive.add_covariates), for the glossary and the Table 1
    notes: three routes, or the protocol's two when no service type counts as liaison."""
    if "Liaison" not in LEVELS["service_entry"]:
        return {"route_kinds": "on an inpatient ward or by a community team",
                "route_rule": "Route into care: inpatient if the team recording the first diagnosis was an inpatient "
                              "ward or, where the team's type is not known, the person had a SLaM bed day in that "
                              "month; otherwise community."}
    safety = "Place of Safety" in CFG.LIAISON_SERVICE_TYPES
    liaison = "a liaison psychiatry team" + (" or a place of safety (section 136 suite)" if safety else "")
    contact = "a SLaM A&E liaison or crisis assessment unit contact" + (
        " or a section 136 start" if "mha" in CFG.LIAISON_FALLBACK_COLUMNS else "")
    return {"route_kinds": f"on an inpatient ward, by {liaison} (SLaM's liaison teams work in general hospitals, "
                           "mostly in A&E) or by a community team",
            "route_rule": f"Route into care comes from the team that recorded the first diagnosis: inpatient for an "
                          f"inpatient ward, liaison for {liaison}, otherwise community"
                          f"{'' if safety else ' (place-of-safety assessments under section 136 included)'}. Where "
                          f"the team's type is not known: inpatient if the person had a SLaM bed day in that month, "
                          f"otherwise liaison if they had {contact} that month, otherwise community."}


def care_rule_wording(ctx, F):
    """Wording that depends on the one-month rule (CFG.MIN_CARE_DAYS): who the primary set is, what
    happens at time 0, and what sensitivity analysis S8 does. F: the facts so far."""
    days = CFG.MIN_CARE_DAYS
    everyone = ctx["res"].get("_everyone")
    if not days or everyone is None or len(everyone) == len(ctx["d"]):
        return {
            "primary_who": "whose first qualifying diagnosis was F29",
            "primary_from_f29": f"The F29 group, after small exclusions, is the primary analysis set ({F['n_primary']}).",
            "left_out_reason": "given a specific diagnosis the same day or not able to be followed (Figure 1)",
            "primary_key": f"Primary analysis set: {F['n_primary']}, of whom {F['n_immediate']} had no follow-up.",
            "flow_pct_note": "Percentages: each exclusion and the study cohort are of everyone in the extract; the "
                             "three first-diagnosis groups are of the study cohort; the F29 exclusions and the primary "
                             "analysis set are of the F29 group; people with no follow-up are of the primary analysis set.",
            "flow_rule_note": "People with no follow-up were diagnosed during a single assessment (for example in A&E "
                              "or a place of safety) or discharged that day. They are kept and counted as discharged on "
                              "day 0; sensitivity analysis S8 removes them.",
            "time0_note": f"The step at time 0: {F['n_immediate']} people ({F['pct_immediate']}) were not under SLaM "
                          "care when diagnosed or were discharged that day, so count as discharged immediately.",
            "s8_f29_set": "the F29 primary analysis set (Figure 1)",
            "s8_note": "S8 (no immediate discharges)"}
    n_all = f"{len(everyone):,d}"
    return {
        "n_everyone": n_all, "min_care_days": days,
        "primary_who": f"whose first qualifying diagnosis was F29 and who were still under SLaM care {days} days later",
        "primary_from_f29": f"The F29 group, after small exclusions, gives everyone who can be followed ({n_all}); "
                            f"those still under SLaM care {days} days after diagnosis are the primary analysis set "
                            f"({F['n_primary']}).",
        "primary_key": f"Primary analysis set (still under SLaM care {days} days after diagnosis): {F['n_primary']} of "
                       f"the {n_all} people first given F29 who could be followed.",
        "flow_pct_note": "Percentages: each exclusion and the study cohort are of everyone in the extract; the three "
                         "first-diagnosis groups are of the study cohort; the F29 exclusions and the primary analysis "
                         "set are of the F29 group.",
        "flow_rule_note": f"The primary analysis keeps only people still under SLaM care {days} days after their first "
                          "F29 diagnosis, a departure from the protocol: people whose care ended sooner, often after a "
                          "single assessment (for example in A&E or a place of safety), had little chance of a later "
                          f"diagnosis. Sensitivity analysis S8 repeats the primary analysis with everyone ({n_all}). "
                          "Tables S1A, S1B and 3, the trends and the times to discharge include everyone.",
        "time0_note": f"Everyone here was still under SLaM care {days} days after the first F29 diagnosis, so no one is "
                      "discharged or dies in the first month; specific diagnoses in that month count. Sensitivity "
                      "analysis S8 includes everyone (Table S15).",
        "s8_f29_set": "everyone first given F29 who could be followed (Figure 1; the set of sensitivity analysis S8)",
        "left_out_reason": f"most of them because their SLaM care ended within {days} days of the diagnosis",
        "s8_note": f"S8 (everyone first given F29, including people whose care ended within {days} days)"}


def facts(ctx):
    res, d, pat = ctx["res"], ctx["d"], ctx["pat"]
    F = {"start": long_date(CFG.OBS_START), "end": long_date(RUN.admin_end),
         "start_year": pd.Timestamp(CFG.OBS_START).year, "end_year": RUN.admin_end.year,
         "protocol_end": long_date(CFG.OBS_END),
         "n_cohort": f"{len(pat):,d}", "n_primary": f"{len(d):,d}", "min_cell": CFG.MIN_CELL,
         "data_label": CFG.DATA_LABEL,
         "min_admissions": CFG.MIN_ADMISSIONS,
         "rx_end": long_date(min(RUN.admin_end, RUN.meds_cutoff)) if pd.notna(RUN.meds_cutoff) else "unknown",
         "meds_end": long_date(RUN.meds_cutoff) if pd.notna(RUN.meds_cutoff) else "unknown",
         "imd_deciles": ("Deciles are national: decile 1 holds the 10% most deprived areas in England."
                         if CFG.IMD_NATIONAL_DECILE_CUTS is not None
                         else "Deciles divide this cohort into tenths; they are not national deciles."),
         "symptom_rule": ("by the month of that diagnosis" if CFG.ENTRY_SYMPTOM_WINDOW == "by_dx" else
                          f"at any time from {long_date(CFG.OBS_START)} to {long_date(RUN.admin_end)}, not "
                          "necessarily by the time of the diagnosis"),
         **route_wording(), **oasis_wording(), **window_wording(res)}
    skipped = [f"{lab.split()[0]} ({_sens_name(lab)[0].lower() + _sens_name(lab)[1:]})"
               for lab in res.get("_sensitivity_skipped", [])]
    F["sens_skipped"] = f" Not reported here: {'; '.join(skipped)}." if skipped else ""
    nf = int((pat["first_dx"] == CFG.INDEX_DX).sum())
    ns = int(pat["first_specific"].sum())
    F.update(n_f29=f"{nf:,d}", pct_f29=f"{100 * nf / len(pat):.0f}%", n_ons=f"{len(pat) - nf - ns:,d}", n_spec=f"{ns:,d}",
             n_left_out=f"{nf - len(d):,d}")
    imm = int(d["immediate_discharge"].sum()) if "immediate_discharge" in d else 0
    F["n_immediate"] = f"{imm:,d}" if imm == 0 or imm >= CFG.MIN_CELL else SMALL
    F["pct_immediate"] = f"{100 * imm / len(d):.0f}%" if imm >= CFG.MIN_CELL else "a few"
    F.update(care_rule_wording(ctx, F))
    s = res["03_primary_summary"].iloc[0]
    F.update(n_trans=fmt_n(s["transition_n"]), n_disc=fmt_n(s["discharge_n"]), n_death=fmt_n(s["death_n"]),
             n_cens=fmt_n(s["admin_censored_n"]), median_fu=f"{s['median_followup_years']:.1f}",
             py=f"{s['person_years']:,.0f}")
    cif = res["04_primary_cumulative_incidence"]
    tot = {}
    for key, name in (("Transition", "trans"), ("Discharge", "disc"), ("Death", "death")):
        for t in (1, 4, 10):
            r = cif[cif["outcome"].str.startswith(key) & (cif["years"] == t)]
            if len(r):
                r = r.iloc[0]
                tot[(name, t)] = r["cum_incidence_pct"]
                F[f"{name}_{t}y"] = f"{r['cum_incidence_pct']:.1f}%"
                F[f"{name}_{t}y_ci"] = fmt_ci(r["cum_incidence_pct"], r["CI_low"], r["CI_high"], 1, True)
    for t in (1, 4):
        if all((k, t) in tot for k in ("trans", "disc", "death")):
            F[f"still_{t}y"] = f"{100 - sum(tot[(k, t)] for k in ('trans', 'disc', 'death')):.0f}%"
    ds = res["05_destinations"]
    ds = ds[~ds["destination"].str.startswith(("Any", "Any specific -"))]
    if len(ds):
        pc = pd.to_numeric(ds["% of transitions"], errors="coerce")
        top = ds.loc[pc.idxmax()] if pc.notna().any() and not ds["n (% of F29 cohort)"].eq("(s)").any() else None
        if top is not None:
            F["top_dest"] = top["destination"].split(" (")[0].lower()
            F["top_dest_share"] = f"{float(top['% of transitions']):.0f}%"
    F["km_median"] = (f"{s.get('KM_median_years_to_transition (discharge/death censored; blank = not reached)'):.1f} years"
                      if pd.notna(s.get("KM_median_years_to_transition (discharge/death censored; blank = not reached)"))
                      else "not reached")
    # Figure S3: the Kaplan-Meier probability of no specific diagnosis yet, at the landmarks the
    # curve reaches (it stops where fewer than MIN_CELL remain at risk)
    km = res.get("_km_primary")
    left = np.sort(d["time"].to_numpy(float))
    stop = left[-CFG.MIN_CELL] if len(left) > CFG.MIN_CELL else 0.0
    for t in (1, 4):
        if km is not None and len(km) and t <= stop:
            r = km.loc[:t].iloc[-1]
            F[f"km_{t}y"] = fmt_ci(r["est"], r["lo"], r["hi"], 2)
    # trends
    if "02_first_dx_by_year" in res:
        F.update(trend_facts(res))
    # landmark persistence among F29 patients still in care
    ov = res.get("06_landmark_overview")
    if ov is not None and len(ov):
        for nm in CFG.LANDMARKS_MONTHS:
            x = ov[(ov["landmark"] == nm) & (ov["group"] == "F29")]
            if len(x):
                F[f"{nm}_f29_incare"] = x["in SLaM care at landmark"].iloc[0]
                F[f"{nm}_f29_nonspec"] = x["in care: holding a non-specific dx"].iloc[0]
                F[f"{nm}_f29_still_f29"] = x["in care: holding F29"].iloc[0]
    # Cox
    adj = res.get("03_primary_cox_adjusted")
    if adj is not None and len(adj):
        F["n_cc"] = model_count(adj["n"].iloc[0], len(d))
        F["ev_cc"] = model_count(adj["events"].iloc[0], int(d["event"].sum()))
        ph = adj[adj["PH_test_p"] < 0.05]
        from .figures import _plain_term
        fail = ", ".join(_plain_term(t) for t in ph["term"])
        if fail:
            F["ph_sentence"] = (f"The constant-hazard-ratio test flagged {fail}. Table S5 shows these associations "
                                "for the first year, years 1–4 and after year 4.")
        elif adj["PH_test_p"].notna().any():
            F["ph_sentence"] = "The constant-hazard-ratio tests in Table S5 flagged no tested association."
        else:
            F["ph_sentence"] = "The constant-hazard-ratio tests were unavailable."
        sig = adj[(adj["CI_low"].round(2) > 1) | (adj["CI_high"].round(2) < 1)]
        F["sig_list"] = "; ".join(f"{_plain_term(r['term'])}: HR {r['estimate']:.2f} ({r['CI_low']:.2f}{DASH}"
                                  f"{r['CI_high']:.2f})" for _, r in sig.iterrows()) or "none (all 95% CIs include 1)"
    # sensitivity range
    sc = res.get("13_sensitivity_cumulative_incidence")
    if sc is not None and len(sc):
        x = sc[sc["outcome"].str.startswith("Transition") & (sc["years"] == 4) & (sc["group"] != "Primary")]
        if len(x):
            F.update(n_sens=len(x), sens_min=f"{x['cum_incidence_pct'].min():.0f}%",
                     sens_max=f"{x['cum_incidence_pct'].max():.0f}%")
    miss = d[["ethnicity", "imd_decile"]].isna().mean().mul(100)
    F["miss_eth"], F["miss_imd"] = f"{miss['ethnicity']:.0f}%", f"{miss['imd_decile']:.0f}%"
    F["mice_run"] = "13_sensitivity_cox" in res and res["13_sensitivity_cox"]["model"].str.startswith("MICE").any()
    return F


def disclosure_issues(ctx):
    """Places where a count of 1-9 could be worked out by subtraction from totals shown
    elsewhere. These need a human decision before the outputs leave CRIS."""
    out = []
    for name, df in (("study cohort", ctx["pat"]), ("F29 primary analysis set", ctx["d"])):
        if not df["age10"].isna().equals(df["age_group"].isna()):
            out.append(f"Recorded age and age group disagree in the {name}.")
        if small(int(df["imd_decile"].isna().sum())):
            out.append(f"Missing {VAR_PLAIN['imd_decile'].lower()} in the {name}: a published total and "
                       "recorded count could reveal a group below the disclosure threshold "
                       "(Tables 1, S1A, S1C or S5).")
    if ctx["pat"]["first_group3"].value_counts().map(small).any():
        out.append("Figure 1 contains a first-diagnosis group below the disclosure threshold.")
    for chain in FLOW_CHAINS:
        for keys, k in flow_removals(FLOW, chain):
            if small(k):
                out.append(f"The cohort flow: fewer than {CFG.MIN_CELL} people are removed between two counts that are "
                           f"shown throughout the outputs (up to the step '{keys[-1]}' in Check C1), so the code can't mask "
                           f"that difference.")
    return out


def disclosure_flags(ctx):
    out = disclosure_issues(ctx)
    out.append("Keep the shared masks when editing Tables 1, 2, 3, S1A–S1C, S4–S8, S10–S11 and S15 and Figures 5 and S1. "
               "First-F29 counts are linked to the primary set and exclusions, including missing sex. Landmark "
               "counts are linked to the service and medicine denominators. Figure 2 uses the published cells of "
               "Tables S2 and S3. Recheck any edited table, figure or additional release against the others.")
    out.append("Percentages are shown next to counts; a masked count with an unmasked percentage would reveal it. The "
               "code masks both together, but check any table edited by hand.")
    return out


# ---- thin wrappers named in the catalogue ---------------------------------------------------
def crosstab_first_vs_held(res):
    return crosstab_blocks(res, ["06_dx_first_vs_Y1", "06_dx_first_vs_Y4"],
                           ["A. Diagnosis held at 1 year (people under SLaM care at 1 year)",
                            "B. Diagnosis held at 4 years (people under SLaM care at 4 years)"])


def crosstab_discharge(res):
    return crosstab_blocks(res, ["06_dx_at_discharge_Y1", "06_dx_at_discharge_Y4"],
                           ["A. People discharged by 1 year", "B. People discharged by 4 years"])


def service_use(res):
    return tableone_blocks(res, "08_service_use", SERVICE_PLAIN, "Service use")


def treatment(res):
    return tableone_blocks(res, "09_treatment_receipt", TREAT_PLAIN, "Medicine (dated dose record, including before diagnosis)")


def robustness_blocks(table, keys):
    """One row per outcome and group, side-by-side with the unrestricted analysis."""
    result = []
    for key, panel in table.groupby(keys, sort=False):
        wide = panel.pivot(index=["outcome", "group"], columns="sensitivity", values="result")
        order = panel[["outcome", "group"]].drop_duplicates()
        wide = wide.reindex(pd.MultiIndex.from_frame(order)).reindex(columns=panel.sensitivity.unique())
        wide = wide.reset_index().rename(columns={"outcome": "Outcome", "group": "Diagnosis group"})
        result.append((" / ".join(key if isinstance(key, tuple) else [key]), wide.fillna("—").assign(_kind="row")))
    return result


def interval_receipt(res):
    return robustness_blocks(res["14_interval_medication"], ["landmark", "view"])


def _summarise_restrictions(values):
    """Compare only the displayed bounds and group repeated reasons for unavailable results."""
    pattern = r"(?:[\d.]+ \()?([\d.]+)–([\d.]+)(?:%|\))"
    main = values["Main"]
    baseline = re.fullmatch(pattern, main)
    separated, other = [], {}
    for restriction, value in values.drop("Main").items():
        current = re.fullmatch(pattern, value)
        if current and baseline and float(current[1]) > float(baseline[2]):
            separated.append(f"{restriction} higher · {value}")
        elif current and baseline and float(current[2]) < float(baseline[1]):
            separated.append(f"{restriction} lower · {value}")
        else:
            label = "Overlaps Main" if current and baseline else value
            other.setdefault(label, []).append(restriction)
    return [main, " / ".join(separated) or "—",
            " / ".join(f"{label} · {', '.join(codes)}" for label, codes in other.items()) or "—"]


def _landmark_guide(detail):
    """Copy a fixed set of comparisons from the full, disclosure-protected panels."""
    panels = {name: frame.drop(columns="_kind").set_index(["Outcome", "Diagnosis group"]) for name, frame in detail}
    guide = []
    for nm, months in CFG.LANDMARKS_MONTHS.items():
        if nm not in panels:
            continue
        first = f"{nm} / dx at first presentation"
        held = f"{nm} / dx held at {nm}"
        focus = [(nm, "Discharged by landmark", "All", "Discharged by landmark, all people"),
                 (nm, "In care at landmark", "All", "In care at landmark, all people"),
                 (first, "CMHT contacts (IRR)", "Schizophrenia", "Community contact rate (IRR), by first diagnosis"),
                 (first, "Any antipsychotic (historical dose record) (OR)", "Schizophrenia", "Any antipsychotic on record (OR), by first diagnosis"),
                 (first, "Any antipsychotic (index to landmark) (OR)", "Schizophrenia", "Any antipsychotic since diagnosis (OR), by first diagnosis"),
                 (held, "Death after landmark (HR)", "Schizophrenia", "Subsequent mortality (HR), by diagnosis held at landmark")]
        rows = []
        for panel, outcome, group, label in focus:
            if panel not in panels or (outcome, group) not in panels[panel].index:
                continue
            values = panels[panel].loc[(outcome, group)]
            rows.append(("row", label, _summarise_restrictions(values)))
        guide.append((f"Year {months // 12} at a glance. Adjusted comparisons are schizophrenia versus F29.",
                      block(rows, ["Outcome", "Main", "Ranges entirely below or above Main", "Other restrictions"])))
    return guide


def secondary_sensitivities(res):
    blocks = robustness_blocks(res["14_landmark_status"], ["landmark"])
    m = res["14_landmark_comparisons"].copy()
    m["outcome"] = m.outcome + " (" + m.measure + ")"
    m["result"] = [status or f"{v:.2f} ({lo:.2f}–{hi:.2f})"
                   for status, v, lo, hi in zip(m.status, m.estimate, m.low, m.high)]
    blocks += robustness_blocks(m, ["landmark", "view"])
    return _landmark_guide(blocks) + blocks


def symptom_followup(res):
    table = res["14_symptom_followup"].copy()
    # Saved analyses can label the same follow-up time "1 year" in Main and
    # "1.0 year" in S6. Use one display label before pairing the estimates.
    table["outcome"] = table["outcome"].str.replace(r"(, \d+)\.0+( years?)$", r"\1\2", regex=True)
    return robustness_blocks(table, ["analysis"])


def activity_check(res):
    return simple(res, "00_activity_data_by_month", {"month": "Month", "mean_patients_in_contact_per_day":
                                                     "People in contact per day (mean)", "looks_complete": "Looks complete"})


def missing_check(res):
    t = res["00_missingness"].reset_index()
    t["covariate"] = t["covariate"].map(lambda v: VAR_PLAIN.get(v, v))
    return simple({"x": t}, "x", {"covariate": "Characteristic", "pct_missing_full_cohort": "% missing, study cohort",
                                  "pct_missing_primary_F29": "% missing, F29 primary analysis set"})


def oasis_check(res):
    return simple(res, "00_oasis_check", {"OASIS diagnoses": "People with a diagnosis recorded by OASIS",
                                          "people": "People"})


def entry_check(res):
    return simple(res, "00_service_entry_source", {"service_entry_source": "Decided by (team lookup: service type)"})
