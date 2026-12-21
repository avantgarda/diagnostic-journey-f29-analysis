"""Research input contract and source-independent reductions used during ingestion."""
from dataclasses import dataclass
import re

import numpy as np
import pandas as pd

from .config import DX_LABEL


def positive_symptoms(counts, keep):
    """At least one positive symptom mention in either source. Missing counts mean zero."""
    pos = np.zeros(int(keep.sum()), dtype=bool)
    for s in counts:
        pos |= pd.to_numeric(counts[s], errors="coerce").fillna(0).to_numpy()[keep] > 0
    return pos


def reconcile_doses(out):
    """Reconcile singleton dose dates in place. Reject contradictory histories."""
    # One qualified record fixes both extrema, even if one field was left blank.
    single = out["mentions"].eq(1)
    out.loc[single, "dose_date"] = out.loc[single, "dose_date"].fillna(out.loc[single, "last_dose"])
    out.loc[single, "last_dose"] = out.loc[single, "last_dose"].fillna(out.loc[single, "dose_date"])
    reversed_dates = out["last_dose"] < out["dose_date"]
    conflicting = out["last_dose"].gt(out["dose_date"]) & single
    if reversed_dates.any() or conflicting.any():
        raise ValueError("Medication extract has contradictory first/last dose dates or singleton counts. "
                         "Check the dose-qualified fields before analysing medication timing.")


def monthly_totals(mon):
    """Combine paired service counts and approximate admissions by runs of bed months."""
    def add(a, b):
        return (mon[a].astype("uint32") + mon[b]).astype("uint16")

    mon["bed"] = add("ward", "intensive")
    mon["cmht"] = add("community_direct", "community_indirect")
    mon["ed"] = add("emergency_direct", "emergency_indirect")
    mon["htt_contacts"] = add("home_direct", "home_indirect")
    mon = mon.rename(columns={"intensive": "picu", "home_days": "htt_days",
                              "care_days": "active", "detentions": "mha"})
    mon = mon.drop(columns=["community_direct", "community_indirect", "emergency_direct",
                            "emergency_indirect", "home_direct",
                            "home_indirect", "ward"])
    # ASSUMPTION: an admission starts in a month with bed days whose preceding month had none
    mon = mon.sort_values(["pid", "ym"]).reset_index(drop=True)
    prev_bed = ((mon["pid"].shift() == mon["pid"]) & (mon["ym"].shift() == mon["ym"] - 1)
                & (mon["bed"].shift().fillna(0) > 0))
    mon["adm"] = ((mon["bed"] > 0) & ~prev_bed).astype("uint8")
    return mon


@dataclass(frozen=True)
class StudyData:
    """Canonical, in-memory inputs. No source identifiers, raw team names or additional fields."""
    participants: pd.DataFrame
    episodes: pd.DataFrame
    medicines: pd.DataFrame
    months: pd.DataFrame
    services: dict[str, str]

    def validate(self):
        required = {
            "participants": "pid dob death_date first_accepted latest_discharge sex ethnicity",
            "episodes": "pid dx epid start end team",
            "medicines": "pid agent dose_date last_dose mentions cls",
            "months": "pid ym picu htt_days active mha pos_sym imd bed cmht ed htt_contacts adm",
        }
        dates = {"dob", "death_date", "first_accepted", "latest_discharge", "first_sud_date",
                 "start", "end", "dose_date", "last_dose"}
        for table, columns in required.items():
            frame = getattr(self, table)
            expected = set(columns.split())
            optional = {"first_sud_date"} if table == "participants" else set()
            if (not frame.columns.is_unique or expected - set(frame) or set(frame) - expected - optional):
                raise ValueError(f"{table} does not match the study schema")
            if frame.pid.isna().any() or not pd.api.types.is_integer_dtype(frame.pid):
                raise ValueError(f"{table} needs non-null integer keys")
            if table != "participants" and not frame.pid.isin(self.participants.pid).all():
                raise ValueError(f"{table} contains an unknown participant")
            for field in dates.intersection(frame):
                if not pd.api.types.is_datetime64_any_dtype(frame[field]):
                    raise ValueError(f"{table}.{field} must be a datetime column")
        if self.participants.pid.duplicated().any():
            raise ValueError("Duplicate participant")
        if self.months.duplicated(["pid", "ym"]).any():
            raise ValueError("Duplicate participant-month")
        if not self.episodes.dx.isin(DX_LABEL).all():
            raise ValueError("Unknown diagnosis")
        if not pd.MultiIndex.from_frame(self.episodes[["pid", "start", "epid"]]).is_monotonic_increasing:
            raise ValueError("Episodes must be ordered by participant, date and episode number")
        token = re.compile(r"(?:site|oasis)_\d+")
        if not all(isinstance(k, str) and token.fullmatch(k) for k in
                   [*self.services, *self.episodes.team.dropna().unique()]):
            raise ValueError("Use only coded team tokens")
