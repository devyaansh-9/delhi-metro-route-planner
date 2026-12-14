"""
From-Scratch Data Preprocessing & Statistical Analysis Engine (Q1).

Implements every statistical primitive without NumPy/Pandas statistical built-ins:
  - Missing value percentage reporting & median imputation
  - Interquartile Range (IQR) outlier detection & Winsorization (lower/upper capping)
  - Boxplot summary statistics (before & after capping) and histogram binning
  - manual_variance(column), manual_covariance(x, y), manual_correlation(x, y)
  - Full correlation matrix and collinear feature dropping (|r| > threshold)
"""

import math
from typing import Dict, List, Optional, Tuple
import pandas as pd


def manual_mean(values: List[float]) -> float:
    if not values:
        return 0.0
    total = 0.0
    for v in values:
        total += v
    return total / len(values)


def manual_median(values: List[float]) -> float:
    if not values:
        return 0.0
    s = sorted(values)
    n = len(s)
    mid = n // 2
    if n % 2 == 1:
        return float(s[mid])
    return (s[mid - 1] + s[mid]) / 2.0


def manual_percentile(values: List[float], p: float) -> float:
    """Linear-interpolated percentile (0 <= p <= 100) implemented from scratch."""
    s = sorted(values)
    n = len(s)
    if n == 0:
        return 0.0
    if n == 1:
        return float(s[0])
    k = (p / 100.0) * (n - 1)
    lo = int(math.floor(k))
    hi = int(math.ceil(k))
    if lo == hi:
        return float(s[lo])
    return s[lo] + (k - lo) * (s[hi] - s[lo])


def manual_variance(column: List[float]) -> float:
    """Sample variance (ddof=1) implemented from scratch without library functions."""
    n = len(column)
    if n < 2:
        return 0.0
    mu = manual_mean(column)
    sq_sum = 0.0
    for x in column:
        diff = x - mu
        sq_sum += diff * diff
    return sq_sum / (n - 1)


def manual_covariance(x: List[float], y: List[float]) -> float:
    """Sample covariance (ddof=1) implemented from scratch without library functions."""
    n = min(len(x), len(y))
    if n < 2:
        return 0.0
    mx = manual_mean(x[:n])
    my = manual_mean(y[:n])
    prod_sum = 0.0
    for i in range(n):
        prod_sum += (x[i] - mx) * (y[i] - my)
    return prod_sum / (n - 1)


def manual_correlation(x: List[float], y: List[float]) -> float:
    """Pearson correlation coefficient using manual_covariance and manual_variance."""
    vx = manual_variance(x)
    vy = manual_variance(y)
    if vx <= 0.0 or vy <= 0.0:
        return 0.0
    cov = manual_covariance(x, y)
    r = cov / math.sqrt(vx * vy)
    return max(-1.0, min(1.0, r))


def compute_histogram(values: List[float], bins: int = 12) -> Dict:
    """Compute histogram bin edges and counts from scratch for any numerical feature."""
    if not values:
        return {"labels": [], "counts": []}
    lo, hi = min(values), max(values)
    if lo == hi:
        return {"labels": [f"{lo:.2f}"], "counts": [len(values)]}
    step = (hi - lo) / bins
    counts = [0] * bins
    for v in values:
        idx = int((v - lo) / step)
        if idx >= bins:
            idx = bins - 1
        counts[idx] += 1
    labels = [f"{lo + i * step:.1f}–{lo + (i + 1) * step:.1f}" for i in range(bins)]
    return {"labels": labels, "counts": counts}


def boxplot_stats(values: List[float]) -> Dict:
    q1 = manual_percentile(values, 25)
    med = manual_median(values)
    q3 = manual_percentile(values, 75)
    iqr = q3 - q1
    lower_bound = q1 - 1.5 * iqr
    upper_bound = q3 + 1.5 * iqr
    outliers = [round(v, 3) for v in values if v < lower_bound or v > upper_bound]
    return {
        "min": round(min(values), 3),
        "q1": round(q1, 3),
        "median": round(med, 3),
        "q3": round(q3, 3),
        "max": round(max(values), 3),
        "iqr": round(iqr, 3),
        "lower_bound": round(lower_bound, 3),
        "upper_bound": round(upper_bound, 3),
        "outlier_count": len(outliers),
        "outliers": outliers[:20],
    }


def run_preprocessing_pipeline(
    df: pd.DataFrame,
    outlier_col: Optional[str] = None,
    corr_threshold: float = 0.90,
) -> Dict:
    """Execute Tasks 1–5 of the Data Preprocessing & Statistical Analysis pipeline."""
    num_cols = [c for c in df.columns if pd.api.types.is_numeric_dtype(df[c])]
    if not num_cols:
        raise ValueError("Dataset contains no numerical columns.")

    total_rows = len(df)
    target_col = outlier_col if (outlier_col and outlier_col in num_cols) else (
        "yield" if "yield" in num_cols else num_cols[-1]
    )

    # Task 1: Missing value percentages & median imputation
    missing_report = []
    medians = {}
    cleaned = df[num_cols].copy()
    for col in num_cols:
        missing_count = int(cleaned[col].isna().sum())
        pct = round((missing_count / total_rows) * 100.0, 2) if total_rows else 0.0
        non_null = [float(v) for v in cleaned[col].dropna().tolist()]
        med = manual_median(non_null)
        medians[col] = round(med, 3)
        cleaned[col] = cleaned[col].fillna(med)
        missing_report.append(
            {
                "column": col,
                "missing_count": missing_count,
                "missing_pct": pct,
                "imputed_median": round(med, 3),
            }
        )

    # Task 2 & 3: IQR outlier detection & capping on `target_col`
    before_vals = [float(v) for v in cleaned[target_col].tolist()]
    q1 = manual_percentile(before_vals, 25)
    q3 = manual_percentile(before_vals, 75)
    iqr = q3 - q1
    lb = q1 - 1.5 * iqr
    ub = q3 + 1.5 * iqr
    before_box = boxplot_stats(before_vals)
    after_vals = [max(lb, min(ub, v)) for v in before_vals]
    cleaned[target_col] = after_vals
    after_box = boxplot_stats(after_vals)

    # Task 4: Manual variance, covariance, correlation matrix
    col_lists = {col: [float(v) for v in cleaned[col].tolist()] for col in num_cols}
    feature_stats = []
    for col in num_cols:
        vals = col_lists[col]
        var = manual_variance(vals)
        feature_stats.append(
            {
                "column": col,
                "mean": round(manual_mean(vals), 3),
                "median": round(manual_median(vals), 3),
                "variance": round(var, 3),
                "std_dev": round(math.sqrt(var), 3),
                "histogram": compute_histogram(vals, bins=10),
            }
        )

    corr_matrix: Dict[str, Dict[str, float]] = {}
    for c1 in num_cols:
        corr_matrix[c1] = {}
        for c2 in num_cols:
            corr_matrix[c1][c2] = round(manual_correlation(col_lists[c1], col_lists[c2]), 4)

    # Task 5: Drop features with |correlation| > corr_threshold (keep first encountered)
    dropped_features: List[str] = []
    high_corr_pairs: List[Dict] = []
    for i in range(len(num_cols)):
        for j in range(i + 1, len(num_cols)):
            c1, c2 = num_cols[i], num_cols[j]
            r = corr_matrix[c1][c2]
            if abs(r) > corr_threshold:
                high_corr_pairs.append({"feature_a": c1, "feature_b": c2, "correlation": r})
                if c2 not in dropped_features:
                    dropped_features.append(c2)

    final_cols = [c for c in num_cols if c not in dropped_features]
    final_preview = cleaned[final_cols].round(3).head(15).to_dict(orient="records")

    return {
        "row_count": total_rows,
        "numeric_columns": num_cols,
        "outlier_column": target_col,
        "corr_threshold": corr_threshold,
        "missing_report": missing_report,
        "outliers": {
            "before": before_box,
            "after": after_box,
            "before_histogram": compute_histogram(before_vals, bins=12),
            "after_histogram": compute_histogram(after_vals, bins=12),
        },
        "feature_stats": feature_stats,
        "correlation_matrix": corr_matrix,
        "high_corr_pairs": high_corr_pairs,
        "dropped_features": dropped_features,
        "retained_features": final_cols,
        "clean_preview": final_preview,
    }
