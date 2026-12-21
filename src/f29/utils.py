"""Small date and data-frame helpers shared by every module."""
import numpy as np
import pandas as pd

from .config import LEVELS

FAR = pd.Timestamp("2200-01-01")   # stands in for "never" when comparing dates
MONTH_DAYS = 365.25 / 12           # days in an average month: months = years * 12 = days / MONTH_DAYS


def to_date(s):
    """Excel exports are read as str and contain mixed date formats (see notebook)."""
    try:
        out = pd.to_datetime(s, format="mixed", errors="coerce")
    except (TypeError, ValueError):
        out = pd.to_datetime(s, errors="coerce")
    return out.dt.normalize()


def ym_of(d):
    """Month index (year*12 + month-1) of a datetime Series."""
    return d.dt.year * 12 + (d.dt.month - 1)


def ym_start(ym):
    """First day of each month index."""
    ym = np.asarray(ym, dtype="int64")
    return pd.to_datetime(pd.DataFrame({"year": ym // 12, "month": ym % 12 + 1, "day": 1}))


def _rowwise(args, how):
    idx = next(a.index for a in args if isinstance(a, pd.Series))
    cols = [a if isinstance(a, pd.Series) else pd.Series(pd.Timestamp(a), index=idx) for a in args]
    return getattr(pd.concat(cols, axis=1), how)(axis=1)


def dmin(*args):
    """Row-wise earliest of date Series / single dates (NaT ignored)."""
    return _rowwise(args, "min")


def dmax(*args):
    """Row-wise latest of date Series / single dates (NaT ignored)."""
    return _rowwise(args, "max")


def yrs(end, start):
    """Years between two date Series; a same-day (or earlier) end counts as half a day."""
    return (end - start).dt.days.clip(lower=0.5) / 365.25


def lower_cols(df):
    df.columns = [str(c).strip().lower() for c in df.columns]
    return df


def need(df, cols, name):
    missing = [c for c in cols if c not in df.columns]
    if missing:
        raise KeyError(f"{name}: expected column(s) {missing} not found.\n"
                       f"Available columns: {list(df.columns)}")


def as_cat(s, var):
    """Categorical with the configured level order (first level = model reference)."""
    return pd.Categorical(s, categories=LEVELS[var])
