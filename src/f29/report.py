"""
Run log, cohort-flow log, run notes, and small-number (disclosure) formatting.

CRIS rule: counts of 1-9 are never reported. Everything that writes a count to a
table goes through one of these helpers.

Warnings raised by the statistical packages are not silenced: `noting_warnings` and
`capture_warnings` collect them so each distinct one is written to the run notes
(Check C5 / notes.txt) under the label of the model or table that raised it.
"""
from collections import Counter
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
import re
from textwrap import fill
from time import perf_counter
import traceback
import warnings

import numpy as np
import pandas as pd

from .config import CFG

FLOW = []    # cohort derivation steps -> 00_flow
NOTES = []   # run-time warnings / model failures -> notes.txt


_session = ContextVar("notebook_run_log", default=None)


def _duration(seconds):
    if seconds < 60:
        return f"{seconds:.1f}s"
    minutes, seconds = divmod(round(seconds), 60)
    return f"{minutes}m {seconds:02d}s"


def log(msg):
    """Routine detail goes to the internal log during notebook runs."""
    session = _session.get()
    print(msg, file=session[0] if session else None, flush=True)


def notice(msg):
    """Show a status or warning in the notebook as well as the internal log."""
    log(msg)
    if _session.get():
        print(msg, flush=True)


def notice_block(title, lines):
    """A plain-text block that stays legible in narrow notebook views and saved logs."""
    def wrap(line, indent):
        return fill(line, width=76, initial_indent=indent, subsequent_indent=indent,
                    break_long_words=False, break_on_hyphens=False)
    notice("\n" + "\n".join([wrap(title, ""), *(wrap(line, "    ") for line in lines)]) + "\n")


def note(msg, *, routine=False, summary=None, title=None):
    """Keep the full note in Check C5. Only warnings need an immediate notebook line."""
    detail = f"{title}: {msg}" if title else msg
    NOTES.append(detail)
    if routine or summary:
        log("  [NOTE] " + detail)
        if summary and _session.get():
            _session.get()[1][summary] += 1
    else:
        notice_block(f"Warning — {title}" if title else "Warning", msg.splitlines())


@contextmanager
def section(label):
    start = perf_counter()
    notice(f"Starting {label}")
    try:
        yield
    except BaseException:
        notice(f"{label} stopped after {_duration(perf_counter() - start)}")
        raise
    else:
        notice(f"{label}  {_duration(perf_counter() - start)}")


@contextmanager
def notebook_log(out_dir, mode):
    """Separate full-run and redraw records. Flush each message for long-running fits."""
    path = Path(out_dir) / "technical" / f"{mode}.log"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as stream:
        summaries = Counter()
        token = _session.set((stream, summaries))
        start = perf_counter()
        try:
            yield
        except BaseException:
            traceback.print_exc(file=stream)
            notice(f"{mode.capitalize()} stopped after {_duration(perf_counter() - start)}. Log: {path}")
            raise
        else:
            if summaries:
                notice_block("Model notes", [f"{name}: {n}" for name, n in summaries.items()])
            notice(f"{mode.capitalize()} complete in {_duration(perf_counter() - start)}. Log: {path}")
        finally:
            _session.reset(token)


def note_warnings(label, caught):
    """Write each distinct warning to the run notes once, with how often it occurred."""
    seen = {}
    for w in caught:
        key = f"{w.category.__name__}: {str(w.message).splitlines()[0][:160]}"
        seen[key] = seen.get(key, 0) + 1
    for key, n in seen.items():
        note(f"[{label}] {key}" + (f" (x{n})" if n > 1 else ""))


def capture_warnings(fn, *args, **kw):
    """Call `fn` and return (result, warnings it raised), so the caller can decide whether
    the warnings explain a fit it rejects or belong in the run notes."""
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        out = fn(*args, **kw)
    return out, caught


def noting_warnings(label, fn, *args, **kw):
    """Call `fn`; any warnings it raises (including just before it fails) go to the run
    notes under `label`."""
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        try:
            return fn(*args, **kw)
        finally:
            note_warnings(label, caught)


def flow(step, n, key=None):
    """Record a cohort-derivation step; `key` lets the flow diagram find it."""
    FLOW.append({"step": step, "n_patients": int(n), "key": key})
    if not _session.get():  # the protected flow is already saved as Check C1
        print(f"  {step:<75s} {int(n):>8,d}", flush=True)


def small(n):
    return 0 < n < CFG.MIN_CELL


def cnt(n):
    """A count for logs and notes, masked if 1-9."""
    n = int(n)
    return f"<{CFG.MIN_CELL}" if small(n) else f"{n:,d}"


def n_pct(n, denom):
    """'n (x.x%)', masked if n is 1-9."""
    n = int(n)
    if denom == 0:
        return "0"
    return f"<{CFG.MIN_CELL}" if small(n) else f"{n:,d} ({100 * n / denom:.1f}%)"


def med_iqr(x, d=1):
    x = pd.to_numeric(pd.Series(x), errors="coerce").dropna()
    if len(x) < CFG.MIN_CELL:
        return f"n<{CFG.MIN_CELL}" if len(x) else "-"
    q = x.quantile([.25, .5, .75]).values
    return f"{q[1]:.{d}f} ({q[0]:.{d}f}-{q[2]:.{d}f})"


def suppress_counts(tab):
    """Numeric table: replace counts 1-9 with '<10'."""
    out = tab.astype(object).copy()
    for c in out.columns:
        v = pd.to_numeric(tab[c], errors="coerce")
        out.loc[(v > 0) & (v < CFG.MIN_CELL), c] = f"<{CFG.MIN_CELL}"
    return out


def masked_label(v):
    """How a masked count is shown: '<10' if it is itself 1-9, else '(s)' (masked so that
    another count can't be worked out by subtraction)."""
    return f"<{CFG.MIN_CELL}" if small(v) else "(s)"


def protect(values, lines, hidden=(), unprinted=(), keep=(), fixed=()):
    """Primary and secondary suppression for counts tied together by totals.

    values: {cell: count}, any hashable cell names. lines: [(parts, total)], meaning the counts
    of the cells in `parts` add up to the count of the cell `total`. hidden: cells that are never
    shown at all (a group too small for a column, or a count shown nowhere). unprinted: cells no
    table prints that could still be worked out from those it does (the 'No' of a Yes/No item, a
    remainder); like printed cells they count as known, but hiding one costs the reader nothing.
    keep: printed cells to hide only when no other choice will do (the F29 and All columns).
    fixed: cells another output prints (a total in the cohort flow): never masked here. A masked
    count that a line gives from fixed cells and zeros is known to the reader, so the lines around
    it are closed instead (until 14 Dec 2026 such a total could be 'masked' here, which hid nothing).
    Returns the set of cells that must not be shown, hidden cells included.

    Counts of 1-9 are masked. Then, for every line and until nothing changes:
      - if exactly one non-zero count in the line (a part or the total) is masked, it could be
        worked out from the others;
      - if the total is shown and the masked parts add up to 1-9, that sum is itself a small
        count (people in any of those cells);
    so another non-zero part is masked too (or the total, if no part is left). The part chosen
    is, in order: one that is not the only non-zero part of another line (masking that would mean
    masking that line's total too: a Yes/No item where everyone said yes would lose its group's n);
    then an unprinted one, then a printed one not in `keep`; then one whose masking leaves the
    fewest other lines newly open to subtraction (preferring one that closes another line's gap);
    then the smallest. In a cross-tab this gives the usual rectangle of four masked cells rather
    than a cascade. The choice changes which count is lost, never the protection: every line is
    checked again until none is open to subtraction.
    Zero is shown: knowing that a cell is empty discloses no one. Checking each line on its own
    is the usual rule for tables; it does not search every combination of lines."""
    unprinted, keep, fixed = set(unprinted), set(keep), set(fixed)
    masked = ({c for c, v in values.items() if small(v)} | set(hidden)) - fixed
    revealed = set()                              # masked, but a line gives them from what is shown
    lines = [(list(parts), total) for parts, total in lines]
    member = {}
    for i, (parts, total) in enumerate(lines):
        for c in parts + [total]:
            member.setdefault(c, []).append(i)

    def unknown(i):
        parts, total = lines[i]
        return [c for c in parts + [total] if c in masked and c not in revealed and values[c] != 0]

    def cost(c, i):
        forced = opened = 0
        for j in member[c]:
            if j == i:
                continue
            parts, total = lines[j]
            if c in parts and total not in masked and not any(values[p] for p in parts if p != c):
                forced += 1                       # c equals that total: it would have to go too
            k = len(unknown(j))
            opened += 1 if k == 0 else -1 if k == 1 else 0
        return forced, 0 if c in unprinted else 2 if c in keep else 1, opened, values[c]

    changed = True
    while changed:
        changed = False
        for i, (parts, total) in enumerate(lines):
            masked_sum = sum(values[c] for c in parts if c in masked)
            if not (len(unknown(i)) == 1 or (total not in masked and small(masked_sum))):
                continue
            open_parts = [c for c in parts if c not in masked and c not in fixed and values[c] != 0]
            if open_parts:
                masked.add(min(open_parts, key=lambda c: cost(c, i)))
            elif total not in masked and total not in fixed and values[total] != 0:
                masked.add(total)
            elif len(unknown(i)) == 1:
                revealed.add(unknown(i)[0])
            else:
                continue
            changed = True
    return masked


def derivable(values, lines, known):
    """Every cell a reader can work out from the `known` cells, one line at a time (a line with
    one unknown count gives it), reusing what it learns; zeros count as known. Returns
    {cell: index of the line that gave it, or None if known from the start}."""
    how = {c: None for c in values if c in known or values[c] == 0}
    member = {}
    for i, (parts, total) in enumerate(lines):
        for c in [*parts, total]:
            member.setdefault(c, []).append(i)
    todo = list(range(len(lines)))
    while todo:
        i = todo.pop()
        parts, total = lines[i]
        unknown = [c for c in [*parts, total] if c not in how]
        if len(unknown) == 1:
            how[unknown[0]] = i
            todo.extend(member[unknown[0]])
    return how


def protect_chains(values, lines, printed, hidden=(), fixed=(), last=()):
    """Masking for counts linked in long chains, where most cells are never printed (Figure 3's
    numbers: the changes between any two times, and 'follow-up ended so far').

    report.protect counts every unprinted cell as known, which suits a 'No' row (the group minus
    'Yes') but not a change between two times that a reader can only work out if both ends are
    shown; there it hides far more than it needs to. Here a reader knows the printed cells that are
    not masked, the `fixed` cells (shown by another output) and every zero, and works out whatever
    the lines then give (`derivable`). Until nothing more is found: if a count of 1-9 can be worked
    out, or a known total less its known parts leaves 1-9, one more printed count on that
    derivation is masked (outside `last` if possible, then the one leaving the fewest such leaks,
    then the nearest, then the smallest).
    hidden: printed cells masked from the start (masked in another output).
    Returns (masked cells, cells it could not protect: they follow from fixed cells and zeros)."""
    printed, fixed, last = set(printed), set(fixed), set(last)
    masked = {c for c in printed if small(values[c]) and c not in fixed} | set(hidden)
    exposed = set()

    def leaks(hide):
        """What a reader could still work out with `hide` masked: (leak, the other cells of the
        line that gives it, the derivations) for each count of 1-9, then each line whose known
        total less its known parts leaves 1-9."""
        how = derivable(values, lines, {c for c in printed if c not in hide} | fixed)
        out = [(c, [x for x in [*lines[how[c]][0], lines[how[c]][1]] if x != c] if how[c] is not None else [])
               for c in values if c in how and small(values[c]) and c not in exposed]
        out += [(("sum", i), [x for x in [*parts, total] if x in how and values[x] != 0])
                for i, (parts, total) in enumerate(lines) if total in how and ("sum", i) not in exposed
                and small(sum(values[c] for c in parts if c not in how))]
        return out, how

    def options(cells, how):
        """Printed counts that can be masked, found by following each cell back to the line that
        gave it: {cell: steps back}."""
        seen, found, queue = set(), {}, [(c, 0) for c in cells]
        while queue:
            c, depth = queue.pop(0)
            if c in seen:
                continue
            seen.add(c)
            if c in printed and c not in masked and c not in fixed and values[c] != 0:
                found.setdefault(c, depth)
            elif how.get(c) is not None:
                parts, total = lines[how[c]]
                queue += [(x, depth + 1) for x in [*parts, total] if x != c]
        return found

    while True:
        found_leaks, how = leaks(masked)
        if not found_leaks:
            return masked, exposed
        leak, cells = found_leaks[0]
        found = options(cells, how)
        if not found:
            exposed.add(leak)
            continue
        # Look one step ahead: of the counts that would stop this leak, mask the one that leaves
        # the fewest leaks (so a run of close counts loses every other one, not all of them).
        masked.add(min(found, key=lambda c: (c in last, len(leaks(masked | {c})[0]), found[c], values[c], str(c))))


def suppress_set(d, keys):
    """Mask counts 1-9 among d[keys], whose total is known, and more of them wherever a masked
    count could be worked out from the total (see protect). Masked counts become '<10', or
    'suppressed' where the count itself is 10 or more."""
    values = {k: int(d[k]) for k in keys}
    values[None] = sum(values.values())
    for k in protect(values, [(list(keys), None)]) - {None}:
        d[k] = f"<{CFG.MIN_CELL}" if small(d[k]) else "suppressed"
    return d


def crosstab_cells(tab, name):
    """A cross-tab with 'All' margins as protect cells, named (name, row, column), and the lines
    that tie each row and each column to its margin. Lets a cross-tab be masked in one set with
    other tables that share its counts."""
    t = tab.astype(int)
    values = {(name, r, c): int(t.loc[r, c]) for r in t.index for c in t.columns}
    rows, cols = [r for r in t.index if r != "All"], [c for c in t.columns if c != "All"]
    lines = []
    if "All" in t.columns:
        lines += [([(name, r, c) for c in cols], (name, r, "All")) for r in t.index]
    if "All" in t.index:
        lines += [([(name, r, c) for r in rows], (name, "All", c)) for c in t.columns]
    return values, lines


def masked_crosstab(tab, masked, name):
    """The cross-tab with the cells of `masked` (protect's result) shown as '<10' or '(s)'."""
    out = tab.astype(int).astype(object)
    for cell in masked:
        if isinstance(cell, tuple) and len(cell) == 3 and cell[0] == name:
            out.loc[cell[1], cell[2]] = masked_label(int(tab.loc[cell[1], cell[2]]))
    return out


def suppress_crosstab(tab):
    """Cross-tabulation, usually with an 'All' row and column. Counts 1-9 are masked ('<10');
    then further cells are masked ('(s)') wherever a masked cell could be worked out from a
    row or column total, the margins included (see protect)."""
    values, lines = crosstab_cells(tab, "tab")
    return masked_crosstab(tab, protect(values, lines), "tab")


# ---- the cohort flow ------------------------------------------------------------------------
# Steps that each remove patients from the one before. Each difference is itself a count, so it
# must be 0 or at least 10. A masked step merges its removal with the next one (or, at the end
# of a chain, with the one before). The flow diagram draws the same merged removals, so the two
# can't be combined to recover a small one.
FLOW_CHAINS = (("extract", "legacy", "admin_end", "oasis", "oasis_any", "symptom", "death", "cohort"),
               ("f29", "prior_bipolar", "same_day", "everyone", "late_index", "primary"))
# Counts whose total is shown elsewhere: the guide and the flow diagram give the number of
# immediate discharges, the sum of these two.
FLOW_PARTS = (("not_active", "discharged_at_index"),)
# Shown throughout the outputs (the cohort, the F29 group, the primary analysis set, and everyone
# first given F29 who can be followed, which sensitivity analysis S8 prints under the one-month
# rule), so never masked here. If two of them differ by 1-9, nothing in the flow can hide it:
# disclosure_flags in present.py reports it for the output checker.
FLOW_FIXED = ("cohort", "f29", "everyone", "primary")


def flow_masks(flow_rows):
    """Keys of the cohort-flow steps whose count must not be shown."""
    n = {r["key"]: int(r["n_patients"]) for r in flow_rows if r.get("key")}
    masked = {k for k, v in n.items() if small(v)}
    for chain in FLOW_CHAINS:
        steps = [k for k in chain if k in n]
        changed = True
        while changed:
            changed = False
            shown = [k for k in steps if k not in masked]
            for a, b in zip(shown, shown[1:]):
                if small(n[a] - n[b]):
                    pick = b if b != steps[-1] and b not in FLOW_FIXED else a if a not in FLOW_FIXED else None
                    if pick:
                        masked.add(pick)
                        changed = True
                        break
    for parts in FLOW_PARTS:
        ks = [k for k in parts if k in n]
        values = {**{k: n[k] for k in ks}, "_total": sum(n[k] for k in ks)}
        masked |= protect(values, [(ks, "_total")]) - {"_total"}
    return masked


def published_flow(flow_rows):
    """The cohort flow as it may be shown: masked steps read '<10' or '(s)'."""
    masked = flow_masks(flow_rows)
    return pd.DataFrame([{"step": r["step"], "key": r.get("key"),
                          "n_patients": masked_label(r["n_patients"])
                          if r.get("key") in masked or small(r["n_patients"]) else int(r["n_patients"])}
                         for r in flow_rows])


def flow_removals(flow_rows, chain):
    """[(keys, removed)] between consecutive shown steps of one chain: the steps whose removals
    are merged, and how many patients they removed together (0, or at least 10)."""
    n = {r["key"]: int(r["n_patients"]) for r in flow_rows if r.get("key")}
    masked = flow_masks(flow_rows)
    steps = [k for k in chain if k in n]
    shown = [k for k in steps if k not in masked]
    return [(steps[steps.index(a) + 1: steps.index(b) + 1], n[a] - n[b]) for a, b in zip(shown, shown[1:])]


_LEADING_INT = re.compile(r"^\s*(\d[\d,]*)(\s|$)")


def suppress_strings(tab):
    """Text table (e.g. tableone output): mask any cell whose leading count is 1-9."""
    def fix(v):
        if isinstance(v, (int, np.integer)):
            return f"<{CFG.MIN_CELL}" if small(v) else v
        m = _LEADING_INT.match(str(v)) if isinstance(v, str) else None
        if m and small(int(m.group(1).replace(",", ""))):
            return f"<{CFG.MIN_CELL}"
        return v
    return tab.apply(lambda col: col.map(fix))
