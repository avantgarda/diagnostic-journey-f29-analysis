# Diagnostic trajectories after unspecified psychosis (F29)

This repository contains the Python analysis code for a retrospective cohort study at South London and Maudsley NHS Foundation Trust (SLaM). We used electronic health records from Clinical Record Interactive Search (CRIS) to estimate how often and how soon a more specific diagnosis was recorded after a first diagnosis of unspecified psychosis (ICD-10 F29).

The primary analysis includes people still in care and under observation 31 days after their F29 diagnosis. Follow-up starts on the diagnosis date, so specific diagnoses recorded during the first month count. Discharge and death are competing events. In the wider cohort, the one- and four-year analyses compare diagnoses, treatment and service use. An exploratory analysis examines all-cause mortality.

**You can run the full workflow on synthetic records without access to CRIS.**

[Study protocol](#study-protocol) · [Methods and inputs](METHODS.md) · [Analysis code](#find-the-analysis) · [How to cite](#how-to-cite)

## Run the synthetic demonstration

In a fresh Python 3.12 environment, run these commands from the repository root.

```sh
python -m pip install .
python -m unittest discover -s tests
python -m f29.demo Results/demo
```

The demonstration generates records in memory and requires a new output directory. Open `Results/demo/00_START_HERE_results_guide.html` to view the tables and figures. The synthetic estimates have no clinical interpretation. With small or sparse inputs, some models or cumulative incidence curves may be impossible to estimate.

## Find the analysis

[Methods and inputs](METHODS.md) describes the study populations, departures from the protocol and the data required by each analysis. It also maps the figures and tables to their analyses.

| Question | Source |
| --- | --- |
| Which settings and diagnoses define the study? | [config](src/f29/config.py), [schema](src/f29/schema.py) |
| Who enters, stays under observation or leaves care? | [derive](src/f29/derive.py) |
| How do diagnoses change over time? | [descriptives](src/f29/descriptives.py), [primary](src/f29/primary.py) |
| What happens at one and four years? | [secondary](src/f29/secondary.py), [robustness](src/f29/robustness.py) |
| How are associations, uncertainty and competing events estimated? | [models](src/f29/models.py) |
| Which counts can be displayed together? | [report](src/f29/report.py), [present](src/f29/present.py) |
| Where are the figures, tables and run order defined? | [figures](src/f29/figures.py), [catalogue](src/f29/catalogue.py), [book](src/f29/book.py), [run](src/f29/run.py) |

## Data access

The study records, extract dictionaries, site lookup files and study results remain restricted. This repository provides no access to them. Authorised researchers supply a separate local adapter returning `StudyData` in their secure environment. The statistical analysis and display functions are the same as in the demonstration. Access to the original inputs and the restricted mapping is necessary to reproduce the study estimates.

All working frames, saved analyses, technical outputs, logs and disclosure checks derived from restricted inputs must remain in the approved environment. Suppression and creation of a paper ZIP do not constitute approval to release results.

## Reproducing the study analysis

The revision tagged `verified/paper1-2026-12-21` (`b691a4a`) identifies the analysis code used for the reproducibility check. The statistical modules in this checkout are unchanged from that revision. The package requirements describe compatible versions. For a close reproduction, record the exact interpreter, package versions and numerical libraries used in the original run.

The study replay used Python 3.12 and inherited the numerical settings of the study environment. A fresh process reported two OpenBLAS pools with eight threads each and eight NumExpr threads. The original and refactored implementations reproduced the archived results under those conditions. The comparison covered saved numerical values and displayed results, allowing differences in provenance and file metadata.

Thread limits can affect whether a negative binomial fit passes the convergence and standard error checks in [models.py](src/f29/models.py). When both optimisers fail those checks, the analysis uses Poisson regression with robust standard errors. A single-thread replay changed some of these decisions and some secondary estimates and intervals. Check the model notes and unrounded estimates when comparing runs.

To inspect the numerical environment, run this in a fresh interpreter with the study dependencies, `threadpoolctl` and `numexpr` installed.

```python
import numpy
import scipy.linalg
import statsmodels.api
import numexpr
from threadpoolctl import threadpool_info

for pool in threadpool_info():
    print(pool["internal_api"], pool["version"], pool["num_threads"])
print("NumExpr", numexpr.get_num_threads())
```

If you configure thread limits, set them before starting Python. The library build, operating system and hardware can also affect results. Eight threads alone cannot guarantee identical estimates on another system. The demonstration runs with synthetic data and can use the local defaults.

## How to cite

Please cite the software and the study protocol. Include the Git revision you ran so readers can identify the exact code.

### Software

[Eoin Gogarty](https://orcid.org/0000-0003-4137-4220). *Diagnostic trajectories after unspecified psychosis (F29)*. Python package `diagnostic-journey-f29-analysis`, version 0.1.0. [Machine-readable citation](CITATION.cff).

### Study protocol

Eoin Gogarty, Cameron Watson, Maximin Lange, Ben Carter, Sameer Jauhar, Robin Murray, Robert Stewart, Matthew Broadbent, Samuel Swidzinski, Katherine Beck, Ana Rita Moura and Fiona Gaughran. *Protocol for: Diagnostic trajectories of patients receiving unspecified psychosis-spectrum diagnoses – A retrospective, longitudinal, register-based study in a large UK secondary mental healthcare service from 2007–2024*. medRxiv preprint, version 1, 24 October 2026. [doi:10.64898/2026.10.22.26366201](https://doi.org/10.64898/2026.10.22.26366201).

## Funding and acknowledgements

[Maudsley Charity](https://maudsleycharity.org/our-grants/living-well-with-psychosis-research-and-services/) supports the wider King’s College London project *Recognition and Evidence Based Management of Bipolar Disorder in Psychosis Pathways* through its Living Well with Psychosis programme.

We thank the people whose records made this study possible and the CRIS team at SLaM.

## Licence

The [BSD 3-Clause licence](LICENSE) covers the analysis code, tests and synthetic demonstration. It grants no rights to the study data or the restricted data adapter. Third-party packages retain their own licences.
