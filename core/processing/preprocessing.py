import numpy as np
import pandas as pd


class DataPreprocessor:
    Z_SCORE_METHOD = "zscore"
    IQR_METHOD = "iqr"

    def __init__(self, threshold=2.0, iqr_multiplier=1.5, outlier_method=Z_SCORE_METHOD):
        self.threshold = threshold
        self.iqr_multiplier = iqr_multiplier
        self.outlier_method = outlier_method

        self.missing_count = 0
        self.outlier_count = 0
        self.high_outlier_count = 0
        self.low_outlier_count = 0
        self.outlier_mask = None
        self.high_outlier_mask = None
        self.low_outlier_mask = None
        self.valid_mask = None

        self.mean_value = None
        self.std_value = None
        self.q1_value = None
        self.q3_value = None
        self.iqr_value = None
        self.lower_bound = None
        self.upper_bound = None

        self.missing_ratio = 0.0
        self.outlier_ratio = 0.0
        self.missing_blocks_count = 0
        self.max_missing_block = 0
        self.avg_missing_block = 0.0
        self.variance_value = None
        self.coefficient_of_variation = 0.0
        self.trend_strength = 0.0

    def set_outlier_method(self, method: str):
        normalized_method = (method or self.Z_SCORE_METHOD).strip().lower()
        if normalized_method not in {self.Z_SCORE_METHOD, self.IQR_METHOD}:
            normalized_method = self.Z_SCORE_METHOD
        self.outlier_method = normalized_method

    def set_z_score_threshold(self, threshold: float):
        try:
            self.threshold = max(0.1, float(threshold))
        except (TypeError, ValueError):
            pass

    def set_iqr_multiplier(self, multiplier: float):
        try:
            self.iqr_multiplier = max(0.1, float(multiplier))
        except (TypeError, ValueError):
            pass

    def analyze(self, data: pd.Series):
        if data is None or len(data) == 0:
            self._reset()
            return self.get_stats()

        values = pd.to_numeric(data, errors="coerce")
        values_array = values.to_numpy(dtype=float)

        self.valid_mask = ~np.isnan(values_array)
        self.missing_count = int(np.isnan(values_array).sum())
        self.missing_ratio = float(self.missing_count / len(values_array)) if len(values_array) > 0 else 0.0

        if self.outlier_method == self.IQR_METHOD:
            self._detect_outliers_by_iqr(values_array)
        else:
            self._detect_outliers_by_z_score(values_array)

        self.outlier_ratio = float(self.outlier_count / len(values_array)) if len(values_array) > 0 else 0.0

        block_stats = self._calculate_missing_block_stats(values_array)
        self.missing_blocks_count = block_stats["missing_blocks_count"]
        self.max_missing_block = block_stats["max_missing_block"]
        self.avg_missing_block = block_stats["avg_missing_block"]

        self._calculate_series_shape_features(values_array)
        return self.get_stats()

    def _calculate_missing_block_stats(self, values: np.ndarray):
        missing_mask = np.isnan(values)
        block_lengths = []
        current_length = 0

        for is_missing in missing_mask:
            if is_missing:
                current_length += 1
            else:
                if current_length > 0:
                    block_lengths.append(current_length)
                    current_length = 0

        if current_length > 0:
            block_lengths.append(current_length)

        if not block_lengths:
            return {
                "missing_blocks_count": 0,
                "max_missing_block": 0,
                "avg_missing_block": 0.0,
            }

        return {
            "missing_blocks_count": len(block_lengths),
            "max_missing_block": int(max(block_lengths)),
            "avg_missing_block": float(sum(block_lengths) / len(block_lengths)),
        }

    def _calculate_series_shape_features(self, values: np.ndarray):
        valid_values = values[~np.isnan(values)]
        if len(valid_values) == 0:
            self.variance_value = None
            self.coefficient_of_variation = 0.0
            self.trend_strength = 0.0
            return

        self.variance_value = float(np.var(valid_values))

        mean_abs = float(abs(np.mean(valid_values)))
        if mean_abs > 1e-12:
            self.coefficient_of_variation = float(np.std(valid_values) / mean_abs)
        else:
            self.coefficient_of_variation = 0.0

        if len(valid_values) < 3:
            self.trend_strength = 0.0
            return

        x = np.arange(len(values), dtype=float)
        valid_mask = ~np.isnan(values)
        x_valid = x[valid_mask]
        y_valid = values[valid_mask]

        if len(x_valid) < 3:
            self.trend_strength = 0.0
            return

        try:
            coefficients = np.polyfit(x_valid, y_valid, 1)
            trend_line = np.poly1d(coefficients)(x_valid)
            residual_sum = float(np.sum((y_valid - trend_line) ** 2))
            total_sum = float(np.sum((y_valid - np.mean(y_valid)) ** 2))
            if total_sum <= 1e-12:
                self.trend_strength = 0.0
            else:
                r_squared = max(0.0, 1.0 - residual_sum / total_sum)
                self.trend_strength = float(r_squared)
        except Exception:
            self.trend_strength = 0.0

    def _prepare_outlier_masks(self, size: int):
        self.outlier_mask = np.zeros(size, dtype=bool)
        self.high_outlier_mask = np.zeros(size, dtype=bool)
        self.low_outlier_mask = np.zeros(size, dtype=bool)
        self.high_outlier_count = 0
        self.low_outlier_count = 0
        self.outlier_count = 0
        self.mean_value = None
        self.std_value = None
        self.q1_value = None
        self.q3_value = None
        self.iqr_value = None
        self.lower_bound = None
        self.upper_bound = None

    def _detect_outliers_by_z_score(self, values: np.ndarray):
        self._prepare_outlier_masks(len(values))

        valid_values = values[~np.isnan(values)]
        if len(valid_values) < 2:
            return

        self.mean_value = float(np.mean(valid_values))
        self.std_value = float(np.std(valid_values))

        if self.std_value == 0:
            self.lower_bound = self.mean_value
            self.upper_bound = self.mean_value
            return

        self.upper_bound = self.mean_value + self.threshold * self.std_value
        self.lower_bound = self.mean_value - self.threshold * self.std_value

        valid_indices = np.where(~np.isnan(values))[0]
        high_flags = valid_values > self.upper_bound
        low_flags = valid_values < self.lower_bound

        self.high_outlier_mask[valid_indices] = high_flags
        self.low_outlier_mask[valid_indices] = low_flags
        self.outlier_mask = self.high_outlier_mask | self.low_outlier_mask

        self.high_outlier_count = int(self.high_outlier_mask.sum())
        self.low_outlier_count = int(self.low_outlier_mask.sum())
        self.outlier_count = int(self.outlier_mask.sum())

    def _detect_outliers_by_iqr(self, values: np.ndarray):
        self._prepare_outlier_masks(len(values))

        valid_values = values[~np.isnan(values)]
        if len(valid_values) < 2:
            return

        self.q1_value = float(np.percentile(valid_values, 25))
        self.q3_value = float(np.percentile(valid_values, 75))
        self.iqr_value = float(self.q3_value - self.q1_value)

        self.lower_bound = self.q1_value - self.iqr_multiplier * self.iqr_value
        self.upper_bound = self.q3_value + self.iqr_multiplier * self.iqr_value

        valid_indices = np.where(~np.isnan(values))[0]
        high_flags = valid_values > self.upper_bound
        low_flags = valid_values < self.lower_bound

        self.high_outlier_mask[valid_indices] = high_flags
        self.low_outlier_mask[valid_indices] = low_flags
        self.outlier_mask = self.high_outlier_mask | self.low_outlier_mask

        self.high_outlier_count = int(self.high_outlier_mask.sum())
        self.low_outlier_count = int(self.low_outlier_mask.sum())
        self.outlier_count = int(self.outlier_mask.sum())

    def _reset(self):
        self.missing_count = 0
        self.outlier_count = 0
        self.high_outlier_count = 0
        self.low_outlier_count = 0
        self.outlier_mask = np.array([], dtype=bool)
        self.high_outlier_mask = np.array([], dtype=bool)
        self.low_outlier_mask = np.array([], dtype=bool)
        self.valid_mask = np.array([], dtype=bool)
        self.mean_value = None
        self.std_value = None
        self.q1_value = None
        self.q3_value = None
        self.iqr_value = None
        self.lower_bound = None
        self.upper_bound = None
        self.missing_ratio = 0.0
        self.outlier_ratio = 0.0
        self.missing_blocks_count = 0
        self.max_missing_block = 0
        self.avg_missing_block = 0.0
        self.variance_value = None
        self.coefficient_of_variation = 0.0
        self.trend_strength = 0.0

    def get_stats(self):
        return {
            "missing_count": self.missing_count,
            "outlier_count": self.outlier_count,
            "high_outlier_count": self.high_outlier_count,
            "low_outlier_count": self.low_outlier_count,
            "outlier_mask": self.outlier_mask,
            "high_outlier_mask": self.high_outlier_mask,
            "low_outlier_mask": self.low_outlier_mask,
            "valid_mask": self.valid_mask,
            "mean_value": self.mean_value,
            "std_value": self.std_value,
            "q1_value": self.q1_value,
            "q3_value": self.q3_value,
            "iqr_value": self.iqr_value,
            "lower_bound": self.lower_bound,
            "upper_bound": self.upper_bound,
            "threshold": self.threshold,
            "iqr_multiplier": self.iqr_multiplier,
            "outlier_method": self.outlier_method,
            "missing_ratio": self.missing_ratio,
            "outlier_ratio": self.outlier_ratio,
            "missing_blocks_count": self.missing_blocks_count,
            "max_missing_block": self.max_missing_block,
            "avg_missing_block": self.avg_missing_block,
            "variance_value": self.variance_value,
            "coefficient_of_variation": self.coefficient_of_variation,
            "trend_strength": self.trend_strength,
        }
