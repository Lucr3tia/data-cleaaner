import numpy as np
import pandas as pd


class ProcessingMethods:
    @staticmethod
    def apply_moving_median_for_missing_and_outliers(
        data: pd.Series,
        outlier_mask,
        window_size: int,
    ) -> pd.Series:
        if data is None or len(data) == 0:
            return data

        prepared, target_mask = ProcessingMethods._prepare_series_with_targets_as_nan(
            data,
            outlier_mask,
        )
        values = prepared.to_numpy(dtype=float)
        result = values.copy()

        if window_size < 1:
            window_size = 1

        if window_size % 2 == 0:
            window_size += 1

        half_window = max(1, window_size // 2)
        target_indices = np.where(target_mask)[0]

        for i in target_indices.tolist():
            radius = half_window
            filled = False

            while True:
                left = max(0, i - radius)
                right = min(len(values), i + radius + 1)
                window_values = values[left:right]
                valid_window_values = window_values[~np.isnan(window_values)]

                if len(valid_window_values) > 0:
                    result[i] = float(np.median(valid_window_values))
                    filled = True
                    break

                if left == 0 and right == len(values):
                    break

                next_radius = radius + half_window
                if next_radius == radius:
                    next_radius += 1
                radius = next_radius

            if not filled:
                valid_global_values = values[~np.isnan(values)]
                if len(valid_global_values) > 0:
                    result[i] = float(np.median(valid_global_values))

        processed = pd.Series(result, index=data.index)

        if processed.isna().any():
            processed = processed.interpolate(method="linear", limit_direction="both")
            processed = processed.ffill().bfill()

        return pd.Series(processed.to_numpy(dtype=float), index=data.index)

    @staticmethod
    def _prepare_series_with_targets_as_nan(data: pd.Series, outlier_mask):
        numeric_data = pd.to_numeric(data, errors="coerce").copy()
        values = numeric_data.to_numpy(dtype=float)

        if outlier_mask is None or len(outlier_mask) != len(values):
            outlier_mask = np.zeros(len(values), dtype=bool)
        else:
            outlier_mask = np.asarray(outlier_mask, dtype=bool)

        prepared = numeric_data.copy()
        prepared.iloc[outlier_mask] = np.nan
        target_mask = np.isnan(prepared.to_numpy(dtype=float))
        return prepared, target_mask


    @staticmethod
    def apply_linear_interpolation_for_missing_and_outliers(
        data: pd.Series,
        outlier_mask,
    ) -> pd.Series:
        if data is None or len(data) == 0:
            return data

        prepared, _ = ProcessingMethods._prepare_series_with_targets_as_nan(
            data,
            outlier_mask,
        )

        interpolated = prepared.interpolate(method="linear", limit_direction="both")
        return pd.Series(interpolated.to_numpy(dtype=float), index=data.index)

    @staticmethod
    def apply_polynomial_interpolation_for_missing_and_outliers(
        data: pd.Series,
        outlier_mask,
        degree: int,
    ) -> pd.Series:
        if data is None or len(data) == 0:
            return data

        prepared, target_mask = ProcessingMethods._prepare_series_with_targets_as_nan(
            data,
            outlier_mask,
        )

        values = prepared.to_numpy(dtype=float)
        if not np.any(target_mask):
            return pd.Series(values.copy(), index=data.index)

        x_all = np.arange(len(values), dtype=float)
        known_mask = ~np.isnan(values)
        x_known = x_all[known_mask]
        y_known = values[known_mask]

        if len(x_known) == 0:
            return pd.Series(values.copy(), index=data.index)

        if len(x_known) < 3:
            return ProcessingMethods.apply_linear_interpolation_for_missing_and_outliers(
                data,
                outlier_mask,
            )

        safe_degree = int(max(1, min(int(degree), len(x_known) - 1)))

        interpolated_values = values.copy()
        try:
            coefficients = np.polyfit(x_known, y_known, safe_degree)
            polynomial = np.poly1d(coefficients)
            interpolated_values[target_mask] = polynomial(x_all[target_mask])
        except Exception:
            return ProcessingMethods.apply_linear_interpolation_for_missing_and_outliers(
                data,
                outlier_mask,
            )

        return pd.Series(interpolated_values, index=data.index)

    @staticmethod
    def _natural_cubic_spline_interpolate(
        x_known: np.ndarray,
        y_known: np.ndarray,
        x_target: np.ndarray,
    ) -> np.ndarray:
        n = len(x_known)

        if n == 0:
            return np.array([], dtype=float)

        if n == 1:
            return np.full(len(x_target), float(y_known[0]), dtype=float)

        if n == 2:
            return np.interp(x_target, x_known, y_known).astype(float)

        x = x_known.astype(float)
        y = y_known.astype(float)
        h = np.diff(x)

        if np.any(h <= 0):
            order = np.argsort(x)
            x = x[order]
            y = y[order]
            unique_x, unique_indices = np.unique(x, return_index=True)
            x = unique_x
            y = y[unique_indices]
            n = len(x)
            if n == 1:
                return np.full(len(x_target), float(y[0]), dtype=float)
            if n == 2:
                return np.interp(x_target, x, y).astype(float)
            h = np.diff(x)

        a = np.zeros((n, n), dtype=float)
        b = np.zeros(n, dtype=float)

        a[0, 0] = 1.0
        a[-1, -1] = 1.0

        for i in range(1, n - 1):
            a[i, i - 1] = h[i - 1]
            a[i, i] = 2.0 * (h[i - 1] + h[i])
            a[i, i + 1] = h[i]
            b[i] = 6.0 * (
                (y[i + 1] - y[i]) / h[i]
                - (y[i] - y[i - 1]) / h[i - 1]
            )

        m = np.linalg.solve(a, b)
        result = np.empty(len(x_target), dtype=float)

        for j, xt in enumerate(x_target.astype(float)):
            if xt <= x[0]:
                interval = 0
            elif xt >= x[-1]:
                interval = n - 2
            else:
                interval = int(np.searchsorted(x, xt) - 1)

            hi = x[interval + 1] - x[interval]
            x_left = x[interval]
            x_right = x[interval + 1]

            term1 = m[interval] * ((x_right - xt) ** 3) / (6.0 * hi)
            term2 = m[interval + 1] * ((xt - x_left) ** 3) / (6.0 * hi)
            term3 = (y[interval] - (m[interval] * hi * hi) / 6.0) * ((x_right - xt) / hi)
            term4 = (y[interval + 1] - (m[interval + 1] * hi * hi) / 6.0) * ((xt - x_left) / hi)

            result[j] = term1 + term2 + term3 + term4

        return result

    @staticmethod
    def apply_cubic_spline_interpolation_for_missing_and_outliers(
        data: pd.Series,
        outlier_mask,
    ) -> pd.Series:
        if data is None or len(data) == 0:
            return data

        prepared, target_mask = ProcessingMethods._prepare_series_with_targets_as_nan(
            data,
            outlier_mask,
        )

        values = prepared.to_numpy(dtype=float)
        x_all = np.arange(len(values), dtype=float)
        known_mask = ~np.isnan(values)

        if not np.any(target_mask):
            return pd.Series(values.copy(), index=data.index)

        x_known = x_all[known_mask]
        y_known = values[known_mask]
        x_target = x_all[target_mask]

        if len(x_known) == 0:
            return pd.Series(values.copy(), index=data.index)

        interpolated_values = values.copy()

        if len(x_known) < 3:
            interpolated_values[target_mask] = np.interp(
                x_target,
                x_known,
                y_known,
            )
            return pd.Series(interpolated_values, index=data.index)

        spline_values = ProcessingMethods._natural_cubic_spline_interpolate(
            x_known,
            y_known,
            x_target,
        )
        interpolated_values[target_mask] = spline_values

        return pd.Series(interpolated_values, index=data.index)
