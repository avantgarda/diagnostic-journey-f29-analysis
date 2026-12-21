"""
Paper 1 - Diagnostic trajectories of patients receiving unspecified psychosis-spectrum
diagnoses (F29) in SLaM.
Protocol: medRxiv 10.64898/2026.10.22.26366201.

Modules, in the order the analysis uses them:

    config        settings, code lists, labels; every ASSUMPTION is here
    utils         date and data-frame helpers
    report        run log, cohort-flow log, small-number (disclosure) formatting
    schema        canonical research inputs and validation
    derive        cohort entry, covariates, episodes of care, follow-up, analysis datasets
    models        thin wrappers around lifelines / statsmodels / miceforest
    descriptives  Table 1 (tableone) and temporal trends
    primary       primary outcome, destinations, subgroups, sensitivity patient sets
    secondary     landmark outcomes, re-presentation, mortality, time to treatment
    figures       annotated figures (flow diagram, trends, outcomes, destinations, forest, ...)
    present       formatted, plain-English tables, and the headline numbers the guide quotes
    catalogue     every output in story order with its title, cohort, explanation and notes
    book          writes the results guide (HTML), the formatted workbook and the output folders
    run           main(): runs everything in protocol order and saves the outputs
    version       which commit of the code is running (recorded in every run)
"""
from .version import CODE_ID, CODE_VERSION   # noqa: F401
