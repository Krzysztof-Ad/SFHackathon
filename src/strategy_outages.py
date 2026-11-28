"""Paper challenger for V4's spread when a planned thermal outage may overrun."""

from dataclasses import dataclass
import warnings

import pandas as pd
from sklearn.base import clone
from sklearn.exceptions import ConvergenceWarning
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.pipeline import Pipeline


@dataclass(frozen=True)
class OutageSpreadModel:
    """V4 spread estimators fitted with gate-eligible expected offline MW."""
    huber: Pipeline
    ridge: Pipeline
    tree: HistGradientBoostingRegressor
    columns: tuple[str, ...]

    def predict(self, spread_features, expected_mw):
        """Predict settlement minus clearing in EUR/MWh, aligned to the gate outlook."""
        features = spread_features.assign(planned_extension_mw=expected_mw).reindex(columns=self.columns)
        return pd.Series(0.35 * self.huber.predict(features) + 0.30 * self.ridge.predict(features)
                         + 0.35 * self.tree.predict(features), index=features.index)


def fit_outage_spread(v4, model, train, expected_mw):
    """Refit the three pinned V4 spread heads on released hours with estimated offline MW."""
    _, features = v4.build_feature_matrices(train, history_context=train)
    features = features.assign(planned_extension_mw=expected_mw)
    target = train[v4.SETTLE] - train[v4.CLEAR]
    clipped = target.clip(-v4.SPREAD_CLIP, v4.SPREAD_CLIP)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", ConvergenceWarning)
        huber = clone(model.spread_huber).fit(features, target)
    ridge = clone(model.spread_ridge).fit(features, clipped)
    tree = clone(model.spread_hgb).fit(features, clipped)
    return OutageSpreadModel(huber, ridge, tree, tuple(features.columns))


def selective_outage_orders(v4, brief, clearing, baseline_spread, extended_spread, expected_mw, utilization):
    """Use the extended spread only on positive expected offline MW and return a validated V4 book.

    Series are indexed by UTC product. Missing notice estimates or challenger predictions use the baseline.
    Clearing, baseline spread and utilization follow brief product order. Caps in the brief set the size.
    """
    products = brief["products"]
    forecast = pd.Series(baseline_spread, index=products)
    outage = extended_spread.reindex(products)
    affected = expected_mw.reindex(products).gt(0) & outage.notna()
    return v4.build_bayesian_orders(brief, clearing, forecast.where(~affected, outage), utilization)
