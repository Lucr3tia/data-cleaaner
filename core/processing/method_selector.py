import pandas as pd


class AutoMethodSelector:
    METHOD_MOVING_MEDIAN = "moving_median"
    METHOD_LINEAR = "linear"
    METHOD_POLYNOMIAL = "polynomial"
    METHOD_CUBIC_SPLINE = "cubic_spline"

    METHOD_LABELS = {
        METHOD_MOVING_MEDIAN: "Скользящая медиана",
        METHOD_LINEAR: "Линейная интерполяция",
        METHOD_POLYNOMIAL: "Полиномиальная интерполяция",
        METHOD_CUBIC_SPLINE: "Кубическая сплайн-интерполяция",
    }

    DISPLAY_NAME_TO_METHOD = {value: key for key, value in METHOD_LABELS.items()}

    DEFAULT_PARAMETERS = {
        METHOD_MOVING_MEDIAN: {"window_size": 3},
        METHOD_LINEAR: {},
        METHOD_POLYNOMIAL: {"degree": 2},
        METHOD_CUBIC_SPLINE: {},
    }

    PARAMETER_GRID = {
        METHOD_MOVING_MEDIAN: [
            {"window_size": 3},
            {"window_size": 5},
            {"window_size": 7},
        ],
        METHOD_LINEAR: [{}],
        METHOD_POLYNOMIAL: [
            {"degree": 2},
            {"degree": 3},
            {"degree": 4},
        ],
        METHOD_CUBIC_SPLINE: [{}],
    }

    @classmethod
    def _build_default_selection(cls, method_key: str, reason: str, evaluation_report=None, parameters=None):
        normalized_key = str(method_key or cls.METHOD_LINEAR)
        if normalized_key not in cls.METHOD_LABELS:
            normalized_key = cls.METHOD_LINEAR

        resolved_parameters = dict(parameters or cls.DEFAULT_PARAMETERS.get(normalized_key, {}))
        return {
            "method": normalized_key,
            "method_name": cls.METHOD_LABELS[normalized_key],
            "reason": str(reason),
            "parameters": resolved_parameters,
            "selection_mode": "empirical_validation" if evaluation_report else "fallback",
            "evaluation_report": evaluation_report,
        }

    @classmethod
    def _build_parameter_search_candidates(cls):
        candidates = []
        for method_key in [
            cls.METHOD_MOVING_MEDIAN,
            cls.METHOD_LINEAR,
            cls.METHOD_POLYNOMIAL,
            cls.METHOD_CUBIC_SPLINE,
        ]:
            method_label = cls.METHOD_LABELS[method_key]
            for parameters in cls.PARAMETER_GRID.get(method_key, [{}]):
                parameters = dict(parameters or {})
                display_name = cls._build_display_name(method_label, method_key, parameters)
                candidates.append({
                    "method_key": method_key,
                    "method_name": method_label,
                    "display_name": display_name,
                    "parameters": parameters,
                })
        return candidates

    @classmethod
    def get_parameter_search_candidates(cls):
        return [dict(item) for item in cls._build_parameter_search_candidates()]

    @classmethod
    def _build_display_name(cls, method_label: str, method_key: str, parameters: dict) -> str:
        parameters = parameters or {}
        if method_key == cls.METHOD_MOVING_MEDIAN and "window_size" in parameters:
            return f"{method_label} (окно {int(parameters['window_size'])})"
        if method_key == cls.METHOD_POLYNOMIAL and "degree" in parameters:
            return f"{method_label} (степень {int(parameters['degree'])})"
        return method_label

    @classmethod
    def _format_parameters_for_text(cls, method_key: str, parameters: dict) -> str:
        parameters = parameters or {}
        if method_key == cls.METHOD_MOVING_MEDIAN and "window_size" in parameters:
            return f"размер окна {int(parameters['window_size'])}"
        if method_key == cls.METHOD_POLYNOMIAL and "degree" in parameters:
            return f"степень полинома {int(parameters['degree'])}"
        return "дополнительные параметры не требуются"

    @classmethod
    def _format_top_results(cls, results: list) -> str:
        normalized_results = [item for item in (results or []) if item.get("method")]

        lines = []
        for item in normalized_results:
            method_name = str(item.get("method", "Метод"))
            if "error" in item:
                error_text = str(item.get("error", "Не удалось вычислить метрики"))
                lines.append(f"• {method_name}: ошибка — {error_text}")
                continue

            mae = item.get("mae")
            rmse = item.get("rmse")
            mape = item.get("mape")
            metric_parts = [
                f"MAE = {float(mae):.6f}" if mae is not None else "MAE = н/д",
                f"RMSE = {float(rmse):.6f}" if rmse is not None else "RMSE = н/д",
                f"MAPE = {float(mape):.4f}%" if mape is not None else "MAPE = н/д",
            ]
            lines.append(f"• {method_name}: {', '.join(metric_parts)}")

        return "\n".join(lines)

    @classmethod
    def choose_method(
        cls,
        data: pd.Series,
        stats: dict,
        evaluator=None,
        preprocessor=None,
        hidden_percent: int = 10,
        runs: int = 5,
        scenario_key: str | None = None,
    ):
        total_points = len(data) if data is not None else 0
        if total_points == 0:
            return cls._build_default_selection(
                cls.METHOD_LINEAR,
                "Нет данных для анализа, выбран базовый устойчивый метод.",
            )

        if evaluator is None or preprocessor is None:
            return cls._build_default_selection(
                cls.METHOD_LINEAR,
                "Эмпирический авто-выбор недоступен: отсутствует модуль оценки качества. "
                "Использована линейная интерполяция как безопасный базовый метод.",
            )

        resolved_scenario = scenario_key or getattr(evaluator, "SCENARIO_ALL", "all")
        resolved_hidden_percent = max(5, min(50, int(hidden_percent)))
        resolved_runs = max(1, min(20, int(runs)))
        candidate_configs = cls._build_parameter_search_candidates()

        evaluation_report = evaluator.evaluate(
            data,
            preprocessor,
            resolved_hidden_percent,
            resolved_runs,
            scenario_key=resolved_scenario,
            candidate_configs=candidate_configs,
        )

        if not evaluation_report or evaluation_report.get("error"):
            error_text = "Не удалось выполнить оценку методов."
            if evaluation_report and evaluation_report.get("error"):
                error_text = str(evaluation_report["error"])
            return cls._build_default_selection(
                cls.METHOD_LINEAR,
                "Эмпирический авто-выбор не дал результата. "
                f"Причина: {error_text} "
                "Использована линейная интерполяция как резервный метод.",
                evaluation_report=evaluation_report,
            )

        best_method = evaluation_report.get("best_method") or {}
        best_method_key = str(best_method.get("method_key") or "")
        if best_method_key not in cls.METHOD_LABELS:
            best_method_name = str(best_method.get("method")) if best_method else ""
            best_method_key = cls.DISPLAY_NAME_TO_METHOD.get(best_method_name, cls.METHOD_LINEAR)

        best_parameters = dict(best_method.get("parameters") or cls.DEFAULT_PARAMETERS.get(best_method_key, {}))
        best_display_name = str(
            best_method.get("method")
            or cls._build_display_name(cls.METHOD_LABELS.get(best_method_key, cls.METHOD_LABELS[cls.METHOD_LINEAR]), best_method_key, best_parameters)
        )
        top_results_text = cls._format_top_results(evaluation_report.get("results", []))
        best_rmse = best_method.get("rmse") if best_method else None
        best_rmse_text = f"{float(best_rmse):.6f}" if best_rmse is not None else "н/д"
        parameter_description = cls._format_parameters_for_text(best_method_key, best_parameters)

        reason_lines = [
            "Метод и параметры выбраны по результатам встроенной оценки.",
            f"Система искусственно повреждает {resolved_hidden_percent}% корректных точек и выполняет {resolved_runs} прогонов.",
            "",
            f"Лучший средний результат по RMSE показала конфигурация «{best_display_name}» (RMSE = {best_rmse_text}).",
            "",
            f"Выбранные параметры: {parameter_description}.",
        ]
        if top_results_text:
            reason_lines.extend([
                "",
                "Сводка результатов:",
                top_results_text,
            ])

        return cls._build_default_selection(
            best_method_key,
            "\n".join(reason_lines),
            evaluation_report=evaluation_report,
            parameters=best_parameters,
        )
