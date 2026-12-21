"""
Secondary outcomes (protocol, "Secondary outcomes" and "Secondary analyses").

    landmark_tables       status, diagnosis held, service use and treatment at Year 1 / Year 4,
                          with negative binomial (service use) and logistic (treatment) models
    representation_table  re-presentation after first discharge
    mortality_analysis    all-cause mortality (exploratory)
    time_to_treatment     cumulative incidence of first documented-dose prescription,
                          discharge and death as competing events
"""
import numpy as np
import pandas as pd

from . import models
from .config import CFG, COVARS, DX_GROUP, DX_GROUP_ORDER, DX_LABEL, RUN, SERVICE_OUTCOMES, TREATMENTS, VAR_LABELS
from .descriptives import _shown_groups, prepare_summaries
from .report import cnt, crosstab_cells, masked_crosstab, masked_label, med_iqr, n_pct, note, protect, small
from .utils import FAR, MONTH_DAYS, as_cat, dmin, yrs

LM_LABELS = {"discharged_by_lm": "Discharged by landmark", "dead_by_lm": "Died by landmark",
             "active_at_lm": "In active SLaM contact at landmark", "active_years": "Years of active SLaM contact",
             "rx_ap_one_only": "Exactly one antipsychotic", **{f"rx_{t}": lab for t, lab in TREATMENTS.items()},
             **{f"{o}_rate": f"{lab} per year active" for o, lab in SERVICE_OUTCOMES.items()},
             **{f"{o}_any": f"{lab}: any" for o, lab in SERVICE_OUTCOMES.items()}}


def _n(n):
    return n if n >= CFG.MIN_CELL else f"<{CFG.MIN_CELL}"


def landmark_overview(L, nm):
    """Status at the landmark by diagnosis group at first presentation (Table 3), the diagnosis
    held by the F29 group still in care (Table 2C), and the cross-tabs of first diagnosis against
    the diagnosis held at the landmark, for those in care (Table S4), and at discharge, for those
    discharged by the landmark (Table S7).

    These share their counts, so they are masked as one set of linked totals (report.protect):
    for each measure the groups add up to All, and yes and no add up to the group; among those in
    care, F29, other non-specific, specific and none recorded add up to the number in care, and
    'non-specific' is F29 plus other non-specific; each cross-tab's rows and columns add up to its
    margins, and the rows of a group's diagnoses add up to that group's counts in Table 3 (with
    any held no diagnosis as an unprinted remainder). Table 2C is the in-care cross-tab's F29 row.
    Groups with fewer than 10 patients get no row in Table 3 and are masked there. A masked count
    shows as '<10' or '(s)'; a count whose denominator is masked is shown without its percentage.

    Returns (overview, diagnoses held by the F29 group, first dx x dx held, first dx x dx at
    discharge)."""
    return _landmark_outputs(L, nm, None)[:4]


def _landmark_outputs(L, nm, summary):
    grp = L["first_dx_group"].astype(object).fillna("(none)")
    groups = list(grp.unique())
    shown = _shown_groups(L["first_dx_group"], DX_GROUP_ORDER)
    flags = {"discharged by landmark": "discharged_by_lm", "died by landmark": "dead_by_lm",
             "in SLaM care at landmark": "active_at_lm"}
    nonspec = L["lm_dx"].isin(CFG.NONSPECIFIC)
    held = {"F29": L["lm_dx"] == CFG.INDEX_DX, "other": nonspec & (L["lm_dx"] != CFG.INDEX_DX),
            "specific": ~nonspec & L["lm_dx"].notna(), "none": L["lm_dx"].isna()}
    first = L["first_dx"].map(DX_LABEL)
    group_of = dict(zip(first, grp))                            # first-dx label -> its group
    care, disc = L["active_at_lm"].to_numpy(bool), L["discharged_by_lm"].to_numpy(bool)
    xc = pd.crosstab(first[care], L.loc[care, "lm_dx"].map(DX_LABEL), margins=True)
    xd = pd.crosstab(first[disc], L.loc[disc, "dx_at_discharge"].map(DX_LABEL), margins=True)
    values, lines = crosstab_cells(xc, "xt care")
    v, ln = crosstab_cells(xd, "xt discharge")
    values.update(v)
    lines += ln
    label_class = {DX_LABEL[c]: "F29" if c == CFG.INDEX_DX else "other" if c in CFG.NONSPECIFIC else "specific"
                   for c in L["lm_dx"].dropna().unique()}
    for g in groups + ["All"]:
        x = grp.index if g == "All" else grp.index[grp == g]
        a = x[L.loc[x, "active_at_lm"].to_numpy(bool)]
        values[("N", g)] = len(x)
        for m, col in flags.items():
            yes = int(L.loc[x, col].sum())
            values[(m, "yes", g)], values[(m, "no", g)] = yes, len(x) - yes
            lines.append(([(m, "yes", g), (m, "no", g)], ("N", g)))
        for h, mask in held.items():
            values[("held", h, g)] = int(mask.loc[a].sum())
        values[("held", "non-specific", g)] = values[("held", "F29", g)] + values[("held", "other", g)]
        values[("held", "any", g)] = values[("held", "non-specific", g)] + values[("held", "specific", g)]
        # protect checks one total at a time, so every sum someone could form from the printed
        # counts is listed, not only the ones the others imply
        in_care = ("in SLaM care at landmark", "yes", g)
        lines += [([("held", h, g) for h in held], in_care),
                  ([("held", "non-specific", g), ("held", "specific", g), ("held", "none", g)], in_care),
                  ([("held", "any", g), ("held", "none", g)], in_care),
                  ([("held", "F29", g), ("held", "other", g)], ("held", "non-specific", g)),
                  ([("held", h, g) for h in ("F29", "other", "specific")], ("held", "any", g)),
                  ([("held", "non-specific", g), ("held", "specific", g)], ("held", "any", g))]
        # the cross-tabs' rows for this group's first diagnoses
        rows_c = ["All"] if g == "All" else [r for r in xc.index if r != "All" and group_of[r] == g]
        for h in ("F29", "other", "specific"):
            lines.append(([("xt care", r, k) for r in rows_c for k in xc.columns if label_class.get(k) == h],
                          ("held", h, g)))
        lines.append(([("xt care", r, "All") for r in rows_c], ("held", "any", g)))
        lines.append(([("xt care", r, "All") for r in rows_c] + [("held", "none", g)], in_care))
        rows_d = ["All"] if g == "All" else [r for r in xd.index if r != "All" and group_of[r] == g]
        values[("disc none", g)] = values[("discharged by landmark", "yes", g)] - sum(values[("xt discharge", r, "All")] for r in rows_d)
        lines.append(([("xt discharge", r, "All") for r in rows_d] + [("disc none", g)], ("discharged by landmark", "yes", g)))
    lines.append(([("N", g) for g in groups], ("N", "All")))
    for cell in [(m, lv) for m in flags for lv in ("yes", "no")] + [("held", h) for h in [*held, "non-specific", "any"]]:
        lines.append(([(*cell, g) for g in groups], (*cell, "All")))
    lines.append(([("disc none", g) for g in groups], ("disc none", "All")))
    overview_cell = lambda c: c[0] in ("N", "held", *flags)
    hidden = {c for c in values if overview_cell(c) and c[-1] not in shown and c[-1] != "All"}
    # Counts no table prints: they are hidden first when another count has to be hidden. Hide
    # the F29 and All columns (and Table 2C, the F29 row of S4) last.
    f29, g29 = DX_LABEL[CFG.INDEX_DX], DX_GROUP[CFG.INDEX_DX]
    unprinted = {c for c in values if (c[0] in flags and c[1] == "no") or c[0] == "disc none" or
                 (c[0] == "held" and c[1] in ("F29", "other", "none", "any"))}
    keep = {c for c in values if (overview_cell(c) and c[-1] in (g29, "All")) or c[:2] == ("xt care", f29)}
    if summary is not None:
        sv, sl, sh, su, render = summary
        values.update(sv)
        lines.extend(sl)
        hidden.update(sh)
        unprinted |= su
        keep |= {c for c in sv if c[1:] == (None, "Overall") or c[2] == g29}
        # Positive observed time is required by S10/S11. Preserve the difference even when
        # it is zero, so both occurrences of an identical denominator share their mask.
        group_for_label = {DX_LABEL[c]: g for c, g in DX_GROUP.items()}
        care_total = ("in SLaM care at landmark", "yes", "All")
        overall_gap = ("no positive time", None, "Overall")
        values[overall_gap] = values[care_total] - sv[("n", None, "Overall")]
        lines.append(([("n", None, "Overall"), overall_gap], care_total))
        unprinted.add(overall_gap)
        denominators = [(None, "Overall", care_total, overall_gap)]
        held_groups = L.loc[care, "lm_dx_group"].astype(object).fillna("(none)").unique()
        for by, levels in (("first_dx_group", groups), ("lm_dx_group", held_groups)):
            gaps = []
            for group in levels:
                if by == "first_dx_group":
                    total = ("in SLaM care at landmark", "yes", group)
                else:
                    total = ("in care by held diagnosis", group)
                    parts = ([("held", "none", "All")] if group == "(none)" else
                             [("xt care", "All", c) for c in xc.columns if group_for_label.get(c) == group])
                    values[total] = sum(values[c] for c in parts)
                    lines.append((parts, total))
                    unprinted.add(total)
                cell = ("n", by, group)
                values.setdefault(cell, 0)  # group with nobody eligible for the rate table
                gap = ("no positive time", by, group)
                values[gap] = values[total] - values[cell]
                lines.append(([cell, gap], total))
                unprinted.add(gap)
                denominators.append((by, group, total, gap))
                gaps.append(gap)
            lines.append((gaps, overall_gap))
        # Table 3 also shows the number in care, including any patients with
        # zero measured exposure. Subtracting medication counts from that larger
        # denominator must protect small combined differences as well.
        for by, group, total, gap in denominators:
            none = (("rx_ap_any", "No"), by, group)
            if none in sv:
                one = (("rx_ap_one_only", "Yes"), by, group)
                multiple = (("rx_ap_2plus", "Yes"), by, group)
                any_ap = (("rx_ap_any", "Yes"), by, group)
                lines.extend([([gap, none, any_ap], total), ([gap, none, one, multiple], total)])
    masked = protect(values, lines, hidden, unprinted, keep)

    def show(cell, denom):
        v = values[cell]
        if cell in masked:
            return masked_label(v)
        return f"{v:,d}" if denom in masked else n_pct(v, values[denom])

    rows = []
    for g in ["All"] + [g for g in DX_GROUP_ORDER if g in shown]:
        row = {"landmark": nm, "group": g, "N": masked_label(values[("N", g)]) if ("N", g) in masked else values[("N", g)]}
        for m in flags:
            row[m] = show((m, "yes", g), ("N", g))
        in_care = ("in SLaM care at landmark", "yes", g)
        row["in care: holding a non-specific dx"] = show(("held", "non-specific", g), in_care)
        row["in care: holding F29"] = show(("held", "F29", g), in_care)
        row["in care: holding a specific dx"] = show(("held", "specific", g), in_care)
        rows.append(row)
    col = "diagnosis held (first dx F29, active at landmark)"
    held_f29 = pd.DataFrame([{"landmark": nm, col: k, "n (%)": show(("xt care", f29, k), ("in SLaM care at landmark", "yes", g29)),
                              "_n": values[("xt care", f29, k)]}
                             for k in xc.columns if f29 in xc.index and k != "All" and values[("xt care", f29, k)] > 0],
                            columns=["landmark", col, "n (%)", "_n"])
    held_f29 = held_f29.sort_values("_n", ascending=False, kind="stable").drop(columns="_n")
    return (pd.DataFrame(rows), held_f29,
            masked_crosstab(xc, masked, "xt care"), masked_crosstab(xd, masked, "xt discharge"),
            render(masked) if summary is not None else [])


def landmark_views(nm):
    return [("first_dx_group", "dx at first presentation"), ("lm_dx_group", f"dx held at {nm}")]


def _protected_antipsychotic_columns(active):
    """Keep small medication counts ambiguous even when diagnosis columns are pooled.

    A positive pooled count below the threshold includes at least one group with
    a positive, below-threshold count in the same category. For each such group,
    protect an occupied first-by-held diagnosis cell in that category. Changing
    one patient's medication category there must change no published medication
    count: mask its two margins and the shared overall, leaving denominators alone.

    Any occupied cell gives that protection, so the opposite margin is chosen to
    hide as little as possible: a margin already protected; else a column that is
    never printed; else the smallest diagnosis group; F29, the group the paper is
    about, only when no other group is occupied.
    """
    bys = ["first_dx_group", "lm_dx_group"]
    diagnoses = active[bys].astype(object).fillna("(none)")
    category = np.select([active["rx_ap_one_only"].eq(1), active["rx_ap_2plus"].eq(1)],
                         ["one", "multiple"], default="none")
    sizes = {by: diagnoses[by].value_counts() for by in bys}
    f29 = DX_GROUP[CFG.INDEX_DX]

    def cost(by, group):
        printed = group in DX_GROUP_ORDER
        return (group == f29, printed, sizes[by].get(group, 0),
                DX_GROUP_ORDER.index(group) if printed else -1)

    protected = set()
    for _, patients in diagnoses.groupby(category):
        pairs = pd.crosstab(patients[bys[0]], patients[bys[1]])
        for by, other, table in ((bys[0], bys[1], pairs), (bys[1], bys[0], pairs.T)):
            totals = table.sum(axis=1)
            for group in totals.index[totals.map(small)]:
                protected.add((by, group))
                occupied = table.loc[group]
                occupied = list(occupied.index[occupied.gt(0)])
                if not any((other, g) in protected for g in occupied):
                    protected.add((other, min(occupied, key=lambda g: cost(other, g))))
    return protected


def landmark_summary(A, nm, service):
    treat = [("rx_ap_one_only", "yes")] + [(f"rx_{t}", "yes") for t in TREATMENTS]
    # one set: the same patients grouped two ways, sharing the Overall column and group sizes
    summary = prepare_summaries(A, [(col, DX_GROUP_ORDER, v, f"{nm}, active at landmark, by {lab}", dec)
                              for col, lab in landmark_views(nm) for v, dec in ((service, 2), (treat, 1))], LM_LABELS)
    values, lines, hidden, unprinted, render = summary
    for key, by, group in list(values):
        if key != "n":
            continue
        # The three mutually exclusive categories (none, one, multiple) also
        # form the complements and subtotals of the three published yes/no rows.
        one, multiple, none = [(k, by, group) for k in
                               (("rx_ap_one_only", "Yes"), ("rx_ap_2plus", "Yes"), ("rx_ap_any", "No"))]
        for cell in (one, multiple, none):
            values.setdefault(cell, 0)  # an unobserved level has no tableone cell
        for parts, subtotal in (([one, multiple], ("rx_ap_any", "Yes")),
                                ([one, none], ("rx_ap_2plus", "No")),
                                ([multiple, none], ("rx_ap_one_only", "No"))):
            total = (subtotal, by, group)
            values.setdefault(total, 0)
            lines.append((parts, total))
            if subtotal[1] == "No":
                unprinted.add(total)
        unprinted.add(none)
        lines.append(([none, one, multiple], (key, by, group)))
    # Apply the additional masks to the shared medication rows used by both
    # exports. This only removes published counts after the linked masking pass.
    protected = _protected_antipsychotic_columns(A)

    def render_landmark(masked):
        tables = render(masked)
        if protected:
            labels = [LM_LABELS[var] + ", n (%)" for var in ("rx_ap_any", "rx_ap_one_only", "rx_ap_2plus")]
            for (by, _), table in zip(landmark_views(nm), tables[1::2]):
                cols = [g for b, g in protected if b == by and g in table.columns]
                table.loc[table["characteristic"].isin(labels), ["Overall", *cols]] = "(s)"
        return tables

    return values, lines, hidden, unprinted, render_landmark


def landmark_models(active, nm, excluded_rates, prefix=""):
    """Adjusted comparisons with F29 among patients active at the landmark (protocol). Rate
    models need time under care for their offset, so they use those with some; the medicine
    models use everyone active."""
    fits = []
    covs = COVARS + ["dxg"]
    for group, view in landmark_views(nm):
        a = active.assign(dxg=as_cat(active[group], "dxg"))
        timed = a[a["active_years"] > 0]
        for outcome, label in SERVICE_OUTCOMES.items():
            if outcome not in excluded_rates:
                fit = models.negbin(timed, outcome, covs, f"{prefix}{nm} | {label} | by {view}", exposure="active_years")
                if fit is not None:
                    # One person may account for many contacts. Report a diagnosis
                    # contrast only if both groups have enough distinct contributors.
                    complete = timed.dropna(subset=[*covs, outcome, "active_years"])
                    contributors = complete.loc[complete[outcome].gt(0), "dxg"].value_counts()
                    contrasts = fit.term.str.extract(r"^" + VAR_LABELS["dxg"] + r": (.+) vs (.+)$")
                    allowed = (contrasts.isna().all(axis=1)
                               | contrasts.isin(contributors[contributors >= CFG.MIN_CELL].index).all(axis=1))
                    fits.append(fit.loc[allowed])

        for outcome, label in TREATMENTS.items():
            fits.append(models.logit(a, f"rx_{outcome}", covs, f"{prefix}{nm} | {label} | by {view}"))
    return [fit for fit in fits if fit is not None]


def landmark_tables(lms):
    out = {k: [] for k in ["06_landmark_overview", "06_landmark_dx_of_F29", "08_service_use",
                           "09_treatment_receipt", "10_secondary_models"]}
    checks = []
    for nm, L in lms.items():
        # discharge, death and care by the landmark (whole landmark-observable cohort), and the
        # diagnosis held by those in care. (An older separate status table repeated the first
        # three columns, masked on its own, so the two could disagree; it was dropped.)
        # everything else: patients in active contact at the landmark
        A = L[L["active_at_lm"]].copy()

        excluded_rates = set()
        for o in ("bed", "picu"):
            affected = A[f"{o}_excess_month"] > 0
            checks.append({"landmark": nm, "measure": o,
                           "patients_with_inconsistent_months": cnt(affected.sum()),
                           "patients_above_365_25_days_per_active_year": cnt(((A[o] > A.active) & (A.active > 0)).sum()),
                           "patients_with_zero_exposure": cnt(A.active.eq(0).sum()),
                           "patients_with_1_to_30_active_days": cnt(A.active.between(1, 30).sum())})
            if affected.any():
                excluded_rates.add(o)
        if excluded_rates:
            note("Rates and adjusted rate ratios withheld for " + ", ".join(SERVICE_OUTCOMES[o] for o in sorted(excluded_rates))
                 + ". Recorded bed days exceed active days in contributing months. See technical/00_landmark_bed_check.csv.",
                 title=f"{nm} bed-day rates")
        # Every outcome uses everyone active at the landmark (protocol). A rate per year under
        # care needs some time under care, so rates (and rate models) leave out the few with none;
        # the counts and 'any' rows keep them.
        A["active_years"] = A["active_years"].fillna(0)
        timed = A["active_years"].where(A["active_years"] > 0)
        service = [("active_years", "median")]
        for o in SERVICE_OUTCOMES:
            if o not in excluded_rates:
                A[f"{o}_rate"] = A[o] / timed
                service.append((f"{o}_rate", "both"))
            A[f"{o}_any"] = A[o] > 0
            service.append((f"{o}_any", "yes"))
        summary = landmark_summary(A, nm, service)
        overview, held_f29, first_vs_held, at_discharge, tabs = _landmark_outputs(L, nm, summary)
        out["06_landmark_overview"].append(overview)
        out["06_landmark_dx_of_F29"].append(held_f29)
        out[f"06_dx_first_vs_{nm}"], out[f"06_dx_at_discharge_{nm}"] = first_vs_held, at_discharge
        out["08_service_use"] += tabs[0::2]
        out["09_treatment_receipt"] += tabs[1::2]
        out["10_secondary_models"].extend(landmark_models(A, nm, excluded_rates))
    out["00_landmark_bed_check"] = pd.DataFrame(checks)
    return {k: (pd.concat([t for t in v if t is not None], ignore_index=True) if isinstance(v, list) else v)
            for k, v in out.items() if not isinstance(v, list) or any(t is not None for t in v)}


def representation_table(pat):
    rows = []
    for g in ["All"] + DX_GROUP_ORDER:
        x = pat if g == "All" else pat[pat["first_dx_group"] == g]
        dsc = x[x["discharge_date"].notna()]
        if dsc.empty:
            continue
        censor = dmin(dsc["death_obs"], RUN.admin_end)
        event = (dsc["represent_date"] > dsc["discharge_date"]) & (dsc["represent_date"] <= censor)
        rep = dsc[event]
        stop = dsc["represent_date"].where(event, censor)
        t = (stop - dsc["discharge_date"]).dt.days / 365.25
        ok = t > 0
        km = models.km_median(t[ok], event[ok].astype(int), g) if ok.sum() else {}
        rows.append({"first_dx_group": g, "N": _n(len(x)),
                     "discharged at least once": n_pct(len(dsc), len(x)),
                     "re-presented after first discharge (% of discharged)": n_pct(len(rep), len(dsc)),
                     "years from discharge to re-presentation among re-presenters, median (IQR)":
                         med_iqr((rep["represent_date"] - rep["discharge_date"]).dt.days / 365.25, 2),
                     "months from discharge to re-presentation among re-presenters, median (IQR)":
                         med_iqr((rep["represent_date"] - rep["discharge_date"]).dt.days / MONTH_DAYS, 1),
                     "KM median years to re-presentation (blank = not reached)": km.get("KM_median_years", np.nan),
                     "subsequent episodes of care among re-presenters, median (IQR)": med_iqr(rep["n_later_spells"], 0),
                     ">=2 subsequent episodes of care (% of discharged)": n_pct((rep["n_later_spells"] >= 2).sum(), len(dsc))})
    return pd.DataFrame(rows)


def mortality_analysis(pat, lms, prefix=""):
    """Crude death rates and adjusted Cox models by diagnosis group: at first presentation
    (followed from index), and as held at each landmark (followed from the landmark)."""
    rows, fits = [], []
    p = pat.assign(start=pat["index_date"], dxg=as_cat(pat["first_dx_group"], "dxg"))
    sets = [(p, "dx at first presentation (from index)", "dx at first presentation")]
    for nm, L in lms.items():
        A = L[L["active_at_lm"]]
        sets.append((A.assign(start=A["lm_date"], dxg=as_cat(A["lm_dx_group"], "dxg")),
                     f"dx held at {nm} (active at landmark; from landmark)", f"dx held at {nm}"))
    for df, grouping, short in sets:
        df = df.assign(time=(dmin(df["death_obs"], RUN.admin_end) - df["start"]).dt.days / 365.25,
                       event=df["death_obs"].notna().astype(int))
        baseline_n = df["dxg"].value_counts()
        baseline_total = len(df)
        df = df[df["time"] > 0]
        for g in DX_GROUP_ORDER:
            x = df[df["dxg"] == g]
            py, deaths = x["time"].sum(), int(x["event"].sum())
            shown = deaths == 0 or deaths >= CFG.MIN_CELL
            patients = "(s)" if small(baseline_n.get(g, 0) - len(x)) else _n(len(x))
            rows.append({"grouping": grouping, "group": g, "N": patients, "person_years": round(py, 1),
                         "deaths": deaths if shown else f"<{CFG.MIN_CELL}",
                         "rate per 1000 PY": round(1000 * deaths / py, 2) if py > 0 and shown else np.nan})
        fit = models.cox(df, COVARS + ["dxg"], f"{prefix}All-cause mortality | {short}")
        if fit is not None:
            n, events = fit.iloc[0][["n", "events"]]
            fit["published_n"] = "(s)" if small(baseline_total - n) or small(len(df) - n) else n
            fit["published_events"] = "(s)" if small(int(df.event.sum()) - events) else events
            fits.append(fit)
    return pd.DataFrame(rows), (pd.concat(fits, ignore_index=True) if fits else pd.DataFrame())


def treatment_count_masks(groups, prev):
    """Each medicine has the same starting population. Assume its group totals are known
    from another medicine or paper table. Hide both halves of a split together, including
    secondary masks required by either column's All row."""
    groups = groups.astype(object).where(groups.notna(), "(none)")
    labels = list(groups.unique())
    totals = groups.value_counts()
    before = prev.groupby(groups).sum().reindex(labels)
    masked = set()
    lines = [(labels, "All")]
    columns = (before, totals - before)
    while True:
        previous = masked.copy()
        for counts in columns:
            values = {**counts.to_dict(), "All": int(counts.sum())}
            masked.update(protect(values, lines, hidden=masked))
        if masked == previous:
            return masked


def _first_dose_followup(pat, meds_pt):
    """For each medicine: everyone (p), those with an earlier or undated first dose (prev), the
    people who can have a first dose after the diagnosis (q), and their status (1 first dose,
    2 discharge, 3 death, 0 the end of the data) and years of follow-up (tm)."""
    if pd.isna(RUN.meds_cutoff):
        return
    end = min(RUN.admin_end, RUN.meds_cutoff)
    p = pat.merge(meds_pt, on="pid", how="left")
    p = p[p["index_date"] < end]
    for t, lab in TREATMENTS.items():
        prev = p[f"{t}_first_unknown"] | (p[f"{t}_date"] < p["index_date"])
        q = p[~prev]
        t_rx, t_disc, t_death = q[f"{t}_date"].fillna(FAR), q["discharge_date"].fillna(FAR), q["death_obs"].fillna(FAR)
        stop = dmin(t_disc, t_death, end)
        ev = t_rx <= stop
        status = np.select([ev, (t_death <= t_disc) & (t_death <= end), t_disc <= end], [1, 3, 2], default=0)
        tm = yrs(t_rx.where(ev, stop), q["index_date"])
        yield t, lab, p, prev, q, status, tm


def time_to_treatment(pat, meds_pt):
    """First documented-dose mention after index. Patients with a mention before index
    (prevalent users) are excluded for that drug."""
    rows = []
    for t, lab, p, prev, q, status, tm in _first_dose_followup(pat, meds_pt):
        masked = treatment_count_masks(p["first_dx_group"], prev)
        for g in ["All"] + DX_GROUP_ORDER:
            k = np.ones(len(q), bool) if g == "All" else (q["first_dx_group"] == g).values
            if k.sum() < CFG.MIN_CELL:
                continue
            ct, _ = models.cif_table(tm[k], status[k], g, causes={1: lab}, times=[1, 4])
            n_prev = int((prev & ((p["first_dx_group"] == g) | (g == "All"))).sum())
            ct["prevalent_users_excluded"] = _n(n_prev) if n_prev else 0
            treated = tm[k][status[k] == 1]
            ct["years to first mention among treated, median (IQR)"] = med_iqr(treated, 2)
            ct["months to first mention among treated, median (IQR)"] = med_iqr(treated * 12, 1)
            ct["days to first mention among treated, median (IQR)"] = med_iqr(treated * 365.25, 0)
            if g in masked and not ct.empty:
                ct["n"] = masked_label(int(k.sum()))
                ct["prevalent_users_excluded"] = masked_label(n_prev)
                ct[["cum_incidence_pct", "CI_low", "CI_high"]] = np.nan
                if int((status[k] == 1).sum()) < CFG.MIN_CELL:
                    for unit in ("years", "months", "days"):
                        ct[f"{unit} to first mention among treated, median (IQR)"] = "-"
            rows.append(ct)
    return pd.concat(rows, ignore_index=True) if rows else pd.DataFrame()


def treatment_cox(pat, meds_pt):
    """Adjusted cause-specific Cox models of the first documented dose of each medicine after the
    diagnosis, by diagnosis group at first diagnosis (F29 the reference), in the people of Table
    S13 (no earlier dose). Discharge, death and the end of the data end follow-up: a cause-specific
    hazard ratio compares the rate of first doses among people still under care, the competing-risks
    method the protocol names for time to first prescription, with its covariates. Complete cases.
    Only model-level counts are published, hidden as '(s)' where they differ by 1-9 from the
    people or first doses they are drawn from."""
    fits = []
    for t, lab, p, prev, q, status, tm in _first_dose_followup(pat, meds_pt):
        df = q.assign(time=np.asarray(tm, float), event=(status == 1).astype(int), dxg=as_cat(q["first_dx_group"], "dxg"))
        df = df[df["time"] > 0]
        fit = models.cox(df, COVARS + ["dxg"], f"First dose | {lab} | by dx at first presentation")
        if fit is None:
            continue
        n, events = fit.iloc[0][["n", "events"]]
        fit["published_n"] = "(s)" if small(len(q) - n) else n
        fit["published_events"] = "(s)" if small(int((status == 1).sum()) - events) else events
        fits.append(fit)
    return pd.concat(fits, ignore_index=True) if fits else pd.DataFrame()
