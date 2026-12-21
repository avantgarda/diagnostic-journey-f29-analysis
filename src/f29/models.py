"""
Statistical models. Each function is a thin wrapper around a published package; the
wrappers only (1) select complete cases, (2) withhold estimates that would rest on
fewer than 10 patients (CRIS disclosure rule), (3) return a tidy table, and (4) write any
warning a package raises while fitting to the run notes, under the model's label, rather
than discarding it.

    Cox proportional hazards + PH test   lifelines        CoxPHFitter, proportional_hazard_test
                                         (+ scipy)        rankdata, for the test's time rank
    Cumulative incidence (Aalen-Johansen) scikit-survival  cumulative_incidence_competing_risks
    Kaplan-Meier median and curve        lifelines        KaplanMeierFitter, median_survival_times
    Negative binomial (NB2) with offset  statsmodels      formula.api.negativebinomial(exposure=)
    Logistic regression                  statsmodels      formula.api.logit
    Multiple imputation (MICE)           miceforest       ImputationKernel (LightGBM models)

Categorical covariates are pandas Categoricals whose first level is the reference
(config.LEVELS), so model formulas need no contrast coding. Every model table has the
same columns: model, term, measure (HR / IRR / OR), estimate, CI_low, CI_high, p, n.
"""
import re

import numpy as np
import pandas as pd

from .config import CFG, VAR_LABELS
from .report import capture_warnings, note, note_warnings, noting_warnings

_TERM = re.compile(r"^(\w+)\[T\.(.+)\]$")


def _label(term, x):
    """'ethnicity[T.Black]' -> 'Ethnicity: Black vs White'."""
    m = _TERM.match(term)
    if not m:
        return VAR_LABELS.get(term, term)
    var, level = m.groups()
    return f"{VAR_LABELS.get(var, var)}: {level} vs {x[var].cat.categories[0]}"


def _prepare(df, cols, covs, outcome, label, binary, both=False, min_n=0):
    """Complete cases; for binary outcomes, omit category levels with <10 patients with
    (and, if both=True, without) the outcome; for counts, omit levels in which no patient
    had the outcome. Returns None if too little data remain."""
    x = df[cols].dropna().copy()
    complete = len(x)
    cats = [c for c in covs if isinstance(x[c].dtype, pd.CategoricalDtype)]
    for c in cats:
        x[c] = x[c].cat.remove_unused_categories()
        g = x.groupby(c, observed=True)[outcome].agg(["sum", "size"])
        if binary:
            bad = g.index[(g["sum"] < CFG.MIN_CELL) | (both & (g["size"] - g["sum"] < CFG.MIN_CELL))]
        else:
            # A level with no events has no finite rate ratio: its estimate heads for zero and
            # the fit cannot converge. Its patients then add nothing to the likelihood, so
            # leaving them out gives the same estimates for everything else. The note says
            # "too few", as for binary outcomes, so that no note states a count.
            bad = g.index[g["sum"] == 0]
        if len(bad):
            lost_reference = c == "dxg" and CFG.INDEX_DX in bad
            if lost_reference:
                title = label.replace("by dx", "by diagnosis")
                reason = "with or without the outcome" if both else "with the outcome"
                # In the secondary sensitivity grid each unavailable contrast
                # is already marked in the table. Summarise repeated notebook
                # warnings while keeping every labelled reason in the run log.
                summary = ("secondary sensitivity fits without F29 (Tables S18–S19)"
                           if label.startswith(("Main ", "S1 ", "S3 ", "S4 ", "S5 ", "S6 ", "S7 ")) else None)
                note(f"Comparisons against F29 are unavailable. The model omitted "
                     f"{', '.join(bad)} because there were too few patients {reason}.", title=title, summary=summary)
            else:
                note(f"[{label}] {c}={list(bad)}: too few patients with{' or without' if both else ''} "
                     "the outcome - these patients are omitted from this model", summary="sparse-level omissions")
            x = x[~x[c].isin(bad)].copy()
            x[c] = x[c].cat.remove_unused_categories()
    ev = int(x[outcome].sum()) if binary else CFG.MIN_CELL
    # A count model is sized on every complete case: the patients of a level without events
    # never informed the other estimates, so leaving them out does not make the fit smaller.
    n = len(x) if binary else complete
    if n < min_n or x.empty or ev < CFG.MIN_CELL or (both and len(x) - ev < CFG.MIN_CELL):
        note(f"[{label}] not fitted: too few patients or outcome events",
             summary=None if label.startswith("Primary:") else "fits skipped for sparse data")
        return None
    return x


def _tidy(label, x, measure, coef, lo, hi, p, **extra):
    """One row per term: exp(coefficient) and 95% CI. Estimates with absurdly wide CIs
    (separation / sparse data) are withheld."""
    keep = coef.index != "Intercept"
    with np.errstate(over="ignore"):
        t = pd.DataFrame({"model": label, "term": [_label(k, x) for k in coef.index[keep]], "measure": measure,
                          "estimate": np.exp(coef[keep].values), "CI_low": np.exp(lo[keep].values),
                          "CI_high": np.exp(hi[keep].values), "p": p[keep].values, "n": len(x), **extra})
    unstable = ~np.isfinite(t["CI_high"]) | (t["CI_high"] / t["CI_low"].clip(lower=1e-300) > 1e4)
    if unstable.any():
        note(f"[{label}]: {int(unstable.sum())} unstable estimate(s) withheld (sparse data)")
        t.loc[unstable, ["estimate", "CI_low", "CI_high", "p"]] = np.nan
    return t


# ---- Cox proportional hazards (lifelines) -------------------------------------------
def _fit_cph(x, covs, time="time", event="event", strata=None, label=None):
    """CoxPHFitter with a formula. With label=None warnings are left to the caller."""
    from lifelines import CoxPHFitter
    fit = CoxPHFitter().fit
    args, kw = (x, time, event), dict(formula=" + ".join(covs), strata=strata)
    return fit(*args, **kw) if label is None else noting_warnings(label, fit, *args, **kw)


def _event_time_rank(durations, events, _weights):
    """Time transform for the proportional-hazards test: the rank of each event time among
    all event times, ties averaged (as R's survival::cox.zph does with transform = "rank").

    Not lifelines' own "rank", which is np.cumsum(events) in the fitted model's row order.
    That is a time rank only when the rows are sorted by time. In a stratified model they
    are sorted by stratum first, so the test picked up stratum membership, not time, and
    the p-values changed with the order of the strata. Rows without an event are not used
    by the test (NaN here). Unweighted, like every model in this package."""
    from scipy.stats import rankdata
    ev = np.asarray(events, dtype=bool)
    out = np.full(len(durations), np.nan)
    out[ev] = rankdata(np.asarray(durations, dtype=float)[ev], method="average")
    return pd.Series(out, index=durations.index)      # lifelines needs a Series here


def cox(df, covs, label, time="time", event="event", strata=None):
    """Cox model -> hazard ratios, plus the Grambsch-Therneau test of proportional
    hazards (rank of event times; see _event_time_rank) for each term."""
    from lifelines.statistics import proportional_hazard_test
    x = _prepare(df, list(covs) + [time, event] + ([strata] if strata else []), covs, event, label,
                 binary=True, min_n=5 * len(covs))
    if x is None:
        return None
    if strata:
        # lifelines groups by the strata column without saying observed=, which pandas 2.x
        # warns about for Categoricals; plain values give the same strata without the warning.
        x[strata] = x[strata].astype(object)
    try:
        cph = _fit_cph(x, covs, time, event, [strata] if strata else None, label=label)
    except Exception as e:                                   # separation / collinearity
        note(f"[{label}] failed: {type(e).__name__}: {str(e)[:100]}")
        return None
    s = cph.summary
    t = _tidy(label, x, "HR", s["coef"], s["coef lower 95%"], s["coef upper 95%"], s["p"], events=int(x[event].sum()))
    try:
        ph = noting_warnings(f"{label} (PH test)", proportional_hazard_test, cph, x, time_transform=_event_time_rank)
        t["PH_test_p"] = ph.summary["p"].reindex(s.index).values
    except Exception as e:
        note(f"[{label} (PH test)] failed: {type(e).__name__}: {str(e)[:100]}")
        t["PH_test_p"] = np.nan
    return t


def logrank(durations, groups, events, label):
    """Log-rank test that the time to an event is the same in every group (lifelines'
    multivariate_logrank_test); people with no group (NaN) are left out."""
    from lifelines.statistics import multivariate_logrank_test
    keep = pd.Series(groups).notna().to_numpy()
    g = pd.Series(groups)[keep].astype(str).to_numpy()
    r = noting_warnings(label, multivariate_logrank_test, np.asarray(durations, float)[keep], g,
                        np.asarray(events, int)[keep])
    return {"comparison": label, "groups": len(set(g)), "statistic": r.test_statistic,
            "df": r.degrees_of_freedom, "p": r.p_value}


def cox_by_followup(df, covs, adjusted):
    """Exploratory adjusted HRs for PH-flagged terms, conditional on still being at risk."""
    terms = adjusted.loc[adjusted["PH_test_p"].lt(.05), "term"].tolist()
    rows = []
    if not terms:
        return pd.DataFrame()
    for start, end, period in [(0, 1, "First year"), (1, 4, "Years 1–4"), (4, np.inf, "After year 4")]:
        label = f"Primary PH follow-up ({period})"
        x = df.loc[df["time"] > start, [*covs, "time", "event"]].copy()
        x["event"] = x["event"].where(x["time"] <= end, 0)
        x["time"] = x["time"].clip(upper=end) - start
        # Dropping one sparse category can make another sparse in this interval.
        while True:
            before = len(x)
            x = _prepare(x, list(x.columns), covs, "event", label, binary=True, min_n=5 * len(covs))
            if x is None or len(x) == before:
                break
        estimates = {}
        if x is not None:
            try:
                fit = _fit_cph(x, covs, label=label).summary
                table = _tidy(label, x, "HR", fit["coef"], fit["coef lower 95%"],
                              fit["coef upper 95%"], fit["p"])
                estimates = table.set_index("term").to_dict("index")
            except Exception as e:
                note(f"[{label}] failed: {type(e).__name__}: {str(e)[:100]}")
        # Match the full contrast, including its reference, even if a level was removed.
        for term in terms:
            result = estimates.get(term, {})
            rows.append({"term": term, "period": period,
                         **{col: result.get(col, np.nan) for col in ("estimate", "CI_low", "CI_high", "p")}})
    return pd.DataFrame(rows)


# ---- count and binary outcomes (statsmodels) ----------------------------------------
def negbin(df, y, covs, label, exposure):
    """NB2 regression of a count with log(exposure) offset -> incidence rate ratios.
    NB2 starts from the Poisson fit. If NB2 does not converge (usually no overdispersion, so
    NB2 reduces to Poisson), that Poisson GLM, with robust standard errors, is reported
    instead and labelled as such."""
    import statsmodels.api as sm
    import statsmodels.formula.api as smf
    x = _prepare(df[df[exposure] > 0], [y, exposure] + list(covs), covs, y, label, binary=False,
                 min_n=10 * (len(covs) + 2))
    if x is None:
        return None
    formula = f"{y} ~ " + " + ".join(covs)
    try:
        poisson = noting_warnings(label, smf.glm(formula, x, family=sm.families.Poisson(), exposure=x[exposure]).fit,
                                  cov_type="HC0")
    except Exception as e:
        note(f"[{label}] failed: {type(e).__name__}: {str(e)[:100]}")
        return None
    # statsmodels' own start for alpha is a moment estimate that divides by the fitted mean
    # twice, so it is huge when expected counts are small. From there Newton moves away from
    # the maximum, and BFGS tries steps big enough to overflow. Start instead at the Poisson
    # coefficients and alpha = 0.05, the lowest start statsmodels itself uses.
    start = np.r_[poisson.params.values, 0.05]
    rejected = []
    for method in ("newton", "bfgs"):
        try:
            r, caught = capture_warnings(smf.negativebinomial(formula, x, exposure=x[exposure]).fit,
                                 start_params=start, method=method, maxiter=1000, disp=0)
        except Exception as exc:
            rejected.append(f"{method}: {type(exc).__name__}")
            continue
        # A fit that did not converge, or whose Hessian could not be inverted (statsmodels
        # warns about both), is rejected here; those warnings are why the next method is tried.
        if r.mle_retvals.get("converged", False) and np.isfinite(r.bse).all():
            note_warnings(label, caught)
            ci = r.conf_int().drop("alpha")
            return _tidy(label, x, "IRR", r.params.drop("alpha"), ci[0], ci[1], r.pvalues.drop("alpha"),
                         method=f"NB2 MLE ({method}; alpha={r.params['alpha']:.2f})")
        reason = "non-finite standard errors" if r.mle_retvals.get("converged", False) else "did not converge"
        rejected.append(f"{method}: {reason}")
    note(f"[{label}] NB2 fit rejected ({', '.join(rejected)}); using the Poisson GLM with robust SEs",
         summary="Poisson fallback attempts")
    ci = poisson.conf_int()
    return _tidy(label, x, "IRR", poisson.params, ci[0], ci[1], poisson.pvalues,
                 method="Poisson GLM, robust SE (NB2 did not converge)")


def logit(df, y, covs, label):
    """Logistic regression of a binary outcome -> odds ratios."""
    import statsmodels.formula.api as smf
    x = _prepare(df, [y] + list(covs), covs, y, label, binary=True, both=True, min_n=10 * (len(covs) + 1))
    if x is None:
        return None
    try:
        r = noting_warnings(label, smf.logit(f"{y} ~ " + " + ".join(covs), x).fit, disp=0, maxiter=200)
    except Exception as e:
        note(f"[{label}] failed: {type(e).__name__}: {str(e)[:100]}")
        return None
    if not (r.mle_retvals.get("converged", False) and np.isfinite(r.bse).all()):
        note(f"[{label}] not reported: the logistic regression did not converge (usually separation: "
             f"a group in which everyone, or no one, has the outcome)")
        return None
    ci = r.conf_int()
    return _tidy(label, x, "OR", r.params, ci[0], ci[1], r.pvalues, method="logistic MLE")


# ---- cumulative incidence with competing risks (scikit-survival) --------------------
def cif_curves(time, status, label="cumulative incidence"):
    """Aalen-Johansen cumulative incidence for every event type in `status` (0 = censored),
    with log-log 95% CIs. Tied times are handled exactly. Returns a frame indexed by time
    with columns est_k, lo_k, hi_k for each event code k present."""
    from sksurv.nonparametric import cumulative_incidence_competing_risks
    status = np.asarray(status, int)
    codes = sorted(set(status) - {0})
    if not codes:
        return pd.DataFrame()
    consecutive = np.where(status > 0, np.searchsorted(codes, status) + 1, 0)   # sksurv needs codes 1..k
    t, est, ci = noting_warnings(label, cumulative_incidence_competing_risks, consecutive, np.asarray(time, float),
                      conf_type="log-log")
    cols = {}
    for i, k in enumerate(codes, start=1):
        cols.update({f"est_{k}": est[i], f"lo_{k}": ci[i, 0], f"hi_{k}": ci[i, 1]})
    return pd.DataFrame(cols, index=t)


def cif_table(time, status, label, causes=None, times=None):
    """Cumulative incidence (%) with 95% CIs at fixed times. Times at which fewer than
    10 patients remain at risk are not reported. Returns (table, curves)."""
    causes = causes or {1: "Transition to specific diagnosis", 2: "Discharge", 3: "Death"}
    time = np.asarray(time, float)
    curves = cif_curves(time, status, label=f"{label}: cumulative incidence" if label else "cumulative incidence")
    rows = []
    for k, name in causes.items():
        for t in CFG.CIF_TIMES_YEARS if times is None else times:
            at_risk = int((time >= t).sum())
            if t > time.max() or at_risk < CFG.MIN_CELL:
                continue
            upto = curves.loc[:t]
            vals = [upto[f"{c}_{k}"].iloc[-1] if f"est_{k}" in upto and len(upto) else np.nan for c in ("est", "lo", "hi")]
            rows.append({"group": label, "outcome": name, "years": t, "n": len(time), "n_at_risk": at_risk,
                         "cum_incidence_pct": 100 * np.nan_to_num(vals[0]), "CI_low": 100 * vals[1], "CI_high": 100 * vals[2]})
    return pd.DataFrame(rows), curves


# ---- Kaplan-Meier median (lifelines) ------------------------------------------------
def km_median(time, event, label):
    from lifelines import KaplanMeierFitter
    from lifelines.utils import median_survival_times, qth_survival_times
    if len(time) < CFG.MIN_CELL or 0 < np.sum(event) < CFG.MIN_CELL:
        return {"group": label, "n": len(time) if len(time) >= CFG.MIN_CELL else f"<{CFG.MIN_CELL}",
                "events": f"<{CFG.MIN_CELL}"}
    km = KaplanMeierFitter().fit(time, event)
    ci = median_survival_times(km.confidence_interval_)
    fin = lambda v: v if np.isfinite(v) else np.nan       # noqa: E731  NaN = median not reached
    # Quartiles of the time to the event: the times by which a quarter and three quarters have had it
    # (survival 0.75 and 0.25). Blank if the curve never falls that far. lifelines' own percentile()
    # does the same, but always warns that it approximates from survival_function_: for
    # Kaplan-Meier, a step function known exactly at every observed time, nothing is approximated
    # (lifelines' median, above, reads the same table in the same way).
    return {"group": label, "n": len(time), "events": int(np.sum(event)),
            "KM_median_years": fin(km.median_survival_time_), "CI_low": fin(ci.iloc[0, 0]),
            "CI_high": fin(ci.iloc[0, 1]), "median_reached": bool(np.isfinite(km.median_survival_time_)),
            "KM_q1_years": fin(qth_survival_times(0.75, km.survival_function_)),
            "KM_q3_years": fin(qth_survival_times(0.25, km.survival_function_))}


def km_curve(time, event, label):
    """Kaplan-Meier: the probability of no event yet, with every other way of leaving follow-up
    treated as censoring, and lifelines' 95% CI (exponential Greenwood, i.e. log-log). Returns a
    frame indexed by time with columns est, lo, hi, or an empty frame if there are fewer than
    MIN_CELL people or events. Figures stop it where fewer than MIN_CELL remain at risk, as for
    every curve."""
    from lifelines import KaplanMeierFitter
    if len(time) < CFG.MIN_CELL or np.sum(event) < CFG.MIN_CELL:
        return pd.DataFrame(columns=["est", "lo", "hi"])
    km = noting_warnings(label, KaplanMeierFitter().fit, np.asarray(time, float), np.asarray(event, int))
    ci = km.confidence_interval_
    return pd.DataFrame({"est": km.survival_function_.iloc[:, 0].values, "lo": ci.iloc[:, 0].values,
                         "hi": ci.iloc[:, 1].values}, index=km.survival_function_.index.values)


# ---- multiple imputation (miceforest + lifelines, pooled by Rubin's rules) ----------
def rubin_pool(estimates, variances):
    """Rubin's rules (Rubin 1987) for m sets of log-scale estimates. No maintained Python
    package pools arbitrary model output (statsmodels' pooling is internal to its own
    MICE class), so the standard formulas are applied directly."""
    from scipy import stats
    q, u = np.asarray(estimates), np.asarray(variances)
    m = q.shape[0]
    qbar, ubar, b = q.mean(0), u.mean(0), q.var(0, ddof=1)
    total = ubar + (1 + 1 / m) * b
    df = (m - 1) * (1 + ubar / ((1 + 1 / m) * b + 1e-12)) ** 2
    se, tcrit = np.sqrt(total), stats.t.ppf(0.975, df)
    return {"est": qbar, "lo": qbar - tcrit * se, "hi": qbar + tcrit * se,
            "p": 2 * stats.t.sf(np.abs(qbar / se), df), "fmi": (1 + 1 / m) * b / total}


def mice_cox(df, covs, label, time="time", event="event"):
    """Cox model after multiple imputation by chained equations (miceforest). The
    imputation model includes all covariates, the event indicator, follow-up time and the
    Nelson-Aalen cumulative hazard (White & Royston, Stat Med 2009)."""
    import miceforest as mf
    from lifelines import NelsonAalenFitter
    x = df[list(covs) + [time, event]].reset_index(drop=True).copy()
    x["cumhaz"] = NelsonAalenFitter().fit(x[time], x[event]).cumulative_hazard_at_times(x[time]).values
    # Only the final completed datasets are used, so do not keep every iteration's models and
    # candidate values (the default): that storage triggers ~1,200 pandas PerformanceWarnings and
    # does not change the imputations (checked: identical pooled estimates either way).
    kernel = noting_warnings(f"{label}: imputation", mf.ImputationKernel, x, num_datasets=CFG.MI_M,
                             save_all_iterations_data=False, random_state=CFG.SEED)
    noting_warnings(f"{label}: imputation", kernel.mice, CFG.MI_ITER)
    # one note per distinct warning across all imputed datasets, not one per dataset
    fits = noting_warnings(label, lambda: [
        _fit_cph(kernel.complete_data(dataset=i).drop(columns="cumhaz"), covs, time, event) for i in range(CFG.MI_M)])
    terms = fits[0].params_.index
    pool = rubin_pool([f.params_.reindex(terms).values for f in fits],
                      [f.standard_errors_.reindex(terms).values ** 2 for f in fits])
    s = {k: pd.Series(v, index=terms) for k, v in pool.items()}
    t = _tidy(label, kernel.complete_data(dataset=0), "HR", s["est"], s["lo"], s["hi"], s["p"],
              events=int(x[event].sum()), imputations=CFG.MI_M)
    t["n"], t["FMI"] = len(x), pool["fmi"]
    return t
