"""
Runs the whole analysis in protocol order and saves the outputs.

    from f29.run import main
    results = main(study)  # StudyData or a zero-argument provider

Output folder (CFG.OUT_DIR):
    00_START_HERE_results_guide.html   open this first: the story, a map and every output explained
    Paper1_tables.xlsx                 every formatted table
    main/ supplementary/ checks/       figures (PNG) and tables (CSV), numbered as in the paper
    technical/                         raw machine-readable tables (as before) and notes.txt

To rebuild only the presentation outputs after changing wording or layout (no re-analysis):
    run.rebuild_outputs(res)
This also works in a fresh kernel or with newer code, as long as only the drawing modules and
the display settings have changed: see reasons_to_rerun. The CRIS notebook uses it to decide
between a full analysis and a redraw.
"""
import copy
import gc
import os

import numpy as np
import pandas as pd

from . import descriptives, derive, models, primary, robustness, secondary
from .config import CFG, COVARS, DRAWING_SETTINGS, LEVELS, RUN
from .report import FLOW, NOTES, cnt, log, note, published_flow, section, suppress_counts
from .schema import StudyData
from .utils import ym_start
from .version import CODE_VERSION, DRAWING_MODULES, NOTEBOOK_MODULES, analysis_hashes


def set_admin_end(ep, mon, meds, res):
    """Administrative end = the earliest of the protocol end and the last date each
    extract can actually observe (diagnoses, monthly activity)."""
    last_ym = int(mon["ym"].max())
    mon_end = ym_start([last_ym])[0] + pd.offsets.MonthEnd(0)
    ep_cut = ep["end"].max()                                   # pipeline right-censoring date
    act_ym, res["00_activity_data_by_month"] = derive.activity_data_end(mon)
    act_end = ym_start([act_ym])[0] + pd.offsets.MonthEnd(0)
    if act_ym < last_ym:
        note(f"Follow-up stops at {act_end.date()}. Recorded active SLaM days drop sharply "
             "from the next month. Continuing would count patients still in care as discharged. "
             "See Check C2 for monthly activity.", title="Activity data look incomplete")
    RUN.admin_end = min(pd.Timestamp(CFG.OBS_END), mon_end, act_end, ep_cut if pd.notna(ep_cut) else mon_end)
    RUN.meds_cutoff = meds[["dose_date", "last_dose"]].max().max()
    RUN.last_ym = min(last_ym, RUN.admin_end.year * 12 + RUN.admin_end.month - 1)
    RUN.period_labels = CFG.PERIOD_LABELS + [f"{CFG.PERIOD_BINS[-2] + 1}-{min(CFG.PERIOD_BINS[-1], RUN.admin_end.year)}"]
    LEVELS["period"], LEVELS["age_group"] = RUN.period_labels, CFG.AGE_LABELS
    LEVELS["service_entry"] = derive.route_levels()
    log(f"  diagnosis extract cut-off {ep_cut.date() if pd.notna(ep_cut) else 'NA'}; monthly data to "
        f"{mon_end.date()}; medication mentions to {RUN.meds_cutoff.date()}")
    if RUN.admin_end < pd.Timestamp(CFG.OBS_END):
        note(f"ADMINISTRATIVE END IS {RUN.admin_end.date()}, earlier than the protocol's {CFG.OBS_END}",
             routine=act_ym < last_ym and RUN.admin_end == act_end)
    if pd.isna(RUN.meds_cutoff):
        note("No dated dose records. Medication timing estimates are unavailable.")
    elif RUN.meds_cutoff < RUN.admin_end:
        note(f"medication extract appears to stop at {RUN.meds_cutoff.date()} (before the administrative end): "
             f"time-to-treatment stops there and interval analyses require a fully covered landmark")


def save_results(res):
    """Raw machine-readable tables (unformatted, full precision) -> technical/."""
    folder = os.path.join(CFG.OUT_DIR, "technical")
    os.makedirs(folder, exist_ok=True)
    tables = {k: v for k, v in res.items() if not k.startswith("_") and isinstance(v, pd.DataFrame)}
    keep_index = lambda v: isinstance(v.index, pd.MultiIndex) or v.index.name is not None   # noqa: E731
    for k, v in tables.items():
        v.to_csv(os.path.join(folder, f"{k}.csv"), index=keep_index(v))
    try:
        with pd.ExcelWriter(os.path.join(folder, "paper1_raw_results.xlsx")) as xw:
            for k, v in tables.items():
                v.to_excel(xw, sheet_name=k[:31], index=keep_index(v))
    except Exception as e:
        note(f"Excel workbook not written ({type(e).__name__}: {e}); CSVs are complete")
    write_notes()
    log(f"\nSaved {len(tables)} raw tables to {folder}")


def write_notes():
    """The run notes (Check C5) as plain text -> technical/notes.txt."""
    folder = os.path.join(CFG.OUT_DIR, "technical")
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, "notes.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(NOTES))


def analysis_settings():
    """Every setting in CFG that can affect the results: all except the display settings
    (config.DRAWING_SETTINGS) and OUT_DIR."""
    return {k: copy.deepcopy(v) for k, v in vars(CFG).items()
            if not k.startswith("_") and k not in DRAWING_SETTINGS and k != "OUT_DIR"}


def run_state():
    """Everything a redraw needs besides the result tables: the values the run worked out
    (RUN, LEVELS), the cohort flow, the run notes, the output folder, and what produced the
    results (code version, analysis-module hashes, analysis settings)."""
    return {"code_version": CODE_VERSION, "analysis_code": analysis_hashes(),
            "settings": analysis_settings(), "out_dir": CFG.OUT_DIR,
            "RUN": {k: copy.deepcopy(v) for k, v in vars(RUN).items() if not k.startswith("_")},
            "LEVELS": copy.deepcopy(LEVELS), "FLOW": copy.deepcopy(FLOW), "NOTES": list(NOTES)}


def _changed(then, now):
    """Keys whose values differ between two dicts (a missing key counts as a change)."""
    def same(a, b):
        try:
            return bool(a == b)
        except (TypeError, ValueError):                 # e.g. arrays: compare their text instead
            return repr(a) == repr(b)
    missing = object()
    return sorted(k for k in set(then) | set(now) if not same(then.get(k, missing), now.get(k, missing)))


def reasons_to_rerun(res):
    """Why the results in `res` can't simply be redrawn with the code and settings now loaded.
    An empty list means a redraw is enough: only the drawing modules (version.DRAWING_MODULES),
    the run notebook's module (version.NOTEBOOK_MODULES) or the display settings
    (config.DRAWING_SETTINGS) have changed, or nothing has."""
    state = (res or {}).get("_run_state")
    if state is None:
        return ["these results were made by code that did not record what produced them"]
    why = []
    code = _changed(state["analysis_code"], analysis_hashes())
    if code:
        why.append(f"the analysis code has changed ({', '.join(code)})")
    if "settings" not in state:
        why.append("these results were made by code that did not record its settings")
    else:
        settings = _changed(state["settings"], analysis_settings())
        if settings:
            why.append(f"settings that affect the analysis have changed ({', '.join(settings)})")
    return why


def restore_run_state(state):
    for k, v in state["RUN"].items():
        setattr(RUN, k, copy.deepcopy(v))
    if "out_dir" in state:                               # redraw into the results' own folder
        CFG.OUT_DIR = state["out_dir"]
    LEVELS.clear()
    LEVELS.update(copy.deepcopy(state["LEVELS"]))
    FLOW[:] = copy.deepcopy(state["FLOW"])
    NOTES[:] = list(state["NOTES"])


def rebuild_outputs(res):
    """Figures, formatted tables, workbook and results guide from an existing result dict.

    The run state saved with the results is restored first (including the output folder),
    so this also works in a fresh kernel or after loading newer code. It refuses if anything
    that affects the analysis has changed since it ran: see reasons_to_rerun."""
    res.pop("_paper_archive", None)
    if not CFG.MAKE_GUIDE:
        return None
    state = res.get("_run_state")
    if state is None:
        note("these results were made by code that did not save its run state: the outputs use the state "
             "now in memory, and could not be checked against the analysis code")
    else:
        why = reasons_to_rerun(res)
        if why:
            raise RuntimeError(
                f"Nothing was redrawn: {'; '.join(why)} since these results were made (analysis ran with "
                f"{state['code_version']}, the code now loaded is {CODE_VERSION}). Run the analysis again. "
                f"Between an analysis and a redraw, only the drawing modules ({', '.join(DRAWING_MODULES)}), "
                f"the run notebook's module ({', '.join(NOTEBOOK_MODULES)}) and the display settings "
                f"({', '.join(DRAWING_SETTINGS)}) may change.")
        restore_run_state(state)
        if CODE_VERSION != state["code_version"]:
            note(f"Outputs drawn with code version {CODE_VERSION}; the analysis ran with {state['code_version']}", routine=True)
    from . import book
    ctx = {"res": res, "d": res["_primary"], "pat": res["_patients"], "lms": res["_landmarks"]}
    archive = os.path.join(CFG.OUT_DIR, book.PAPER_ARCHIVE)
    if os.path.isfile(archive):
        os.remove(archive)  # invalidate the previous generated package before rebuilding
    out = book.build(ctx)
    if state is not None:
        res["_paper_archive"] = book.paper_archive(ctx, out)
    write_notes()
    return out


def imputation_required(max_missing):
    """Strictly above the prespecified threshold in the primary analysis population."""
    return max_missing > CFG.MI_THRESHOLD or CFG.MI_FORCE


def main(source):
    """Analyse validated canonical data. A provider can stream and log during loading."""
    FLOW.clear()
    NOTES.clear()
    np.random.seed(CFG.SEED)
    res = {}
    RUN.code_version = CODE_VERSION
    note(f"Analysis run with code version {CODE_VERSION}", routine=True)

    with section("Loading"):
        study = source() if callable(source) else source
        if not isinstance(study, StudyData):
            raise TypeError("Expected StudyData or a provider returning StudyData.")
        study.validate()
        cohort, ep, meds = study.participants, study.episodes, study.medicines
        mon, lookup = study.months, study.services
        del study, source
        set_admin_end(ep, mon, meds, res)

    with section("Cohort derivation"):
        symptom_check, oasis_check = {}, {}
        pat, traj = derive.derive_entry(ep, mon, cohort, symptom_check, oasis_check)
        res["00_symptom_window"] = pd.DataFrame([symptom_check])
        res["00_oasis_check"] = derive.oasis_table(oasis_check["records"])          # Check C6
        mon = mon[mon["pid"].isin(pat["pid"]) & (mon["ym"] <= RUN.last_ym)].reset_index(drop=True)
        gc.collect()
        bed = mon["bed"] > 0
        excess = mon["bed"] > mon["active"]
        res["00_bed_day_check"] = pd.DataFrame([{
            "months_with_beds_above_active_days": cnt(excess.sum()),
            "months_with_beds_but_zero_active_days": cnt((bed & mon["active"].eq(0)).sum()),
            "patients_with_beds_above_active_days": cnt(mon.loc[excess, "pid"].nunique())}])
        if excess.any():
            note("Some patient-months contain more bed days than active-care days. "
                 "See technical/00_bed_day_check.csv and 00_landmark_bed_check.csv.", title="Bed-day exposure")
        spells = derive.build_spells(mon)
        pat = derive.add_covariates(pat, mon, lookup)
        pat = derive.add_followup(pat, traj, spells)
        meds_pt = derive.med_flags(meds, pat)
        everyone, d = derive.primary_sets(pat)
        miss = pat[COVARS].isna().mean().mul(100).round(1).rename("pct_missing_full_cohort").to_frame()
        miss["pct_missing_primary_F29"] = d[COVARS].isna().mean().mul(100).round(1)
        res["00_missingness"] = miss.rename_axis("covariate")
        # Check C4: each service type in the team lookup (and the fallback) by the route it gave
        res["00_service_entry_source"] = suppress_counts(pd.crosstab(pat["service_entry_source"], pat["service_entry"]))

    with section("Descriptives"):
        pat["first_group3"] = np.select([pat["first_dx"] == CFG.INDEX_DX, ~pat["first_specific"]],
                                        ["F29", "Other non-specific"], "Specific")
        pat["first_class"] = np.where(pat["first_specific"], "Specific", "Non-specific")
        pat["first_label"] = descriptives.s1_label(pat["first_dx"])
        s1_columns = list(dict.fromkeys(descriptives.s1_label(pd.Series(CFG.NONSPECIFIC + CFG.SPECIFIC))))
        # one set: the three describe the same patients, each grouping nested in the next, and
        # Table S2 gives the first diagnoses of each year
        tables, counts, year_table, t1_masks = descriptives.table1(pat, [
            ("first_group3", ["F29", "Other non-specific", "Specific"], "By first diagnosis group"),
            ("first_class", ["Non-specific", "Specific"], "By class of first diagnosis"),
            ("first_label", s1_columns, "By first diagnosis")], d, everyone)
        res["01_table1_main"], res["01_table1_by_class"], res["01_table1_by_first_dx"] = tables
        res["_primary_counts"] = counts
        res.update(descriptives.trends(pat, traj, mon, year_table))

    with section("Primary analysis"):
        pr = primary.primary_analysis(d, "Primary")
        res["03_primary_summary"] = pr["summary"]
        if "cox" in pr and pr["cox"]["PH_test_p"].lt(0.05).any():
            res["03_primary_cox_by_followup"] = models.cox_by_followup(d, COVARS, pr["cox"])
            note("The proportional-hazards test flagged one or more terms (p < 0.05). "
                 "See the estimates by follow-up period below and the age-stratified model in Table S5.",
                 title="Primary Cox model")
        for key, name in [("cox", "adjusted"), ("cox_unadjusted", "unadjusted"), ("cox_age_stratified", "age_stratified")]:
            if key in pr:
                res[f"03_primary_cox_{name}"] = pr[key]
        window = primary.equal_window_cox(d)
        if window is not None:
            res["03_primary_cox_equal_window"] = window
        # Figure 3's numbers, masked as one set with Table 2; the CIF table shows the same masks
        res["04_primary_risk_table"] = risk = primary.risk_table(d, pr["summary"].iloc[0])
        res["04_primary_cumulative_incidence"] = pr["cif"].assign(n_at_risk=pr["cif"]["years"].map(risk["at_risk"]))
        res["_curves_primary"] = pr["_curves"]
        res["_km_primary"] = pr["_km"]
        res["_km_outcomes_primary"] = pr["_km_outcomes"]
        res["05_destinations"], res["05_time_to_first_discharge"], res["05_time_to_first_discharge_logrank"] = \
            primary.destination_table(d, pat, counts, everyone)

    with section("Landmark (Year 1 / Year 4) secondary outcomes"):
        lms = derive.landmark_frames(pat, traj, mon, meds_pt, meds)
        res.update(secondary.landmark_tables(lms))
        res["07_representation"] = secondary.representation_table(pat)
        res["09_time_to_treatment"] = secondary.time_to_treatment(pat, meds_pt)
        res["09_time_to_treatment_cox"] = secondary.treatment_cox(pat, meds_pt)
        res["11_mortality_rates"], res["11_mortality_cox"] = secondary.mortality_analysis(pat, lms)

    with section("Subgroup analyses"):
        res["12_subgroups"], res["12_subgroup_models"] = primary.subgroup_analyses(d, mon, counts)

    with section("Sensitivity analyses"):
        sens_sum, sens_cox, sens_cif = [pr["summary"]], [pr.get("cox")], [pr["cif"]]
        subsets = primary.sensitivity_sets(pat, d, mon, lms, everyone)
        res["_sensitivity_skipped"] = []           # named in Figure S2 and Table S15
        for lab, ids in subsets.items():
            x = everyone[everyone["pid"].isin(ids)]          # everyone holds the primary set
            if len(x) < 5 * CFG.MIN_CELL or 0 < abs(len(d) - len(x)) < CFG.MIN_CELL:
                note(f"This analysis leaves too few patients or removes fewer than {CFG.MIN_CELL}. "
                     "Reporting the difference could disclose a small count.", title=f"Sensitivity analysis omitted — {lab}")
                res["_sensitivity_skipped"].append(lab)
                continue
            log(f"  {lab}: n={len(x):,d}")
            r = primary.primary_analysis(x, lab, verbose=False)
            sens_sum.append(r["summary"])
            sens_cox.append(r.get("cox"))
            sens_cif.append(r["cif"])

    with section("Secondary sensitivity analyses at 1 and 4 years"):
        res.update(robustness.landmark_results(lms, mon, res))
        res["14_symptom_followup"] = robustness.symptom_followup(pat, meds_pt, res)

    with section("Multiple imputation and sensitivity results"):
        worst = d[COVARS].isna().mean().max()
        if imputation_required(worst):
            log(f"  multiple imputation (max covariate missingness {100 * worst:.1f}%; {CFG.MI_M} datasets)")
            try:
                sens_cox.append(models.mice_cox(d, COVARS, "MICE (multiple imputation)"))
            except Exception as e:
                note(f"MICE failed: {type(e).__name__}: {e}")
        else:
            note(f"MICE not run: max covariate missingness {100 * worst:.1f}% <= {100 * CFG.MI_THRESHOLD:.0f}%", routine=True)
        res["13_sensitivity_summary"] = pd.concat(sens_sum, ignore_index=True)
        res["_sensitivity_counts"] = primary.sensitivity_counts(d, pat, lms, subsets, res["13_sensitivity_summary"],
                                                                everyone)
        res["13_sensitivity_cox"] = pd.concat([c for c in sens_cox if c is not None], ignore_index=True)
        # No at-risk column: nothing reads it, and the numbers at risk in a subset subtracted
        # from those in the primary set (04_primary_risk_table) could leave a count of 1-9.
        res["13_sensitivity_cumulative_incidence"] = pd.concat(sens_cif, ignore_index=True).drop(columns="n_at_risk")

    with section("Table 1: the F29 primary analysis set by first outcome"):
        # Masked last, against every count the outputs above print, so it changes none of their masks.
        s6 = next((v for k, v in res["_sensitivity_counts"].items() if str(k).startswith("S6 ")), None)
        res["01_table1_f29_by_outcome"], res["01_table1_f29_left_out"] = descriptives.f29_tables(
            pat, d, everyone, t1_masks, pr["summary"].iloc[0], s6)
        del t1_masks
        res["00_flow"] = published_flow(FLOW)          # masked; the flow diagram reads report.FLOW
        res["_patients"], res["_primary"], res["_landmarks"] = pat, d, lms
        res["_everyone"] = everyone
        res["_run_state"] = run_state()

    with section("Presentation outputs"):
        try:
            rebuild_outputs(res)
        except Exception as e:
            note(f"presentation outputs failed: {type(e).__name__}: {e} - raw tables are still saved; fix and call "
                 f"run.rebuild_outputs(res)")

    with section("Save technical outputs"):
        save_results(res)

    return res
