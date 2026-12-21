"""
Study settings, code lists and labels.

Edit CFG before calling run.main(). Every protocol choice the extract cannot support
directly is marked "ASSUMPTION" so it can be found and changed in one place.
RUN holds values that are only known once the data are loaded (filled in by run.py).
"""
import numpy as np


class CFG:
    # ---- files ------------------------------------------------------------------
    STUDY_LABEL = "Paper 1"
    OUT_DIR = "./Results/Paper1/"

    # ---- observation window -----------------------------------------------------
    OBS_START = "2007-01-01"
    OBS_END = "2024-12-31"   # administrative end; shortened automatically if an extract stops earlier

    # ---- diagnostic classification (protocol, "Diagnostic Classification") -------
    SPECIFIC = ["F20", "F21", "F22", "F24", "F25", "Manic_bipolar", "Affective_psychosis"]
    NONSPECIFIC = ["F29", "F28", "Affective_unspecified", "F23", "Substance_psychosis"]
    NEEDS_SYMPTOM_FOR_ENTRY = ["Manic_bipolar", "Affective_unspecified"]   # F30/F31, F39
    INDEX_DX = "F29"

    # Positive psychotic symptoms that satisfy the entry criterion (protocol list).
    # Behavioural/activation symptoms (aggression, agitation, arousal, hostility,
    # irritability) deliberately do NOT count.
    # ASSUMPTION: 'ever' = symptom documented at any time in the observation period
    # (sensitivity analysis 6 applies the stricter 'at or before index' rule).
    # 'by_dx' = symptom required by the month of the F30/F31/F39 diagnosis.
    ENTRY_SYMPTOM_WINDOW = "ever"
    # ASSUMPTION: a patient with an earlier F30/F31 episode that failed the symptom rule
    # is not a "first presentation" F29 and is removed from the primary cohort.
    EXCLUDE_PRIOR_UNQUALIFIED_BIPOLAR_FROM_PRIMARY = True
    OASIS_REGEX = r"^oasis_"   # authorised data providers encode the specialist flag in the team token
    # PROTOCOL DEPARTURE (8 Dec 2026, after the review of the results): "any"
    # leaves out anyone with a diagnosis recorded by an OASIS team, as OASIS sees people before
    # psychosis is established. The protocol's rule is "only": leave out people whose every
    # recorded team is OASIS, and run S5 (first diagnosis not made by OASIS). Under "any" there is
    # no S5, as the main cohort already meets it. The extract records only diagnosing teams, so
    # this means a diagnosis recorded by OASIS, not any contact with OASIS.
    OASIS_RULE = "any"

    # ---- service entry (route into care) ----------------------------------------
    # ASSUMPTION: the extract has no "first accepted team". Service entry = service type
    # of the team recording the index diagnosis (team -> lookup); where unmapped,
    # inpatient if any SLaM bed day in the calendar month of the index diagnosis, else
    # liaison if any of LIAISON_FALLBACK_COLUMNS is positive that month, else community.
    INPATIENT_SERVICE_TYPES = ["Acute Inpatient", "PICU"]
    INPATIENT_SERVICE_REGEX = r"(?i)inpatient|ward|picu"
    # PROTOCOL DEPARTURE (8 Dec 2026, asked for after the review of the results): the protocol
    # has two routes, inpatient and community. Liaison is a third. [] gives the protocol's two,
    # with liaison teams counted as community as before. Add "Place of Safety" (section 136
    # suites) to count those as liaison too, with "mha" (section 136 starts) in the fallback.
    LIAISON_SERVICE_TYPES = ["Liaison Psychiatry"]
    # Monthly counts that mark liaison for a team not in the lookup: "ed" = SLaM A&E liaison
    # and crisis assessment unit contacts (data specification, emergency contacts).
    LIAISON_FALLBACK_COLUMNS = ["ed"]

    # ---- covariates -------------------------------------------------------------
    AGE_BINS = [-np.inf, 25, 35, 45, np.inf]
    AGE_LABELS = ["<25", "25-34", "35-44", ">=45"]
    PERIOD_BINS = [2006, 2012, 2018, 2024]       # by year of index diagnosis; the last label
    PERIOD_LABELS = ["2007-2012", "2013-2018"]   # is built at run time from the data end
    # ASSUMPTION: the extract holds the IMD 2015 *score*, not the decile. These nine national
    # score cut-points (ascending) give national deciles: a score at or above the k-th from the
    # top is in decile k, so decile 1 is the most deprived 10% of areas in England. None gives
    # cohort-internal deciles. Public reference values, not CRIS results: worked out on 14 Dec
    # 2026 from the gov.uk English indices of deprivation 2015, File 7 (CSV, 9,783,456 bytes,
    # SHA-256 4e385b6f...b76234), as half a thousandth below the lowest score in each of deciles
    # 9 to 1, so that scores stored as float32 (input schema) still fall on the right side. They put
    # 32,840 of England's 32,844 areas (LSOAs) in their official decile, and all 733 in Lambeth,
    # Southwark, Lewisham and Croydon. The other 4 share a 3-decimal score with an area in the
    # next decile (gov.uk ranked unrounded scores) and go one decile more deprived.
    IMD_NATIONAL_DECILE_CUTS = (5.6725, 8.3725, 11.0155, 13.9235, 17.3975, 21.4335, 26.7535, 33.8805, 44.5735)
    IMD_NATIONAL_SCORE_RANGE = (0.477, 92.601)   # File 7's lowest and highest IMD 2015 scores

    # ---- follow-up / discharge --------------------------------------------------
    # ASSUMPTION: no referral/discharge spell table. Episodes of SLaM care are rebuilt
    # from monthly active days: a spell = consecutive calendar months with >0 active days;
    # discharge = estimated last active day of the spell.
    DEATH_AT_DISCHARGE_WINDOW_DAYS = 14   # discharge within N days before death = death
    DISCHARGE_DX_GRACE_DAYS = 0           # dx recorded <= N days after est. discharge still counts
    # Patients diagnosed outside an active spell, or discharged on/before the index date
    # (liaison / place-of-safety assessments), have no follow-up.
    # True  = keep as immediate discharges (half a day of follow-up)
    # False = drop them (reported as sensitivity analysis S8 either way)
    # Only matters when MIN_CARE_DAYS is 0: a one-month rule removes them anyway.
    INCLUDE_IMMEDIATE_DISCHARGES = True
    # ASSUMPTION and protocol departure (14 Dec 2026, asked for by the team's senior clinician):
    # the primary analysis set keeps only people still under SLaM care this many days after their
    # first F29 diagnosis. Their episode of care has not ended by discharge or death by then, and
    # the diagnosis is at least this long before the end of the data. Time still runs from the
    # diagnosis, so no one in the set is discharged or dies in the first month; specific diagnoses
    # in that month count. The rule applies to the F29 outcome analyses (Figures 3-5, Table 2,
    # Figures S1, S3 and S4, Tables S5, S6, S20 and S21, sensitivity analyses S1-S7). Table 1,
    # the trends, Table 3 and the landmark tables, and Tables S8 and S9 keep everyone: they
    # compare groups, or describe discharge itself. Sensitivity analysis S8 repeats the primary
    # analysis on everyone first given F29 (the protocol's set). 0 restores the protocol.
    MIN_CARE_DAYS = 31
    # ASSUMPTION: when the whole index spell lies inside one calendar month, its position
    # in that month is unknown. 0 = diagnosis on its first day, 1 = on its last, 0.5 = middle.
    SINGLE_MONTH_SPELL_DX_POSITION = 0.5
    # ASSUMPTION: active contact plus a carried-forward study diagnosis is the available
    # proxy for continued psychosis-spectrum care in the Year 4 OASIS sensitivity.
    # Landmark medication coverage ends at the latest observed dose-qualified date.
    LANDMARKS_MONTHS = {"Y1": 12, "Y4": 48}
    EARLY_ADMISSION_LANDMARK_DAYS = 183
    CIF_TIMES_YEARS = [0.5, 1, 2, 4, 5, 10]
    # EXPLORATORY CHECK (not in the protocol; added 8 Dec 2026): the primary adjusted Cox model
    # again, with every calendar period given the same follow-up. Only people diagnosed at least
    # this many years before the data end are kept, and everyone is followed for at most this
    # long (Table S20). It tests whether shorter follow-up explains the latest period's lower HR.
    EQUAL_WINDOW_YEARS = 2

    # ---- sensitivity analyses ---------------------------------------------------
    MIN_CONTACTS_PER_YEAR = 12
    COUNT_BED_DAYS_AS_CONTACTS = True     # an inpatient day counts as a clinical contact
    MIN_ADMISSIONS = 2
    MI_THRESHOLD = 0.10                   # run multiple imputation if any covariate exceeds this
    MI_FORCE = False
    MI_M = 20                             # imputed datasets
    MI_ITER = 10                          # MICE iterations

    # ---- reporting --------------------------------------------------------------
    MIN_CELL = 10                         # CRIS: counts 1..9 are suppressed
    SEED = 23095
    # Presentation outputs (results guide, formatted tables, annotated figures)
    MAKE_GUIDE = True
    FIGURE_TEXT = True          # title, "who is included" and notes printed on each figure;
                                # set False for journal versions (legends go in the manuscript)
    FIGURE_FORMATS = ("png",)   # add "pdf" for vector copies
    FIGURE_MAX_YEARS = 10       # x-axis limit for curves
    DATA_LABEL = ""             # e.g. "SYNTHETIC DATA - layout check only"; printed on every output


# Settings that only change how finished results are drawn. A redraw may use new values of
# these; a change to any other setting (except OUT_DIR) means the analysis must be run again
# (run.reasons_to_rerun). Only add a setting here if no analysis module reads it.
DRAWING_SETTINGS = ("MAKE_GUIDE", "FIGURE_TEXT", "FIGURE_FORMATS", "FIGURE_MAX_YEARS", "DATA_LABEL")


class RUN:
    """Filled in by run.main() once the extracts are loaded."""
    admin_end = None      # pd.Timestamp: end of follow-up actually observable
    last_ym = None        # last month index (year*12 + month-1) used
    meds_cutoff = None    # last documented-dose date in the medication extract
    period_labels = None  # calendar-period labels, last one ending at the data end
    code_version = None   # version of the code that ran the analysis (see version.py)


# ---- diagnoses -----------------------------------------------------------------------
DX_LABEL = {
    "F20": "Schizophrenia (F20)", "F21": "Schizotypal disorder (F21)",
    "F22": "Delusional disorder (F22)", "F23": "Acute and transient psychotic disorder (F23)",
    "F24": "Induced delusional disorder (F24)", "F25": "Schizoaffective disorder (F25)",
    "F28": "Other non-organic psychotic disorders (F28)",
    "F29": "Unspecified non-organic psychosis (F29)",
    "Manic_bipolar": "Bipolar disorder (F30/F31)",
    "Affective_psychosis": "Psychotic depression (F32.3/F33.3)",
    "Affective_unspecified": "Unspecified mood disorder (F39)",
    "Substance_psychosis": "Substance-induced psychotic disorder (F1x.5)",
}
DX_CANON = {k.lower(): k for k in DX_LABEL}
# Collapsed groups used as the exposure in regression models (F29 = reference)
DX_GROUP = {
    "F29": "F29", "F23": "Other non-specific", "F28": "Other non-specific",
    "Affective_unspecified": "Other non-specific", "Substance_psychosis": "Other non-specific",
    "F20": "Schizophrenia", "F25": "Schizoaffective", "Manic_bipolar": "Bipolar",
    "Affective_psychosis": "Psychotic depression",
    "F21": "Other specific", "F22": "Other specific", "F24": "Other specific",
}
DX_GROUP_ORDER = ["F29", "Other non-specific", "Schizophrenia", "Schizoaffective", "Bipolar",
                  "Psychotic depression", "Other specific"]
DEST_GROUP = {"F20": "Schizophrenia (F20)", "F25": "Schizoaffective disorder (F25)",
              "Manic_bipolar": "Bipolar disorder (F30/F31)",
              "Affective_psychosis": "Psychotic depression (F32.3/F33.3)",
              "F21": "Other specific (F21/F22/F24)", "F22": "Other specific (F21/F22/F24)",
              "F24": "Other specific (F21/F22/F24)"}

# ---- demographics --------------------------------------------------------------------
ETHNICITY_ORDER = ["White", "Black", "Asian", "Mixed", "Other"]

# Categorical variables: the FIRST level is the reference category in every model.
LEVELS = {
    "sex": ["Female", "Male"],
    "ethnicity": ETHNICITY_ORDER,
    "service_entry": ["Community", "Inpatient", "Liaison"],    # set at run time (route_levels)
    "sud": ["No", "Yes"],
    "age_group": CFG.AGE_LABELS,
    "dxg": DX_GROUP_ORDER,
    "early_admission": ["No", "Yes"],
    # "period" is added at run time (see RUN.period_labels)
}

# Adjustment set for every adjusted model (protocol, "Primary Statistical Model")
COVARS = ["age10", "sex", "ethnicity", "imd_decile", "service_entry", "period"]

# Plain-English names of the model covariates (figures and formatted tables)
VAR_PLAIN = {"age10": "Age at first SLaM contact (per 10 years older)",
             "imd_decile": "Area deprivation (per decile less deprived)",
             "sex": "Sex", "ethnicity": "Ethnicity", "service_entry": "Route into care at diagnosis",
             "period": "Year of first F29 diagnosis", "sud": "Recorded substance-use disorder",
             "age_group": "Age group at first SLaM contact", "early_admission": "Inpatient bed use in complete months"}
LEVEL_PLAIN = {"Community": "Community team", "Inpatient": "Inpatient ward", "Liaison": "Liaison psychiatry",
               "No": "No", "Yes": "Yes"}

VAR_LABELS = {
    "age10": "Age (per 10 years)", "imd_decile": "IMD decile (per decile; 1 = most deprived)",
    "sex": "Sex", "ethnicity": "Ethnicity", "service_entry": "Service entry",
    "period": "Calendar period", "sud": "Comorbid substance use", "age_group": "Age group",
    "dxg": "Diagnosis group", "early_admission": "Inpatient bed use in complete months",
}

# ---- outcomes -----------------------------------------------------------------
TREATMENTS = {"ap_any": "Any antipsychotic", "ap_2plus": ">=2 distinct antipsychotics",
              "clozapine": "Clozapine", "lai": "Long-acting injectable antipsychotic",
              "lithium": "Lithium", "valproate": "Valproate",
              "antidepressant": "Antidepressant", "benzodiazepine": "Benzodiazepine"}

SERVICE_OUTCOMES = {"bed": "Total bed days", "adm": "Inpatient admissions (approx.)",
                    "htt_days": "HTT days", "picu": "PICU bed days", "ed": "ED liaison contacts",
                    "mha": "Section 136 starts", "cmht": "CMHT contacts"}
