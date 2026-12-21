# Methods and inputs

## Cohort

The first qualifying diagnosis defined cohort entry (index date). We excluded patients with episodes before January 2007 or a recorded death before entry. Entry via F30, F31 or F39 required a positive psychotic symptom in any fully observed month, including later months. Subsequent bipolar diagnoses counted as specific regardless of symptoms.

Follow-up ended at the earliest of December 2024, the end of diagnosis coverage and the end of reliable activity data. The code checks the last 24 monthly changes in mean daily activity. If activity falls by more than 10% and never recovers to 90% of its previous level, coverage ends in the preceding month.

## Departures from the protocol

| Criterion | [Protocol](https://doi.org/10.64898/2026.10.22.26366201) | Analysis |
| --- | --- | --- |
| OASIS exclusion | OASIS was the sole recorded diagnosing team | OASIS recorded any diagnosis, making sensitivity analysis S5 redundant |
| Primary F29 cohort | All eligible patients | At least 31 days in care and under observation after diagnosis. Sensitivity analysis S8 retained all eligible patients. |
| Route into care | Inpatient or community | Added liaison psychiatry. For unmapped teams, index-month bed days took priority over liaison contacts. We classified the remainder as community care. |

## Primary analysis

Among patients with F29 at entry, we excluded those with an earlier bipolar episode that failed the symptom criterion or a specific diagnosis on the index date. Follow-up began at diagnosis, so specific diagnoses in the first month counted.

Consecutive active months defined care spells. Death within 14 days of estimated discharge took precedence over discharge.

We estimated cumulative incidence of the first subsequent specific diagnosis using Aalen–Johansen, treating discharge and death as competing events. The Kaplan–Meier comparison censored both events.

The cause-specific Cox model used complete cases and adjusted for age at first contact, sex, ethnicity, national deprivation decile, route into care and calendar period. The code repeats the analysis with multiple imputation if missingness exceeds 10% for any covariate in the primary cohort.

[Sensitivity analyses](src/f29/primary.py) examined contact patterns, admissions and symptom timing. The early admission analysis measured bed use in complete months and began follow-up after day 183. An exploratory model capped follow-up at two years for patients with at least two years of potential observation.

## Secondary analyses

One- and four-year comparisons used the last recorded diagnosis in the wider cohort, including patients who returned to care. Each run of months with bed days counted as one admission. Section 136 starts measured detention. We used active time for rates and withheld bed-day rates where bed days exceeded that time.

Medication history included records before diagnosis. First and last documented dose dates bounded exposure between diagnosis and each landmark. Mortality analyses were exploratory.

## Tables and figures

| Outputs | Analysis |
| --- | --- |
| Figures 1–2, Tables 1 and S1A–S3 | Cohort selection, characteristics and time trends |
| Figures 3–5 and S1, Tables 2 and S4–S9 | Diagnostic changes, competing events, Cox models, subgroups and return to care |
| Tables 3 and S10–S14 | Service use, treatment and mortality |
| Figure S2, Tables S15–S20 | Sensitivity analyses and equal follow-up |
| Figures S3–S4, Table S21 | Kaplan–Meier and Aalen–Johansen estimates |

## Inputs

Set `f29.config.CFG.OUT_DIR` to a new directory. Call `f29.run.main(source)` once per process with a [`StudyData`](src/f29/schema.py) object or a callable returning one. Use local integer keys (`pid`), pandas datetimes and `NaT` for missing dates.

| Input | Fields and conventions |
| --- | --- |
| `participants` | One row per `pid`. `dob`, `death_date`, `first_accepted`, `latest_discharge`, `sex`, `ethnicity`. Optional `first_sud_date` for substance use disorder. |
| `episodes` | `pid`, `start`, `epid` (sort in this order), `end`, [`dx`](src/f29/config.py), `team`. Leave unknown teams missing. |
| `services` | Map `site_N` and `oasis_N` tokens to service categories. |
| `months` | One row per person per month, sorted by `pid` and `ym` (12 × year + month − 1). Days (`active`, `bed`, `picu`, `htt_days`), counts (`cmht`, `ed`, `htt_contacts`, `mha`), admission starts (`adm`), English IMD 2015 score (`imd`) and symptom flag (`pos_sym`). |
| `medicines` | `pid`, normalised `agent`, `cls` (`ap`, `ap_depot`, `lithium`, `valproate`, `antidepressant` or `benzodiazepine`), `dose_date`, `last_dose` and dose-qualified `mentions`. |

Set `pos_sym` for any record of delusions, hallucinations, paranoia, passivity, persecution or thought broadcast, insertion or withdrawal. Behavioural activation alone does not qualify. Combine direct and indirect contacts by service and sum ward and intensive care bed days.

## Reproducibility

In CRIS, `verified/paper1-2026-12-21` (`b691a4a`) matched the archived numerical values and displayed results, excluding provenance and file metadata. The run used Python 3.12, two OpenBLAS pools with eight threads each and eight NumExpr threads.

The [count models](src/f29/models.py) use Poisson regression with robust standard errors if neither negative binomial optimiser converges with finite standard errors. Single-thread execution changed some model choices, secondary estimates and confidence intervals.

Record library versions and thread counts. After importing NumPy, `scipy.linalg` and `statsmodels.api`, inspect `threadpoolctl.threadpool_info()` and `numexpr.get_num_threads()`. Matching thread counts alone does not guarantee identical results across systems.

## Disclosure and interpretation

Counts of 1–9 are suppressed, along with linked counts where needed to prevent disclosure by subtraction. Keep restricted data, outputs and logs inside CRIS. Release requires separate approval.

The analyses describe recorded diagnoses and care. They cannot establish symptom onset or causal effects.
