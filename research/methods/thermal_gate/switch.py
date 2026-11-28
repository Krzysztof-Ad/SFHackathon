"""Choose the trailed thermal limits when the daily clearing correction exceeds the original V3 buffer."""

import numpy as np

THRESHOLD_EUR_MWH = 4.5


def choose(book):
    """Return the choice and median absolute lag-based DA adjustment (EUR/MWh) on the 24-hour gate grid."""
    correction = (book["da"] - book["da_static"]).abs()
    if len(correction) != 24 or not np.isfinite(correction).all():
        return "v3", None
    magnitude = float(correction.median())
    return ("thermal" if magnitude > THRESHOLD_EUR_MWH else "v3"), magnitude
