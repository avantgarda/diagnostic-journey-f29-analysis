"""Independent checks of population, time, estimation and disclosure rules using invented data."""
import contextlib
import io
import unittest
from dataclasses import replace
from unittest.mock import patch

import numpy as np
import pandas as pd

from f29 import derive, models, report, run
from f29.config import CFG, RUN
from f29.demo import simulate
from f29.schema import positive_symptoms, reconcile_doses


class AnalysisTests(unittest.TestCase):
    def test_schema(self):
        data = simulate(30)
        data.validate()
        cases = [replace(data, participants=data.participants.assign(unneeded=True)),
                 replace(data, months=pd.concat([data.months, data.months.head(1)])),
                 replace(data, episodes=data.episodes.assign(team="real team name")),
                 replace(data, episodes=data.episodes.assign(pid=-1)),
                 replace(data, episodes=data.episodes.iloc[::-1])]
        for bad in cases:
            with self.assertRaises(ValueError):
                bad.validate()

    def test_positive_window(self):
        counts = pd.DataFrame({"x": [None, 0, 0, 2], "y": [0, 1, None, None]})
        keep = np.array([True, True, False, True])
        self.assertEqual(positive_symptoms(counts, keep).tolist(), [False, True, True])

    def test_irrecoverable_drop(self):
        dates = pd.date_range("2023-11-01", periods=5, freq="MS")
        month = dates.year * 12 + dates.month - 1
        for daily, expected in [([100, 100, 0, 0, 0], 1), ([100, 100, 0, 100, 100], 4),
                                ([100, 100, 90, 89, 88], 4)]:
            mon = pd.DataFrame(dict(ym=month, active=dates.days_in_month * daily))
            cutoff, check = derive.activity_data_end(mon)
            self.assertEqual(cutoff, month[expected])
            self.assertEqual(check.looks_complete.sum(), expected + 1)

    def test_any_diagnosing_team(self):
        df = pd.DataFrame(dict(pid=[1, 1, 2, 2, 3], team=["site_0", "oasis_1", None, "oasis_1", None]))
        r = derive.oasis_records(df)
        self.assertEqual(r["any"].tolist(), [True, True])
        self.assertEqual(r["only"].tolist(), [False, True])
        self.assertEqual(r["first"].tolist(), [False, True])

    def test_31_days_and_first_month_event(self):
        index = pd.Timestamp("2021-01-01")
        data = pd.DataFrame(dict(pid=range(4), first_dx="F29", index_date=index,
            discharge_date=index + pd.to_timedelta([30, 31, 32, 32], unit="D"),
            spec_date=index + pd.to_timedelta([5, 5, 0, np.nan], unit="D"),
            spec_dx="F20", death_obs=pd.NaT, prior_unqualified_bipolar=False,
            immediate_discharge=False, active_at_index=True))
        with patch.object(RUN, "admin_end", pd.Timestamp("2023-12-31")), contextlib.redirect_stdout(io.StringIO()):
            everyone, selected = derive.primary_sets(data)
        self.assertEqual(everyone.pid.tolist(), [0, 1, 3])
        self.assertEqual(selected.pid.tolist(), [1, 3])
        self.assertEqual(selected.status.tolist(), [1, 2])
        self.assertEqual(selected.time.iloc[0], 5 / 365.25)

    def test_admission_runs(self):
        m = simulate(8).months
        previous = m.groupby("pid").bed.shift(fill_value=0)
        self.assertTrue(m.adm.eq((m.bed > 0) & (previous == 0)).all())

    def test_singleton_dose(self):
        df = pd.DataFrame(dict(mentions=[1], dose_date=[pd.NaT], last_dose=[pd.Timestamp("2018-01-01")]))
        reconcile_doses(df)
        self.assertTrue(df.dose_date.eq(df.last_dose).all())
        with self.assertRaises(ValueError):
            reconcile_doses(df.assign(last_dose=pd.Timestamp("2018-01-02")))

    def test_competing_risks(self):
        from statsmodels.duration.survfunc import CumIncidenceRight
        rng = np.random.default_rng(4)
        t = rng.integers(1, 60, 800)
        s = rng.integers(0, 4, len(t))
        curves = models.cif_curves(t, s)
        with np.errstate(invalid="ignore", divide="ignore"):
            reference = CumIncidenceRight(t, s)
        for i, values in enumerate(reference.cinc, 1):
            np.testing.assert_allclose(curves[f"est_{i}"].loc[reference.times], values, rtol=1e-12, atol=1e-14)

    def test_imputation_threshold(self):
        with patch.object(CFG, "MI_FORCE", False):
            self.assertFalse(run.imputation_required(.1))
            self.assertTrue(run.imputation_required(np.nextafter(.1, 1.0)))

    def test_linked_masks(self):
        hidden = report.protect({"small": 5, "other": 11, "total": 16},
                                [(["small", "other"], "total")], fixed=["total"])
        self.assertEqual(hidden, {"small", "other"})
        self.assertEqual(str(report.cnt(9)), "<10")
        self.assertEqual(str(report.cnt(10)), "10")


if __name__ == "__main__":
    unittest.main()
