"""
Cohort derivation: who is in the study, their covariates, their follow-up, and the
analysis datasets. This is study-specific logic with no package equivalent.

Order of use (see run.py):
    activity_data_end -> derive_entry -> build_spells -> add_covariates -> add_followup
    -> primary_dataset / med_flags / landmark_frames
"""
import numpy as np
import pandas as pd

from .config import CFG, COVARS, DEST_GROUP, DX_GROUP, RUN, TREATMENTS
from .report import cnt, flow, masked_label, note, protect
from .utils import FAR, as_cat, dmax, dmin, ym_of, ym_start, yrs


# ---- data completeness --------------------------------------------------------------

def imd_deciles(score):
    """IMD decile from the IMD 2015 score; 1 = most deprived. National deciles from
    CFG.IMD_NATIONAL_DECILE_CUTS (a score at or above the k-th cut from the top is in decile k),
    or cohort-internal tenths if it is None. Missing scores stay missing."""
    s = pd.Series(score, dtype=float)
    if CFG.IMD_NATIONAL_DECILE_CUTS is None:
        note("IMD deciles are COHORT-INTERNAL (CFG.IMD_NATIONAL_DECILE_CUTS not supplied)", routine=True)
        # highest score = most deprived = decile 1
        return pd.qcut(s.rank(method="first", ascending=False), 10, labels=False) + 1
    note("IMD deciles are national (IMD 2015 cut-points in CFG.IMD_NATIONAL_DECILE_CUTS)", routine=True)
    lo, hi = CFG.IMD_NATIONAL_SCORE_RANGE
    outside = s.notna() & ((s < lo - 0.001) | (s > hi + 0.001))
    if outside.any():
        # outside England's range: the score is not the IMD 2015 overall score
        note(f"{cnt(outside.sum())} people have an IMD score outside the national IMD 2015 range "
             f"({lo}–{hi}): check that the input score is the IMD 2015 overall score before using "
             "national deciles.")
    dec = 10 - np.searchsorted(np.asarray(CFG.IMD_NATIONAL_DECILE_CUTS, float), s.values, side="right")
    return pd.Series(np.where(s.notna(), dec, np.nan), index=s.index)

def activity_data_end(mon):
    """Last month in which the activity data (monthly active days) look complete.

    If the referral snapshot behind the monthly extract was taken before the diagnosis
    extract, active days collapse to zero from that point, and every open episode of
    care would otherwise be read as a discharge. Returns (month index, table of the last
    18 months)."""
    tot = mon.groupby("ym")["active"].sum().astype(float)
    days = pd.Series((ym_start(tot.index) + pd.offsets.MonthEnd(0)).dt.day.values, index=tot.index)
    per_day = (tot / days).values                  # mean patients in contact per day
    yms = tot.index.values
    cut = None                                      # first >10% step down that never recovers
    for i in range(max(1, len(per_day) - 24), len(per_day)):
        if per_day[i] < 0.9 * per_day[i - 1] and per_day[i:].max() < 0.9 * per_day[i - 1]:
            cut = i
            break
    ok = np.ones(len(per_day), bool)
    if cut is not None:
        ok[cut:] = False
    recent = pd.DataFrame({"month": ym_start(yms[-18:]).dt.strftime("%Y-%m").values,
                           "mean_patients_in_contact_per_day": per_day[-18:].round(0),
                           "looks_complete": ok[-18:]})
    return (int(yms[cut - 1]) if cut is not None else int(yms.max())), recent


# ---- episodes of SLaM care ----------------------------------------------------------
def build_spells(mon):
    """ASSUMPTION: an episode of care ('spell') = consecutive calendar months with active
    days. Start/end days are placed using the active-day count in the first/last month."""
    a = mon.loc[mon["active"] > 0, ["pid", "ym", "active"]]
    new = (a["pid"] != a["pid"].shift()) | (a["ym"] != a["ym"].shift() + 1)
    sp = a.groupby(new.cumsum().values).agg(
        pid=("pid", "first"), first_ym=("ym", "first"), last_ym=("ym", "last"),
        first_active=("active", "first"), last_active=("active", "last")).reset_index(drop=True)
    sp["spell_no"] = sp.groupby("pid").cumcount() + 1
    s0, s1 = ym_start(sp["first_ym"]), ym_start(sp["last_ym"])
    me0, me1 = s0 + pd.offsets.MonthEnd(0), s1 + pd.offsets.MonthEnd(0)
    multi = sp["last_ym"] > sp["first_ym"]
    days = lambda c: pd.to_timedelta(sp[c].astype(int) - 1, unit="D")   # noqa: E731
    sp["spell_start"] = dmax((me0 - days("first_active")).where(multi, s0), s0)
    sp["spell_end"] = dmin((s1 + days("last_active")).where(multi, s0 + days("first_active")), me1)
    return sp


# ---- inclusion / exclusion ----------------------------------------------------------
def _eligible_episodes(ep, first_month):
    ep = ep.merge(first_month.rename("sym_first_ym"), on="pid", how="left")
    needs = ep["dx"].isin(CFG.NEEDS_SYMPTOM_FOR_ENTRY)
    ok = (ep["sym_first_ym"] <= ym_of(ep["start"])) if CFG.ENTRY_SYMPTOM_WINDOW == "by_dx" else ep["sym_first_ym"].notna()
    ep["entry_ok"] = ~needs | ok
    ep = ep.sort_values(["pid", "start", "epid"])
    ep["after_entry"] = ep.groupby("pid")["entry_ok"].cummax()
    pre = ep[~ep["after_entry"]]
    prior_unq_bip = set(pre.loc[pre["dx"] == "Manic_bipolar", "pid"])
    traj = ep[ep["after_entry"]].copy()
    return traj, prior_unq_bip


def oasis_records(ep):
    """Per patient with any recorded diagnosing team: any = a diagnosis recorded by OASIS;
    only = every recorded team is OASIS; first = OASIS recorded the earliest diagnosis that has
    a team (episodes come sorted by date, then episode number)."""
    loc = ep.dropna(subset=["team"])
    o = loc.assign(o=loc["team"].str.contains(CFG.OASIS_REGEX, regex=True)).groupby("pid", sort=False)["o"]
    return pd.DataFrame({"any": o.any(), "only": o.all(), "first": o.first()})


def oasis_table(records):
    """Check C6: people with a diagnosis recorded by OASIS, by where it came in their sequence.
    The parts add up to the total, and the last two to the people the protocol's rule keeps but
    OASIS_RULE = "any" leaves out (a removal in the cohort flow), so they are masked as one set."""
    r = records[records["any"]]
    rows = {"Every recorded team was OASIS (the protocol excludes these)": int(r["only"].sum()),
            "OASIS recorded the first diagnosis; another team a later one": int((r["first"] & ~r["only"]).sum()),
            "Another team recorded the first diagnosis; OASIS a later one": int((~r["first"]).sum())}
    parts = list(rows)
    values = {**rows, "Any diagnosis recorded by OASIS": len(r), "_also seen by other teams": len(r) - rows[parts[0]]}
    masked = protect(values, [(parts, "Any diagnosis recorded by OASIS"), (parts[1:], "_also seen by other teams")],
                     unprinted=["_also seen by other teams"])
    return pd.DataFrame({"people": [masked_label(v) if k in masked else v for k, v in values.items()
                                    if not k.startswith("_")]},
                        index=pd.Index([k for k in values if not k.startswith("_")], name="OASIS diagnoses"))


def derive_entry(ep, mon, cohort, symptom_check=None, oasis_check=None):
    """Apply the protocol inclusion/exclusion criteria.

    Returns (pat, traj): one row per patient with the index (first qualifying) diagnosis,
    and that patient's diagnostic trajectory from the index diagnosis onward."""
    flow("Patients in extract with >=1 psychosis-spectrum/affective diagnosis episode", ep["pid"].nunique(), "extract")

    # legacy dummy dates (1900...) make the true first diagnosis date unknowable
    bad = ep.loc[ep["start"] < pd.Timestamp(CFG.OBS_START), "pid"].unique()
    ep = ep[~ep["pid"].isin(bad)]
    flow(f"  after excluding patients with an episode dated before {CFG.OBS_START} (dummy/legacy)", ep["pid"].nunique(), "legacy")
    ep = ep[ep["start"] < RUN.admin_end]
    flow("  with first episode before administrative end", ep["pid"].nunique(), "admin_end")

    # OASIS: first the protocol's rule (every recorded diagnosing team is OASIS), then, under
    # OASIS_RULE = "any" (a protocol departure: see config), anyone else with a diagnosis
    # recorded by OASIS. Two steps, so the flow shows what the departure adds.
    if CFG.OASIS_RULE not in ("any", "only"):
        raise ValueError(f"CFG.OASIS_RULE must be 'any' or 'only', not {CFG.OASIS_RULE!r}")
    oasis = oasis_records(ep)
    if oasis_check is not None:
        oasis_check["records"] = oasis
    ep = ep[~ep["pid"].isin(oasis.index[oasis["only"]])]
    flow("  after excluding patients whose only recorded team is OASIS", ep["pid"].nunique(), "oasis")
    if CFG.OASIS_RULE == "any":
        ep = ep[~ep["pid"].isin(oasis.index[oasis["any"]])]
        flow("  after also excluding patients with any diagnosis recorded by OASIS", ep["pid"].nunique(), "oasis_any")

    # documented positive psychotic symptom required for entry through F30/F31 or F39
    positive = mon.loc[mon["pos_sym"], ["pid", "ym"]]
    first_month = positive.groupby("pid")["ym"].min()
    # A monthly flag cannot establish a symptom before a mid-month cut-off.
    last_complete = RUN.last_ym - int(not RUN.admin_end.is_month_end)
    start = pd.Timestamp(CFG.OBS_START)
    first_complete = start.year * 12 + start.month - 1 + int(start.day != 1)
    within = positive.loc[positive.ym.between(first_complete, last_complete)].groupby("pid")["ym"].min()
    traj, prior_unq_bip = _eligible_episodes(ep, within)
    if symptom_check is not None:
        after = first_month > last_complete
        old = _eligible_episodes(ep, first_month)[0] if not within.equals(first_month) else traj

        def index_records(rows):
            first = rows.drop_duplicates("pid").set_index("pid")
            death = cohort.set_index("pid")["death_date"].reindex(first.index)
            return first.loc[~(death < first["start"]), ["start", "dx"]]

        old_index, new_index = index_records(old), index_records(traj)
        common = old_index.index.intersection(new_index.index)
        changed = old_index.loc[common].ne(new_index.loc[common]).any(axis=1)
        symptom_check.update(first_symptom_after_window=cnt(after.sum()),
                             first_symptom_before_window=cnt((first_month < first_complete).sum()),
                             cohort_members_removed=cnt(len(old_index.index.difference(new_index.index))),
                             cohort_members_added=cnt(len(new_index.index.difference(old_index.index))),
                             index_date_or_diagnosis_changed=cnt(changed.sum()))
        if not old_index.equals(new_index):
            note("Restricting symptoms to the observation window affected entry. "
                 "See technical/00_symptom_window.csv.", title="Symptom timing")
    flow("  after requiring a documented positive psychotic symptom for entry via F30/F31/F39", traj["pid"].nunique(), "symptom")

    traj["seq"] = traj.groupby("pid").cumcount() + 1
    traj["specific"] = traj["dx"].isin(CFG.SPECIFIC)
    first = traj.loc[traj["seq"] == 1, ["pid", "dx", "start", "team", "sym_first_ym"]]
    pat = cohort.merge(first.rename(columns={"dx": "first_dx", "start": "index_date",
                                             "team": "index_location"}), on="pid", how="inner")
    pat["prior_unqualified_bipolar"] = pat["pid"].isin(prior_unq_bip)
    pat["index_ym"] = ym_of(pat["index_date"]).astype(int)
    pat["first_specific"] = pat["first_dx"].isin(CFG.SPECIFIC)
    pat["first_dx_group"] = pat["first_dx"].map(DX_GROUP)
    pat = pat[~(pat["death_date"].notna() & (pat["death_date"] < pat["index_date"]))].copy()
    flow("  after excluding recorded death before index date (data error)", len(pat), "death")
    traj = traj[traj["pid"].isin(pat["pid"])]
    flow("ANALYSIS COHORT (first qualifying diagnosis)", len(pat), "cohort")
    return (pat.reset_index(drop=True),
            traj[["pid", "seq", "dx", "specific", "start", "team"]].reset_index(drop=True))


# ---- covariates ---------------------------------------------------------------------
def route_levels():
    """Routes into care, community first (the reference in every model). Liaison is a level
    only if some service type counts as liaison (config.LIAISON_SERVICE_TYPES)."""
    return ["Community", "Inpatient"] + (["Liaison"] if CFG.LIAISON_SERVICE_TYPES else [])


def add_covariates(pat, mon, lookup):
    # age at first SLaM presentation
    pat["age"] = (pat["first_accepted"].fillna(pat["index_date"]) - pat["dob"]).dt.days / 365.25
    implausible = pat["age"].notna() & ((pat["age"] < 5) | (pat["age"] > 110))
    if implausible.any():
        note(f"{cnt(implausible.sum())} ages outside the range 5–110 years were set to missing.",
             title="Age at first SLaM contact")
        pat.loc[implausible, "age"] = np.nan
    pat["age_group"] = as_cat(pd.cut(pat["age"], CFG.AGE_BINS, labels=CFG.AGE_LABELS, right=False), "age_group")
    pat["age10"] = pat["age"] / 10.0
    pat["sex"] = as_cat(pat["sex"], "sex")
    pat["ethnicity"] = as_cat(pat["ethnicity"], "ethnicity")

    # calendar period of the index diagnosis
    pat["index_year"] = pat["index_date"].dt.year
    pat["period"] = as_cat(pd.cut(pat["index_year"], CFG.PERIOD_BINS, labels=RUN.period_labels), "period")

    # IMD at first recorded address (mon is sorted by pid, ym)
    imd = mon.loc[mon["imd"].notna(), ["pid", "imd"]].drop_duplicates("pid").rename(columns={"imd": "imd_score"})
    pat = pat.merge(imd, on="pid", how="left")
    pat["imd_decile"] = imd_deciles(pat["imd_score"])

    # service entry, i.e. route into care (ASSUMPTION and protocol departure: see config)
    st = pat["index_location"].map(lookup) if lookup else pd.Series(None, index=pat.index, dtype=object)
    st = st.where(~st.isin(["Other / Unknown", "nan"]))
    mapped = st.notna()
    inpt_team = st.isin(CFG.INPATIENT_SERVICE_TYPES) | st.fillna("").str.contains(CFG.INPATIENT_SERVICE_REGEX, regex=True)
    liaison_team = st.isin(CFG.LIAISON_SERVICE_TYPES)
    idx_month = mon.merge(pat[["pid", "index_ym"]], left_on=["pid", "ym"], right_on=["pid", "index_ym"]).set_index("pid")
    bed_idx = pat["pid"].map(idx_month["bed"]).fillna(0) > 0
    # an unmapped team: a bed day that month comes first, as someone seen in A&E and admitted
    # entered care as an inpatient
    liaison_idx = pat["pid"].map(idx_month[CFG.LIAISON_FALLBACK_COLUMNS].sum(axis=1)).fillna(0) > 0
    liaison_idx &= bool(CFG.LIAISON_SERVICE_TYPES)
    pat["service_entry_source"] = np.where(mapped, "Team lookup: " + st.fillna("").astype(str),
                                           "Not in lookup: activity in the month of diagnosis")
    pat["service_entry"] = as_cat(np.select([mapped & inpt_team, mapped & liaison_team, ~mapped & bed_idx, ~mapped & liaison_idx],
                                            ["Inpatient", "Liaison", "Inpatient", "Liaison"], "Community"), "service_entry")
    pat["index_service_type"] = st
    pat["index_in_oasis"] = pat["index_location"].fillna("").str.contains(CFG.OASIS_REGEX, regex=True)

    # comorbid substance-use disorder at or before index; unknown if the extract has no column
    if "first_sud_date" in pat:
        has_sud = pat["first_sud_date"].notna() & (pat["first_sud_date"] <= pat["index_date"])
        pat["sud"] = as_cat(np.where(has_sud, "Yes", "No"), "sud")
    else:
        pat["sud"] = as_cat(np.full(len(pat), np.nan, dtype=object), "sud")
    # documented positive symptom at/before index (sensitivity analysis 6)
    pat["sym_by_index"] = pat["sym_first_ym"] <= pat["index_ym"]
    return pat


# ---- follow-up ----------------------------------------------------------------------
def add_followup(pat, traj, spells):
    """Index episode of care, first discharge, re-presentation, first specific diagnosis."""
    end_admin = RUN.admin_end
    sp = spells.merge(pat[["pid", "index_ym", "index_date"]], on="pid")
    cover = sp[(sp["first_ym"] <= sp["index_ym"]) & (sp["last_ym"] >= sp["index_ym"])]
    # allow a spell starting the month after index (diagnosis on the cusp of acceptance)
    nxt = sp[(sp["first_ym"] == sp["index_ym"] + 1) & ~sp["pid"].isin(cover["pid"])]
    idx = pd.concat([cover, nxt]).drop_duplicates("pid").set_index("pid")
    pat["active_at_index"] = pat["pid"].isin(idx.index)
    pat["index_spell_no"] = pat["pid"].map(idx["spell_no"])
    end = pat["pid"].map(idx["spell_end"])

    # index spell wholly inside the index month: position unknown -> anchor on index date
    single = pat["pid"].map(idx["first_ym"] == idx["last_ym"]).eq(True) & (pat["pid"].map(idx["first_ym"]) == pat["index_ym"])
    a_days = pat["pid"].map(idx["first_active"]).fillna(1).astype(int)
    anchored = pat["index_date"] + pd.to_timedelta(np.round((a_days - 1) * (1 - CFG.SINGLE_MONTH_SPELL_DX_POSITION)), unit="D")
    end = dmin(anchored, pat["index_date"] + pd.offsets.MonthEnd(0)).where(single, end)
    pat["index_spell_single_month"] = single

    still_open = pat["pid"].map(idx["last_ym"]) >= RUN.last_ym
    disc = end.where(~still_open)                                # NaT = still in care at data end
    disc = dmax(disc, pat["index_date"]).where(disc.notna())
    disc = disc.where(disc < end_admin)
    # a 'discharge' produced by death is a death
    by_death = disc.notna() & pat["death_date"].notna() & \
        (pat["death_date"] <= disc + pd.Timedelta(days=CFG.DEATH_AT_DISCHARGE_WINDOW_DAYS))
    pat["discharge_date"] = disc.where(~by_death)

    # diagnosed outside any active spell = not under SLaM care at index = discharged at index
    prev = sp[sp["last_ym"] < sp["index_ym"]].groupby("pid").size()
    na = ~pat["active_at_index"]
    pat.loc[na, "index_spell_no"] = pat.loc[na, "pid"].map(prev).fillna(0)
    pat.loc[na & (pat["index_date"] < end_admin), "discharge_date"] = pat.loc[na, "index_date"]
    pat["immediate_discharge"] = pat["discharge_date"].notna() & (pat["discharge_date"] <= pat["index_date"])

    # Count distinct later spells in (first discharge, death or administrative end].
    later = sp.merge(pat[["pid", "index_spell_no", "discharge_date", "death_date"]], on="pid")
    observed = later[(later["spell_no"] > later["index_spell_no"])
                     & (later["spell_start"] > later["discharge_date"])
                     & (later["spell_start"] <= dmin(later["death_date"], end_admin))]
    starts = observed.groupby("pid")["spell_start"]
    pat["represent_date"] = pat["pid"].map(starts.min())
    pat["n_later_spells"] = pat["pid"].map(starts.size()).fillna(0).astype(int)

    # first subsequent specific diagnosis
    sub = traj[(traj["seq"] > 1) & traj["specific"]].drop_duplicates("pid").set_index("pid")
    pat["spec_date"] = pat["pid"].map(sub["start"])
    pat["spec_dx"] = pat["pid"].map(sub["dx"])
    pat["death_obs"] = pat["death_date"].where(pat["death_date"] <= end_admin)
    return pat


def primary_dataset(pat):
    """The primary analysis set (see primary_sets)."""
    return primary_sets(pat)[1]


def primary_sets(pat):
    """Time from first F29 to first subsequent specific diagnosis, for (everyone, primary set).
    status: 1 transition, 2 discharge, 3 death, 0 still in care at administrative end.

    Everyone: the protocol's set, all first-F29 people who can be followed. The primary set is
    everyone still under SLaM care CFG.MIN_CARE_DAYS after diagnosis (the same people if it is 0)."""
    end_admin = RUN.admin_end
    d = pat[pat["first_dx"] == CFG.INDEX_DX].copy()
    flow(f"PRIMARY: first qualifying diagnosis = {CFG.INDEX_DX}", len(d), "f29")
    if CFG.EXCLUDE_PRIOR_UNQUALIFIED_BIPOLAR_FROM_PRIMARY:
        d = d[~d["prior_unqualified_bipolar"]]
        flow("  no earlier bipolar diagnosis (failing the symptom rule)", len(d), "prior_bipolar")
    d = d[~(d["spec_date"].notna() & (d["spec_date"] <= d["index_date"]))]
    flow("  no specific diagnosis recorded on the same day as the first F29", len(d), "same_day")
    d = d[d["index_date"] < end_admin]
    flow("  of whom: not in active SLaM contact in the month of index diagnosis", (~d["active_at_index"]).sum(), "not_active")
    flow("  of whom: active, but discharged on or before the day of index diagnosis",
         (d["active_at_index"] & d["immediate_discharge"]).sum(), "discharged_at_index")
    if not CFG.INCLUDE_IMMEDIATE_DISCHARGES:
        d = d[~d["immediate_discharge"]]

    t_disc, t_death, t_spec = d["discharge_date"].fillna(FAR), d["death_obs"].fillna(FAR), d["spec_date"].fillna(FAR)
    grace = pd.Timedelta(days=CFG.DISCHARGE_DX_GRACE_DAYS)
    event = t_spec <= dmin(t_disc + grace, t_death, end_admin)
    d["end_date"] = t_spec.where(event, dmin(t_disc, t_death, end_admin))
    d["status"] = np.select([event, (t_death <= t_disc) & (t_death <= end_admin), t_disc <= end_admin], [1, 3, 2], default=0)
    d["time"] = yrs(d["end_date"], d["index_date"])
    d["event"] = (d["status"] == 1).astype(int)
    d["dest"] = d["spec_dx"].where(d["event"] == 1).map(DEST_GROUP)
    d["end_ym"] = ym_of(d["end_date"]).astype(int)
    d = d.reset_index(drop=True)
    days = CFG.MIN_CARE_DAYS
    if not days:
        flow("PRIMARY ANALYSIS SET" + (" (immediate discharges kept with half a day of follow-up)"
                                       if CFG.INCLUDE_IMMEDIATE_DISCHARGES else ""), len(d), "primary")
        return d, d
    flow("  everyone first given F29 who can be followed (sensitivity analysis S8)", len(d), "everyone")
    cut = pd.Timedelta(days=days)
    m = d[d["index_date"] + cut <= end_admin]
    flow(f"  diagnosed at least {days} days before the end of the data", len(m), "late_index")
    care_end = dmin(m["discharge_date"].fillna(FAR), m["death_obs"].fillna(FAR))
    m = m[care_end >= m["index_date"] + cut]
    flow(f"PRIMARY ANALYSIS SET: still under SLaM care {days} days after the first F29 diagnosis",
         len(m), "primary")
    return d, m.reset_index(drop=True)


# ---- helpers used by several analyses -----------------------------------------------
def window_sums(mon, bounds, cols):
    """Sum monthly columns over start_ym <= ym < end_ym. bounds: pid, start_ym, end_ym."""
    m = mon[["pid", "ym"] + cols].merge(bounds[["pid", "start_ym", "end_ym"]], on="pid")
    m = m[(m["ym"] >= m["start_ym"]) & (m["ym"] < m["end_ym"])]
    out = m.groupby("pid")[cols].sum().astype("int64")
    return bounds[["pid"]].merge(out, left_on="pid", right_index=True, how="left").fillna(0).set_index("pid")


def dx_at(traj, pids_dates):
    """Diagnosis held (carried forward) on a date. pids_dates: DataFrame with pid, date."""
    a = pids_dates.assign(date=pd.to_datetime(pids_dates["date"]).astype("datetime64[ns]")).sort_values("date")
    # merge_asof takes the last matching row. Within a patient-date, seq
    # follows the source episode ordinal established by derive_entry.
    t = traj[["pid", "start", "seq", "dx"]].assign(start=traj["start"].astype("datetime64[ns]"))
    t = t.sort_values(["start", "pid", "seq"])
    return pd.merge_asof(a, t, left_on="date", right_on="start", by="pid", direction="backward").set_index("pid")["dx"]


def med_flags(meds, pat):
    """First documented-dose date per treatment outcome, one row per patient."""
    out = pat[["pid"]].set_index("pid")
    # A missing first date can still have dated evidence (the last dose).
    # Compare the earliest and latest possible first date for each endpoint.
    meds = meds.assign(earliest=meds.dose_date.fillna(pd.Timestamp("1800-01-01")),
                       latest=meds.dose_date.fillna(meds.last_dose).fillna(FAR))
    for t, rows in medication_groups(meds).items():
        if t == "ap_2plus":
            drugs = rows.groupby(["pid", "agent"])[["earliest", "latest"]].min()
            # The second drug may differ between the two orderings.
            dates = {}
            for col in drugs:
                ordered = drugs[col].sort_values()
                second = ordered.groupby(level="pid").cumcount().eq(1)
                dates[col] = ordered[second].droplevel("agent")
            extrema = pd.DataFrame(dates)
        else:
            extrema = rows.groupby("pid")[["earliest", "latest"]].min()
        out[f"{t}_date"] = extrema.latest.where(extrema.latest < FAR)
        unknown = extrema.earliest.ne(extrema.latest)
        out[f"{t}_first_unknown"] = out.index.isin(extrema.index[unknown])
    dated_ap = medication_groups(meds)["ap_any"]
    out["n_ap"] = dated_ap.loc[dated_ap.latest.lt(FAR)].groupby("pid").agent.nunique().reindex(out.index, fill_value=0)
    return out.reset_index()


def medication_groups(rows):
    ap = rows[rows["cls"].isin(["ap", "ap_depot"]) & rows.agent.ne("")]
    return {"ap_any": ap, "ap_2plus": ap, "clozapine": ap[ap["agent"].eq("clozapine")],
            "lai": rows[rows["cls"].eq("ap_depot")],
            **{c: rows[rows["cls"].eq(c)] for c in ("lithium", "valproate", "antidepressant", "benzodiazepine")}}


def interval_medication(meds, landmarks):
    """Bounds for a dated dose in [index, landmark], including distinct-drug counts.

    First/last on either boundary proves receipt. Two distinct outside endpoints
    exhaust two mentions. An unlocated additional mention can fall between them.
    Collapse rows within each molecule before counting distinct antipsychotics.
    """
    r = meds.merge(landmarks[["pid", "index_date", "lm_date"]], on="pid")
    first, last = r["dose_date"], r["last_dose"]
    index, end = r["index_date"], r["lm_date"]
    r["certain"] = first.between(index, end) | last.between(index, end)
    overlaps = (first.isna() | first.le(end)) & (last.isna() | last.ge(index))
    # Distinct known extrema occupy two mentions. Equal extrema fix every dose date.
    exhausted = first.notna() & last.notna() & (first.eq(last) | r["mentions"].eq(2).fillna(False))
    r["possible"] = r["certain"] | (overlaps & ~exhausted)

    bounds = pd.DataFrame(index=pd.Index(landmarks["pid"], name="pid"))
    groups = medication_groups(r)
    counts = (groups["ap_any"].groupby(["pid", "agent"])[["certain", "possible"]].max()
              .groupby(level="pid").sum().reindex(bounds.index, fill_value=0))
    for side, flag in [("lo", "certain"), ("hi", "possible")]:
        for t, rows in groups.items():
            if t in ("ap_any", "ap_2plus"):
                bounds[f"{t}_{side}"] = counts[flag] >= (1 if t == "ap_any" else 2)
            else:
                bounds[f"{t}_{side}"] = bounds.index.isin(rows.loc[rows[flag], "pid"])
    bounds["ap_one_only_lo"] = counts["certain"].eq(1) & counts["possible"].eq(1)
    bounds["ap_one_only_hi"] = counts["certain"].le(1) & counts["possible"].ge(1)
    return bounds


def landmark_frames(pat, traj, mon, meds_pt, meds):
    """One frame per landmark (Year 1, Year 4): status, diagnosis held, service use from
    index to landmark, and treatment received by the landmark."""
    out = {}
    mon = mon.assign(bed_excess_month=mon["bed"] > mon["active"], picu_excess_month=mon["picu"] > mon["active"])
    cols = ["bed", "picu", "htt_days", "ed", "mha", "cmht", "adm", "active", "bed_excess_month", "picu_excess_month"]
    m = meds_pt.set_index("pid")
    for nm, months in CFG.LANDMARKS_MONTHS.items():
        L = pat[["pid", "index_date", "index_ym", "first_dx", "first_dx_group", "death_obs", "discharge_date",
                 "active_at_index", "sud", "age_group", "index_in_oasis", "sym_by_index"] + COVARS].copy()
        L["lm_date"] = L["index_date"] + pd.DateOffset(months=months)
        L = L[L["lm_date"] <= RUN.admin_end].copy()               # landmark observable
        L["lm_ym"] = ym_of(L["lm_date"]).astype(int)
        L["dead_by_lm"] = L["death_obs"].notna() & (L["death_obs"] <= L["lm_date"])
        L["discharged_by_lm"] = L["discharge_date"].notna() & (L["discharge_date"] <= L["lm_date"])
        act = mon.loc[mon["active"] > 0, ["pid", "ym"]].merge(L[["pid", "lm_ym"]], left_on=["pid", "ym"], right_on=["pid", "lm_ym"])
        L["active_at_lm"] = L["pid"].isin(act["pid"]) & ~L["dead_by_lm"]
        L["lm_dx"] = L["pid"].map(dx_at(traj, L[["pid"]].assign(date=L["lm_date"].values)))
        L["lm_dx_group"] = L["lm_dx"].map(DX_GROUP)
        dd = L.loc[L["discharged_by_lm"], ["pid", "discharge_date"]].rename(columns={"discharge_date": "date"})
        L["dx_at_discharge"] = L["pid"].map(dx_at(traj, dd)) if len(dd) else None
        su = window_sums(mon, L.assign(start_ym=L["index_ym"], end_ym=L["lm_ym"]), cols)
        for c in cols:
            L[c] = L["pid"].map(su[c]).values
        L["active_years"] = L["active"] / 365.25
        for t in TREATMENTS:
            dt = L["pid"].map(m[f"{t}_date"])
            L[f"rx_{t}"] = (dt.notna() & (dt <= L["lm_date"])).astype(int)
        L["rx_ap_one_only"] = ((L["pid"].map(m["ap_any_date"]) <= L["lm_date"])
                               & ~(L["pid"].map(m["ap_2plus_date"]) <= L["lm_date"])).astype(int)
        out[nm] = L.join(interval_medication(meds, L), on="pid")
    return out
