# Diagnostic trajectories after unspecified psychosis (F29)

This Python package studies what happens after a first recorded F29 diagnosis in a longitudinal mental health record. It estimates the probability of a subsequent specific diagnosis while a person remains in care, with discharge and death as competing events. It also describes diagnostic stability, treatment, service use and mortality.

The [study protocol](https://doi.org/10.64898/2026.10.22.26366201) describes the South London and Maudsley cohort. [Methods and inputs](METHODS.md) explains the analysis populations, departures from the protocol and the data contract.

## Run a demonstration

Use Python 3.12 in a fresh environment. From this directory run

```sh
python -m pip install .
python -m unittest discover -s tests
python -m f29.demo Results/demo
```

The demonstration generates invented records in memory, then runs the full workflow. It requires a new output directory. Open `Results/demo/00_START_HERE_results_guide.html` to inspect the tables and figures. The demo values have no clinical interpretation. With small or unusually sparse inputs, a model or an entire competing-risk calculation may be inestimable.

## Find the analysis

| Question | Source |
| --- | --- |
| Which settings and diagnoses define the study? | [config](src/f29/config.py), [schema](src/f29/schema.py) |
| Who enters, stays under observation or leaves care? | [derive](src/f29/derive.py) |
| How do diagnoses change over time? | [descriptives](src/f29/descriptives.py), [primary](src/f29/primary.py) |
| What happens at one and four years? | [secondary](src/f29/secondary.py), [robustness](src/f29/robustness.py) |
| How are associations, uncertainty and competing events estimated? | [models](src/f29/models.py) |
| Which counts can be displayed together? | [report](src/f29/report.py), [present](src/f29/present.py) |
| Where are the figures, tables and run order defined? | [figures](src/f29/figures.py), [catalogue](src/f29/catalogue.py), [book](src/f29/book.py), [run](src/f29/run.py) |

## Data access and reproducibility

The study uses restricted records. This repository contains no study records, extract dictionaries, site lookup files, study results or access mechanism. Authorised researchers supply a separate local adapter returning `StudyData` in their secure environment. The statistical analysis and display functions are the same as in the demonstration. Access to the original inputs and the restricted mapping is necessary to reproduce the study estimates.

All working frames, saved analyses, technical outputs, logs and disclosure checks derived from restricted inputs must remain in the approved environment. Suppression and creation of a paper ZIP do not constitute approval to release results.

## Reproducing the study analysis

The local revision labelled `verified/paper1-2026-12-21` (`b691a4a`) identifies the analysis code used for the reproducibility check. The statistical modules in this checkout are unchanged from that revision. The package requirements describe compatible versions. For a close reproduction, record the exact interpreter, package versions and numerical libraries used in the original run.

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

## Licence and citation

The [BSD 3-Clause licence](LICENSE) covers the analysis code, tests and synthetic demonstration. It grants no rights to the study data or the restricted data adapter. Third-party packages retain their own licences.

If you use this code, please cite the [study protocol](https://doi.org/10.64898/2026.10.22.26366201) and report the Git revision you used.
