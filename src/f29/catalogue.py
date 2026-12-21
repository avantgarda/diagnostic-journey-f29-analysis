"""
The results catalogue: every output in the order of the paper's story, with the words
that make it readable on its own. Edit the wording here; book.py renders it.

Each output has
    id, tier         'Figure 3' / 'Table S5' ...; 'main', 'supplementary' or 'checks'
    section          which part of the story it belongs to (SECTIONS)
    paper            where it goes in the manuscript
    file             file name (without extension) in the tier's folder
    make             figure function name (figures.py) or table builder (present.py)
    title, question  what it is, and the question it answers
    who              exactly which patients it includes
    shows            what is in it, in plain English
    read             how to read it (bullets)
    notes            numbered footnotes, printed on figures and under tables
    keys             headline numbers quoted in the guide (optional)

Text in {braces} is filled in from present.facts() when the outputs are built.
"""

# Plain-English names of the seven diagnosis groups, used in every figure and table.
GROUP_LABEL = {"F29": "F29 (unspecified psychosis)",
               "Other non-specific": "Other non-specific (F23, F28, F39, F1x.5)",
               "Schizophrenia": "Schizophrenia (F20)", "Schizoaffective": "Schizoaffective disorder (F25)",
               "Bipolar": "Bipolar disorder (F30/F31)", "Psychotic depression": "Psychotic depression (F32.3/F33.3)",
               "Other specific": "Other specific (F21, F22, F24)"}
# Plain-English names of the sensitivity analyses (keyed by their prefix)
SENS_LABEL = {"Primary": "Main analysis (primary analysis set)",
              "S1": "Under SLaM care for at least 12 months after diagnosis",
              "S2": "Still under SLaM care at 4 years",
              "S3": "At least 12 clinical contacts in every year of follow-up",
              "S4": "At least 2 inpatient admissions",
              "S5": "First diagnosis not made by the OASIS at-risk service",
              "S6": "Psychotic symptom recorded by the month of diagnosis",
              "S7": "Never discharged during follow-up",
              "S8": "Excluding people with no follow-up (discharged on the day)",
              "S8 everyone": "Everyone first given F29, including people whose care ended within {days} days",
              "MICE": "Missing characteristics filled in by multiple imputation"}


STORY = [
    ("cohort", "{n_cohort} people had a first diagnosis of a psychosis-spectrum disorder, or of an affective disorder "
               "with psychotic symptoms, recorded in SLaM between {start} and {end}; {n_f29} of them ({pct_f29}) were "
               "first given F29, unspecified non-organic psychosis.", "Figure 1, Table S1A"),
    ("trends", "F29 went from {f29_first_y0} of first diagnoses in {trend_y0} to {f29_first_y1} in {trend_y1}; among "
               "everyone under SLaM care at the end of each year, from {f29_ye_y0} ({ye_y0}) to {f29_ye_y1} ({ye_y1}).",
     "Figure 2"),
    ("outcomes", "After a first F29 diagnosis, an estimated {trans_1y} had a specific diagnosis within 1 year and "
                 "{trans_4y} within 4 years. Most people were instead discharged with the diagnosis unchanged "
                 "({disc_4y} by 4 years).", "Figure 3, Table 2"),
    ("outcomes", "When a specific diagnosis came, it was most often {top_dest} ({top_dest_share} of all specific "
                 "diagnoses).", "Figure 4, Table 2"),
    ("predictors", "Characteristics associated with receiving a specific diagnosis, after allowing for the others: "
                   "{sig_list}.", "Figure 5"),
    ("care", "Of people first given F29 still under SLaM care 4 years later, {Y4_f29_nonspec} still held a non-specific "
             "diagnosis.", "Table 3, Table 2C"),
    ("robust", "Across {n_sens} sensitivity analyses the 4-year estimate ranged from {sens_min} to {sens_max} "
               "(main analysis {trans_4y}).", "Figure S2"),
]

START_WITH = ["Figure 3", "Figure 2", "Figure 5", "Table 2"]

SECTIONS = [
    ("cohort", "1. Who was studied",
     "How people were selected from the records, and what they were like when first diagnosed."),
    ("trends", "2. How often F29 is used, and how this has changed",
     "Secondary objective 1: the mix of first diagnoses each year, and of diagnoses held by everyone under care."),
    ("outcomes", "3. What happened after a first F29 diagnosis",
     "Primary objective: how often, and how quickly, F29 was replaced by a specific diagnosis, compared with discharge "
     "from SLaM with the diagnosis unchanged."),
    ("predictors", "4. Who was more likely to receive a specific diagnosis",
     "The protocol's primary statistical model, and the subgroup analyses (secondary objective 2)."),
    ("care", "5. Discharge, care, medicines and mortality, one and four years on",
     "Secondary objective 3: people first given F29 compared with people first given other diagnoses."),
    ("robust", "6. How robust the findings are",
     "The protocol's sensitivity analyses: the main analysis repeated in different subsets of people, and with "
     "missing data filled in."),
    ("checks", "Appendix: data checks (not for publication)",
     "Checks on the data and on this run, to review before the results are used or released."),
]

GLOSSARY = [
    ("F29", "ICD-10 code for 'unspecified non-organic psychosis': used when someone has psychotic symptoms but the "
            "clinician has not (yet) given a more specific diagnosis."),
    ("Non-specific diagnosis", "F29, F28 (other non-organic psychosis), F23 (acute and transient psychotic disorder), "
                               "F39 (unspecified mood disorder) or F1x.5 (substance-induced psychotic disorder)."),
    ("Specific diagnosis", "Schizophrenia (F20), schizotypal (F21), delusional (F22), induced delusional (F24) or "
                           "schizoaffective disorder (F25), bipolar disorder (F30/F31), or psychotic depression "
                           "(F32.3/F33.3)."),
    ("First (qualifying) diagnosis / index date", "The first diagnosis of a psychosis-spectrum disorder, or of an "
                                                  "affective disorder with psychotic symptoms, recorded in SLaM's "
                                                  "structured diagnosis field from {start}; its date is the start of "
                                                  "follow-up. Bipolar disorder and F39 qualify only if a psychotic "
                                                  "symptom was recorded in the notes."),
    ("Transition", "Receiving a specific diagnosis after a first F29 diagnosis (the primary outcome)."),
    ("Under SLaM care (active)", "At least one day in a month with an accepted SLaM referral that had not yet been "
                                 "discharged, from SLaM's monthly activity records."),
    ("Discharge", "The end of the episode of SLaM care, worked out from the activity records (there is no discharge "
                  "table in the extract). 'Discharged with the diagnosis unchanged' means discharged before any "
                  "specific diagnosis."),
    ("Re-presentation", "Coming back to SLaM care after a discharge."),
    ("Follow-up", "The time from the first diagnosis until the outcome, discharge, death or the end of the data "
                  "({end}), whichever came first."),
    ("At risk", "Still being followed with no outcome yet at that time."),
    ("Censored", "Follow-up stopped (e.g. at the end of the data) before the outcome happened; the method uses the time "
                 "they were followed but does not assume what happened next."),
    ("Competing outcomes", "Outcomes that prevent each other being the first thing to happen: someone discharged "
                           "without a specific diagnosis cannot (in this analysis) then receive one first."),
    ("Cumulative incidence (Aalen-Johansen)", "The estimated percentage of people who have had an outcome by a given "
                                              "time, allowing for competing outcomes and censoring."),
    ("Kaplan-Meier median", "The time by which half of people would have the outcome if nobody were discharged or "
                            "died. A hypothetical figure; cumulative incidence describes what actually happened."),
    ("Hazard ratio (HR)", "How the rate of an outcome in one group compares with a reference group at any given time. "
                          "1 = no difference; 1.5 = 50% higher; 0.7 = 30% lower."),
    ("Unadjusted / adjusted", "Unadjusted: one characteristic on its own. Adjusted: all characteristics in one model, so "
                              "each result allows for the others (age, sex, ethnicity, deprivation, route into care, "
                              "year)."),
    ("95% confidence interval (CI)", "The range of values compatible with the data. If an HR's interval includes 1, the "
                                     "data are compatible with no difference."),
    ("Proportional hazards", "The Cox model's assumption that an HR stays the same throughout follow-up; tested for "
                             "every characteristic."),
    ("Landmark (Year 1 / Year 4)", "Fixed points 12 and 48 months after the first diagnosis at which status, diagnosis, "
                                   "care and medicines are described."),
    ("Rate ratio (IRR) / odds ratio (OR)", "Like an HR, but for counts (e.g. bed days per year) and for yes/no outcomes "
                                           "(e.g. ever prescribed clozapine) respectively."),
    ("IMD decile", "Index of Multiple Deprivation 2015 for the home address, in tenths; 1 = most deprived."),
    ("Route into care", "Whether the first diagnosis was made {route_kinds}."),
    ("OASIS", "SLaM's service for people at high risk of developing psychosis."),
    ("Multiple imputation (MI)", "A method that fills in missing characteristics (e.g. ethnicity) many times, using "
                                 "everything else known, so people with missing data can stay in the analysis."),
    ("<10 and (s)", "CRIS rules: any count from 1 to 9 is shown as '<10'; '(s)' marks a second number hidden so the "
                    "first cannot be worked out by subtraction."),
]

_T1_READ = ["Numbers are counts with the percentage of the column in brackets, unless the row says otherwise. "
            "Percentages are omitted when the column total is hidden.",
            "Mean (SD): average and standard deviation (how spread out the values are). Median (IQR): the middle value "
            "and the range covering the middle half of people.",
            "Compare along a row to see how the groups differ. Nothing in this table is adjusted for other differences.",
            "'<10' means fewer than {min_cell} people (hidden for confidentiality); " + "'(s)' = a second number hidden so the first cannot be worked out " +
            "from a row or column total. 'n<{min_cell}' = a mean or median based on fewer than {min_cell} recorded values."]
_T1_NOTES = [
    "Positive counts below {min_cell} are shown as <{min_cell}. (s) marks an additional count hidden to prevent subtraction.",
    "Age is at the person's first contact with SLaM (first accepted referral), not at the diagnosis. People with no "
    "recorded age, if any, are counted with the oldest group ('>=45 or not recorded'), so that a few unrecorded ages "
    "don't hide that group.",
    "Sex shows the number recorded as female and the number with no sex recorded; everyone else is recorded as male. "
    "Substance use shows the number with a substance-use disorder recorded.",
    "Ethnicity is grouped from the recorded category: White (British, Irish, Gypsy or Irish Traveller, other White); "
    "Black (Caribbean, African, other Black); Asian (Indian, Pakistani, Bangladeshi, Chinese, other Asian); Mixed; "
    "Other (including Arab). 'Not stated' is shown as missing.",
    "Area deprivation: Index of Multiple Deprivation 2015 for the home address, in tenths (deciles); 1 = most deprived. "
    "{imd_deciles}",
    "{route_rule}",
    "Under active SLaM care in the month of first diagnosis: at least one day in that calendar month with an accepted "
    "SLaM referral that had not yet been discharged (from SLaM's monthly activity records), or a new episode of care "
    "starting the following month.",
    "Psychotic symptoms come from text-mining of the clinical notes (delusions, hallucinations, paranoia, passivity, "
    "persecution, thought broadcast, insertion or withdrawal).",
]
_CIF_NOTE = ("Percentages are estimated with the Aalen-Johansen method: the outcomes compete (each person has only one "
             "first outcome) and people whose records stop at the end of the data are allowed for correctly.")
_SMALL_NOTE = ("Curves stop where fewer than {min_cell} people remain at risk. In the tables, '<10' = fewer than 10 "
               "people; '(s)' = a second number hidden so the first cannot be worked out by subtraction.")

OUTPUTS = [
    # ---------------------------------------------------------------- 1. cohort
    dict(id="Figure 1", tier="main", section="cohort", paper="Methods / start of Results", make="fig_flow",
         file="Figure_1_cohort_flow_diagram",
         title="How the study cohort was selected",
         question="Which people are in the study, and why were others left out?",
         who="Everyone in the CRIS extract with a psychosis-spectrum or affective diagnosis recorded in SLaM's "
             "structured diagnosis field.",
         shows="Each box is a step in selecting people; the grey boxes give the number removed at each step and why. "
               "The study cohort ({n_cohort} people) is split by first qualifying diagnosis: F29 ({n_f29}), another "
               "non-specific diagnosis ({n_ons}) or a specific diagnosis ({n_spec}). {primary_from_f29}",
         read=["Read from top to bottom: each number is the number of people left after the step above.",
               "A qualifying diagnosis is a psychosis-spectrum disorder (F20-F29, F1x.5) or an affective disorder with "
               "psychotic symptoms: psychotic depression (F32.3/F33.3), or bipolar disorder (F30/F31) or unspecified "
               "mood disorder (F39) with a psychotic symptom recorded in the notes.",
               "The coloured boxes use the colours these groups have in every other figure."],
         notes=["The protocol planned follow-up to {protocol_end}; SLaM activity data in this extract are complete only "
                "to {end}, so the study period ends there.",
                "{oasis_rule}",
                "A step that removed fewer than {min_cell} people is merged with the next step (or, at the end of "
                "a column, with the one before), so that no number below {min_cell} is shown or can be worked out by "
                "subtraction. Percentages are given only beside numbers that are shown.",
                "{flow_pct_note}",
                "{flow_rule_note}"],
         keys=["Study cohort: {n_cohort} people.", "First diagnosis F29: {n_f29} ({pct_f29} of the cohort).",
               "{primary_key}"]),
    dict(id="Table 1", tier="main", section="cohort", paper="Results: study population", make="table1_f29",
         file="Table_1_F29_characteristics_by_first_outcome",
         title="Characteristics of people first given F29, by what happened first",
         question="Who is first given F29, and how do the people whose diagnosis became specific differ from those "
                  "discharged, those who died and those still under care?",
         who="The {n_primary} people {primary_who} (primary analysis set), together and by their first outcome after "
             "the diagnosis.",
         shows="Age, sex, ethnicity, area deprivation, route into care, year of diagnosis, substance use, recorded "
               "psychotic symptoms and follow-up time: for everyone in the primary analysis set, and for those whose "
               "first outcome was a specific diagnosis ({n_trans}), discharge with the diagnosis still non-specific "
               "({n_disc}) or death ({n_death}), and those still under SLaM care with a non-specific diagnosis when the "
               "data end ({n_cens}).",
         read=[_T1_READ[0], _T1_READ[1],
               "Compare along a row to see how the groups differ. Nothing in this table is adjusted, and the columns "
               "differ in how long people were followed (see note 2).",
               _T1_READ[3]],
         notes=["Each person counts once, in the column of their first outcome after the F29 diagnosis, as in Figure 3: "
                "a specific diagnosis (F20, F21, F22, F24, F25, F30/F31 or F32.3/F33.3); discharge from SLaM care with "
                "the diagnosis still non-specific; death before either; or none of these by the end of the data ({end}).",
                "People diagnosed recently had less time for any outcome, so they are more often in the last column: "
                "the row 'Time from first diagnosis to the end of the data' shows this. Figure 5 and Table S5 give the "
                "associations with receiving a specific diagnosis, allowing for follow-up time and for the other "
                "characteristics.",
                "The Died column shows only its size, sex, and the averages and medians: too few people died before "
                "another outcome for its other counts to be shown. '-' = not shown.",
                "Table S1A compares people first given F29 with people first given other diagnoses. Table S1C compares "
                "the primary analysis set with the people first given F29 who are not in it.",
                "'<10' = fewer than {min_cell} people; '(s)' = a second number hidden so the first cannot be worked out "
                "by subtraction, here or with Tables S1A, S1C, S5, S6 and S15, which print some of the same numbers. "
                "A number shown without a percentage has a hidden denominator."]
               + [n for i, n in enumerate(_T1_NOTES) if i not in (0, 6)]),
    # ---------------------------------------------------------------- 2. trends
    dict(id="Figure 2", tier="main", section="trends", paper="Results: secondary objective 1", make="fig_trends",
         file="Figure_2_F29_use_over_time",
         title="Use of F29 over time: first diagnoses each year, and a year-end snapshot of the diagnoses held by "
               "everyone under care",
         question="Has F29 become more or less common?",
         who="A: all {n_cohort} people in the cohort, by the year of their first qualifying diagnosis. B: everyone in "
             "the cohort under SLaM care in December, alive on 31 December and diagnosed by that date.",
         shows="Each bar is one year and adds up to 100%. A shows the mix of first diagnoses among people diagnosed for "
               "the first time that year. B is a cross-sectional snapshot (year-end prevalence): the diagnosis held on "
               "31 December by everyone under SLaM care that December, however long ago they were first diagnosed. "
               "Red gives the F29 share wherever its count is published.",
         read=["The number under each bar is the number of people in it.",
               "Red and yellow are non-specific diagnoses; the other colours are specific diagnoses.",
               "Each colour adds up the published counts for that group. The hatch pools the remaining people across groups."],
         notes=["Colours show the published counts in Tables S2 and S3. When any code in a group is withheld, its colour shows a lower bound for that group's share. Hatching pools withheld counts and any unrecorded diagnoses.",
                "Bars require a complete year and a published total of at least {min_cell} people (data end {end}).",
                "Panel B uses this cohort only, which starts in {start_year}: early years contain only recently "
                "diagnosed people and the group grows as each year's newly diagnosed people join, so early bars are not a full "
                "caseload.",
                "First diagnoses in the first year or two may include some people diagnosed before SLaM's electronic "
                "record began; read the earliest years with caution.",
                "Most recent diagnosis = the last qualifying diagnosis recorded on or before 31 December."],
         keys=["F29 was the first diagnosis for {f29_first_y0} of newly diagnosed people in {trend_y0} and "
               "{f29_first_y1} in {trend_y1}.",
               "Any non-specific first diagnosis: {ns_first_y0} in {trend_y0}, {ns_first_y1} in {trend_y1}.",
               "Among people active in December and alive at year-end, F29 was held by {f29_ye_y0} in {ye_y0} and {f29_ye_y1} in "
               "{ye_y1}."]),
    # ---------------------------------------------------------------- 3. outcomes
    dict(id="Figure 3", tier="main", section="outcomes", paper="Results: primary objective", make="fig_outcomes",
         file="Figure_3_outcomes_after_first_F29",
         title="What happened to people after their first F29 diagnosis",
         question="After a first F29 diagnosis, how many people went on to a specific diagnosis, how many were "
                  "discharged with the diagnosis unchanged, and how quickly?",
         who="The {n_primary} people {primary_who} (primary analysis set), each followed "
             "from the date of that diagnosis; diagnoses {start_year}-{end_year}.",
         shows="At each time since the first F29 diagnosis, people are split into four groups that add up to 100%: "
               "received a specific diagnosis (blue); died (dark grey); discharged from SLaM with the diagnosis still "
               "non-specific (light grey); still under SLaM care with the diagnosis still non-specific (pale red, top). "
               "The box on the right gives the percentages at 1 and 4 years; the table underneath gives numbers of people.",
         read=["Pick a time on the horizontal axis and read upwards: the height of each coloured area is the estimated "
               "percentage of people in that situation at that time.",
               "The pale red area at the top is everyone with no outcome yet: still under SLaM care, still with F29 or "
               "another non-specific diagnosis. It shrinks as people receive a specific diagnosis or are discharged.",
               "Only the first outcome counts: once discharged, a person stays in the discharged area even if they "
               "later return (returns are in Table S9).",
               "The table underneath counts people at each time: at risk means still followed with no outcome yet; the "
               "other rows count how many had each outcome so far. People whose records stop at {end} with no outcome "
               "are not shown, so the rows add up to less than the total."],
         notes=["A specific diagnosis is the first later record of F20, F21, F22, F24, F25, F30/F31 or F32.3/F33.3. "
                "Discharge is the end of the episode of SLaM care in which F29 was given, worked out from the monthly "
                "record of days in contact. Death is from the linked death record.",
                _CIF_NOTE,
                "Later estimates can depend on few people; the at-risk row shows how many remain under observation.",
                "Figure S3 gives the Kaplan-Meier view, which treats discharge and death as the end of follow-up "
                "rather than as outcomes.",
                "{time0_note}",
                _SMALL_NOTE, "Dotted vertical lines mark the protocol's 1-year and 4-year landmarks."],
         keys=["By 1 year: {trans_1y_ci} had received a specific diagnosis; {disc_1y} had been discharged without one; "
               "{still_1y} were still under care with a non-specific diagnosis.",
               "By 4 years: {trans_4y_ci} had received a specific diagnosis; {disc_4y} had been discharged without one.",
               "By 10 years: {trans_10y_ci} had received a specific diagnosis.",
               "Over all follow-up: {n_trans} specific diagnoses, {n_disc} discharges, {n_death} deaths; {n_cens} still "
               "under care with a non-specific diagnosis when the data end."]),
    dict(id="Table 2", tier="main", section="outcomes", paper="Results: primary objective", make="table2",
         file="Table_2_outcomes_after_first_F29",
         title="Outcomes after a first F29 diagnosis in numbers (the data behind Figures 3 and 4)",
         question="Exactly what percentage had each outcome by each time, which specific diagnoses did people move to, "
                  "how long did it take, and how often did F29 persist?",
         who="Parts A, B, D and E follow the {n_primary} people {primary_who} (primary analysis set). Part C uses all people whose first "
             "diagnosis was F29, including those excluded from the primary set, who reached each landmark.",
         shows="A: estimated percentage in each situation from 6 months to 10 years (the four situations add up to "
               "100%). B: the first specific diagnosis received, how common each was and how long it took. C: the "
               "diagnosis held 1 and 4 years on by people still under care, the protocol's measure of persistence. "
               "D: follow-up totals, and how long people were followed. E: how many people's follow-up ended "
               "without a specific diagnosis by 1 and 4 years, and why.",
         read=["Brackets after a percentage give its 95% confidence interval: the range of values compatible with the "
               "data.",
               "In B, 'Share of all specific diagnoses' adds up to 100% across diagnoses; 'People, n (% of the primary "
               "analysis set)' uses everyone in the primary analysis set as the denominator.",
               "In B, time to diagnosis is measured only among people who received it: it says how quickly it came when "
               "it did, not how likely it was.",
               "In C, percentages are of people still under care at that point, not of everyone.",
               "In D, follow-up per person ends at the first outcome, discharge or death, so it is short for most people; "
               "the time to the end of the data is how long each person could have been followed.",
               "In E, the three reasons add up to the first row: those are the people censored in the Kaplan-Meier "
               "analysis (Figure S3) by that time. The discharged and died rows are the numbers under Figure 3."],
         notes=["Estimated percentages in A and B use the Aalen-Johansen method (competing outcomes); they are not simple "
                "proportions of people, because recently diagnosed people have not been followed for long.",
                "The Kaplan-Meier median in D answers a hypothetical question (if nobody were discharged or died) and is "
                "shown because the protocol asks for it (Figure S3 shows the whole curve); part A is the better description of "
                "what actually happened.",
                "In A, the number at risk at 6 months counts the people followed beyond 183 days, the same people as "
                "the six-month landmark in Table S6.",
                "Part C uses the most recent diagnosis recorded on the landmark date: someone who moved to a specific "
                "diagnosis and later back to F29 counts as F29.",
                "'<10' = fewer than {min_cell} people; times and percentages for such groups are not shown. "
                "'(s)' = a second number hidden so the first cannot be worked out by subtraction (in parts A and E, from "
                "the numbers under Figure 3 or the totals in D; in part C, from a total here or in Table 3, which "
                "shares these counts)."],
         keys=["{trans_1y_ci} by 1 year and {trans_4y_ci} by 4 years had received a specific diagnosis.",
               "Most common specific diagnosis: {top_dest} ({top_dest_share} of all specific diagnoses).",
               "Under SLaM care at 1 year: {Y1_f29_incare} of people first given F29 followed that long; of them {Y1_f29_nonspec} "
               "still held a non-specific diagnosis ({Y4_f29_nonspec} at 4 years)."]),
    dict(id="Figure 4", tier="main", section="outcomes", paper="Results: primary objective", make="fig_destinations",
         file="Figure_4_which_specific_diagnosis",
         title="The first specific diagnosis people received after a first F29 diagnosis, and when",
         question="When F29 is replaced by a specific diagnosis, which is the first one given, and how quickly?",
         who="The {n_primary} people in the primary analysis set, followed from their first F29 diagnosis.",
         shows="One line per specific diagnosis: the estimated percentage of the people in the primary analysis set who had received it as "
               "their first specific diagnosis by each time, with 95% confidence intervals shaded. Figure 3 includes all destinations, including any withheld here.",
         read=["A steep early rise means the diagnosis usually comes soon after F29; a line that keeps rising means it "
               "also comes years later.",
               "The box on the right gives the values at 1 and 4 years; the table underneath gives numbers still at risk."],
         notes=["Each person counts once, for their first specific diagnosis; later changes (for example schizophrenia "
                "then schizoaffective disorder) are in Table S4.",
                "Discharge, death and the other specific diagnoses are competing outcomes (Aalen-Johansen method).",
                "Other specific = schizotypal (F21), delusional (F22) or induced delusional disorder (F24). Diagnoses "
                "with masked counts in Table 2B are omitted here too.",
                _SMALL_NOTE],
         keys=["Most common: {top_dest} ({top_dest_share} of all specific diagnoses)."]),
    # ---------------------------------------------------------------- 4. predictors
    dict(id="Figure 5", tier="main", section="predictors", paper="Results: primary statistical model", make="fig_forest",
         file="Figure_5_characteristics_associated_with_specific_diagnosis",
         title="Characteristics associated with receiving a specific diagnosis after F29",
         question="Which people are more, or less, likely to have F29 replaced by a specific diagnosis?",
         who="The {n_primary} people in the primary analysis set. The adjusted model uses the {n_cc} people "
             "({ev_cc} specific diagnoses) with every characteristic recorded.",
         shows="Adjusted hazard ratios (HRs) from the protocol's primary Cox model. Each compares the rate of "
               "receiving a specific diagnosis among people still followed, allowing for the other characteristics shown.",
         read=["HR = 1 (vertical line): no difference from the reference group. Above 1: specific diagnoses came at a "
               "higher rate (1.5 = 50% higher at any given time). Below 1: a lower rate (0.7 = 30% lower).",
               "The line through each marker is its 95% confidence interval. If it crosses 1, the data are compatible "
               "with no difference. Adjusted HRs whose printed interval excludes 1 are in bold."],
         notes=["Follow-up ends at a specific diagnosis, discharge, death or the end of the data. Figure 3 gives the absolute probabilities.",
                "{ph_sentence}",
                "Table S5 gives counts of people and events and unadjusted estimates. Figure S2 and Table S16 include the analysis with imputed covariates.",
                "Table S20 repeats the model with every calendar period followed for the same {window_years} years, to check "
                "whether the latest period's shorter follow-up explains its result (an exploratory check, not in the protocol)."],
         keys=["Adjusted associations whose 95% CI excludes 1: {sig_list}."]),
    # ---------------------------------------------------------------- 5. care
    dict(id="Table 3", tier="main", section="care", paper="Results: secondary objective 3", make="table3",
         file="Table_3_one_and_four_years_on_by_first_diagnosis",
         title="One and four years after the first diagnosis: discharge, diagnosis, care and medicines, by first "
               "diagnosis",
         question="One and four years on, how do people first given F29 compare with people first given other "
                  "diagnoses?",
         who="People in the cohort whose landmark fell on or before {end}. Status rows overlap. A person discharged and back in care by the landmark counts in both rows.",
         shows="Status by first diagnosis, then the diagnosis held, service use and documented-dose records among those in care. Dose records can predate diagnosis. Where a count is shown without a percentage, a short panel after the year gives a minimum percentage.",
         read=["Columns are the diagnosis people were given FIRST; by the landmark they may hold a different one.",
               "The status rows include everyone reaching that calendar date, including people who died earlier. Each later heading identifies the group used for its percentages.",
               "These are descriptions; comparisons with F29 adjusted for age, sex, ethnicity, deprivation, route into "
               "care and year are in Table S12, and full detail in Tables S10-S11."],
         notes=["Discharge and death count events up to the landmark. A person discharged and later re-referred who is "
                "back under care at the landmark counts as under care (protocol).",
                "Under SLaM care at the landmark = at least one day in that calendar month with an accepted SLaM "
                "referral that had not yet been discharged.",
                "Service use counts from the month of first diagnosis through the month before the landmark. Rates divide by recorded time under care in those months; people with none are left out of the rates but kept in every count. Admissions are approximated from monthly bed use. Section 136 starts come from the monthly section record.",
                "Minimum percentages, given only where a count is shown without one: the count shown (for a hidden All count, the sum of the diagnosis groups shown) "
                "divided by everyone under SLaM care at the landmark, rounded down. The true percentage is at least this. "
                "'-' there means a percentage is shown already or no minimum can be given.",
                "Bed-day rates are omitted where contributing months contain more bed days than recorded active days.",
                "Medicines include dated dose records before diagnosis, through the earlier of the landmark and {meds_end}. Table S17 addresses receipt since diagnosis.",
                "Antipsychotic counts marked (s) are withheld together across Tables 3 and S11 to protect pooled groups.",
                "Other non-specific = F23, F28, F39, F1x.5; Other specific = F21, F22, F24. Groups with fewer than "
                "{min_cell} people are not shown.",
                "'<10' = fewer than {min_cell} people; '(s)' = a second number hidden so the first cannot be worked out by subtraction, "
                "here or with Table 2C or Tables S4 and S7, which share these counts. A number shown without a "
                "percentage has a hidden denominator."],
         keys=["People first given F29 still under care at 4 years holding a non-specific diagnosis: {Y4_f29_nonspec}."]),
    # ---------------------------------------------------------------- supplementary
    dict(id="Table S1A", tier="supplementary", section="cohort", paper="Supplement", make="table1_main",
         file="Table_S01A_characteristics_by_first_diagnosis_group",
         title="Characteristics at first diagnosis: F29 compared with other first diagnoses",
         question="Who is first given F29, and how do they differ from people first given another diagnosis?",
         who="All {n_cohort} people in the study cohort, by their first qualifying diagnosis: F29 ({n_f29}), another "
             "non-specific diagnosis (F23, F28, F39, F1x.5; {n_ons}) or a specific diagnosis ({n_spec}).",
         shows="Age, sex, ethnicity, area deprivation, route into care, year of diagnosis, substance use and recorded "
               "psychotic symptoms for each group and for everyone together.",
         read=_T1_READ, notes=_T1_NOTES + [
             "The F29 column holds everyone first given F29 ({n_f29}). Table 1 describes the primary analysis set "
             "({n_primary}), and Table S1C compares the two."]),
    dict(id="Table S1B", tier="supplementary", section="cohort", paper="Supplement", make="table1_by_dx",
         file="Table_S01B_characteristics_by_each_first_diagnosis",
         title="Characteristics at first diagnosis, by each individual first diagnosis",
         question="How do people differ across every individual first diagnosis (not just the three groups)?",
         who="All {n_cohort} people in the study cohort, one column per first qualifying diagnosis.",
         shows="The same characteristics as Table S1A, split by each ICD-10 first diagnosis.",
         read=_T1_READ, notes=_T1_NOTES + [
             "Bipolar disorder (F30/F31) and unspecified mood disorder (F39) count as a first diagnosis only if a "
             "psychotic symptom was recorded in the notes {symptom_rule}. The row 'Psychotic symptom recorded in "
             "notes by the month of first diagnosis' shows how many had one by then.",
             "Schizotypal, delusional and induced delusional disorder (F21, F22, F24) share one column, as in Table 3 "
             "and Figure 4: each is too rare for a column of its own.",
             "Diagnoses given first to fewer than {min_cell} people have no column."]),
    dict(id="Table S1C", tier="supplementary", section="cohort", paper="Supplement", make="table1_left_out",
         file="Table_S01C_F29_primary_analysis_set_and_people_left_out",
         title="People first given F29: the primary analysis set compared with the people not in it",
         question="How do the people left out of the primary analysis differ from those in it?",
         who="All {n_f29} people first given F29: the {n_primary} in the primary analysis set and the {n_left_out} "
             "not in it, {left_out_reason}.",
         shows="The same characteristics as Table S1A, for everyone first given F29, the primary analysis set and the "
               "people not in it.",
         read=_T1_READ,
         notes=["Figure 1 gives the number left out for each reason. Sensitivity analysis S8 repeats the primary "
                "analysis with {s8_f29_set} (Figure S2, Table S15).",
                "'<10' = fewer than {min_cell} people; '(s)' = a second number hidden so the first cannot be worked out "
                "by subtraction, here or with Tables 1, S1A, S5, S6 and S15, which print some of the same numbers. "
                "A number shown without a percentage has a hidden denominator."]
               + _T1_NOTES[1:]),
    dict(id="Table S2", tier="supplementary", section="trends", paper="Supplement", make="by_year_first",
         file="Table_S02_first_diagnoses_by_year",
         title="First diagnoses given each year (the numbers behind Figure 2A)",
         question="How many newly diagnosed people received each first diagnosis in each year?",
         who="All {n_cohort} people in the cohort, by year of their first qualifying diagnosis.",
         shows="One row per year: the number of newly diagnosed people and how many (and what %) received each "
               "first diagnosis.",
         read=["Percentages are of the row (that year's newly diagnosed people).",
               "Column codes: F20 schizophrenia, F21 schizotypal, F22 delusional, F23 acute and transient, F24 induced "
               "delusional, F25 schizoaffective, F28 other non-organic psychosis, F29 unspecified psychosis, F30/31 "
               "bipolar, F32.3/33.3 psychotic depression, F39 unspecified mood disorder, F1x.5 substance-induced."],
         notes=["'<10' = fewer than {min_cell} people; '(s)' = a second number hidden so the first cannot be worked out "
                "from the year's total or the diagnosis's total over all years. Their percentages are hidden too.",
                "Each colour in Figure 2A sums the published counts for that diagnosis group. Withheld counts share one hatched area."]),
    dict(id="Table S3", tier="supplementary", section="trends", paper="Supplement", make="by_year_end",
         file="Table_S03_diagnosis_held_at_each_year_end",
         title="Diagnosis held on 31 December by people active in December (the numbers behind Figure 2B)",
         question="What diagnoses did the people under care hold at the end of each year?",
         who="People in the cohort active in December and alive on 31 December who had already had their first "
             "qualifying diagnosis.",
         shows="One row per year: the number under care and how many (and what %) held each diagnosis.",
         read=["Percentages are of the row. Column codes as in Table S2."],
         notes=["The cohort starts in {start_year}, so early years contain only recently diagnosed people (see Figure 2).",
                "'<10' = fewer than {min_cell} people; '(s)' = a second number hidden so the first cannot be worked out "
                "from the year's total. Their percentages are hidden too.",
                "Each colour in Figure 2B sums the published counts for that diagnosis group. The hatching includes withheld counts and any people without a recorded diagnosis."]),
    dict(id="Figure S3", tier="supplementary", section="outcomes", paper="Supplement (with Figure 3 and Table 2D)",
         make="fig_km", file="Figure_S03_time_to_specific_diagnosis_kaplan_meier",
         title="Time to a specific diagnosis after a first F29 diagnosis, while still followed (Kaplan-Meier)",
         question="Among people still under SLaM care and alive, how quickly was F29 replaced by a specific diagnosis?",
         who="The {n_primary} people {primary_who} (primary analysis set), each followed "
             "from the date of that diagnosis; diagnoses {start_year}-{end_year}.",
         shows="The estimated probability of not yet having a specific diagnosis at each time since the first F29 "
               "diagnosis (line), with its 95% confidence interval (shaded). Follow-up ends at a specific diagnosis "
               "(the event), or at discharge, death or the end of the data (censored). The table underneath gives the "
               "number still followed and the number censored so far.",
         read=["The curve starts at 1 (no one has a specific diagnosis on the day F29 is given) and steps down each time "
               "someone receives one. The time at which it falls to 0.5 is the median time in Table 2D.",
               "Censored people leave the curve without counting as an event. The method assumes they would have gone "
               "on to a specific diagnosis as often as people still followed. Discharged people probably would not, so "
               "1 minus this curve is higher than the share who actually received a specific diagnosis; Figure 3 shows "
               "that share, with discharge and death as outcomes in their own right.",
               "The shaded band widens as fewer people remain, showing that later estimates are less certain."],
         notes=["A specific diagnosis is the first later record of F20, F21, F22, F24, F25, F30/F31 or F32.3/F33.3 "
                "(as in Figure 3).",
                "Kaplan-Meier estimate with a 95% confidence interval (exponential Greenwood). Discharge, death and the "
                "end of the data ({end}) are censoring.",
                "The protocol's main estimate is the cumulative incidence in Figure 3 (Aalen-Johansen), which treats "
                "discharge and death as competing outcomes. This curve is supplementary; its median is in Table 2D.",
                "Censored so far = discharged, died, or followed to the end of the data without a specific diagnosis "
                "by that time. At risk = still followed with no specific diagnosis yet. The two add up to the "
                "{n_primary} people less the specific diagnoses so far (Figure 3).",
                _SMALL_NOTE],
         keys=["Probability of no specific diagnosis yet, while still followed: {km_1y} at 1 year and {km_4y} at 4 years.",
               "Median time to a specific diagnosis (Kaplan-Meier): {km_median}."]),
    dict(id="Figure S4", tier="supplementary", section="outcomes",
         paper="Figure 1 of the manuscript draft (numbering to be agreed)", make="fig_km_vs_aj",
         file="Figure_S04_kaplan_meier_vs_aalen_johansen",
         title="Cumulative incidence of a specific diagnosis, discharge and death after a first F29 diagnosis: "
               "Kaplan-Meier compared with Aalen-Johansen",
         question="How much does ignoring discharge and death as competing outcomes overstate how often each outcome "
                  "happened?",
         who="The {n_primary} people {primary_who} (primary analysis set), each followed "
             "from the date of that diagnosis; diagnoses {start_year}-{end_year}.",
         shows="Draft caption: Cumulative incidence of specific diagnosis, discharge and death after a first F29 "
               "diagnosis. (A) One minus the Kaplan–Meier estimate for each outcome, treating the other two as "
               "censoring. (B) Aalen–Johansen estimate, treating specific diagnosis, discharge from SLaM and death "
               "as competing events. Dotted vertical lines mark the 1-year and 4-year landmarks. Panel A is higher "
               "because the Kaplan–Meier method treats people who were discharged or died as if they had stayed "
               "at the same risk as those still followed, so it describes a situation in which neither could happen.",
         read=["Both panels show the same people and the same three outcomes; only the method differs. In panel B the "
               "three curves and the people with no outcome yet add up to 1 at every time (Figure 3 shows them stacked).",
               "Panel A's three curves can add up to more than 1, because each counts people who had one of the other "
               "outcomes as if they might still have this one.",
               "Two versions are saved: without confidence bands (this one) and with 95% confidence bands for every curve "
               "(file name ending _with_CI). Each comes as a PNG (300 dpi) and a PDF, 17 cm wide."],
         notes=["A specific diagnosis is the first later record of F20, F21, F22, F24, F25, F30/F31 or F32.3/F33.3. "
                "Discharge and death count only when they come first: death means death before a specific diagnosis or "
                "discharge, not every death.",
                "Every curve stops at the last time at which at least 20 people remain at risk (Table S21 gives the time). "
                "The numbers at risk are those under Figure 3, masked with Table 2.",
                "{time0_note}",
                "95% confidence intervals: exponential Greenwood for Kaplan-Meier (lifelines), log-log for Aalen-Johansen "
                "(scikit-survival).",
                "In the PDF the axes and text are vector, but the curves and bands are a 300-dpi image, as in the PNG: "
                "exact vector steps would let the number of events at each time be read off, including counts below "
                "{min_cell}."]),
    dict(id="Table S21", tier="supplementary", section="outcomes", paper="Supplement (checks for Figure S4)",
         make="km_vs_aj", file="Table_S21_kaplan_meier_vs_aalen_johansen",
         title="The numbers behind Figure S4: Kaplan-Meier and Aalen-Johansen estimates at 1 and 4 years",
         question="At 1 and 4 years, what does each method estimate, by how much does Kaplan-Meier exceed "
                  "Aalen-Johansen, and do the estimates add up?",
         who="The {n_primary} people in the primary analysis set, as in Figures 3 and S4.",
         shows="For each outcome at 1 and 4 years: the Aalen-Johansen cumulative incidence (as in Table 2A), one minus "
               "the Kaplan-Meier estimate with the other two outcomes censored, and the difference. Below them, the "
               "people with no outcome yet and the totals, and where Figure S4's curves stop.",
         read=["Aalen-Johansen: the three outcomes and 'no outcome yet' (Kaplan-Meier for any outcome) add up to 100%.",
               "1 minus Kaplan-Meier: the three can add up to more than 100%, because each treats people with the other "
               "outcomes as if they could still have this one.",
               "Difference = 1 minus Kaplan-Meier less Aalen-Johansen, in percentage points: how much ignoring the "
               "competing outcomes overstates each one."],
         notes=["Estimates with 95% confidence intervals: log-log for Aalen-Johansen (scikit-survival), exponential "
                "Greenwood for Kaplan-Meier (lifelines).",
                "'No outcome yet' is the Kaplan-Meier probability of no outcome of any kind by that time; for "
                "Aalen-Johansen it equals 100% less the three cumulative incidences."]),
    dict(id="Table S4", tier="supplementary", section="outcomes", paper="Supplement", make="crosstab_first_vs_held",
         file="Table_S04_first_vs_later_diagnosis",
         title="First diagnosis compared with the diagnosis held 1 and 4 years later",
         question="For each first diagnosis, which diagnosis did people still under care hold 1 and 4 years later?",
         who="People in the cohort under SLaM care at 1 year (A) and at 4 years (B) after their first diagnosis.",
         shows="Rows: first diagnosis. Columns: diagnosis held at the landmark (codes as in Table S2). The diagonal is "
               "people whose diagnosis had not changed.",
         read=["Read along a row to see where people with that first diagnosis had got to.",
               "'All' gives row and column totals."],
         notes=["'<10' = fewer than {min_cell} people; '(s)' = a second number hidden so the first cannot be worked out "
                "from a row or column total, or from Table 3, which shares these counts."]),
    dict(id="Table S7", tier="supplementary", section="care", paper="Supplement", make="crosstab_discharge",
         file="Table_S07_diagnosis_at_discharge",
         title="Diagnosis recorded at discharge, by first diagnosis",
         question="When people were discharged, what diagnosis did they leave with?",
         who="People in the cohort discharged from SLaM by 1 year (A) and by 4 years (B) after their first diagnosis.",
         shows="Rows: first diagnosis. Columns: the most recent diagnosis recorded at the date of discharge.",
         read=["Read along a row. Codes as in Table S2."],
         notes=["Diagnosis at discharge = the most recent qualifying diagnosis recorded on or before the discharge date.",
                "'<10' = fewer than {min_cell} people; '(s)' = a second number hidden so the first cannot be worked out "
                "from a row or column total, or from Table 3, which shares these counts."]),
    dict(id="Table S5", tier="supplementary", section="predictors", paper="Supplement", make="cox_full",
         file="Table_S05_primary_model_full_results",
         title="Primary Cox model and exploratory estimates by follow-up period",
         question="What are the exact numbers behind Figure 5, and does the model's main assumption hold?",
         who="The primary set includes {n_primary} people. The main adjusted model uses {n_cc} complete cases. Period estimates use eligible people still at risk at the start of each period.",
         shows="People and specific diagnoses per group; unadjusted and adjusted HRs with 95% CIs and p-values; the "
               "test of whether each HR is constant over time; and the adjusted model stratified by age group "
               "(which allows the baseline rate to differ by age group). A second panel gives adjusted HRs by follow-up period for flagged contrasts.",
         read=["For a flagged contrast, compare its period estimates and confidence intervals. The people still at risk change over follow-up."],
         notes=["A Grambsch–Therneau test on ranked event times with p < 0.05 flags a contrast for the exploratory period panel. The full-follow-up adjusted model is the prespecified primary analysis.",
                "Each period compares the same contrast among people still followed without a specific diagnosis. Sparse data can make a contrast unavailable. Differences between periods are exploratory.",
                "p: two-sided test that the hazard ratio is 1 (Wald test from the same model). The period p-values are exploratory, like the period estimates.",
                "'<10' = fewer than {min_cell} people. '(s)' marks an additional count hidden to protect a small number."]),
    dict(id="Figure S1", tier="supplementary", section="predictors", paper="Supplement", make="fig_subgroups",
         file="Figure_S01_specific_diagnosis_by_subgroup",
         title="Receiving a specific diagnosis after F29, by personal characteristic",
         question="Does the chance of a specific diagnosis look different in different groups of people?",
         who="The {n_primary} people in the primary analysis set, split by each characteristic in turn.",
         shows="In each panel, one line per group: the estimated percentage who had received a specific diagnosis by "
               "each time since the first F29 diagnosis. The legend gives the number of people and the 4-year value.",
         read=["Lines that are higher, or rise faster, mean more (or earlier) specific diagnoses in that group.",
               "These are unadjusted: groups differ in other ways too. Figure 5 gives comparisons that allow for the "
               "other characteristics."],
         notes=[_CIF_NOTE, "A panel requires at least two publishable groups. A curve requires published counts of people and of specific diagnoses of at least {min_cell}. Each line "
                "stops where fewer than {min_cell} remain at risk. Confidence intervals are in Table S6.",
                "'Follow-up <4 yrs' means the line stops before 4 years."]),
    dict(id="Table S6", tier="supplementary", section="predictors", paper="Supplement", make="subgroups",
         file="Table_S06_subgroup_analyses",
         title="Subgroup analyses of the primary outcome",
         question="How often, and how quickly, did each subgroup receive a specific diagnosis?",
         who="The {n_primary} people in the primary analysis set. The early bed-use analysis includes only "
             "people still followed, without a specific diagnosis, 6 months after F29.",
         shows="A: for each subgroup (protocol: sex, ethnicity, age group, substance use), the number of people and "
               "specific diagnoses, and time to diagnosis. B: estimated percentages by 1 and 4 years, for the subgroups "
               "where they can be shown. C: adjusted HRs for substance use, age group and inpatient bed use during "
               "complete calendar months before the six-month landmark.",
         read=["Percentages with 95% CIs as in Table 2; HRs as in Figure 5."],
         notes=["Panel B leaves out a subgroup whose size or number of specific diagnoses is hidden in panel A ('<10' or "
                "'(s)'): its estimate and confidence interval could reveal that number. The 6-month bed-use groups have "
                "no estimate; they are compared in panel C.", "Early bed use means any inpatient bed day in complete months from diagnosis up to the six-month landmark. Ongoing stays count.",
                "Within-subgroup adjusted models (all covariates fitted within each subgroup) are in the technical "
                "outputs (12_subgroup_models.csv).", "'<10' = fewer than {min_cell} people. '(s)' marks an additional count hidden to protect a small number."]),
    dict(id="Table S8", tier="supplementary", section="care", paper="Supplement", make="discharge_times",
         file="Table_S08_time_to_first_discharge",
         title="Time from first diagnosis to first discharge from SLaM",
         question="How long do people stay under SLaM care after their first diagnosis?",
         who="All people in the cohort, by first diagnosis group; and {s8_f29_set} by sex and ethnicity (protocol).",
         shows="The median time to first discharge (Kaplan-Meier), censored at death and the end of the data, with "
               "its interquartile range, in years and in months (A); and log-rank tests of whether the time to first "
               "discharge differs between the groups (B).",
         read=["Median = the time by which half of the group had been discharged (if nobody had died).",
               "Interquartile range: the times by which a quarter and three quarters had been discharged, from the same "
               "Kaplan-Meier curve. 'Not reached' = the curve never got that far.",
               "Months = years x 12."],
         notes=["Discharge as defined in Figure 3. 'Not reached' means the Kaplan-Meier estimate of the proportion discharged never reached 50%.",
                "Panel B: log-rank tests over the whole follow-up, unadjusted, with death and the end of the data "
                "censoring as in panel A. People outside the seven first-diagnosis groups, and F29 rows with sex or "
                "ethnicity not recorded, are left out. With groups this large, small differences give small p-values: "
                "read them with the medians in panel A.",
                "'<10' = fewer than {min_cell} people; '(s)' = a second number hidden so the first cannot be worked out "
                "by subtraction."]),
    dict(id="Table S9", tier="supplementary", section="care", paper="Supplement", make="representation",
         file="Table_S09_return_to_care_after_discharge",
         title="Coming back to SLaM care after discharge (re-presentation)",
         question="How many people discharged after their first diagnosis came back, and how soon?",
         who="All people in the cohort, by first diagnosis group; percentages of those discharged at least once.",
         shows="Discharged at least once; came back afterwards; time to return; later episodes of care.",
         read=["Re-presentation = the start of the next episode of SLaM care after the first discharge.",
               "Time to return is given in years and in months (an average month: 365.25 / 12 days)."],
         notes=["Episodes of care are worked out from the monthly activity data. A return counts if its estimated start "
                "is after discharge and on or before death or the end of follow-up, whichever comes first.", "'<10' = fewer than {min_cell} "
                "people."]),
    dict(id="Table S10", tier="supplementary", section="care", paper="Supplement", make="service_use",
         file="Table_S10_service_use_by_landmark",
         title="Use of services from first diagnosis to 1 and 4 years, by diagnosis group",
         question="How much inpatient, crisis, emergency and community care did each group use?",
         who="People in the cohort under SLaM care at the landmark. Blocks are grouped by diagnosis at "
             "first presentation, and again by the diagnosis held at the landmark.",
         shows="Each service measure as a rate per year under SLaM care (mean and median) and as the share with any "
               "use.",
         read=["Means are pulled up by a few very high users; medians and 'any use' are often easier to read."],
         notes=["HTT = home treatment (crisis) team; PICU = psychiatric intensive care; ED = emergency department "
                "liaison; CMHT = community mental health team.",
                "Admissions are approximated from monthly bed use. Section 136 starts cover this section only.",
                "Rates leave out the few people with no recorded time under care before the landmark; the 'any use' rows include them.",
                "Bed-day rates are omitted where contributing months contain more bed days than recorded active days.", "'<10' = fewer than {min_cell} "
                "people. '(s)' marks an additional count hidden to protect a small number."]),
    dict(id="Table S11", tier="supplementary", section="care", paper="Supplement", make="treatment",
         file="Table_S11_medicines_by_landmark",
         title="Historical medication exposure by 1 and 4 years, including records before diagnosis",
         question="Which medicines had each group been prescribed?",
         who="People in the cohort under SLaM care at the landmark.",
         shows="Dated dose records at any time up to the landmark or the medication cut-off, whichever came first.",
         read=["Percentages are of people under care at the landmark."],
         notes=["Latest observed dose date: {meds_end}. Historical exposure includes mentions before diagnosis. Antipsychotic counts use named drug groups. Table S17 gives bounds for the interval since diagnosis.",
                "Antipsychotic counts marked (s) are withheld together across both groupings and Table 3 to protect pooled groups.", "'<10' = fewer than {min_cell} people. '(s)' marks an additional count hidden to protect a small number."]),
    dict(id="Table S12", tier="supplementary", section="care", paper="Supplement", make="adjusted_comparisons",
         file="Table_S12_adjusted_comparisons_with_F29",
         title="Care and historical medication exposure compared with F29, after adjustment",
         question="Do differences in care and medicines between diagnosis groups remain after allowing for age, sex, "
                  "ethnicity, deprivation, route into care and year?",
         who="People in the cohort under SLaM care at the 1-year (A) or 4-year (B) landmark, grouped by first diagnosis.",
         shows="For each outcome, a rate ratio (counts per year under care; negative binomial regression) or odds ratio "
               "(yes/no outcomes; logistic regression) for each group compared with F29, with its 95% CI and p-value.",
         read=["1 = same as F29; above 1 = more than F29; below 1 = less. Intervals that include 1 are compatible with no "
               "difference."],
         notes=["Adjusted for age, sex, ethnicity, deprivation, route into care and calendar period; complete cases. "
                "Rate ratios leave out people with no recorded time under care before the landmark.",
                "Medication odds ratios include pre-index dose records. See Tables S17–S18 for receipt since diagnosis.",
                "p: two-sided test that the ratio is 1 (Wald test from the same model; robust standard errors where a "
                "Poisson model replaced the negative binomial). Many comparisons are shown, so expect some p < 0.05 by chance.",
                "Bed-day rate ratios are omitted where contributing months contain more bed days than recorded active days.",
                "A dash marks an unavailable or unstable contrast. Rate ratios require at least {min_cell} distinct service users in both comparison groups.",
                "Comparisons by the diagnosis held at the landmark, and every covariate's estimate, are in the technical "
                "outputs (10_secondary_models.csv)."]),
    dict(id="Table S13", tier="supplementary", section="care", paper="Supplement", make="time_to_treatment",
         file="Table_S13_time_to_first_prescription",
         title="Time from first diagnosis to first recorded mention of each medicine with a documented dose",
         question="When was each treatment endpoint first recorded after diagnosis?",
         who="For each endpoint, people with no earlier occurrence and ascertainable first-dose timing. For two distinct antipsychotics the endpoint is the second drug.",
         shows="Estimated percentage with a documented dose by 1 and 4 years (discharge and death compete), and time "
               "to the first such record among those with one (A); and, for each medicine, adjusted hazard ratios "
               "comparing each diagnosis group with F29 (B).",
         read=["Estimated percentages with 95% CIs as in Table 2.",
               "Time to the first documented dose is given in years, months (an average month: 365.25 / 12 days) and "
               "days. A median of 0 days means that for at least half of those with a dose, it was first recorded on "
               "the day of diagnosis."],
         notes=[_CIF_NOTE,
                "Panel B: cause-specific Cox models, one per medicine, in the same people as panel A, adjusted for age, "
                "sex, ethnicity, deprivation, route into care and calendar period (complete cases). Discharge, death "
                "and the end of follow-up end each person's time, so an HR compares the rate of first doses among people "
                "still under SLaM care: above 1 = recorded sooner than in F29. p: two-sided Wald test that the HR is 1. "
                "Eight medicines and six groups give many comparisons, so expect some p < 0.05 by chance. '(s)' = a "
                "model count hidden because its difference from panel A's would be fewer than {min_cell}.",
                "Where a row's count of people is hidden ('(s)'), its estimates are withheld ('-'). The time to the first documented "
                "dose is still shown if at least {min_cell} people had one.", "Follow-up ends at {rx_end}, the earlier of the study end and the medication extract cut-off ({meds_end}).",
                "'<10' = fewer than {min_cell} people. '(s)' hides a related count so that subtraction across "
                "medicine blocks or diagnosis groups cannot reveal the small count."]),
    dict(id="Table S14", tier="supplementary", section="care", paper="Supplement", make="mortality",
         file="Table_S14_mortality", title="Deaths, by diagnosis group (exploratory)",
         question="Did death rates differ between diagnosis groups?",
         who="People with positive follow-up from first diagnosis or, for landmark analyses, from the landmark while under care.",
         shows="A: deaths and crude death rates per 1,000 person-years. B: hazard ratios for death compared with F29, "
               "adjusted for the usual characteristics.",
         read=["The protocol treats this as exploratory: groups differ in age and follow-up, and deaths are few."],
         notes=["Deaths from the linked death record, up to {end}.", "'<10' = fewer than {min_cell} people. (s) protects a small difference from a starting group."]),
    dict(id="Figure S2", tier="supplementary", section="robust", paper="Supplement", make="fig_sensitivity",
         file="Figure_S02_sensitivity_analyses",
         title="Sensitivity analyses: do the main results change when the analysis is repeated in different ways?",
         question="Are the main findings robust to who is included and to missing data?",
         who="The primary analysis set and the subsets defined by each sensitivity analysis. (s) masks a sample size to protect a small difference.",
         shows="A: the estimated percentage with a specific diagnosis by 4 years in each analysis (dotted line = main "
               "analysis). Further panels: adjusted HRs for the characteristics most clearly associated with a specific "
               "diagnosis in the main analysis.",
         read=["If the markers sit close to the main analysis, the finding does not depend on that choice.",
               "Restricting to people with longer or more intense care (e.g. at least 2 admissions) is expected to "
               "raise the percentage because continued contact gives more opportunity to record a diagnosis."],
         notes=["Sensitivity analyses as listed in the protocol (S1-S7) plus {s8_note} and multiple "
                "imputation of missing characteristics (adjusted model only).",
                "{s5_primary}",
                "An analysis is not reported if it removes fewer than {min_cell} people (the difference would reveal a "
                "small number) or leaves too few to analyse.{sens_skipped}"]),
    dict(id="Table S15", tier="supplementary", section="robust", paper="Supplement", make="sensitivity_summary",
         file="Table_S15_sensitivity_analyses_summary",
         title="Sensitivity analyses: people, specific diagnoses and estimated percentages",
         question="How many people does each sensitivity analysis include, and what does it estimate?",
         who="As Figure S2.", shows="One row per analysis.",
         read=["Compare each row with the first (main) row."],
         notes=["'<10' = fewer than {min_cell} people. (s) protects differences between nested groups.", "{s5_primary}",
                "An analysis is not reported if it removes fewer than {min_cell} people (the difference would reveal a "
                "small number) or leaves too few to analyse.{sens_skipped}"]),
    dict(id="Table S16", tier="supplementary", section="robust", paper="Supplement", make="sensitivity_cox",
         file="Table_S16_sensitivity_analyses_hazard_ratios",
         title="Sensitivity analyses: adjusted hazard ratios in every analysis",
         question="Do the associations in Figure 5 hold in every sensitivity analysis?",
         who="As Figure S2.",
         shows="Rows: characteristics (vs their reference group). Columns: Main = main analysis; S1-S8 as in Table S15; "
               "MI = multiple imputation.",
         read=["Compare across a row."],
         notes=["Adjusted for all characteristics shown.",
                "'-' = not estimated in that analysis (too few people or specific diagnoses in a group).",
                "p: two-sided test that the hazard ratio is 1 (Wald test from the same model; for MI, pooled across the "
                "imputed datasets by Rubin's rules). The sensitivity analyses ask whether the estimates stay similar, "
                "so compare the hazard ratios more than the p-values: smaller analyses give larger p-values."]),
    dict(id="Table S20", tier="supplementary", section="robust", paper="Supplement", make="equal_window",
         file="Table_S20_figure5_same_follow_up_for_every_period",
         title="Figure 5 check: the same model with every calendar period followed for the same time",
         question="Is the lower rate of specific diagnoses in the latest calendar period explained by its shorter follow-up?",
         who="The main analysis as in Figure 5, beside the same model restricted to people diagnosed on or before "
             "{window_last}, each followed for at most {window_years} years.",
         shows="Adjusted hazard ratios (HRs, 95% CI; p) from the protocol's primary Cox model, and from the same model "
               "with the same follow-up window for every period. The rows for year of diagnosis come first.",
         read=["A hazard ratio already compares people at the same time since diagnosis, so shorter follow-up on its "
               "own does not lower it. Follow-up length could still matter through diagnoses recorded late, or through "
               "when and why follow-up ends. With the same {window_years} years for everyone, neither can differ "
               "between periods.",
               "If the latest period's HR is similar in both columns, its shorter follow-up does not explain it. If it "
               "moves towards 1 with the same window, part of the difference came from follow-up.",
               "The columns can also differ if an association changes with time since diagnosis: the second column "
               "covers only the first {window_years} years after diagnosis."],
         notes=["An exploratory check, not in the registered protocol. Same characteristics and method as Figure 5. "
                "Follow-up ends at a specific diagnosis, discharge, death or {window_years} years, whichever comes first.",
                "In the second column the latest period includes only diagnoses up to {window_last}.",
                "'-' = not estimated (too few specific diagnoses in a group within the window). (s) = a count hidden "
                "because its difference from the main analysis would be fewer than {min_cell}.",
                "p: two-sided test that the hazard ratio is 1 (Wald test from the same model). The second column has "
                "fewer people and less follow-up, so its p-values are larger for the same hazard ratio."],
         keys=["{window_period}."]),
    # ---------------------------------------------------------------- checks
    dict(id="Table S17", tier="supplementary", section="care", paper="Supplement", make="interval_receipt",
         file="Table_S17_dose_records_since_diagnosis", title="Medication recorded between diagnosis and the landmark",
         question="What proportion could have a dose recorded during this interval?",
         who="People alive and active at a landmark within medication coverage, including re-referrals.",
         shows="The lower bound counts definite receipt. The upper bound also allows receipt when the first and last records leave timing uncertain.",
         read=["Antipsychotic counts use distinct named drug groups. Depot exposure is identified by drug class. "
               "The ranges describe documentation and include rounding for disclosure. They are not confidence intervals."],
         notes=["Index and landmark days are included. A dated endpoint in the interval confirms receipt. A record on either side only allows an intervening mention if the mention count permits it.",
                "Published ranges allow a disclosure margin at each end and are rounded outwards, more coarsely for smaller groups. "
                "Each band spans at least {min_cell} people. No nested counts are printed.",
                "Main uses all eligible people. {landmark_sets} use the landmark restrictions defined in Table S18. "
                "No separate estimate means the restricted group is identical to Main or differs by fewer than {min_cell} people. Withheld covers small groups."]),
    dict(id="Table S18", tier="supplementary", section="robust", paper="Supplement", make="secondary_sensitivities", front_read=True,
         file="Table_S18_secondary_landmark_sensitivities", title="Secondary outcomes under the landmark restrictions",
         question="How do landmark status and adjusted comparisons with F29 change under the protocol restrictions?",
         who="Status uses everyone reaching the calendar landmark. Historical medication models use everyone in active care; service-rate models, those with some measured time under care. "
             "Interval medication models require active care and a landmark within medication coverage. Mortality follow-up starts at the landmark among survivors under care.",
         shows="Percentages of people by first diagnosis, then adjusted rate ratios (IRR), odds ratios (OR) and mortality hazard ratios (HR), with 95% confidence intervals.",
         read=["Start with the year summaries for overall status and selected adjusted comparisons of schizophrenia with F29. The full tables follow.",
               "Higher and lower mark ranges wholly above or below Main. Overlapping ranges can still have different estimates. Status ranges protect small counts. Model ranges are 95% confidence intervals. These comparisons are descriptive.",
               "Main includes all eligible people. {s5_landmark}",
               "S6 requires a positive psychotic symptom recorded by the month of first diagnosis in every group. S1 requires 365 active days, S3 frequent clinical contact, S4 at least {min_admissions} inferred bed-use starts and S7 no first discharge by the landmark.",
               "No separate estimate means fewer than {min_cell} exclusions from Main, including zero. Unavailable indicates an unestimable contrast. Interval timing unresolved means the dose dates cannot classify everyone. Table S17 gives the possible range of receipt."],
         notes=["S1 requires 365 accumulated active days. S3 requires the minimum clinical contact frequency in every active follow-up year, prorated for active months. "
                "S4 requires at least {min_admissions} inferred bed-use starts. Monthly restrictions run from index month through the month before the landmark and stop at the last complete month before or at death. "
                "S7 requires no first discharge by the landmark. S2 is primary only. Selections on service use describe different populations.",
                "Intervals of possible medication receipt are in S17. An interval OR is fitted only if timing is determinate for all otherwise eligible complete cases. "
                "Historical ORs include dose records before diagnosis.",
                "Status and diagnoses held by those active or discharged use outward percentage bands. No separate estimate means zero or fewer than {min_cell} exclusions from Main. Withheld protects small populations. "
                "Unavailable covers sparse, unstable or absent F29 contrasts. A defining outcome is omitted."]),
    dict(id="Table S19", tier="supplementary", section="robust", paper="Supplement", make="symptom_followup",
         file="Table_S19_symptom_restricted_followup", title="Return to care, first medication and mortality with symptom corroboration",
         question="How do follow-up outcomes change when all people have a documented positive symptom by the index month?",
         who="People eligible for the corresponding Main or S6 analysis in Tables S9, S13 and S14.",
         shows="Return frequencies among discharged people, time and frequency among returners, median time by Kaplan–Meier, cumulative incidence of first dose and adjusted mortality HRs.",
         read=["First-dose estimates use the S13 risk sets and competing events. For two distinct antipsychotics the event is the second drug. Mortality follow-up starts at diagnosis."],
         notes=["Percentages are shown in outward bands. No separate estimate covers zero or fewer than {min_cell} exclusions. Small groups are withheld. Unavailable includes a median that was never reached or a contrast that could not be estimated. "
                "A dash denotes an unavailable result."]),
    dict(id="Check C1", tier="checks", section="checks", paper="Not for publication", make="flow_table",
         file="Check_C1_cohort_derivation_steps", title="Every cohort selection step, as logged by the code",
         question="Did each selection step remove the expected number of people?",
         who="The whole extract.", shows="The raw log behind Figure 1.",
         read=["Indented rows are sub-counts or further steps."],
         notes=["'<10' = fewer than {min_cell} people; '(s)' = a step whose number is hidden because the people "
                "removed just before or after it, fewer than {min_cell}, could otherwise be worked out. Its removal is "
                "counted with the next step shown, as in Figure 1."]),
    dict(id="Check C2", tier="checks", section="checks", paper="Not for publication", make="activity_check",
         file="Check_C2_activity_data_completeness", title="Completeness of the monthly activity data at the end of the "
                                                           "extract",
         question="Where do the activity data stop being complete? (This sets the end of follow-up.)",
         who="All people in the monthly activity file.",
         shows="Average number of people in contact per day, by month, for the last 18 months of data.",
         read=["A sudden fall marks where the extract stops being complete; follow-up ends before it."], notes=[]),
    dict(id="Check C3", tier="checks", section="checks", paper="Not for publication", make="missing_check",
         file="Check_C3_missing_data", title="Missing data in the model characteristics",
         question="How much is missing, and is multiple imputation needed?",
         who="The study cohort and the primary analysis set.", shows="Percentage missing for each characteristic.",
         read=["The protocol uses multiple imputation if any characteristic is more than 10% missing."], notes=[]),
    dict(id="Check C4", tier="checks", section="checks", paper="Not for publication", make="entry_check",
         file="Check_C4_route_into_care_source", title="How route into care was worked out",
         question="Which team types gave each route into care, and how often did the fallback decide it?",
         who="The study cohort.", shows="Counts by the service type of the team that recorded the first diagnosis "
                                         "(from the team lookup), and by route into care.",
         read=["{route_rule} 'Not in lookup' rows are the people whose team's type is not known."],
         notes=[]),
    dict(id="Check C5", tier="checks", section="checks", paper="Not for publication", make="notes_table",
         file="Check_C5_run_notes", title="Notes recorded during the run",
         question="Did anything go wrong or need a decision?", who="-", shows="Warnings, model failures and data-end "
                                                                              "decisions logged by the code.",
         read=["Square brackets name the analysis a note refers to, for example its landmark, outcome and grouping."],
         notes=[]),
    dict(id="Check C6", tier="checks", section="checks", paper="Not for publication", make="oasis_check",
         file="Check_C6_OASIS_diagnoses", title="Where OASIS diagnoses come in each person's sequence",
         question="Does OASIS always record the first diagnosis, and whom does the OASIS rule leave out?",
         who="People in the extract with a first diagnosis before the end of usable data and a diagnosing team "
             "recorded.",
         shows="People with a diagnosis recorded by OASIS, by whether OASIS recorded their first diagnosis.",
         read=["{oasis_rule}", "The second and third rows are the people the protocol's rule keeps. A large third row "
               "would mean OASIS often follows another team, for example after a brief psychotic episode seen first in "
               "A&E."],
         notes=[]),
]
