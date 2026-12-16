"""When labels are settled on a dataset: the time from prediction to the label-defining event.

The figure is drawn from the task's YAML, so it shows the label window as the task defines it. A long window
can still have every outcome early in it. A cohort statistics document from
[meds_summary_stats](https://github.com/Medical-Event-Data-Standard/meds_summary_stats), extracted with
``--time-to-label-event``, measures the realized time per dataset: days from each prediction to the event
that settled its label, the outcome for a positive and the end of its label window for a negative. Its
``time_to_label_event`` block holds quantiles of those days over all samples and over positives.
:func:`read_label_timing` reads them, for :func:`taskviz.render_svg` to draw on the label window.

The document is already aggregated and privacy-filtered; a distribution it withholds is simply not drawn.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class Spread:
    """Quantiles of days from prediction to the label event, keyed like ``p25`` (percent)."""

    quantiles: dict[float, float] = field(default_factory=dict)  # percent -> days
    n: int | None = None

    @property
    def median(self) -> float | None:
        return self.quantiles.get(50.0)

    @property
    def box(self) -> tuple[float, float] | None:
        """The interquartile range, when both quartiles are reported."""
        q = self.quantiles
        return (q[25.0], q[75.0]) if 25.0 in q and 75.0 in q else None

    @property
    def range(self) -> tuple[float, float]:
        """From the lowest to the highest reported quantile."""
        return min(self.quantiles.values()), max(self.quantiles.values())


@dataclass
class LabelTiming:
    """The time to the label event on one dataset: over every sample, and over positives alone."""

    all: Spread | None = None
    positive: Spread | None = None
    dataset: str | None = None
    split: str | None = None

    @property
    def spreads(self) -> list[tuple[str, Spread]]:
        """The distributions there are to draw, positives first."""
        return [(name, s) for name, s in (("positives", self.positive), ("all", self.all)) if s is not None]


def _spread(block) -> Spread | None:
    if not isinstance(block, dict) or block.get("suppressed") or not block.get("quantiles"):
        return None
    quantiles = {float(key.lstrip("p")): float(value) for key, value in block["quantiles"].items()}
    return Spread(quantiles=quantiles, n=block.get("n"))


def read_label_timing(source: str | Path | dict, split: str | None = None) -> LabelTiming | None:
    """Reads the time to the label event from a cohort statistics document.

    Args:
        source: the document, or the path of its JSON file.
        split: a split's distributions (``"train"`` for the training distribution) instead of the cohort's.

    Returns:
        None when the document was extracted without ``--time-to-label-event``, or when every distribution
        in it is withheld.

    Raises:
        ValueError: the split is not in the document.

    >>> doc = {"dataset": {"dataset_name": "MIMIC-IV"}, "time_to_label_event": {"present": True, "days": {
    ...     "all": {"n": 245, "quantiles": {"p25": 2.3, "p50": 4.5, "p75": 8.6}},
    ...     "positive": {"suppressed": True}}}}
    >>> timing = read_label_timing(doc)
    >>> timing.dataset, timing.all.median, timing.all.box, timing.positive
    ('MIMIC-IV', 4.5, (2.3, 8.6), None)
    >>> read_label_timing({"time_to_label_event": {"present": False}}) is None
    True
    """
    doc = json.loads(Path(source).read_text()) if not isinstance(source, dict) else source
    block = doc.get("time_to_label_event") or {}
    if not block.get("present"):
        return None
    if split is None:
        days = block.get("days", {})
    elif split in block.get("by_split", {}):
        days = block["by_split"][split]
    else:
        raise ValueError(f"The document has no time to the label event for split {split!r}.")
    timing = LabelTiming(
        all=_spread(days.get("all")),
        positive=_spread(days.get("positive")),
        dataset=(doc.get("dataset") or {}).get("dataset_name"),
        split=split,
    )
    return timing if timing.spreads else None


def days_text(days: float) -> str:
    """A duration in days, in the unit that reads best.

    >>> days_text(60), days_text(4.5466), days_text(0.25), days_text(1 / 1440), days_text(-0.5)
    ('60d', '4.5d', '6h', '1m', '-12h')
    """
    sign = "-" if days < 0 else ""
    value = abs(days)
    if value >= 2:
        return f"{sign}{value:.1f}".rstrip("0").rstrip(".") + "d"
    if value * 24 >= 2:
        return f"{sign}{value * 24:.1f}".rstrip("0").rstrip(".") + "h"
    return f"{sign}{value * 1440:.1f}".rstrip("0").rstrip(".") + "m"
