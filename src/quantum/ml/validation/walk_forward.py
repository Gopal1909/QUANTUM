"""Chronological walk-forward evaluation runner for ML pipelines."""

import numpy as np
import pandas as pd

from quantum.ml.training.pipeline import MLPipeline
from quantum.ml.validation.splits import TimeSeriesSplitter


def walk_forward_evaluate(
    pipeline: MLPipeline,
    features: pd.DataFrame,
    labels: pd.Series | pd.DataFrame,
    n_splits: int = 5,
    test_size: int = 20,
    train_size: int | None = None,
    gap: int = 0,
    expanding: bool = True,
) -> dict:
    """Evaluate an ML pipeline across sequential chronological folds without future leakage."""
    if not isinstance(features, pd.DataFrame):
        raise ValueError("features must be a pandas DataFrame")
    if not isinstance(labels, (pd.Series, pd.DataFrame)):
        raise ValueError("labels must be a pandas Series or DataFrame")

    splitter = TimeSeriesSplitter(
        n_splits=n_splits,
        test_size=test_size,
        train_size=train_size,
        gap=gap,
        expanding=expanding,
    )

    y_series = labels.iloc[:, 0] if isinstance(labels, pd.DataFrame) else labels
    fold_metrics = []
    all_preds = []
    all_test_indices = []

    for fold_num, (train_idx, test_idx) in enumerate(splitter.split(features)):
        X_train, y_train = features.iloc[train_idx], y_series.iloc[train_idx]
        X_test, y_test = features.iloc[test_idx], y_series.iloc[test_idx]

        # Fit fresh pipeline on train fold only
        pipeline.fit(X_train, y_train)

        # Evaluate strictly on test fold
        metrics = pipeline.evaluate(X_test, y_test)
        metrics["fold"] = fold_num
        metrics["train_start"] = str(features.index[train_idx[0]])
        metrics["train_end"] = str(features.index[train_idx[-1]])
        metrics["test_start"] = str(features.index[test_idx[0]])
        metrics["test_end"] = str(features.index[test_idx[-1]])
        fold_metrics.append(metrics)

        # Collect out-of-sample predictions
        preds = pipeline.predict(X_test)
        all_preds.extend(preds)
        all_test_indices.extend(features.index[test_idx])

    pred_series = pd.Series(all_preds, index=pd.DatetimeIndex(all_test_indices), name="prediction")

    # Aggregate key metrics across folds
    report = {
        "n_splits": n_splits,
        "expanding": expanding,
        "fold_metrics": fold_metrics,
        "predictions": pred_series,
    }

    # If regression metrics exist
    if "rmse" in fold_metrics[0]:
        report["mean_rmse"] = float(np.mean([m["rmse"] for m in fold_metrics]))
        report["std_rmse"] = float(np.std([m["rmse"] for m in fold_metrics]))
        report["mean_mae"] = float(np.mean([m["mae"] for m in fold_metrics]))
        report["mean_r2"] = float(np.mean([m["r2"] for m in fold_metrics]))
        report["mean_directional_accuracy"] = float(
            np.mean([m["directional_accuracy"] for m in fold_metrics])
        )
    elif "accuracy" in fold_metrics[0]:
        report["mean_accuracy"] = float(np.mean([m["accuracy"] for m in fold_metrics]))
        report["mean_f1"] = float(np.mean([m["f1"] for m in fold_metrics]))
        if "roc_auc" in fold_metrics[0]:
            report["mean_roc_auc"] = float(
                np.mean([m["roc_auc"] for m in fold_metrics if "roc_auc" in m])
            )

    return report
