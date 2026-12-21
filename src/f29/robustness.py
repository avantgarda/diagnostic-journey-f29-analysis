"""Secondary robustness analyses using only information available by each landmark."""
import numpy as np
import pandas as pd

from . import models, secondary
from .config import CFG, COVARS, DX_GROUP, DX_GROUP_ORDER, RUN, SERVICE_OUTCOMES, TREATMENTS, VAR_LABELS
from .derive import window_sums
from .primary import contact_intensity_set
from .utils import as_cat, dmin, ym_of

MEDICINES = {"ap_one_only": "Exactly one antipsychotic", **TREATMENTS}
STATUS = {"discharged_by_lm": "Discharged by landmark", "dead_by_lm": "Died by landmark",
          "active_at_lm": "In care at landmark"}


def landmark_sets(landmark, nm, mon):
    """S5 retains an OASIS entrant at four years if alive, active and holding a study diagnosis.
    It runs only under the protocol's OASIS rule: under OASIS_RULE = "any" the main cohort
    already has no one with a diagnosis recorded by OASIS."""
    keep_oasis = landmark.active_at_lm & landmark.lm_dx_group.isin(DX_GROUP_ORDER) if nm == "Y4" else False
    last_month = landmark.lm_ym - 1
    # A monthly total cannot be split at a mid-month death.
    death_end = ym_of(landmark.death_obs) - (~landmark.death_obs.dt.is_month_end).astype(int)
    last_month = np.minimum(last_month, death_end.fillna(last_month).astype(int))
    frequent = contact_intensity_set(mon, landmark.assign(end_ym=last_month))
    days, starts = landmark.active.copy(), landmark.adm.copy()
    before = landmark.loc[last_month.lt(landmark.lm_ym - 1)]
    if len(before):
        use = window_sums(mon, before.assign(start_ym=before.index_ym, end_ym=last_month.loc[before.index] + 1),
                          ["active", "adm"])
        days.loc[before.index] = before.pid.map(use.active)
        starts.loc[before.index] = before.pid.map(use.adm)
    sets = {"S5": ~landmark.index_in_oasis | keep_oasis, "S6": landmark.sym_by_index,
            "S1": days.ge(365), "S3": landmark.pid.isin(frequent),
            "S4": starts.ge(CFG.MIN_ADMISSIONS), "S7": ~landmark.discharged_by_lm}
    if CFG.OASIS_RULE != "only":
        del sets["S5"]
    return sets


def population_status(total, included):
    if included < 5 * CFG.MIN_CELL:
        return "Withheld"
    if total - included < CFG.MIN_CELL:
        return "No separate estimate"
    return ""


def prevalence_band(lower, upper, n):
    """Outward bands for nested/overlapping populations. Never publish their exact counts
    or a point percentage. Every bin includes at least MIN_CELL possible numerators."""
    if n < 2 * CFG.MIN_CELL:
        return "Withheld"
    # Work in tenths of a percentage point. Also retain a margin around both
    # endpoints so a band cannot resolve a suppressed small difference from an
    # exact historical count, a larger denominator or a pool of diagnosis groups.
    width = next(w for w in (1, 5, 10, 20, 50, 100, 200, 250, 500) if n * w >= 1000 * CFG.MIN_CELL)
    margin = CFG.MIN_CELL - 1

    def bin_start(count):
        return min(1000 - width, (1000 * count // (width * n)) * width)

    left = bin_start(max(0, lower - margin))
    right = bin_start(min(n, upper + margin)) + width
    return f"{left / 10:g}–{right / 10:g}%"


def group_rows(frame, col):
    yield "All", frame
    for group in DX_GROUP_ORDER:
        yield group, frame.loc[frame[col].eq(group)]


def estimates(fit):
    if fit is None or fit.empty:
        return {}
    group_terms = fit[fit.term.str.startswith(VAR_LABELS["dxg"] + ": ") & fit.term.str.endswith(" vs F29")]
    return {r.term.split(": ", 1)[1].removesuffix(" vs F29"): (r.estimate, r.CI_low, r.CI_high)
            for r in group_terms.itertuples() if np.isfinite(r.estimate)}


def model_rows(rows, nm, sensitivity, view, outcome, measure, fit=None, reason=""):
    effects = estimates(fit)
    for group in DX_GROUP_ORDER:
        if group == "F29":
            continue
        est, lo, hi = effects.get(group, (np.nan, np.nan, np.nan))
        rows.append(dict(landmark=nm, sensitivity=sensitivity, view=view, outcome=outcome,
                         group=group, measure=measure, estimate=est, low=lo, high=hi,
                         status=reason or ("" if group in effects else "Unavailable")))


def landmark_status(landmark, keep, nm, label):
    rows = []

    def add(group, population, flag, outcome, defining=False):
        g = population.loc[keep]
        skip = population_status(len(population), len(g)) if label != "Main" else ""
        count = int(flag.loc[g.index].sum())
        result = "Defines restriction" if defining else skip or prevalence_band(count, count, len(g))
        rows.append(dict(landmark=nm, sensitivity=label, outcome=outcome, group=group, result=result))

    held = landmark.lm_dx_group
    exited = landmark.dx_at_discharge.map(DX_GROUP)
    for group, all_g in group_rows(landmark, "first_dx_group"):
        for var, title in STATUS.items():
            add(group, all_g, landmark[var], title, label == "S7" and var == "discharged_by_lm")
        for diagnosis in DX_GROUP_ORDER:
            add(group, all_g.loc[landmark.active_at_lm], held.eq(diagnosis), "In care, holding " + diagnosis)
            add(group, all_g.loc[landmark.discharged_by_lm], exited.eq(diagnosis),
                "At first discharge, holding " + diagnosis, label == "S7")
    return rows


def interval_results(eligible, keep, nm, label):
    """Describe all active, medication-covered patients. Model only fully classified outcomes."""
    bounds, ratios = [], []
    rx = eligible.loc[keep]
    for col, view in secondary.landmark_views(nm):
        for group, all_g in group_rows(eligible, col):
            if group == "All" and col == "lm_dx_group":
                continue
            g = all_g.loc[keep]
            skip = population_status(len(all_g), len(g)) if label != "Main" else ""
            for var, name in MEDICINES.items():
                band = skip or prevalence_band(int(g[var + "_lo"].sum()), int(g[var + "_hi"].sum()), len(g))
                bounds.append(dict(landmark=nm, sensitivity=label, view=view, outcome=name, group=group, result=band))

        covs = COVARS + ["dxg"]
        complete = rx.assign(dxg=as_cat(rx[col], "dxg")).dropna(subset=covs)
        n_base = len(eligible.dropna(subset=COVARS + [col]))
        for var, name in MEDICINES.items():
            reason = population_status(n_base, len(complete)) if label != "Main" else ""
            fit = None
            if not reason:
                if complete.empty:
                    reason = "No eligible complete cases"
                elif complete[var + "_lo"].ne(complete[var + "_hi"]).any():
                    reason = "Interval timing unresolved"
                else:
                    fit = models.logit(complete.assign(receipt=complete[var + "_lo"].astype(int)),
                                       "receipt", covs, f"{label} {nm} | {name} within interval | by {view}")
            model_rows(ratios, nm, label, view, name + " (index to landmark)", "OR", fit, reason)

    return bounds, ratios


def landmark_results(lms, mon, main):
    bounds, status, ratios = [], [], []
    for nm, landmark in lms.items():
        restrictions = {"Main": landmark.pid.notna(), **landmark_sets(landmark, nm, mon)}
        active = landmark.active_at_lm
        service = active & landmark.active_years.gt(0)
        covered = active & landmark.lm_date.le(RUN.meds_cutoff)
        full_models = main.get("10_secondary_models", pd.DataFrame(columns=["model"]))
        for label, keep in restrictions.items():
            # Discharge and death use the full observable cohort, including re-referrals.
            status.extend(landmark_status(landmark, keep, nm, label))

            # As in the main analysis: medicine models use everyone active, rate models those
            # with some time under care, so each is checked against its own Main population.
            a = landmark.loc[active & keep]
            restricted = {False: population_status(int(service.sum()), int((service & keep).sum())),
                          True: population_status(int(active.sum()), len(a))} if label != "Main" else {False: "", True: ""}
            excluded = {o for o in ("bed", "picu") if landmark.loc[active & keep, f"{o}_excess_month"].gt(0).any()}
            if label == "S4":
                excluded.add("adm")
            if label == "Main":
                fits = full_models
            elif all(restricted.values()):
                fits = pd.DataFrame(columns=["model"])
            else:
                parts = secondary.landmark_models(a, nm, excluded, prefix=label + " ")
                fits = pd.concat(parts, ignore_index=True) if parts else pd.DataFrame(columns=["model"])
            for col, view in secondary.landmark_views(nm):
                prefix = "" if label == "Main" else label + " "
                for var, name in {**SERVICE_OUTCOMES, **TREATMENTS}.items():
                    historical = var in TREATMENTS
                    title = name + " (historical dose record)" if historical else name
                    reason = restricted[historical]
                    if var in excluded:
                        reason = "Defines restriction" if var == "adm" else "Inconsistent bed days"
                    fit = fits[fits.model.eq(f"{prefix}{nm} | {name} | by {view}")]
                    model_rows(ratios, nm, label, view, title, "OR" if historical else "IRR", fit, reason)
            bounds_rows, med_models = interval_results(landmark.loc[covered], keep, nm, label)
            bounds.extend(bounds_rows)
            ratios.extend(med_models)

            # Exploratory mortality is prospective from the landmark; deaths on/before it
            # cannot enter this risk set. Use the same eligibility and time scale as S14.
            alive = active & landmark.lm_date.lt(RUN.admin_end)
            q = landmark.loc[alive & keep]
            view = f"dx held at {nm}"
            reason = population_status(int(alive.sum()), len(q)) if label != "Main" else ""
            fit = None
            if label == "Main":
                mort = main["11_mortality_cox"]
                fit = mort[mort.model.eq("All-cause mortality | " + view)] if not mort.empty else None
            elif not reason:
                q = q.assign(dxg=as_cat(q.lm_dx_group, "dxg"), event=q.death_obs.notna().astype(int),
                             time=(dmin(q.death_obs, RUN.admin_end) - q.lm_date).dt.days / 365.25)
                fit = models.cox(q, COVARS + ["dxg"], f"{label} mortality | {view}")
            model_rows(ratios, nm, label, view, "Death after landmark", "HR", fit, reason)
    return {"14_interval_medication": pd.DataFrame(bounds), "14_landmark_status": pd.DataFrame(status),
            "14_landmark_comparisons": pd.DataFrame(ratios)}


def symptom_followup(pat, meds_pt, main):
    """S6 is known at baseline, so it also applies to the non-landmark follow-up analyses.
    Reuse their risk sets and estimators. Publish no nested patient or event counts."""
    rows = []
    subset = pat.loc[pat.sym_by_index]
    skip = population_status(len(pat), len(subset))
    for label, cohort in (("Main", pat), ("S6", subset)):
        prior = label == "Main"
        reason = "" if prior else skip
        rep = main["07_representation"] if prior or reason else secondary.representation_table(cohort)
        cif = main["09_time_to_treatment"] if prior or reason else secondary.time_to_treatment(cohort, meds_pt)
        mort = main["11_mortality_cox"] if prior or reason else secondary.mortality_analysis(cohort, {}, prefix="S6 ")[1]
        for group, all_g in group_rows(pat, "first_dx_group"):
            g = all_g if prior else all_g.loc[all_g.sym_by_index]
            discharged = g.dropna(subset=["discharge_date"])
            base = all_g.discharge_date.notna().sum()
            omit = reason or (population_status(base, len(discharged)) if not prior else "")
            rep_g = rep.loc[rep.first_dx_group.eq(group)] if not rep.empty else rep
            returned = discharged.represent_date.notna()
            for title, numerator in [("Returned after first discharge", returned.sum()),
                                     ("Two or more later spells", discharged.n_later_spells.ge(2).sum())]:
                rows.append(dict(analysis="After first discharge", sensitivity=label, group=group, outcome=title,
                                 result=omit or prevalence_band(int(numerator), int(numerator), len(discharged))))
            for col, title in [("years from discharge to re-presentation among re-presenters, median (IQR)",
                                "Years to return among returners, median (IQR)"),
                               ("KM median years to re-presentation (blank = not reached)", "Kaplan–Meier median years to return"),
                               ("subsequent episodes of care among re-presenters, median (IQR)", "Later spells among returners, median (IQR)")]:
                val = rep_g.iloc[0][col] if len(rep_g) else np.nan
                if pd.isna(val):
                    val = "Unavailable"
                elif isinstance(val, float):
                    val = f"{val:.2f}"
                rows.append(dict(analysis="After first discharge", sensitivity=label, group=group, outcome=title,
                                 result=omit or val))
        base_cif = main["09_time_to_treatment"]
        base_n = (base_cif.set_index(["outcome", "group", "years"]).n.to_dict() if not base_cif.empty else {})
        for r in cif.itertuples():
            # A masked S13 eligibility split has no public incidence estimate.
            # Coarsen new nested comparisons; retain the estimator's underlying risk-set guard.
            pct = r.cum_incidence_pct
            result = "Unavailable"
            if np.isfinite(pct) and isinstance(r.n, (int, np.integer)) and r.n_at_risk >= CFG.MIN_CELL:
                risk = int(r.n_at_risk)
                scaled = np.clip(pct, 0, 100) * risk / 100
                result = prevalence_band(int(np.floor(scaled)), int(np.ceil(scaled)), risk)
            if not prior and result not in ("Unavailable", "Withheld"):
                baseline = base_n.get((r.outcome, r.group, r.years))
                if isinstance(baseline, (int, np.integer)):
                    result = population_status(baseline, r.n) or result
                else:
                    result = "Withheld"
            rows.append(dict(analysis="First documented dose since index (competing risks)", sensitivity=label,
                             group=r.group, outcome=f"{r.outcome}, {r.years} year" + ("s" if r.years != 1 else ""), result=reason or result))
        fit = mort[mort.model.str.endswith("All-cause mortality | dx at first presentation")] if not mort.empty else None
        effects = estimates(fit)
        for group in DX_GROUP_ORDER[1:]:
            val = effects.get(group)
            rows.append(dict(analysis="From first diagnosis", sensitivity=label, group=group, outcome="Adjusted mortality HR vs F29",
                             result=reason or (f"{val[0]:.2f} ({val[1]:.2f}–{val[2]:.2f})" if val else "Unavailable")))
    return pd.DataFrame(rows)
