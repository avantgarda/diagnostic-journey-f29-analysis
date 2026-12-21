"""
Descriptive tables, all built with the tableone package (Pollard et al., JAMIA Open 2018):
Table 1, and the summary tables of status, service use and treatment by diagnosis group.
Also the temporal trends in first diagnoses and in the diagnoses held by patients in care.
"""
import numpy as np
import pandas as pd

from .config import CFG, DX_LABEL, ETHNICITY_ORDER, RUN
from .derive import dx_at
from .report import (crosstab_cells, derivable, masked_crosstab, masked_label, note, noting_warnings, protect, small,
                     suppress_crosstab, suppress_strings)

T1_LABELS = {
    "age": "Age at first SLaM presentation", "age_group": "Age group", "sex": "Sex", "ethnicity": "Ethnicity",
    "service_entry": "Service entry", "period": "Calendar period of first diagnosis",
    "sud": "Comorbid substance-use disorder at/before index", "imd_decile": "IMD decile (1 = most deprived)",
    "sym_by_index": "Positive psychotic symptom documented at/before index",
    "sym_ever": "Positive psychotic symptom documented ever",
    "active_at_index": "In active SLaM contact in index month",
    "fu_potential": "Potential follow-up to administrative end, years",
    "imd_missing": "IMD not recorded",
    "fu_observed": "Follow-up to the first outcome or the end of the data, years",
}

# Tables 1 and S1 print only these levels of a two-level item, as most Table 1s do: 'Female' and
# 'not recorded' (no 'Male' row), and 'Yes' (no 'No' row). The level left out is the rest of the
# column, so hiding it costs the reader nothing: a 'not recorded' count of 1-9 then takes that
# unprinted level with it, instead of a printed count such as 'Female'.
T1_ONLY_LEVELS = {"sex": ["Female", "Missing"], "sud": ["Yes", "Missing"]}
# The few people with no recorded age share the oldest band's row ('>=45 or not recorded'). A
# separate 'not recorded' row of 1-9 would hide the oldest band in every column.
T1_FOLD_MISSING = {"age_group": CFG.AGE_LABELS[-1]}
# Table S1 and Table 1 columns hidden only when no other column will do (report.protect's keep)
T1_KEEP = {("first_group3", "F29"), ("first_class", "Non-specific"),
           *(("first_label", DX_LABEL[c]) for c in ("F29", "F20", "F25", "Manic_bipolar"))}


def summary_table(df, by, groups, variables, labels, title, missing=False, decimals=1):
    """One summary table by group, built with tableone. `variables` is a list of (column, kind):
        'cat'    every level, n (%)              'yes'    share True/'Yes' only, n (%)
        'mean'   mean (SD)                       'median' median [Q1,Q3]
        'both'   mean (SD) and median [Q1,Q3]
    Groups with fewer than 10 patients get no column, and counts are masked so that none of
    1-9 is shown or can be worked out from the totals (see summary_tables)."""
    return summary_tables(df, [(by, groups, variables, title, decimals)], labels, missing)[0]


def summary_tables(df, specs, labels, missing=False):
    """Summary tables of the same patients, one per spec (by, groups, variables, title, decimals),
    masked as one set (see prepare_summaries). They share the Overall column; tables grouped by the
    same column share their group sizes; and where one grouping nests in another (each first
    diagnosis lies within one diagnosis group) the coarser counts are sums of the finer ones, so a
    group too small for a column of its own can't be worked out from its parent group either."""
    values, lines, hidden, unprinted, render = prepare_summaries(df, specs, labels, missing)
    return render(protect(values, lines, hidden, unprinted))


def prepare_summaries(df, specs, labels, missing=False, only=None, fold=None):
    """Collect counts before masking so other tables can join the same suppression pass.
    only: {variable: the levels printed} (the others are left out of the table); fold: {variable:
    the level that the missing values join} (Table 1's T1_ONLY_LEVELS and T1_FOLD_MISSING)."""
    only, fold = only or {}, fold or {}
    built = [_tableone(df, by, variables, labels, title, missing, decimals)
             for by, groups, variables, title, decimals in specs]
    shown = {}
    for (by, groups, *_), (t, _p, _r) in zip(specs, built):
        shown.setdefault(by, _shown_groups(df[by], [g for g in groups if g in t.columns]))
    values, lines, hidden, unprinted, folded = _summary_cells(df, specs, built, shown, missing, only, fold)

    def render(masked):
        out = []
        for (by, _g, variables, title, decimals), (t, _p, rename) in zip(specs, built):
            t = t[(["Missing"] if missing else []) + ["Overall"] + shown[by]]
            t = t.reset_index().rename(columns={"level_0": "characteristic", "level_1": "level"})
            t["level"] = t["level"].replace({"None": "Missing"})
            t = _write_masks(t, df, by, shown[by], variables, rename, masked, values)
            t = _printed_rows(t, by, shown[by], rename, only, folded, masked, values, decimals)
            t.insert(0, "table", title)
            out.append(suppress_strings(t))
        return out

    return values, lines, hidden, unprinted, render


def _tableone(df, by, variables, labels, title, missing, decimals):
    """The tableone summary of `variables` by `by`; returns (table, the columns as given to
    tableone, the row labels)."""
    from tableone import TableOne
    p = pd.DataFrame({by: df[by].astype(object)})          # tableone needs a plain grouping column
    columns, categorical, nonnormal, order, limit, rename = [], [], [], {}, {}, {}
    for col, kind in variables:
        rename[col] = labels.get(col, col)
        if kind in ("cat", "yes"):
            categorical.append(col)
            if kind == "yes":
                p[col] = np.where(df[col].fillna(False).astype(bool), "Yes", "No")
                # only levels that occur: tableone warns about (and ignores) absent ones
                order[col], limit[col] = [v for v in ("Yes", "No") if (p[col] == v).any()], 1
            else:
                p[col] = df[col]
                if isinstance(df[col].dtype, pd.CategoricalDtype):
                    # configured order, levels that occur only (as above); none for an all-missing column
                    present = [v for v in df[col].cat.categories if (df[col] == v).any()]
                    if present:
                        order[col] = present
        else:
            if kind in ("mean", "both"):
                p[col] = df[col]
                columns.append(col)
            if kind in ("median", "both"):
                p[col + " "] = df[col]                       # same label, shown as median
                rename[col + " "] = rename[col]
                nonnormal.append(col + " ")
                columns.append(col + " ")
            continue
        columns.append(col)
    t = noting_warnings(f"Summary table: {title}", lambda: TableOne(
        p, columns=columns, categorical=categorical, nonnormal=nonnormal, groupby=by, overall=True,
        missing=missing, include_null=missing, order=order, limit=limit, rename=rename, decimals=decimals).tableone)
    t.columns = [c[-1] if isinstance(c, tuple) else c for c in t.columns]
    return t, p, rename


def _shown_groups(by_values, candidates):
    """The groups that get a column: those with at least 10 patients. The Overall column also
    counts the patients in groups left out, so if those add up to 1-9 they could be worked out
    by subtraction: then the smallest remaining group is left out too, until they don't."""
    size = by_values.astype(object).fillna("(none)").value_counts()
    shown = [g for g in candidates if size.get(g, 0) >= CFG.MIN_CELL]
    while shown and small(int(size.sum() - size[shown].sum())):
        shown.remove(min(shown, key=lambda g: size[g]))
    return shown


def _summary_cells(df, specs, built, shown, missing=False, only=None, fold=None):
    """Mask the summary tables' counts as one set of linked totals (report.protect).

    Cells are (key, grouping, group), key being 'n' or (variable, level); the Overall column is
    grouping None. For each categorical variable the counts of every level (including levels not
    printed: the 'No' of a Yes/No item, and missing values unless `missing`) add up to the group's
    n; across the groups of each grouping they add up to Overall; and where one grouping nests in
    another, the finer groups add up to their coarser group. Groups without a column are masked
    throughout. `only` and `fold` (see prepare_summaries) add the cells of the levels left out to
    the unprinted ones, and a cell for each folded row (the level plus the missing values) with its
    own totals. Returns counts, total relationships, the cells of groups without a column, the
    cells no table prints (report.protect hides those first when it must hide one more count), and
    {variable: the folded row's (variable, label)}."""
    only, fold = only or {}, fold or {}
    lev = {}
    for (_b, _g, variables, *_), (_t, p, _r) in zip(specs, built):
        for col, kind in variables:
            if kind in ("cat", "yes"):
                lev[col] = p[col].astype(object).where(p[col].notna(), "Missing")
    keys = ["n"] + [(col, lv) for col, s in lev.items() for lv in s.unique()]
    values, lines, hidden = {("n", None, "Overall"): len(df)}, [], set()
    for col, s in lev.items():
        counts = s.value_counts()
        for lv, k in counts.items():
            values[((col, lv), None, "Overall")] = int(k)
        lines.append(([((col, lv), None, "Overall") for lv in counts.index], ("n", None, "Overall")))
    bys = list(dict.fromkeys(s[0] for s in specs))
    grp = {by: df[by].astype(object).fillna("(none)") for by in bys}
    for by in bys:
        groups = list(grp[by].unique())
        for g in groups:
            values[("n", by, g)] = int((grp[by] == g).sum())
        for col, s in lev.items():
            ct = pd.crosstab(s, grp[by]).reindex(columns=groups, fill_value=0)
            for lv in ct.index:
                for g in groups:
                    values[((col, lv), by, g)] = int(ct.loc[lv, g])
            for g in groups:
                lines.append(([((col, lv), by, g) for lv in ct.index], ("n", by, g)))
        for key in keys:
            lines.append(([(key, by, g) for g in groups], (key, None, "Overall")))
        hidden |= {c for c in values if c[1] == by and c[2] not in shown[by]}
    # A folded row (e.g. '>=45 or not recorded') is a printed cell of its own: its level plus the
    # missing values, in every column, adding up across the columns like any other row.
    folded = {}
    for col, top in fold.items():
        if col not in lev or not {top, "Missing"} <= set(lev[col].unique()):
            continue                                      # nothing missing: the level prints as it is
        key, parts = (col, f"{top} or not recorded"), [(col, top), (col, "Missing")]
        for b, g in [(None, "Overall")] + [(by, g) for by in bys for g in grp[by].unique()]:
            values[(key, b, g)] = sum(values.setdefault((p, b, g), 0) for p in parts)
            lines.append(([(p, b, g) for p in parts], (key, b, g)))
        for by in bys:
            lines.append(([(key, by, g) for g in grp[by].unique()], (key, None, "Overall")))
        keys.append(key)
        folded[col] = key
    for fine in bys:
        for coarse in bys:
            pairs = pd.DataFrame({"f": grp[fine], "c": grp[coarse]}).groupby("f")["c"].agg(["nunique", "first"])
            if fine == coarse or (pairs["nunique"] > 1).any():
                continue
            for parent in grp[coarse].unique():
                kids = list(pairs.index[pairs["first"] == parent])
                lines += [([(key, fine, g) for g in kids], (key, coarse, parent)) for key in keys]
    yes_items = {col for _b, _g, variables, *_ in specs for col, kind in variables if kind == "yes"}
    unprinted = {c for c in values if c[0] != "n" and (
        (c[0][0] in yes_items and c[0][1] == "No") or (not missing and c[0][1] == "Missing")
        or (c[0][0] in only and c[0][1] not in only[c[0][0]])
        or (c[0][0] in folded and c[0] != folded[c[0][0]] and c[0][1] in (fold[c[0][0]], "Missing")))}
    return values, lines, hidden, unprinted, folded


def _write_masks(t, df, by, shown, variables, rename, masked, values):
    """Write the masked counts into one tableone table: '<10' or '(s)' (with no percentage).
    Means and medians of fewer than 10 recorded values show as 'n<10', and the Missing column
    (the number with no value) follows the variable's Missing row."""
    t = t.astype(object)
    cell = lambda key, g: (key, None, "Overall") if g == "Overall" else (key, by, g)  # noqa: E731
    categorical = t["characteristic"].str.endswith(", n (%)")
    for g in shown + ["Overall"]:
        if cell("n", g) in masked:
            t.loc[t["characteristic"] == "n", g] = masked_label(values[cell("n", g)])
            # A visible count and its percentage can reveal the hidden column size.
            t.loc[categorical, g] = t.loc[categorical, g].str.split(" (", regex=False).str[0]
    for col, kind in variables:
        if kind not in ("cat", "yes"):
            continue
        char = f"{rename[col]}, n (%)"
        if kind == "yes" and not df[col].fillna(False).astype(bool).any():
            # TableOne returns its sole observed level ("No"). The paper labels this row as use.
            row = t["characteristic"] == char
            t.loc[row, "level"] = "Yes"
            t.loc[row, shown + ["Overall"]] = "0"
        for (key, b, g) in [c for c in values if len(c) == 3 and c[1] is None and c[0] != "n" and c[0][0] == col]:
            at = t.index[(t["characteristic"] == char) & (t["level"].astype(str) == str(key[1]))]
            for g in shown + ["Overall"]:
                if cell(key, g) in masked:
                    t.loc[at, g] = masked_label(values[cell(key, g)])
        miss = cell((col, "Missing"), "Overall")
        if "Missing" in t.columns and miss in masked:
            t.loc[t["characteristic"] == char, "Missing"] = masked_label(values[miss])
    grp = df[by].astype(object).fillna("(none)")
    for col, kind in variables:
        if kind in ("cat", "yes"):
            continue
        recorded = df[col].notna().groupby(grp).sum()
        at = t.index[t["characteristic"].str.startswith(f"{rename[col]}, ")]
        for g in shown + ["Overall"]:
            k = int(recorded.sum() if g == "Overall" else recorded.get(g, 0))
            if small(k):
                t.loc[at, g] = f"n<{CFG.MIN_CELL}"
    return t


def _printed_rows(t, by, shown, rename, only, folded, masked, values, decimals):
    """Leave out the levels Tables 1 and S1 don't print (T1_ONLY_LEVELS), and replace a folded
    variable's level and missing rows with one row (T1_FOLD_MISSING): its count and percentage of
    the column, or its mask."""
    cell = lambda key, g: (key, None, "Overall") if g == "Overall" else (key, by, g)  # noqa: E731
    drop = pd.Series(False, index=t.index)
    for col, levels in only.items():
        if col in rename:
            drop |= (t["characteristic"] == f"{rename[col]}, n (%)") & ~t["level"].astype(str).isin(levels)
    for col, key in folded.items():
        char = t["characteristic"] == f"{rename.get(col, col)}, n (%)"
        top, label = t["level"].astype(str) == folded_level(key), key[1]
        drop |= char & (t["level"].astype(str) == "Missing")
        at = t.index[char & top]
        t.loc[at, "level"] = label
        for g in shown + ["Overall"]:
            k, n = values[cell(key, g)], values[cell("n", g)]
            if cell(key, g) in masked:
                t.loc[at, g] = masked_label(k)
            else:
                t.loc[at, g] = str(k) if cell("n", g) in masked or not n else f"{k} ({100 * k / n:.{decimals}f})"
    return t[~drop]


def folded_level(key):
    """The level a folded row was made from: ('age_group', '>=45 or not recorded') -> '>=45'."""
    return key[1].removesuffix(" or not recorded")


# Table S1 gives the rarer specific diagnoses one column: schizotypal (F21), delusional (F22) and
# induced delusional disorder (F24), as Table 3 and Figure 4 do. Each is often too rare for a column
# of its own, and its small counts forced masks on other diagnoses (schizoaffective, mostly).
S1_POOLED = {c: "Schizotypal or delusional disorder (F21, F22, F24)" for c in ("F21", "F22", "F24")}


def s1_label(first_dx):
    """The Table S1 column of each first diagnosis code."""
    return first_dx.map(lambda c: S1_POOLED.get(c, DX_LABEL.get(c)))


def first_dx_by_year(pat):
    """Table S2's cross-tab, with both margins: first diagnoses (each code) by year of diagnosis."""
    return pd.crosstab(pat["index_year"], pat["first_dx"].map(DX_LABEL), margins=True)


def link_year_tables(p, years, values, lines, by="first_label", key="02_first_dx_by_year"):
    """Add Table S2 (years, from first_dx_by_year) to Table 1's masking set.

    The years of each calendar period add up to that period's row in Tables 1 and S1, for every
    column (each first diagnosis, and Overall), and each code's total over the years is its
    column's size. Masked apart, a period count hidden in Table S1 could be worked out by adding
    up the years in Table S2, and the reverse."""
    v, ln = crosstab_cells(years, key)
    values.update(v)
    lines += ln
    code_of = {lab: c for c, lab in DX_LABEL.items()}
    columns = {"Overall": ["All"]}
    for lab in years.columns.drop("All"):
        columns.setdefault(s1_label(pd.Series([code_of[lab]])).iloc[0], []).append(lab)
    period = p.groupby("index_year")["period"].first().astype(object).dropna()
    new = []
    for g, cols in columns.items():
        target = None if g == "Overall" else by
        new.append(([(key, "All", lab) for lab in cols], ("n", target, g)))
        for lv in period.unique():
            cell = (("period", lv), target, g)
            if cell in values:
                new.append(([(key, y, lab) for y in period.index[period == lv] for lab in cols], cell))
    for parts, total in new:
        if sum(values[c] for c in parts) != values[total]:
            raise ValueError(f"Table S2 does not add up to Table 1 at {total}")
    lines += new


# Table S1A's (until 15 Dec 2026 Table 1's) and Table S1B's rows
T1_VARIABLES = [("age", "both"), ("age_group", "cat"), ("sex", "cat"), ("ethnicity", "cat"), ("service_entry", "cat"),
                ("period", "cat"), ("sud", "cat"), ("imd_decile", "median"), ("imd_missing", "yes"), ("sym_by_index", "yes"),
                ("sym_ever", "yes"), ("active_at_index", "yes"), ("fu_potential", "median")]


def t1_frame(pat):
    """The patient table with the derived items Table 1-style tables print."""
    return pat.assign(sym_ever=pat["sym_first_ym"].notna(), sym_by_index=pat["sym_by_index"] == True,   # noqa: E712
                      fu_potential=(RUN.admin_end - pat["index_date"]).dt.days / 365.25,
                      imd_missing=pat["imd_decile"].isna())


def table1(pat, views, primary, everyone=None):
    """Baseline characteristics overall and by each grouping in `views`, [(by, groups, title)]:
    one table per grouping, masked as one set (summary_tables) with Table S2 (first diagnoses by
    year). Returns the tables, the counts the primary set publishes, Table S2's cross-tab as
    (counts, masked counts), and the masking state that f29_tables builds on. everyone: the
    first-F29 set the primary set was taken from, when it is larger (CFG.MIN_CARE_DAYS); Table S8
    prints its counts by sex and ethnicity."""
    p = t1_frame(pat)
    specs = [(by, groups, T1_VARIABLES, title, 1) for by, groups, title in views]
    values, lines, hidden, unprinted, render = prepare_summaries(p, specs, T1_LABELS, missing=True,
                                                                 only=T1_ONLY_LEVELS, fold=T1_FOLD_MISSING)
    fixed = set()
    counts = link_primary_counts(primary, values, lines, everyone, unprinted, fixed)
    years = first_dx_by_year(p)
    link_year_tables(p, years, values, lines)
    keep = {c for c in values if len(c) == 3 and (c[1:] in T1_KEEP or c[1:] == (None, "Overall"))}
    masked = protect(values, lines, hidden, unprinted, keep - unprinted, fixed)
    published = {key: masked_label(values[key]) if key in masked else values[key] for key in counts}
    state = {"values": values, "lines": lines, "masked": masked, "fixed": fixed}
    return render(masked), published, (years, masked_crosstab(years, masked, "02_first_dx_by_year")), state


# Table 1's Yes/No items that record whether a model covariate is missing: {covariate: item}.
# Table S5 prints the primary set's people with and without the covariate, so these are linked to
# Table 1's F29 column like any other characteristic (link_primary_counts).
MISSING_ITEMS = {"imd_decile": "imd_missing"}


def _linked_levels(d, var):
    """The primary set's value of a linked Table 1 item for each person, 'Missing' if unrecorded."""
    covariate = next((c for c, item in MISSING_ITEMS.items() if item == var), None)
    if covariate is not None:
        return pd.Series(np.where(d[covariate].isna(), "Yes", "No"), index=d.index)
    return d[var].astype(object).where(d[var].notna(), "Missing")


def _discharged(d):
    """First discharge observed before death and the administrative end (Table S8's events)."""
    return d["discharge_date"].notna() & (d["discharge_date"] <= RUN.admin_end) & (
        d["death_obs"].isna() | (d["discharge_date"] <= d["death_obs"]))


# Table S8 prints everyone first given F29 by these levels when the one-month rule
# (CFG.MIN_CARE_DAYS) leaves the primary set smaller (primary.destination_table).
EVERYONE_LEVELS = {"sex": ["Female", "Male"], "ethnicity": ETHNICITY_ORDER}


def link_primary_counts(d, values, lines, everyone=None, unprinted=None, fixed=None):
    """Connect the primary set, excluded patients and the F29 column of Table 1.
    Link transitions and first discharges to their patient denominators too.

    Every item Table 1 and the primary-set outputs both print is linked. Until 14 Dec 2026 area
    deprivation was not: Table 1 gave the F29 people with no IMD and Table S5 the primary set's,
    so one minus the other gave the excluded people with no IMD, a count that could be 1-9.

    everyone: a larger first-F29 set holding the primary set (CFG.MIN_CARE_DAYS). For the
    characteristics Table S8 prints it by (EVERYONE_LEVELS), its people and first discharges
    ('everyone', 'everyone discharges') sit between the two: Table 1's F29 column = everyone +
    excluded, and everyone = primary set + 'short care' (the people the one-month rule removes).
    unprinted: the set of counts no table prints, which protect hides first; the remainders and
    the levels Table S8 leaves out are added to it.
    fixed: the set of counts protect may not mask; the totals are added to it. Each is printed by
    the cohort flow, Table 2 or Table S8, or follows from those by a line added here."""
    nested = everyone is not None and len(everyone) != len(d)
    outcomes = {"transitions": d["event"], "discharges": _discharged(d)}
    totals = {"patients": len(d), **{k: int(v.sum()) for k, v in outcomes.items()}}
    # The people without each outcome add up too. Their total is the printed total less the
    # printed outcomes, so masked levels whose people without it add up to 1-9 need a second mask
    # (found 14 Dec 2026 by check 30; the line was missing before).
    totals.update({"without " + k: len(d) - totals[k] for k in outcomes})
    f29 = values[("n", "first_group3", "F29")]
    if nested:
        edis = int(_discharged(everyone).sum())
        totals.update({"everyone": len(everyone), "everyone discharges": edis,
                       "without everyone discharges": len(everyone) - edis,
                       "short care": len(everyone) - len(d), "excluded": f29 - len(everyone),
                       "excluded or short care": f29 - len(d)})
    else:
        totals["excluded"] = f29 - len(d)
    for k, total in totals.items():
        values[(k, "primary total")] = total
    T = "primary total"
    lines += [([(k, T), ("without " + k, T)], ("patients", T)) for k in outcomes]
    if nested:
        lines += [([("patients", T), ("short care", T)], ("everyone", T)),
                  ([("everyone", T), ("excluded", T)], ("n", "first_group3", "F29")),
                  ([("patients", T), ("excluded or short care", T)], ("n", "first_group3", "F29")),
                  ([("everyone discharges", T), ("without everyone discharges", T)], ("everyone", T))]
    else:
        lines.append(([("patients", T), ("excluded", T)], ("n", "first_group3", "F29")))
    if fixed is not None:
        fixed.update((k, T) for k in totals)
    baseline_keys = [key for key in values if len(key) == 3 and key[1:] == ("first_group3", "F29")]
    published = []
    for var in ("sex", "ethnicity", "age_group", "service_entry", "period", "sud", *MISSING_ITEMS.values()):
        series = _linked_levels(d, var)
        layered = nested and var in EVERYONE_LEVELS
        outer = _linked_levels(everyone, var) if layered else None
        levels = [key[1] for key, _, _ in baseline_keys if isinstance(key, tuple) and key[0] == var]
        for lv in levels:
            inside = series == lv
            n = ("patients", var, lv)
            baseline = ((var, lv), "first_group3", "F29")
            values[n] = int(inside.sum())
            published.append(n)
            if layered:
                e, short, excluded = ("everyone", var, lv), ("short care", var, lv), ("excluded", var, lv)
                event, rest = ("everyone discharges", var, lv), ("without everyone discharges", var, lv)
                values[e] = int((outer == lv).sum())
                values[excluded] = values[baseline] - values[e]
                values[short] = values[e] - values[n]
                values[event] = int(_discharged(everyone)[(outer == lv).to_numpy()].sum())
                values[rest] = values[e] - values[event]
                lines += [([e, excluded], baseline), ([n, short], e), ([event, rest], e)]
                published += [e, event]
                if unprinted is not None:
                    unprinted.update({short, rest} | ({e, event} if lv not in EVERYONE_LEVELS[var] else set()))
            else:
                excluded = ("excluded or short care" if nested else "excluded", var, lv)
                values[excluded] = values[baseline] - values[n]
                lines.append(([n, excluded], baseline))
            for k, outcome in outcomes.items():
                event, rest = (k, var, lv), ("without " + k, var, lv)
                values[event] = int(outcome[inside].sum())
                values[rest] = values[n] - values[event]
                lines.append(([event, rest], n))
                published.append(event)
        keys = ["patients", *outcomes, *("without " + k for k in outcomes)] + (
            ["everyone", "everyone discharges", "without everyone discharges", "short care", "excluded"] if layered
            else ["excluded or short care" if nested else "excluded"])
        for k in keys:
            lines.append(([(k, var, lv) for lv in levels], (k, "primary total")))
    return published


# ---- Table 1 (from 15 Dec 2026) and Table S1C: the F29 tables, masked last -------------------
# Table 1's columns: each person's first outcome in the primary analysis set (derive.primary_sets'
# status), in Figure 3's order. Table S1C's: everyone first given F29, in the primary set or not.
F29_OUTCOMES = {1: "Specific diagnosis", 2: "Discharged", 3: "Died", 0: "Still under care"}
F29_LEFT_OUT = {True: "Kept", False: "Left out"}
F29_OUTCOME_VARIABLES = [("age", "both"), ("age_group", "cat"), ("sex", "cat"), ("ethnicity", "cat"),
                         ("service_entry", "cat"), ("period", "cat"), ("sud", "cat"), ("imd_decile", "median"),
                         ("imd_missing", "yes"), ("sym_by_index", "yes"), ("sym_ever", "yes"),
                         ("fu_potential", "median"), ("fu_observed", "median")]
# The categorical rows the Died column prints; its other categorical rows are left blank (too few
# people die before any other outcome for most of those counts to be shown). Its averages and
# medians are printed, as everywhere, when at least 10 values are recorded.
F29_DIED_ROWS = {"sex"}


def f29_frames(pat, d):
    """The people of Table 1 (the primary set, with each first outcome and follow-up) and of Table
    S1C (everyone first given F29, kept in the primary set or left out)."""
    a = t1_frame(d).assign(first_outcome=d["status"].map(F29_OUTCOMES), fu_observed=d["time"])
    f = t1_frame(pat[pat["first_dx"] == CFG.INDEX_DX])
    b = f.assign(in_primary=f["pid"].isin(d["pid"]).map(F29_LEFT_OUT))
    return a, b


def f29_tables(pat, d, everyone, state, summary, s6=None):
    """Table 1 (the primary analysis set by first outcome) and Table S1C (everyone first given F29,
    in the primary set or not), masked in a second pass after every other output.

    Many of their counts are printed elsewhere: the primary set by characteristic and its specific
    diagnoses (Tables S5, S6 and 2B; table1's masking set, `state`), Table S1A's F29 column (the
    same set), Table 2D's outcome totals (`summary`, the primary summary row) and sensitivity
    analysis S6's people and specific diagnoses (Table S15; `s6` = (n, events) as published there,
    None if not reported). Those outputs keep their masks: each of their counts is fixed (shown, or
    worked out from what is shown) or hidden, and only the new tables' own counts can be masked
    here. So these tables change no other output, and the counts they share with an earlier
    release are shown or hidden exactly as there. Returns (Table 1, Table S1C)."""
    old, old_lines, old_masked = state["values"], state["lines"], state["masked"]
    nested = everyone is not None and len(everyone) != len(d)
    rest = "excluded or short care" if nested else "excluded"
    a, b = f29_frames(pat, d)
    if len(b) != old[("n", "first_group3", "F29")]:
        raise ValueError("Table S1C's people are not Table S1A's F29 column")       # no counts: logs are outputs
    specs_a = [("first_outcome", list(F29_OUTCOMES.values()), F29_OUTCOME_VARIABLES, "F29 by first outcome", 1)]
    specs_b = [("in_primary", list(F29_LEFT_OUT.values()), T1_VARIABLES, "F29: in the primary set or not", 1)]
    va, la, ha, ua, render_a = prepare_summaries(a, specs_a, T1_LABELS, missing=True, only=T1_ONLY_LEVELS,
                                                 fold=T1_FOLD_MISSING)
    vb, lb, hb, ub, render_b = prepare_summaries(b, specs_b, T1_LABELS, missing=True, only=T1_ONLY_LEVELS,
                                                 fold=T1_FOLD_MISSING)
    died = F29_OUTCOMES[3]
    ua = set(ua) | {c for c in va if c[0] != "n" and c[2] == died and c[0][0] not in F29_DIED_ROWS}

    # link_primary_counts also makes cells for a folded row's label (e.g. '>=45 or not recorded') as if
    # it were a level: no one has it, so they hold 0 and the excluded remainder the whole row. They
    # stay, so the first pass masks as it did on 14 Dec, but the folded rows here are built from
    # their parts instead (the CRIS run of 15 Dec 2026 stopped on this).
    folded = {(var, f"{top} or not recorded") for var, top in T1_FOLD_MISSING.items()}

    def linked(measure, key):
        """The first pass's count of the primary set (patients) or its specific diagnoses (transitions)."""
        j = (measure, "primary total") if key == "n" else (measure, *key)
        return j if j in old and key not in folded else None

    prim = lambda key: linked("patients", key) or ("F29 primary", key)                        # noqa: E731
    spec = lambda key: linked("transitions", key) or ("F29 outcome", F29_OUTCOMES[1], key)     # noqa: E731

    def left(key):
        j = (rest, "primary total") if key == "n" else (rest, *key)
        return j if j in old and key not in folded else ("F29 left out", key)

    def joint_a(c):
        key, by, g = c
        return prim(key) if by is None else spec(key) if g == F29_OUTCOMES[1] else ("F29 outcome", g, key)

    def joint_b(c):
        key, by, g = c
        if by is None:
            j = ("n", "first_group3", "F29") if key == "n" else (key, "first_group3", "F29")
            if j not in old:
                raise ValueError(f"Table S1C's F29 column has no Table S1A cell for {key}")
            return j
        return prim(key) if g == F29_LEFT_OUT[True] else left(key)

    values, lines = dict(old), list(old_lines)
    sources, printed = {}, set()
    for v, ln, unp, joint in ((va, la, ua, joint_a), (vb, lb, ub, joint_b)):
        for c, k in v.items():
            j = joint(c)
            if j in values and values[j] != k:
                raise ValueError(f"F29 tables: {c} differs from the same count elsewhere ({j})")
            values[j] = k
            sources[c, joint] = j
            if c not in unp:
                printed.add(j)
        lines += [([joint(p) for p in parts], joint(total)) for parts, total in ln]
    new = {j for j in sources.values() if j not in old}
    # Without the one-month rule, Table S8 prints the primary set's first discharges by sex and
    # ethnicity: people discharged first are among them, and the rest (discharged after a specific
    # diagnosis, or on the day they died) are never printed.
    if not nested:
        for var, levels in EVERYONE_LEVELS.items():
            for lv in levels:
                first, total = ("F29 outcome", F29_OUTCOMES[2], (var, lv)), ("discharges", var, lv)
                if first in values and total in old:
                    later = ("F29 later discharge", (var, lv))
                    values[later] = values[total] - values[first]
                    if values[later] < 0:
                        raise ValueError(f"F29 tables: more people discharged first than discharged ({var}: {lv})")
                    lines.append(([first, later], total))
                    new.add(later)
    # Counts other outputs print, masked there: Table 2D's outcome totals, and S6 in Table S15
    outside = {("F29 outcome", g, "n"): summary[k] for g, k in
               ((F29_OUTCOMES[2], "discharge_n"), (F29_OUTCOMES[3], "death_n"), (F29_OUTCOMES[0], "admin_censored_n"))}
    if s6 is not None and ("sym_by_index", "Yes") in {c[0] for c in va}:
        outside[prim(("sym_by_index", "Yes"))], outside[spec(("sym_by_index", "Yes"))] = s6
    for j, shown in outside.items():
        if j in values and not isinstance(shown, str) and int(shown) != values[j]:
            raise ValueError(f"F29 tables: {j} differs from the count another output prints")
    known = set(derivable(old, old_lines, {c for c in old if c not in old_masked}))
    fixed = known | {j for j, shown in outside.items() if j in values and not isinstance(shown, str)}
    hidden = (set(old_masked) - known) | {j for j, shown in outside.items() if j in values and isinstance(shown, str)}
    hidden |= {sources[c, joint_a] for c in ha} | {sources[c, joint_b] for c in hb}
    unprinted = new - printed
    keep = {prim(c[0]) for c in va if c[1] is None} & new - unprinted
    masked = protect(values, lines, hidden - fixed, unprinted, keep, fixed)
    if masked & fixed or {c for c in masked if c in old} != set(old_masked) - known:
        raise RuntimeError("the F29 tables changed another output's masks")
    how = derivable(values, lines, {c for c in values if c not in masked})
    exposed = [c for c in masked & new if c in how and small(values[c])]
    if exposed:
        note(f"{len(exposed)} count(s) of 1-9 in Table 1 or Table S1C follow from counts that other tables "
             "already print. Check those tables before release.", title="Table 1 (F29 by first outcome)")
    t1 = render_a({c for c in va if sources[c, joint_a] in masked})[0]
    s1c = render_b({c for c in vb if sources[c, joint_b] in masked})[0]
    if died in t1.columns:
        blank = t1["characteristic"].isin([f"{T1_LABELS[v]}, n (%)" for v, kind in F29_OUTCOME_VARIABLES
                                           if kind in ("cat", "yes") and v not in F29_DIED_ROWS])
        t1.loc[blank, died] = "-"
    return t1, s1c


def trends(pat, traj, mon, year_table):
    """Annual first diagnoses (counts and %), and the diagnosis held by patients in
    active SLaM contact at each calendar year-end. year_table: Table S2's cross-tab and its masked
    counts, as masked with Table 1 (table1)."""
    first_class = np.where(pat["first_specific"], "Specific", "Non-specific")
    # Table S2 is masked with Tables 1 and S1, both margins included: the 'All' column is each
    # year's total, the 'All' row each diagnosis's total, and the years of a period add up to the
    # period rows. The class-by-year table is technical only (never released), so masked on its own.
    class_table = pd.crosstab(pat["index_year"], first_class, margins=True)
    out = {}
    for key, (c, n) in (("02_first_dx_by_year", year_table),
                        ("02_first_dx_class_by_year", (class_table, suppress_crosstab(class_table)))):
        shown = ~n.map(lambda v: isinstance(v, str)) & ~n[["All"]].map(lambda v: isinstance(v, str)).values
        pct = c.div(c["All"], axis=0).mul(100).round(1).where(shown)
        out[key] = pd.concat({"n": n, "pct": pct}, axis=1)

    rows = []
    for yr in range(pd.Timestamp(CFG.OBS_START).year, RUN.admin_end.year + 1):
        ye = pd.Timestamp(year=yr, month=12, day=31)
        if yr * 12 + 11 > RUN.last_ym or ye > RUN.admin_end:
            continue                                                  # incomplete final year
        act = mon.loc[(mon["ym"] == yr * 12 + 11) & (mon["active"] > 0), "pid"]
        d = pat[pat["pid"].isin(act) & (pat["index_date"] <= ye) & ~(pat["death_date"] <= ye)]
        for k, v in dx_at(traj, d[["pid"]].assign(date=ye)).map(DX_LABEL).value_counts().items():
            rows.append({"year_end": yr, "diagnosis": k, "n": v, "n_active": len(d)})
    pv = pd.DataFrame(rows)
    if len(pv):
        pv["pct"] = (100 * pv["n"] / pv["n_active"]).round(1)
        pv["class"] = np.where(pv["diagnosis"].isin([DX_LABEL[x] for x in CFG.SPECIFIC]), "Specific", "Non-specific")
        shown = pv.astype(object)
        for yr, idx in pv.groupby("year_end").groups.items():
            # the diagnoses held add up to the patients under care that year (with any who held
            # none as an unprinted remainder); a year with fewer than 10 under care is masked whole
            total = int(pv.loc[idx[0], "n_active"])
            values = {**{i: int(pv.loc[i, "n"]) for i in idx}, "none": total - int(pv.loc[idx, "n"].sum()), "total": total}
            masked = protect(values, [(list(idx) + ["none"], "total")], hidden=list(idx) if small(total) else ())
            for i in idx:
                if i in masked:
                    shown.loc[i, ["n", "pct"]] = [masked_label(values[i]), np.nan]
            if "total" in masked:
                shown.loc[idx, "n_active"] = masked_label(total)
                shown.loc[idx, "pct"] = np.nan
        out["02_yearend_dx_among_active"] = shown

    # quoted in the guide's text as shares of each year: only years whose F29 and non-specific
    # counts are shown in Table S2, so a share can't reveal a masked count
    nf = out["02_first_dx_by_year"]["n"]
    nonspecific = [DX_LABEL[c] for c in CFG.NONSPECIFIC if DX_LABEL[c] in nf]
    complete_year = RUN.admin_end.year - int((RUN.admin_end.month, RUN.admin_end.day) != (12, 31))
    visible = nf.drop(index="All").apply(pd.to_numeric, errors="coerce")
    visible = visible.loc[(visible.index <= complete_year) & (visible["All"] >= CFG.MIN_CELL)]
    visible = visible.dropna(subset=nonspecific)
    out["_first_year_raw"] = pd.DataFrame({
        "pct_f29": 100 * visible.get(DX_LABEL[CFG.INDEX_DX], 0) / visible["All"],
        "pct_nonspecific": 100 * visible[nonspecific].sum(axis=1) / visible["All"],
    })
    return out
