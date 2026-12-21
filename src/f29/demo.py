"""An entirely invented cohort. The distributions are arbitrary, for exercising the code only."""
import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from .config import CFG, DX_LABEL, ETHNICITY_ORDER
from .schema import StudyData, monthly_totals, reconcile_doses


def simulate(n=6000, seed=943):
    rng = np.random.default_rng(seed)
    pid = np.arange(n, dtype="int32")
    start = pd.Timestamp("2007-01-01")
    end = pd.Timestamp("2024-12-31")

    def days(lo, hi):
        return pd.to_timedelta(rng.integers(lo, hi, n), unit="D")

    contact = start + days(0, 5850)
    index = contact + days(0, 25)
    death = (index + days(30, 4500)).where(rng.random(n) < 0.13)
    people = pd.DataFrame(dict(
        pid=pid, dob=contact - days(16 * 365, 78 * 365), death_date=death.where(death <= end),
        first_accepted=contact, latest_discharge=end, sex=rng.choice(["Male", "Female"], n),
        ethnicity=rng.choice(ETHNICITY_ORDER, n), first_sud_date=(index - days(-120, 450)).where(rng.random(n) < .2),
    ))
    people.loc[rng.random(n) < .03, "ethnicity"] = None

    services = {"site_0": "Community", "site_1": "Acute Inpatient", "site_2": "Liaison Psychiatry",
                "oasis_3": "Early intervention"}
    first = np.where(rng.random(n) < .42, "F29", rng.choice(list(DX_LABEL), n))
    records = []
    for seq, diagnosis, date in [
        (1, first, index), (2, rng.choice(list(DX_LABEL), n), index + days(0, 900)),
        (3, rng.choice(CFG.SPECIFIC, n), index + days(901, 2000)),
    ]:
        keep = (date <= end) & (rng.random(n) < (1, .75, .4)[seq - 1])
        team = rng.choice([*services, "site_4", None], n, p=[.38, .32, .17, .02, .08, .03])
        records.append(pd.DataFrame(dict(pid=pid[keep], dx=diagnosis[keep], epid=seq,
                                         start=date[keep], end=end, team=team[keep])))
    episodes = pd.concat(records).sort_values(["pid", "start", "epid"], ignore_index=True)

    # Simulate consecutive active months, breaks and returns. A final year of zero activity
    # exercises the rule for incomplete follow-up. No individual study histories are used.
    calendar = pd.period_range(start, end, freq="M")
    month = calendar.year.to_numpy() * 12 + calendar.month.to_numpy() - 1
    month_id = np.tile(month, n)
    person = np.repeat(pid, len(month))
    time = month_id - (contact.year.to_numpy() * 12 + contact.month.to_numpy() - 1)[person]
    duration = rng.integers(1, 91, n)[person]
    active = ((time >= 0) & (time < duration)) | ((time > duration + 4) & (time < duration + 15))
    active &= month_id < 2024 * 12
    care = active * np.tile(calendar.days_in_month.to_numpy(), n)
    imd = rng.uniform(.5, 65, n).astype("float32")
    imd[rng.random(n) < .03] = np.nan

    def count(mean):
        return np.where(active, rng.poisson(mean, len(time)), 0).astype("uint16")

    monthly = pd.DataFrame(dict(
        pid=person, ym=month_id, imd=imd[person], pos_sym=active & (rng.random(len(time)) < .09),
        ward=count(9) * (rng.random(len(time)) < .12), intensive=count(.04),
        home_days=count(.4), care_days=care, detentions=count(.025), community_direct=count(2),
        community_indirect=count(1), emergency_direct=count(.18), emergency_indirect=count(.05),
        home_direct=count(.3), home_indirect=count(.1),
    ))
    medicines = []
    for group, agent in [("ap", "a"), ("ap", "b"), ("ap", "clozapine"), ("ap_depot", "c"),
                         ("lithium", "d"), ("valproate", "e"), ("antidepressant", "f"), ("benzodiazepine", "g")]:
        date = index + days(-60, 680)
        keep = (date < end) & (rng.random(n) < .45)
        mentions = rng.integers(1, 5, n)
        last = (date + days(0, 800)).where(mentions > 1, date)
        medicines.append(pd.DataFrame(dict(pid=pid[keep], cls=group, agent=agent, dose_date=date[keep],
                                           last_dose=last.where(last < end, end)[keep], mentions=mentions[keep])))
    meds = pd.concat(medicines, ignore_index=True)
    reconcile_doses(meds)
    return StudyData(people, episodes, meds, monthly_totals(monthly), services)


def main():
    from .run import main as analyse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path, help="New directory for the demonstration")
    out = parser.parse_args().out
    out.mkdir(parents=True, exist_ok=False)
    CFG.OUT_DIR = str(out)
    CFG.DATA_LABEL = "SYNTHETIC DATA — invented demonstration, no study results"
    results = analyse(simulate)
    if not results.get("_paper_archive"):
        raise RuntimeError("The demonstration did not produce a complete paper archive. Inspect the notes.")


if __name__ == "__main__":
    main()
