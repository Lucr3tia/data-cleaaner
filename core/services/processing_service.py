import pandas as pd

from ..processing.method_selector import AutoMethodSelector
from ..processing.processing_methods import ProcessingMethods


class ProcessingService:
    METHOD_MOVING_MEDIAN = AutoMethodSelector.METHOD_MOVING_MEDIAN
    METHOD_LINEAR = AutoMethodSelector.METHOD_LINEAR
    METHOD_POLYNOMIAL = AutoMethodSelector.METHOD_POLYNOMIAL
    METHOD_CUBIC_SPLINE = AutoMethodSelector.METHOD_CUBIC_SPLINE

    def apply_named_method(self, data: pd.Series, outlier_mask, method_key: str, parameters=None) -> dict:
        parameters = parameters or {}

        if method_key == self.METHOD_MOVING_MEDIAN:
            window_size = int(parameters.get("window_size", 3))
            processed_data = ProcessingMethods.apply_moving_median_for_missing_and_outliers(
                data,
                outlier_mask,
                window_size,
            )
            return {
                "data": processed_data,
                "parameter_text": f"Размер окна: {window_size}.",
                "details": {"window_size": window_size},
            }

        if method_key == self.METHOD_LINEAR:
            processed_data = ProcessingMethods.apply_linear_interpolation_for_missing_and_outliers(
                data,
                outlier_mask,
            )
            return {
                "data": processed_data,
                "parameter_text": "Дополнительные параметры не требуются.",
                "details": {},
            }

        if method_key == self.METHOD_POLYNOMIAL:
            degree = int(parameters.get("degree", 2))
            processed_data = ProcessingMethods.apply_polynomial_interpolation_for_missing_and_outliers(
                data,
                outlier_mask,
                degree,
            )
            return {
                "data": processed_data,
                "parameter_text": f"Степень полинома: {degree}.",
                "details": {"degree": degree},
            }

        if method_key == self.METHOD_CUBIC_SPLINE:
            processed_data = ProcessingMethods.apply_cubic_spline_interpolation_for_missing_and_outliers(
                data,
                outlier_mask,
            )
            return {
                "data": processed_data,
                "parameter_text": "Использован кубический сплайн.",
                "details": {},
            }

        raise ValueError("Неизвестный метод обработки")

    def choose_and_apply_automatic_method(
        self,
        data: pd.Series,
        stats: dict,
        preprocessor=None,
        evaluator=None,
        hidden_percent: int = 10,
        runs: int = 5,
        scenario_key: str | None = None,
    ) -> dict:
        selection = AutoMethodSelector.choose_method(
            data,
            stats,
            evaluator=evaluator,
            preprocessor=preprocessor,
            hidden_percent=hidden_percent,
            runs=runs,
            scenario_key=scenario_key,
        )
        method_key = selection.get("method")
        parameters = selection.get("parameters", {}) or {}
        processing_result = self.apply_named_method(
            data,
            stats.get("outlier_mask"),
            method_key,
            parameters,
        )

        return {
            **selection,
            **processing_result,
        }
