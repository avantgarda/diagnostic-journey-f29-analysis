# How to read and run the analysis

## Population and estimands

The planned observation window is January 2007 through December 2024. The code takes the earliest available end across diagnosis coverage, activity data and the planned window. It checks the last 24 monthly transitions for a drop in mean daily activity exceeding 10% with no recovery to 90% of the prior level. Such a drop ends follow-up at the preceding month. This prevents a loss of recording from being counted as mass discharge.

The first qualifying diagnosis is established from ordered episodes. Patients with a legacy pre-window diagnosis or death before entry are excluded. Entry via F30/F31 or F39 requires a positive psychotic symptom in an observable complete month. The default allows later documentation. A later bipolar diagnosis counts as specific regardless of that entry restriction. A diagnosis recorded by an OASIS team at any time in the qualifying record excludes the patient. This broadens the protocol exclusion of patients whose only recorded diagnosing team was OASIS. The data establish who recorded a diagnosis, not every contact.

The F29 analysis excludes an earlier unqualified bipolar episode and a specific diagnosis on the index date. The primary population must still be under observation and in care 31 days after diagnosis, inclusive. This restriction was introduced after the protocol. Time starts on the diagnosis date, and specific diagnoses during that first month count. S8 restores the broader eligible population. These estimates are conditional on remaining in care, and cannot describe all first F29 presentations.

Successive active months approximate care spells. Death within 14 days after estimated discharge takes precedence over that discharge. The first subsequent specific diagnosis competes with discharge and death. Aalen–Johansen estimates cumulative incidence. Kaplan–Meier estimates a hypothetical risk when competing exits are censored. Cause-specific Cox models estimate associations among people still at risk. The adjustment set includes age at first contact, sex, ethnicity, national deprivation decile, route and calendar period. Liaison forms a third route alongside inpatient and community care. Missing team classifications use bed days, then liaison activity in the index month. Complete cases enter the main model. Multiple imputation is a sensitivity analysis when the largest primary covariate missingness strictly exceeds 10%.

The one- and four-year comparisons start with the wider qualifying cohort. Diagnosis is carried forward. People who return can be in care at a landmark. New runs of bed months approximate admissions. Section 136 starts are the available detention measure. Rate models use active time and withhold affected bed-day rates when recorded bed days exceed exposure. Count models attempt negative binomial regression and can fall back to robust Poisson regression. Medication history through a landmark differs from dose evidence confined to the interval after diagnosis. First and last dose dates provide bounds on uncertain interval exposure.

## Output map

| Exhibits | Analysis |
| --- | --- |
| Figures 1–2, Table 1, S1A–C, S2–3 | Flow, population characteristics, changes over calendar time |
| Figures 3–5, Table 2, S4–9 | Competing exits, diagnoses, primary models, subgroups, discharge and return |
| Table 3, S10–14 | Landmark service use, medicines, adjusted comparisons, first documented doses and mortality |
| Figures S1–2, S15–19 | Subgroups, restricted populations, dose bounds and secondary sensitivities |
| Figures S3–4, S20–21 | Equal follow-up analysis and comparison with Kaplan–Meier |

The primary sensitivity sets address active time, contact at four years, contact frequency, admissions, symptom timing, continuous care and the broader eligible cohort. The OASIS sensitivity S5 is redundant under the broader exclusion. The early inpatient subgroup starts after day 183 and uses exposure in complete months. The additional equal-window model imposes two years of potential follow-up and caps observation there.

## In-memory input contract

Call `f29.run.main(study)` once per fresh process with a `f29.schema.StudyData` object or a callable returning one. Set `f29.config.CFG.OUT_DIR` to a new directory. All dates use pandas datetimes with missing dates represented by NaT. Use arbitrary integer participant keys local to the run. The linked objects remain sensitive even after removal of original identifiers.

| Object | Fields and meaning |
| --- | --- |
| participants | One row per pid. dob, death_date, first_accepted, latest_discharge, sex and ethnicity. Optional first_sud_date records the first qualifying comorbidity. An absent field means unknown status. |
| episodes | pid, dx from the diagnosis dictionary, epid for tie ordering, start, end and team. Sort by pid, start, epid. Unknown teams are missing. |
| services | A dictionary from opaque site_N or oasis_N tokens to broad service categories. The prefix identifies a specialist diagnosing team. |
| months | One row per pid and ym, ordered by both. ym is year times 12 plus month minus one. active, bed, picu and htt_days are day counts. cmht, ed, htt_contacts and mha are counts. adm marks the first bed month after a gap. imd is the English 2015 score. pos_sym is Boolean. |
| medicines | pid, agent (normalised name), cls (ap, ap_depot, lithium, valproate, antidepressant or benzodiazepine), dose_date, last_dose and mentions for dose-qualified records. |

During preparation, combine positive symptom indicators across sources using any positive count for delusions, hallucinations including subtypes, paranoia, passivity, persecution or thought broadcast, insertion or withdrawal. Behavioural activation alone does not qualify. Combine direct and indirect contacts within each service and sum general and intensive bed days. See [schema.py](src/f29/schema.py) for the reductions, including singleton dose handling. The adapter handles source formatting, linkage, label translation and local data-quality checks.

## Disclosure and interpretation

Counts of 1–9 are hidden. Linked counts may also be hidden to prevent recovery by subtraction across exhibits. Zero, missing, suppressed and omitted values have different meanings. The guide explains model-specific exclusions, uncertainty and denominator changes. The estimates describe recorded diagnoses and care. They do not establish symptom onset or causal effects.
