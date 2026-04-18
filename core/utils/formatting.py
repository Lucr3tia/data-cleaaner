import pandas as pd


def wrap_method_name_for_display(name: str) -> str:
    normalized = str(name or "—")
    replacements = {
        "Кубическая сплайн-интерполяция": "Кубическая\nсплайн-интерполяция",
        "Полиномиальная интерполяция": "Полиномиальная\nинтерполяция",
        "Линейная интерполяция": "Линейная\nинтерполяция",
        "Скользящая медиана": "Скользящая\nмедиана",
    }
    for source, target in replacements.items():
        normalized = normalized.replace(source, target)
    return normalized.replace(" (", "\n(")


def format_series_index_for_display(value) -> str:
    if value is None:
        return "—"

    try:
        if pd.isna(value):
            return "—"
    except Exception:
        pass

    timestamp = None
    try:
        if isinstance(value, pd.Timestamp):
            timestamp = value
        elif hasattr(value, "year") and hasattr(value, "month") and hasattr(value, "day"):
            timestamp = pd.Timestamp(value)
    except Exception:
        timestamp = None

    if timestamp is not None and pd.notna(timestamp):
        is_midnight = (
            timestamp.hour == 0
            and timestamp.minute == 0
            and timestamp.second == 0
            and timestamp.microsecond == 0
        )
        return timestamp.strftime("%d.%m.%Y" if is_midnight else "%d.%m.%Y %H:%M:%S")

    return str(value)
