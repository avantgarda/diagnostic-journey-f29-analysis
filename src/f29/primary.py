"""
Primary outcome: time from first F29 to first subsequent specific diagnosis.

    primary_analysis   Cox model (adjusted, age-stratified, unadjusted), Aalen-Johansen
                       cumulative incidence, summary counts            (protocol: primary)
    destination_table  destination diagnoses and time to first discharge (secondary)
    subgroup_analyses  by sex, ethnicity, age group, substance use; 6-month landmark
    sensitivity_sets   patient sets for sensitivity analyses S1-S8
"""
import numpy as np
import pandas as pd

from . import models
from .config import CFG, COVARS, DEST_GROUP, DX_GROUP_ORDER, ETHNICITY_ORDER, RUN
from .derive import window_sums
from .descriptives import EVERYONE_LEVELS
from .report import log, masked_label, med_iqr, n_pct, note, protect, protect_chains, small, suppress_set
from .utils import as_cat, dmin, ym_of, yrs


RISK_NAMES = {1: "specific diagnosis", 2: "discharge", 3: "death"}


def spread(x, name):
    """Median, quartiles, mean and SD of a follow-up time (years), as summary columns. Quartiles
    and means of hundreds of people disclose no one; with fewer than MIN_CELL values they are
    left blank."""
    x = pd.Series(dtype=float) if x is None else pd.to_numeric(pd.Series(x), errors="coerce").dropna()
    if len(x) < CFG.MIN_CELL:
        return {f"{s}_{name}": np.nan for s in ("median", "q1", "q3", "mean", "sd")}
    q1, med, q3 = x.quantile([.25, .5, .75]).values
    return {f"median_{name}": med, f"q1_{name}": q1, f"q3_{name}": q3, f"mean_{name}": x.mean(),
            f"sd_{name}": x.std()}


def primary_analysis(d, label="Primary", verbose=True):
    res = {}
    adj = models.cox(d, COVARS, f"{label}: adjusted")
    if adj is not None:
        res["cox"] = adj
    # age is the covariate that violates proportional hazards -> stratify on age group
    strat = models.cox(d, [c for c in COVARS if c != "age10"], f"{label}: adjusted, stratified by age group",
                       strata="age_group")
    if strat is not None:
        res["cox_age_stratified"] = strat
    uni = [models.cox(d, [c], f"{label}: unadjusted") for c in COVARS]
    if any(u is not None for u in uni):
        res["cox_unadjusted"] = pd.concat([u for u in uni if u is not None], ignore_index=True)
    res["cif"], res["_curves"] = models.cif_table(d["time"], d["status"], label)
    res["_km"] = models.km_curve(d["time"], d["event"], f"{label}: Kaplan-Meier")
    # Kaplan-Meier for each outcome with the other two censored (status code -> curve), and for
    # any outcome ("any": the probability of none yet). 1 minus each is the Kaplan-Meier panel of
    # Figure S4, set beside the Aalen-Johansen curves; "any" checks that those and the people
    # with no outcome yet add up to 1 (Table S21).
    res["_km_outcomes"] = {k: models.km_curve(d["time"], (d["status"] == k).astype(int),
                                              f"{label}: Kaplan-Meier, {name}")
                           for k, name in RISK_NAMES.items()}
    res["_km_outcomes"]["any"] = models.km_curve(d["time"], (d["status"] > 0).astype(int),
                                                 f"{label}: Kaplan-Meier, any outcome")

    potential = yrs(RUN.admin_end, d["index_date"]) if RUN.admin_end is not None and "index_date" in d else None
    s = {"analysis": label, "n": len(d), "person_years": d["time"].sum(),
         "transition_n": int((d["status"] == 1).sum()), "discharge_n": int((d["status"] == 2).sum()),
         "death_n": int((d["status"] == 3).sum()), "admin_censored_n": int((d["status"] == 0).sum()),
         **spread(d["time"], "followup_years"), **spread(potential, "potential_followup_years")}
    s["transition_rate_per_100py"] = (100 * s["transition_n"] / s["person_years"]
                                      if s["transition_n"] >= CFG.MIN_CELL else np.nan)
    s = suppress_set(s, ["transition_n", "discharge_n", "death_n", "admin_censored_n"])
    km = models.km_median(d["time"], d["event"], label)
    s["KM_median_years_to_transition (discharge/death censored; blank = not reached)"] = km.get("KM_median_years", np.nan)
    s["KM_median_CI_low"], s["KM_median_CI_high"] = km.get("CI_low", np.nan), km.get("CI_high", np.nan)
    res["summary"] = pd.DataFrame([s])
    if verbose and adj is not None:
        log(adj[["term", "estimate", "CI_low", "CI_high", "p", "PH_test_p"]].round(3).to_string(index=False))
    return res


def window_last():
    """The last diagnosis date with a full EQUAL_WINDOW_YEARS of possible follow-up before the
    data end, in the follow-up time's own units (days / 365.25; see utils.yrs)."""
    return RUN.admin_end - pd.Timedelta(days=int(np.ceil(CFG.EQUAL_WINDOW_YEARS * 365.25)))


def equal_window_cox(d):
    """Exploratory check of the calendar-period HRs in Figure 5 (Table S20; not in the protocol).

    The latest period has had less time to be followed. A Cox HR compares people at the same
    time since diagnosis, so shorter follow-up alone does not lower it, but diagnoses recorded
    late, or censoring that differs by period, could. Here only people diagnosed at least
    EQUAL_WINDOW_YEARS before the data end are kept, and each is followed for at most that long,
    so every period has the same window. The model and covariates are the primary adjusted
    model's. Returns its table, or None with a note if the set is too small or removes 1-9."""
    w = CFG.EQUAL_WINDOW_YEARS
    x = d[d["index_date"] <= window_last()].copy()
    if len(x) < 5 * CFG.MIN_CELL or 0 < len(d) - len(x) < CFG.MIN_CELL:
        note(f"The equal {w}-year window leaves too few patients or removes fewer than {CFG.MIN_CELL}.",
             title="Equal-window check omitted")
        return None
    later = x["time"] > w
    x.loc[later, "status"] = 0
    x["event"] = (x["status"] == 1).astype(int)
    x["time"] = x["time"].clip(upper=w)
    return models.cox(x, COVARS, f"Equal {w}-year window: adjusted")


RISK_ROWS = {"specific": 1, "discharged": 2, "died": 3}
LANDMARK_YEARS = tuple(m / 12 for m in CFG.LANDMARKS_MONTHS.values())     # (1.0, 4.0)


def risk_times(time):
    """Every time at which Figures 3-4 or Table 2A can show counts, whatever the display
    horizon: quarters of the first year, whole years up to the last time with at least
    MIN_CELL people at risk, and the cumulative-incidence times."""
    t = np.sort(np.asarray(time, float))
    stop = float(t[-CFG.MIN_CELL]) if len(t) > CFG.MIN_CELL else 0.0
    return sorted(set(range(int(stop) + 1)) | {.25, .5, .75, 1} | set(CFG.CIF_TIMES_YEARS))


def still_followed(time, t):
    """Who counts as still followed at time t: time >= t, except at the six-month landmark (half a
    year is within a day of EARLY_ADMISSION_LANDMARK_DAYS), where it is Table S6's 'followed beyond
    day 183'. The two then count the same people; one day apart, they differed by the handful
    followed for exactly 183 days, a count of 1-9 that hid the number at risk at 6 months."""
    lm = CFG.EARLY_ADMISSION_LANDMARK_DAYS / 365.25
    return time > lm if abs(t - lm) < 1 / 365.25 else time >= t


def risk_table(d, summary):
    """The numbers under Figure 3 (and the at-risk rows of Figure 4, Figure S3 and Table 2A): at
    each time, people still followed with no outcome yet (time >= t; at 6 months, beyond day 183:
    see still_followed), and how many have had each outcome so far, at whole years. Returns a
    frame indexed by time, masked as one set.

    Every count is a cell, and these lines tie them together:
      - at each time, at risk + specific + discharged + died + follow-up ended = the cohort;
      - between any two times (not only neighbouring ones, since a redraw may show a different
        set of times) each outcome's total grows by an unprinted increment, and the people at
        risk fall by the four increments together;
      - the end of follow-up: Table 2D's totals (fixed as that table shows them) and the people
        at risk at each time;
      - the six-month subgroup of Table S6 (time > EARLY_ADMISSION_LANDMARK_DAYS), shown there,
        against the people at risk at each time.
    'Follow-up ended' (censored at the data end), the increments and the gaps to the six-month
    group are never printed: a reader knows them only where the lines give them, so the masking is
    report.protect_chains. Zeros count as known, as everywhere. If a count of 1-9 cannot be
    protected (in data where it follows from Table 2D, Table S6 and zeros alone), the outcome rows
    are hidden after time 0, with a note; if even that is not enough, so is the at-risk row."""
    time, status = d["time"].to_numpy(float), d["status"].to_numpy(int)
    times = risk_times(time)
    kinds = [1, 2, 3, 0]
    ends = {1: "transition_n", 2: "discharge_n", 3: "death_n", 0: "admin_censored_n"}
    v = {"N": len(time), "six": int((time > CFG.EARLY_ADMISSION_LANDMARK_DAYS / 365.25).sum())}
    for t in times:
        still = still_followed(time, t)
        v["R", t] = int(still.sum())
        for k in kinds:
            v[k, t] = int((~still & (status == k)).sum())
    for k in kinds:
        v[k, "end"] = int((status == k).sum())
    lines = [([("R", t)] + [(k, t) for k in kinds], "N") for t in times]
    lines.append(([(k, "end") for k in kinds], "N"))
    points = times + ["end"]
    for i, a in enumerate(points):
        for b in points[i + 1:]:
            for k in kinds:
                v["inc", k, a, b] = v[k, b] - v[k, a]
                lines.append(([(k, a), ("inc", k, a, b)], (k, b)))
            parts = [("inc", k, a, b) for k in kinds]
            lines.append(((parts if b == "end" else [("R", b)] + parts), ("R", a)))
    six = CFG.EARLY_ADMISSION_LANDMARK_DAYS / 365.25
    for t in times:
        v["gap", t] = abs(v["R", t] - v["six"])
        lines.append((["six", ("gap", t)], ("R", t)) if t <= six else ([("R", t), ("gap", t)], "six"))
    shown = [k for k in kinds if not isinstance(summary[ends[k]], str)]
    hide = [(k, "end") for k in kinds if k not in shown]
    # Outcome counts are printed at whole years only (the figure's ticks once its axis passes 2
    # years); the at-risk row also at the quarters and the cumulative-incidence times (Table 2A).
    # Follow-up ended at the data end is printed at the landmarks only (Table 2E: why follow-up
    # ended without a specific diagnosis by 1 and 4 years).
    outcomes = [(k, t) for k in RISK_ROWS.values() for t in times if t > 0 and t == int(t)]
    outcomes += [(0, t) for t in times if t in LANDMARK_YEARS]
    at_risk = [("R", t) for t in times if t > 0]
    for extra in ([], outcomes, outcomes + at_risk):
        # The at-risk row is also Table 2A's and Figure 4's: hide its counts only when nothing else will do.
        masked, exposed = protect_chains(v, lines, printed=at_risk + outcomes + hide, hidden=hide + extra,
                                         fixed=["N", "six", ("R", 0)] + [(k, "end") for k in shown], last=at_risk)
        if not exposed:
            break
        note("A count of 1-9 would follow from Table 2D and Table S6, so "
             + ("the outcome rows are hidden after time 0." if not extra else
                "the at-risk row is hidden too." if extra == outcomes else
                "it cannot be protected in this table alone. Check Table 2D and Table S6 before release."),
             title="Figure 3's table of numbers")
    cell = lambda c: "0" if v[c] == 0 else (f"<{CFG.MIN_CELL}" if small(v[c]) else "(s)") if c in masked else f"{v[c]:,d}"  # noqa: E731
    # Figure S3's 'censored so far' (discharged, died or followed to the data end, without a
    # specific diagnosis) is the cohort less the people at risk and the specific diagnoses: shown
    # only where both of those are, so it reveals nothing they don't.
    censored = lambda t: ("-" if t != int(t) else "(s)" if {("R", t), (1, t)} & masked  # noqa: E731
                          else f"{v['N'] - v['R', t] - v[1, t]:,d}")
    rows = {t: {"at_risk": cell(("R", t)), **{name: cell((k, t)) if t == int(t) else "-" for name, k in RISK_ROWS.items()},
                "censored": censored(t), "data_ended": cell((0, t)) if t in LANDMARK_YEARS else "-"}
            for t in times}
    return pd.DataFrame.from_dict(rows, orient="index").rename_axis("years")


def _dest_row(name, x, denom, n_trans=None):
    return {"destination": name, "n (% of F29 cohort)": n_pct(len(x), denom),
            "% of transitions": (f"{100 * len(x) / max(n_trans, 1):.1f}"
                                 if n_trans is not None and len(x) >= CFG.MIN_CELL else "-"),
            "years to transition, median (IQR)": med_iqr(x["time"], 2),
            "months to transition, median (IQR)": med_iqr(x["time"] * 12, 1),
            "days to transition, median (IQR)": med_iqr(x["time"] * 365.25, 0)}


def destination_counts(d):
    """Published destination counts, protected against the published transition total."""
    counts = d.loc[d["event"] == 1, "dest"].value_counts()
    values = {g: int(counts.get(g, 0)) for g in dict.fromkeys(DEST_GROUP.values())}
    masked = suppress_set(values.copy(), list(values))
    return {g: masked_label(n) if isinstance(masked[g], str) else n for g, n in values.items()}


def destination_table(d, pat, counts, everyone=None):
    """Destination diagnoses among transitions, and Kaplan-Meier time to first discharge."""
    ev = d[d["event"] == 1]
    dests = list(dict.fromkeys(DEST_GROUP.values()))
    published = destination_counts(d)
    rows = [_dest_row("Any specific diagnosis", ev, len(d), len(ev))]
    rows += [_dest_row(g, ev[ev["dest"] == g], len(d), len(ev)) for g in dests]
    # cumulative incidence of each destination (other destinations, discharge and death compete)
    code = d["dest"].map({g: i + 1 for i, g in enumerate(dests)})
    status = np.where(d["status"] == 1, code.fillna(len(dests) + 1), np.where(d["status"] > 1, len(dests) + 2, 0))
    causes = {0: ("Any specific diagnosis", d["status"])}
    causes.update({i + 1: (g, status) for i, g in enumerate(dests)})
    for r in rows:
        k = next(k for k, (g, _) in causes.items() if g == r["destination"])
        st = causes[k][1]
        ct, _ = models.cif_table(d["time"], st, "", causes={max(k, 1): r["destination"]}, times=[1, 4])
        count = published.get(r["destination"], len(ev))
        hidden = isinstance(count, str)
        if hidden:
            r["n (% of F29 cohort)"] = count
            r["% of transitions"] = "-"
            r["days to transition, median (IQR)"] = r["years to transition, median (IQR)"] = "-"
            r["months to transition, median (IQR)"] = "-"
        for t in (1, 4):
            c = ct[ct["years"] == t]
            r[f"cumulative incidence by {t} year{'s' if t > 1 else ''}, % (95% CI)"] = (
                "-" if hidden or count == 0 or c.empty else
                f"{c['cum_incidence_pct'].iloc[0]:.1f} ({c['CI_low'].iloc[0]:.1f}-{c['CI_high'].iloc[0]:.1f})")
    for var, levels in [("sex", ["Female", "Male"]), ("ethnicity", ETHNICITY_ORDER)]:
        for lv in levels:
            row = _dest_row(f"Any specific - {var}: {lv}", ev[ev[var] == lv], int((d[var] == lv).sum()))
            row["n (% of F29 cohort)"] = subgroup_transitions(counts, var, lv)
            rows.append(row)

    # time to first discharge, censored at death and administrative end
    p = pat[pat["index_date"] < RUN.admin_end].copy()
    stop = dmin(p["discharge_date"], p["death_obs"], RUN.admin_end)
    p["t_disc"] = yrs(stop, p["index_date"])
    p["e_disc"] = (p["discharge_date"].notna() & (p["discharge_date"] <= stop)).astype(int)
    sets = {"All patients": p, **{f"First dx: {g}": p[p["first_dx_group"] == g] for g in DX_GROUP_ORDER}}
    # F29 by sex and ethnicity: the primary analysis set, as in every other F29 table by sex or
    # ethnicity (until 25 Nov 2026 all first-F29 patients, so the two could be subtracted). Under
    # the one-month rule (CFG.MIN_CARE_DAYS) the primary set has no discharges in its first month,
    # so these rows use everyone first given F29, whose counts are linked with Table 1 the same way.
    nested = everyone is not None and len(everyone) != len(d)
    f = p[p["pid"].isin((everyone if nested else d)["pid"])]
    levels = {var: [f"F29 - {var}: {lv}" for lv in lvs] for var, lvs in EVERYONE_LEVELS.items()}
    for var, labs in levels.items():
        sets.update({lab: f[f[var] == lab.split(": ", 1)[1]] for lab in labs})
    km = pd.DataFrame([models.km_median(x["t_disc"], x["e_disc"], lab) for lab, x in sets.items()])
    km = km.astype({"n": object, "events": object})
    # The diagnosis groups partition the discharge cohort. The primary-set rows below
    # take their counts from the same suppression pass as Table 1 and the subgroup tables.
    groups = [f"First dx: {g}" for g in DX_GROUP_ORDER]
    for col, count in (("n", len), ("events", lambda x: int(x["e_disc"].sum()))):
        values = {lab: count(sets[lab]) for lab in ["All patients", *groups]}
        values["other groups"] = values["All patients"] - sum(values[g] for g in groups)
        masked = protect(values, [(groups + ["other groups"], "All patients")])
        for lab in masked:
            km.loc[km["group"] == lab, col] = masked_label(values[lab])
    for var, labs in levels.items():
        for lab in labs:
            lv = lab.split(": ", 1)[1]
            for col, measure in ((("n", "everyone"), ("events", "everyone discharges")) if nested else
                                 (("n", "patients"), ("events", "discharges"))):
                km.loc[km["group"] == lab, col] = counts.get((measure, var, lv), 0)
    # Log-rank tests over the same people as the rows: the seven groups (people outside them, in
    # 'All people' only, left out), and the F29 rows by sex and by ethnicity (not recorded left out).
    tests = [models.logrank(p["t_disc"], p["first_dx_group"].where(p["first_dx_group"].isin(DX_GROUP_ORDER)),
                            p["e_disc"], "First diagnosis group")]
    tests += [models.logrank(f["t_disc"], f[var].where(f[var].isin(lvs)), f["e_disc"], f"F29, by {var}")
              for var, lvs in EVERYONE_LEVELS.items()]
    return pd.DataFrame(rows), km, pd.DataFrame(tests)


def subgroup_transitions(counts, var, lv):
    n = counts.get(("patients", var, lv), 0)
    events = counts.get(("transitions", var, lv), 0)
    if isinstance(events, str) or isinstance(n, str):
        return str(events)
    return n_pct(events, n)


def pre_landmark_bed_use(x, mon, days):
    """Use only calendar months wholly inside [index date, landmark date)."""
    bounds = x[["pid"]].assign(start_ym=x["index_ym"] + x["index_date"].dt.day.ne(1).astype(int),
                               end_ym=ym_of(x["index_date"] + pd.Timedelta(days=days)).astype(int))
    return x["pid"].map(window_sums(mon, bounds, ["bed"])["bed"]).gt(0)


def subgroup_analyses(d, mon, counts):
    rows, fits = [], []
    for var, levels in [("sex", ["Female", "Male"]), ("ethnicity", ETHNICITY_ORDER),
                        ("age_group", CFG.AGE_LABELS), ("sud", ["No", "Yes"])]:
        covs = [c for c in COVARS if c != var and not (var == "age_group" and c == "age10")]
        for lv in levels:
            x = d[d[var] == lv]
            if len(x) < CFG.MIN_CELL:
                continue
            ct, _ = models.cif_table(x["time"], x["status"], f"{var}: {lv}",
                                     causes={1: "Transition to specific diagnosis"}, times=[1, 4])
            r = {"subgroup": var, "level": lv, "n": counts["patients", var, lv],
                 "transitions": subgroup_transitions(counts, var, lv),
                 "years to transition among transitioners, median (IQR)": med_iqr(x.loc[x["event"] == 1, "time"], 2)}
            hide_curve = isinstance(r["n"], str) or isinstance(counts["transitions", var, lv], str)
            for _, c in ct.iterrows():
                r[f"CIF {c['years']:g}y % (95% CI)"] = (
                    "(s)" if hide_curve else f"{c['cum_incidence_pct']:.1f} ({c['CI_low']:.1f}-{c['CI_high']:.1f})")
            rows.append(r)
            fits.append(models.cox(x, covs, f"Within {var}={lv}: adjusted"))
        if var in ("sud", "age_group"):        # adjusted association of the subgroup variable itself
            fits.append(models.cox(d, covs + [var], f"Primary cohort + {var}"))

    # six-month landmark: inpatient admission within 6 months of first presentation,
    # among patients still followed and without transition at 6 months
    lm = CFG.EARLY_ADMISSION_LANDMARK_DAYS
    x = d[d["time"] > lm / 365.25].copy()
    x["early_admission"] = as_cat(np.where(pre_landmark_bed_use(x, mon, lm), "Yes", "No"), "early_admission")
    x["time"] = x["time"] - lm / 365.25
    fits.append(models.cox(x, COVARS + ["early_admission"], "Six-month landmark: inpatient bed use in complete months"))
    for lv in ["No", "Yes"]:
        y = x[x["early_admission"] == lv]
        rows.append({"subgroup": "6-month landmark: bed use in complete pre-landmark months", "level": lv,
                     "n": len(y) if len(y) >= CFG.MIN_CELL else f"<{CFG.MIN_CELL}",
                     "transitions": n_pct(y["event"].sum(), len(y)),
                     "years to transition among transitioners, median (IQR)": med_iqr(y.loc[y["event"] == 1, "time"], 2)})
    fits = [f for f in fits if f is not None]
    return pd.DataFrame(rows), (pd.concat(fits, ignore_index=True) if fits else pd.DataFrame())


def contact_intensity_set(mon, windows):
    """Patient IDs meeting the contact rule in every active year through the inclusive end month."""
    m = mon[["pid", "ym", "active", "cmht", "ed", "htt_contacts", "bed"]].merge(windows[["pid", "index_ym", "end_ym"]], on="pid")
    m = m[(m["ym"] >= m["index_ym"]) & (m["ym"] <= m["end_ym"]) & (m["active"] > 0)]
    m["contacts"] = m["cmht"].astype(int) + m["ed"] + m["htt_contacts"] + (m["bed"] if CFG.COUNT_BED_DAYS_AS_CONTACTS else 0)
    g = m.assign(fy=(m["ym"] - m["index_ym"]) // 12).groupby(["pid", "fy"]).agg(c=("contacts", "sum"), months=("ym", "size"))
    ok = (g["c"] >= CFG.MIN_CONTACTS_PER_YEAR * g["months"] / 12).groupby("pid").all()
    return set(ok.index[ok])


def sensitivity_sets(pat, d, mon, lms, everyone=None):
    """Patient-id sets for the protocol's sensitivity analyses (1)-(7), plus S8. S1-S7 are subsets
    of the primary set. S8 is everyone first given F29 when the one-month rule (CFG.MIN_CARE_DAYS)
    made the primary set smaller, and otherwise the primary set without immediate discharges."""
    S = {}
    act = window_sums(mon, d[["pid"]].assign(start_ym=d["index_ym"], end_ym=10 ** 9), ["active", "adm"])
    S["S1 >=12 months active SLaM contact after index"] = set(act.index[act["active"] >= 365])
    L = lms["Y4"]
    S["S2 in active SLaM contact at Year 4"] = set(L.loc[L["active_at_lm"], "pid"])
    # >=12 clinical contacts in each year of active follow-up (pro-rated for part years)
    S[f"S3 >={CFG.MIN_CONTACTS_PER_YEAR} clinical contacts in each year of active follow-up"] = contact_intensity_set(mon, d)
    S[f"S4 >={CFG.MIN_ADMISSIONS} inpatient admissions"] = set(act.index[act["adm"] >= CFG.MIN_ADMISSIONS])
    if CFG.OASIS_RULE == "only":           # under "any" the main cohort already meets S5
        S["S5 excluding first diagnosis recorded in OASIS"] = set(pat.loc[~pat["index_in_oasis"], "pid"])
    S["S6 positive psychotic symptom at/before index"] = set(pat.loc[pat["sym_by_index"] == True, "pid"])  # noqa: E712
    S["S7 never discharged from SLaM during follow-up"] = set(pat.loc[pat["discharge_date"].isna(), "pid"])
    primary_ids = set(d["pid"])
    S = {lab: ids & primary_ids for lab, ids in S.items()}
    if everyone is not None and len(everyone) != len(d):
        S[f"S8 everyone first given F29, including care that ended within {CFG.MIN_CARE_DAYS} days"] = set(everyone["pid"])
    else:
        S["S8 excluding immediate discharges (no follow-up after index)"] = primary_ids & set(
            pat.loc[~pat["immediate_discharge"], "pid"])
    return S


def sensitivity_counts(d, pat, lms, subsets, summary, everyone=None):
    """Coordinate S15 and Figure S2 with nested patient, transition and non-transition sets.
    subsets: as sensitivity_sets gives them (S8 may hold more people than the primary set)."""
    cohort = set(d["pid"])
    followed = d if everyone is None else everyone           # everyone holds the primary set
    transitioned = set(followed.loc[followed.event.eq(1), "pid"])
    groups = {lab: subsets[lab] & set(followed["pid"]) for lab in summary["analysis"] if lab != "Primary"}
    groups["Primary"] = cohort
    first = pat[pat.first_dx.eq(CFG.INDEX_DX)]
    y4 = lms["Y4"]
    # Other paper outputs identify these supersets (Tables 1, 2C, 3 and S4).
    external = [set(first.pid), set(first.loc[first.sym_by_index, "pid"]),
                set(y4.loc[y4.active_at_lm & y4.first_dx.eq(CFG.INDEX_DX), "pid"])]
    event_groups = [group & transitioned for group in groups.values()]
    non_event_groups = [group - transitioned for group in groups.values()]

    def small_nested_difference(group, references):
        return any(small(abs(len(group) - len(other))) and (group <= other or other <= group)
                   for other in references)

    published = {}
    for r in summary.itertuples():
        group = groups[r.analysis]
        n, ev = r.n, r.transition_n
        if r.analysis != "Primary":
            if (small_nested_difference(group & transitioned, event_groups)
                    or small_nested_difference(group - transitioned, non_event_groups)):
                ev = "(s)"
            if small_nested_difference(group, [*groups.values(), *external]):
                n = "(s)"
        published[r.analysis] = (n, ev)
    return published
