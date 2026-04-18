import numpy as np
import pandas as pd

from ..processing.processing_methods import ProcessingMethods


class RestorationMetricsEvaluator:
    SCENARIO_RANDOM_MISSING = "random_missing"
    SCENARIO_BLOCK_MISSING = "block_missing"
    SCENARIO_OUTLIERS = "outliers"
    SCENARIO_MIXED = "mixed"
    SCENARIO_ALL = "all"

    SCENARIO_LABELS = {
        SCENARIO_RANDOM_MISSING: "Случайные пропуски",
        SCENARIO_BLOCK_MISSING: "Блочные пропуски",
        SCENARIO_OUTLIERS: "Выбросы",
        SCENARIO_MIXED: "Смешанный сценарий",
        SCENARIO_ALL: "Все сценарии",
    }

    def __init__(self, random_seed: int = 42):
        self.random_seed = random_seed

    @classmethod
    def get_available_scenarios(cls, include_all: bool = False):
        scenarios = [
            (cls.SCENARIO_RANDOM_MISSING, cls.SCENARIO_LABELS[cls.SCENARIO_RANDOM_MISSING]),
            (cls.SCENARIO_BLOCK_MISSING, cls.SCENARIO_LABELS[cls.SCENARIO_BLOCK_MISSING]),
            (cls.SCENARIO_OUTLIERS, cls.SCENARIO_LABELS[cls.SCENARIO_OUTLIERS]),
            (cls.SCENARIO_MIXED, cls.SCENARIO_LABELS[cls.SCENARIO_MIXED]),
        ]
        if include_all:
            return [(cls.SCENARIO_ALL, cls.SCENARIO_LABELS[cls.SCENARIO_ALL]), *scenarios]
        return scenarios

    @classmethod
    def get_scenario_name(cls, scenario_key: str) -> str:
        return cls.SCENARIO_LABELS.get(str(scenario_key), str(scenario_key or cls.SCENARIO_RANDOM_MISSING))

    @staticmethod
    def _average_metric_values(values):
        filtered = [float(value) for value in values if value is not None]
        if not filtered:
            return None
        return float(np.mean(filtered))

    @staticmethod
    def calculate_metrics(true_values, predicted_values):
        true_values = np.asarray(true_values, dtype=float)
        predicted_values = np.asarray(predicted_values, dtype=float)

        comparable_mask = (~np.isnan(true_values)) & (~np.isnan(predicted_values))
        if not np.any(comparable_mask):
            return None

        y_true = true_values[comparable_mask]
        y_pred = predicted_values[comparable_mask]
        errors = y_true - y_pred

        mae = float(np.mean(np.abs(errors)))
        rmse = float(np.sqrt(np.mean(errors ** 2)))

        non_zero_mask = y_true != 0
        if np.any(non_zero_mask):
            mape = float(np.mean(np.abs(errors[non_zero_mask] / y_true[non_zero_mask])) * 100.0)
        else:
            mape = None

        return {
            "mae": mae,
            "rmse": rmse,
            "mape": mape,
            "count": int(len(y_true)),
        }

    def _build_method_display_name(self, method_label: str, parameters: dict) -> str:
        parameters = parameters or {}
        if method_label == "Скользящая медиана" and "window_size" in parameters:
            return f"{method_label} (окно {int(parameters['window_size'])})"
        if method_label == "Полиномиальная интерполяция" and "degree" in parameters:
            return f"{method_label} (степень {int(parameters['degree'])})"
        return method_label

    def _create_method_callable(self, method_key: str, outlier_mask, parameters: dict):
        parameters = dict(parameters or {})

        if method_key == "moving_median":
            window_size = int(parameters.get("window_size", 3))
            return lambda data: ProcessingMethods.apply_moving_median_for_missing_and_outliers(data, outlier_mask, window_size)

        if method_key == "linear":
            return lambda data: ProcessingMethods.apply_linear_interpolation_for_missing_and_outliers(data, outlier_mask)

        if method_key == "polynomial":
            degree = int(parameters.get("degree", 2))
            return lambda data: ProcessingMethods.apply_polynomial_interpolation_for_missing_and_outliers(data, outlier_mask, degree)

        if method_key == "cubic_spline":
            return lambda data: ProcessingMethods.apply_cubic_spline_interpolation_for_missing_and_outliers(data, outlier_mask)

        raise ValueError(f"Неизвестный метод восстановления: {method_key}")

    def build_methods(self, outlier_mask, candidate_configs=None):
        default_configs = [
            {"method_key": "moving_median", "method_name": "Скользящая медиана", "parameters": {"window_size": 3}},
            {"method_key": "linear", "method_name": "Линейная интерполяция", "parameters": {}},
            {"method_key": "polynomial", "method_name": "Полиномиальная интерполяция", "parameters": {"degree": 2}},
            {"method_key": "cubic_spline", "method_name": "Кубическая сплайн-интерполяция", "parameters": {}},
        ]

        methods = []
        for raw_config in (candidate_configs or default_configs):
            method_key = str(raw_config.get("method_key") or "linear")
            method_label = str(raw_config.get("method_name") or raw_config.get("method_label") or method_key)
            parameters = dict(raw_config.get("parameters") or {})
            display_name = str(raw_config.get("display_name") or self._build_method_display_name(method_label, parameters))
            methods.append({
                "method_key": method_key,
                "method_label": method_label,
                "method_name": display_name,
                "parameters": parameters,
                "method_func": self._create_method_callable(method_key, outlier_mask, parameters),
            })
        return methods

    @staticmethod
    def _copy_result_metadata(result: dict, metadata_source: dict) -> dict:
        enriched = dict(result)
        enriched["method"] = metadata_source.get("method")
        enriched["method_key"] = metadata_source.get("method_key")
        enriched["method_label"] = metadata_source.get("method_label")
        enriched["parameters"] = dict(metadata_source.get("parameters") or {})
        return enriched

    def _aggregate_method_runs(self, method_runs: dict, runs: int):
        aggregated_results = []
        for method_name, method_results in method_runs.items():
            successful_results = [item for item in method_results if "error" not in item]
            failed_results = [item for item in method_results if "error" in item]
            metadata_source = successful_results[0] if successful_results else (failed_results[0] if failed_results else {"method": method_name})

            if not successful_results:
                error_message = failed_results[0].get("error", "Не удалось вычислить метрики") if failed_results else "Не удалось вычислить метрики"
                aggregated_results.append(self._copy_result_metadata({
                    "method": method_name,
                    "error": error_message,
                    "successful_runs": 0,
                    "total_runs": runs,
                }, metadata_source))
                continue

            aggregated_results.append(self._copy_result_metadata({
                "method": method_name,
                "mae": self._average_metric_values([item.get("mae") for item in successful_results]),
                "rmse": self._average_metric_values([item.get("rmse") for item in successful_results]),
                "mape": self._average_metric_values([item.get("mape") for item in successful_results]),
                "count": int(sum(item.get("count", 0) for item in successful_results)),
                "successful_runs": len(successful_results),
                "total_runs": runs,
            }, metadata_source))
        return aggregated_results

    @staticmethod
    def _pick_best_method(results: list):
        successful_results = [item for item in results if "error" not in item and item.get("rmse") is not None]
        if not successful_results:
            return None
        return min(successful_results, key=lambda item: item["rmse"])

    @staticmethod
    def _contiguous_runs(mask: np.ndarray):
        runs = []
        start = None
        for index, is_valid in enumerate(mask.tolist()):
            if is_valid and start is None:
                start = index
            elif not is_valid and start is not None:
                runs.append((start, index - 1))
                start = None
        if start is not None:
            runs.append((start, len(mask) - 1))
        return runs

    def _select_block_indices(self, valid_mask: np.ndarray, count: int, rng) -> np.ndarray:
        count = int(max(0, count))
        if count == 0:
            return np.array([], dtype=int)

        selected_mask = np.zeros(len(valid_mask), dtype=bool)
        remaining = count
        attempts = 0

        while remaining > 0 and attempts < 100:
            available_mask = valid_mask & (~selected_mask)
            runs = self._contiguous_runs(available_mask)
            if not runs:
                break

            max_possible = max(end - start + 1 for start, end in runs)
            preferred_block = max(2, min(remaining, max(2, count // 3 or 2)))
            block_len = int(min(max_possible, preferred_block))
            if remaining <= 2:
                block_len = min(max_possible, remaining)
            if block_len <= 0:
                break

            eligible_runs = [(start, end) for start, end in runs if (end - start + 1) >= block_len]
            if not eligible_runs:
                block_len = 1
                eligible_runs = runs

            run_start, run_end = eligible_runs[int(rng.integers(0, len(eligible_runs)))]
            latest_start = run_end - block_len + 1
            start = int(rng.integers(run_start, latest_start + 1)) if latest_start > run_start else run_start
            selected_mask[start:start + block_len] = True
            remaining = count - int(selected_mask.sum())
            attempts += 1

        if int(selected_mask.sum()) < count:
            remaining_indices = np.where(valid_mask & (~selected_mask))[0]
            extra_needed = min(count - int(selected_mask.sum()), len(remaining_indices))
            if extra_needed > 0:
                extra = rng.choice(remaining_indices, size=extra_needed, replace=False)
                selected_mask[np.asarray(extra, dtype=int)] = True

        return np.where(selected_mask)[0]

    def _generate_outlier_values(self, original_values: np.ndarray, rng) -> np.ndarray:
        original_values = np.asarray(original_values, dtype=float)
        if original_values.size == 0:
            return np.array([], dtype=float)

        finite_values = original_values[np.isfinite(original_values)]
        spread = float(np.std(finite_values)) if finite_values.size > 0 else 0.0
        fallback_scale = float(np.mean(np.abs(finite_values))) if finite_values.size > 0 else 1.0
        if spread <= 1e-12:
            spread = max(1.0, fallback_scale * 0.5, 0.1)

        magnitudes = rng.uniform(3.0, 5.0, size=original_values.size) * spread
        signs = rng.choice(np.array([-1.0, 1.0], dtype=float), size=original_values.size)
        return original_values + signs * magnitudes

    def _build_random_missing_case(self, valid_data: pd.Series, valid_indices: np.ndarray, hidden_count: int, rng):
        target_indices = np.sort(rng.choice(valid_indices, size=hidden_count, replace=False)).astype(int)
        damaged_data = valid_data.copy()
        true_values = damaged_data.iloc[target_indices].to_numpy(dtype=float)
        damaged_data.iloc[target_indices] = np.nan
        return damaged_data, target_indices, true_values, {int(index): "пропуск" for index in target_indices.tolist()}

    def _build_block_missing_case(self, valid_data: pd.Series, valid_mask: np.ndarray, hidden_count: int, rng):
        target_indices = self._select_block_indices(valid_mask, hidden_count, rng)
        damaged_data = valid_data.copy()
        true_values = damaged_data.iloc[target_indices].to_numpy(dtype=float)
        damaged_data.iloc[target_indices] = np.nan
        return damaged_data, target_indices, true_values, {int(index): "блочный пропуск" for index in target_indices.tolist()}

    def _build_outlier_case(self, valid_data: pd.Series, valid_indices: np.ndarray, hidden_count: int, rng):
        target_indices = np.sort(rng.choice(valid_indices, size=hidden_count, replace=False)).astype(int)
        damaged_data = valid_data.copy()
        true_values = damaged_data.iloc[target_indices].to_numpy(dtype=float)
        damaged_values = self._generate_outlier_values(true_values, rng)
        damaged_data.iloc[target_indices] = damaged_values
        return damaged_data, target_indices, true_values, {int(index): "выброс" for index in target_indices.tolist()}

    def _build_mixed_case(self, valid_data: pd.Series, valid_mask: np.ndarray, valid_indices: np.ndarray, hidden_count: int, rng):
        missing_count = max(1, hidden_count // 2)
        outlier_count = max(1, hidden_count - missing_count)

        missing_indices = self._select_block_indices(valid_mask, missing_count, rng)
        available_for_outliers = np.array([index for index in valid_indices.tolist() if index not in set(missing_indices.tolist())], dtype=int)
        if available_for_outliers.size == 0:
            available_for_outliers = missing_indices.copy()

        outlier_count = min(outlier_count, int(available_for_outliers.size))
        outlier_indices = np.sort(rng.choice(available_for_outliers, size=outlier_count, replace=False)).astype(int)

        damaged_data = valid_data.copy()
        damage_types = {}

        if missing_indices.size > 0:
            damaged_data.iloc[missing_indices] = np.nan
            for index in missing_indices.tolist():
                damage_types[int(index)] = "пропуск"

        if outlier_indices.size > 0:
            original_outlier_values = valid_data.iloc[outlier_indices].to_numpy(dtype=float)
            damaged_outlier_values = self._generate_outlier_values(original_outlier_values, rng)
            damaged_data.iloc[outlier_indices] = damaged_outlier_values
            for index in outlier_indices.tolist():
                damage_types[int(index)] = "выброс"

        target_indices = np.array(sorted(set(missing_indices.tolist()) | set(outlier_indices.tolist())), dtype=int)
        true_values = valid_data.iloc[target_indices].to_numpy(dtype=float)
        return damaged_data, target_indices, true_values, damage_types

    def _build_scenario_case(self, valid_data: pd.Series, scenario_key: str, hidden_count: int, rng):
        valid_values = valid_data.to_numpy(dtype=float)
        valid_mask = ~np.isnan(valid_values)
        valid_indices = np.where(valid_mask)[0]

        if scenario_key == self.SCENARIO_BLOCK_MISSING:
            return self._build_block_missing_case(valid_data, valid_mask, hidden_count, rng)
        if scenario_key == self.SCENARIO_OUTLIERS:
            return self._build_outlier_case(valid_data, valid_indices, hidden_count, rng)
        if scenario_key == self.SCENARIO_MIXED:
            return self._build_mixed_case(valid_data, valid_mask, valid_indices, hidden_count, rng)
        return self._build_random_missing_case(valid_data, valid_indices, hidden_count, rng)

    def _evaluate_single_scenario(self, data: pd.Series, preprocessor, hidden_percent: int, runs: int, scenario_key: str, candidate_configs=None):
        valid_data = pd.to_numeric(data, errors="coerce")
        valid_mask = ~np.isnan(valid_data.to_numpy(dtype=float))
        valid_indices = np.where(valid_mask)[0]

        if len(valid_indices) < 5:
            return {
                "error": "Для оценки качества восстановления нужно минимум 5 непустых значений.",
                "scenario_key": scenario_key,
                "scenario_name": self.get_scenario_name(scenario_key),
            }

        runs = max(1, int(runs))
        hidden_count = max(1, int(round(len(valid_indices) * hidden_percent / 100)))
        if hidden_count >= len(valid_indices):
            hidden_count = max(1, len(valid_indices) - 1)

        method_runs = {}
        run_summaries = []
        sample_run = None

        for run_index in range(runs):
            rng = np.random.default_rng(self.random_seed + run_index)
            damaged_data, target_indices, true_values, damage_types = self._build_scenario_case(
                valid_data,
                scenario_key,
                hidden_count,
                rng,
            )

            masked_stats = preprocessor.analyze(damaged_data)
            outlier_mask = masked_stats.get("outlier_mask")
            candidate_methods = self.build_methods(outlier_mask, candidate_configs=candidate_configs)

            run_results = []
            restored_series_by_method = {}
            target_predictions_by_method = {}
            for candidate in candidate_methods:
                method_name = candidate["method_name"]
                method_func = candidate["method_func"]
                try:
                    restored = method_func(damaged_data.copy())
                    predicted_values = restored.iloc[target_indices].to_numpy(dtype=float)
                    metrics = self.calculate_metrics(true_values, predicted_values)
                    if metrics is None:
                        result = {"method": method_name, "error": "Недостаточно сопоставимых значений"}
                    else:
                        result = {"method": method_name, **metrics}
                    result = self._copy_result_metadata(result, {
                        "method": method_name,
                        "method_key": candidate.get("method_key"),
                        "method_label": candidate.get("method_label"),
                        "parameters": candidate.get("parameters"),
                    })
                    restored_series_by_method[method_name] = restored.copy()
                    target_predictions_by_method[method_name] = predicted_values.tolist()
                except Exception as error:
                    result = self._copy_result_metadata({
                        "method": method_name,
                        "error": str(error),
                    }, {
                        "method": method_name,
                        "method_key": candidate.get("method_key"),
                        "method_label": candidate.get("method_label"),
                        "parameters": candidate.get("parameters"),
                    })
                    target_predictions_by_method[method_name] = [None] * len(target_indices)

                run_results.append(result)
                method_runs.setdefault(method_name, []).append(result)

            damaged_points = []
            for point_offset, target_index in enumerate(target_indices.tolist()):
                point_info = {
                    "index": int(target_index),
                    "damage_type": damage_types.get(int(target_index), "повреждение"),
                    "original_value": float(true_values[point_offset]) if point_offset < len(true_values) else None,
                    "predictions": {},
                }
                for method_name, method_values in target_predictions_by_method.items():
                    value = method_values[point_offset] if point_offset < len(method_values) else None
                    point_info["predictions"][method_name] = None if value is None else float(value)
                damaged_points.append(point_info)

            run_summaries.append({
                "run_index": run_index + 1,
                "scenario_key": scenario_key,
                "scenario_name": self.get_scenario_name(scenario_key),
                "target_indices": target_indices.tolist(),
                "hidden_indices": target_indices.tolist(),
                "results": run_results,
                "hidden_points": damaged_points,
                "damaged_points": damaged_points,
            })

            if sample_run is None:
                sample_run = {
                    "run_index": run_index + 1,
                    "scenario_key": scenario_key,
                    "scenario_name": self.get_scenario_name(scenario_key),
                    "target_indices": target_indices.tolist(),
                    "hidden_indices": target_indices.tolist(),
                    "original_values": valid_data.to_numpy(dtype=float).tolist(),
                    "masked_values": damaged_data.to_numpy(dtype=float).tolist(),
                    "restored_by_method": {
                        method_name: restored_series.to_numpy(dtype=float).tolist()
                        for method_name, restored_series in restored_series_by_method.items()
                    },
                }

        aggregated_results = self._aggregate_method_runs(method_runs, runs)
        best_method = self._pick_best_method(aggregated_results)

        return {
            "scenario_key": scenario_key,
            "scenario_name": self.get_scenario_name(scenario_key),
            "hidden_percent": hidden_percent,
            "hidden_count": hidden_count,
            "valid_count": int(len(valid_indices)),
            "runs": runs,
            "results": aggregated_results,
            "best_method": best_method,
            "run_summaries": run_summaries,
            "sample_run": sample_run,
        }

    def _aggregate_across_scenarios(self, scenario_reports: list, runs: int):
        method_values = {}
        successful_scenario_reports = [report for report in scenario_reports if not report.get("error")]

        for report in successful_scenario_reports:
            for result in report.get("results", []):
                method_name = result.get("method")
                if not method_name:
                    continue
                method_values.setdefault(method_name, []).append(result)

        aggregated_results = []
        for method_name, scenario_results in method_values.items():
            successful = [item for item in scenario_results if "error" not in item]
            failed = [item for item in scenario_results if "error" in item]
            metadata_source = successful[0] if successful else (failed[0] if failed else {"method": method_name})
            if not successful:
                error_message = failed[0].get("error", "Не удалось вычислить метрики") if failed else "Не удалось вычислить метрики"
                aggregated_results.append(self._copy_result_metadata({
                    "method": method_name,
                    "error": error_message,
                    "successful_runs": 0,
                    "total_runs": runs,
                }, metadata_source))
                continue

            aggregated_results.append(self._copy_result_metadata({
                "method": method_name,
                "mae": self._average_metric_values([item.get("mae") for item in successful]),
                "rmse": self._average_metric_values([item.get("rmse") for item in successful]),
                "mape": self._average_metric_values([item.get("mape") for item in successful]),
                "count": int(sum(item.get("count", 0) for item in successful)),
                "successful_runs": len(successful),
                "total_runs": runs,
            }, metadata_source))

        return aggregated_results

    def evaluate(self, data: pd.Series, preprocessor, hidden_percent: int = 10, runs: int = 1, scenario_key: str = SCENARIO_RANDOM_MISSING, candidate_configs=None):
        scenario_key = str(scenario_key or self.SCENARIO_RANDOM_MISSING)
        if scenario_key != self.SCENARIO_ALL:
            report = self._evaluate_single_scenario(data, preprocessor, hidden_percent, runs, scenario_key, candidate_configs=candidate_configs)
            report["scenario_reports"] = [report] if not report.get("error") else []
            return report

        scenario_reports = []
        for single_scenario_key, _ in self.get_available_scenarios(include_all=False):
            scenario_reports.append(
                self._evaluate_single_scenario(data, preprocessor, hidden_percent, runs, single_scenario_key, candidate_configs=candidate_configs)
            )

        successful_reports = [report for report in scenario_reports if not report.get("error")]
        if not successful_reports:
            return {
                "error": "Не удалось выполнить ни один сценарий оценки.",
                "scenario_key": self.SCENARIO_ALL,
                "scenario_name": self.get_scenario_name(self.SCENARIO_ALL),
                "scenario_reports": scenario_reports,
            }

        aggregated_results = self._aggregate_across_scenarios(successful_reports, runs)
        best_method = self._pick_best_method(aggregated_results)
        reference_report = successful_reports[0]

        return {
            "scenario_key": self.SCENARIO_ALL,
            "scenario_name": self.get_scenario_name(self.SCENARIO_ALL),
            "hidden_percent": hidden_percent,
            "hidden_count": reference_report.get("hidden_count", 0),
            "valid_count": reference_report.get("valid_count", 0),
            "runs": runs,
            "results": aggregated_results,
            "best_method": best_method,
            "run_summaries": [],
            "sample_run": None,
            "scenario_reports": successful_reports,
        }
