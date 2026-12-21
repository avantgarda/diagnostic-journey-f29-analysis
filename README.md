# Diagnostic trajectories after unspecified psychosis (F29)

We examined how often and how soon a more specific diagnosis followed a first recorded diagnosis of unspecified psychosis (ICD-10 F29). This retrospective cohort study used electronic health records from South London and Maudsley NHS Foundation Trust (SLaM) via Clinical Record Interactive Search (CRIS).

The primary analysis included people still in care 31 days after diagnosis. Follow-up began at diagnosis. Discharge and death were competing events.

## Run the analysis on synthetic data

Run these commands from the repository root in a fresh Python 3.12 environment. `Results/demo/` must not already exist.

```sh
python -m pip install .
python -m unittest discover -s tests
python -m f29.demo Results/demo
```

Open `Results/demo/00_START_HERE_results_guide.html` to view the tables and figures. The [demo](src/f29/demo.py) requires no CRIS access. Its estimates have no clinical interpretation.

## Analysis code

See [Methods and inputs](METHODS.md) for cohort definitions, departures from the protocol and the table and figure index.

| Analysis | Source |
| --- | --- |
| Study definitions and inputs | [config](src/f29/config.py), [schema](src/f29/schema.py) |
| Cohort entry and follow-up | [derive](src/f29/derive.py) |
| Diagnostic trajectories | [descriptives](src/f29/descriptives.py), [primary](src/f29/primary.py) |
| One- and four-year comparisons | [secondary](src/f29/secondary.py), [robustness](src/f29/robustness.py) |
| Statistical models | [models](src/f29/models.py) |
| Disclosure checks and table formatting | [report](src/f29/report.py), [present](src/f29/present.py) |
| Figures and tables | [figures](src/f29/figures.py), [catalogue](src/f29/catalogue.py), [book](src/f29/book.py) |
| Analysis sequence | [run](src/f29/run.py) |

## Data access and reproducibility

Study records and results are restricted. Reproducing the estimates requires authorised access to the original data and the private CRIS adapter.

Revision `b691a4a` reproduced the archived results under the study’s numerical settings. A single-thread run changed some secondary estimates.

## How to cite

Cite the software and study protocol. Include the Git revision you used.

### Software

[Eoin Gogarty](https://orcid.org/0000-0003-4137-4220). *Diagnostic trajectories after unspecified psychosis (F29)*. Python package `diagnostic-journey-f29-analysis`, version 0.1.0. [Machine-readable citation](CITATION.cff).

### Study protocol

Eoin Gogarty, Cameron Watson, Maximin Lange, Ben Carter, Sameer Jauhar, Robin Murray, Robert Stewart, Matthew Broadbent, Samuel Swidzinski, Katherine Beck, Ana Rita Moura and Fiona Gaughran. *Protocol for: Diagnostic trajectories of patients receiving unspecified psychosis-spectrum diagnoses – A retrospective, longitudinal, register-based study in a large UK secondary mental healthcare service from 2007–2024*. medRxiv preprint, version 1, 24 October 2026. [doi:10.64898/2026.10.22.26366201](https://doi.org/10.64898/2026.10.22.26366201).

## Funding and acknowledgements

[Maudsley Charity](https://maudsleycharity.org/our-grants/living-well-with-psychosis-research-and-services/) supports the wider King’s College London project *Recognition and Evidence Based Management of Bipolar Disorder in Psychosis Pathways* through its Living Well with Psychosis programme.

We thank the people whose records made this study possible and the CRIS team at SLaM.

## Licence

The [BSD 3-Clause licence](LICENSE) covers the code, tests and synthetic demonstration. It grants no rights to the study data or restricted adapter.
