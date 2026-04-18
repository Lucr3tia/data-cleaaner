from pathlib import Path

import pandas as pd
from ..ui.dialogs.processing_dialogs import themed_get_item, themed_get_open_file_name


class DataLoader:
    SUPPORTED_SUFFIXES = {'.csv', '.xlsx', '.xls'}
    USER_CANCELLED_MESSAGE = 'Загрузка отменена пользователем'

    def __init__(self):
        self.data = None
        self.file_path = None
        self.last_error = None
        self.last_sheet_name = None
        self.last_value_column = None
        self.last_index_column = None

    def _reset_result(self):
        self.data = None
        self.file_path = None
        self.last_sheet_name = None
        self.last_value_column = None
        self.last_index_column = None

    def _set_error(self, message):
        self.last_error = str(message)
        self._reset_result()
        return False

    @staticmethod
    def _is_missing_text(value) -> bool:
        if value is None:
            return True
        try:
            if pd.isna(value):
                return True
        except Exception:
            pass
        if isinstance(value, str):
            normalized = value.strip().lower()
            return normalized in {'', 'nan', 'none', 'null', 'na', 'n/a', '-', '—', '–'}
        return False

    @classmethod
    def _normalize_numeric_series(cls, series: pd.Series) -> pd.Series:
        if pd.api.types.is_numeric_dtype(series):
            return pd.to_numeric(series, errors='coerce')

        normalized = series.map(
            lambda value: pd.NA if cls._is_missing_text(value) else str(value).strip().replace(' ', '').replace(',', '.')
        )
        return pd.to_numeric(normalized, errors='coerce')

    @classmethod
    def _calculate_column_profile(cls, series: pd.Series) -> dict:
        non_empty_mask = ~series.map(cls._is_missing_text)
        non_empty_count = int(non_empty_mask.sum())

        numeric_series = cls._normalize_numeric_series(series)
        numeric_valid_count = int((non_empty_mask & ~numeric_series.isna()).sum())
        numeric_ratio = float(numeric_valid_count / non_empty_count) if non_empty_count else 0.0

        parsed_dates = pd.to_datetime(series.where(non_empty_mask), errors='coerce', dayfirst=True)
        datetime_valid_count = int((non_empty_mask & ~parsed_dates.isna()).sum())
        datetime_ratio = float(datetime_valid_count / non_empty_count) if non_empty_count else 0.0

        monotonic_numeric = False
        if numeric_valid_count >= 2 and numeric_valid_count == non_empty_count:
            cleaned_numeric = numeric_series[non_empty_mask]
            monotonic_numeric = bool(
                cleaned_numeric.is_monotonic_increasing or cleaned_numeric.is_monotonic_decreasing
            )

        name_lower = str(series.name).strip().lower()
        return {
            'name': str(series.name),
            'name_lower': name_lower,
            'numeric_valid_count': numeric_valid_count,
            'numeric_ratio': numeric_ratio,
            'datetime_valid_count': datetime_valid_count,
            'datetime_ratio': datetime_ratio,
            'non_empty_count': non_empty_count,
            'monotonic_numeric': monotonic_numeric,
        }

    def _read_dataframe(self, file_path: Path, parent=None):
        suffix = file_path.suffix.lower()
        if suffix == '.csv':
            return pd.read_csv(file_path, keep_default_na=True), None

        excel_file = pd.ExcelFile(file_path)
        if not excel_file.sheet_names:
            raise ValueError('В Excel-файле не найдено ни одного листа.')

        selected_sheet = excel_file.sheet_names[0]
        if len(excel_file.sheet_names) > 1 and parent is not None:
            selected_sheet, ok = themed_get_item(
                parent,
                'Выбор листа Excel',
                'Лист:',
                excel_file.sheet_names,
                0,
                False,
            )
            if not ok or not selected_sheet:
                raise RuntimeError(self.USER_CANCELLED_MESSAGE)

        return pd.read_excel(file_path, sheet_name=selected_sheet), selected_sheet

    @staticmethod
    def _clean_dataframe(df: pd.DataFrame) -> pd.DataFrame:
        cleaned = df.copy()
        cleaned = cleaned.dropna(axis=0, how='all')
        cleaned = cleaned.dropna(axis=1, how='all')
        return cleaned

    def _choose_value_and_index_columns(self, df: pd.DataFrame, parent=None):
        profiles = [self._calculate_column_profile(df[column]) for column in df.columns]
        numeric_candidates = [item for item in profiles if item['numeric_valid_count'] >= 2]
        if not numeric_candidates:
            raise ValueError(
                'Не найден столбец со значениями временного ряда. Нужен хотя бы один столбец с числовыми данными.'
            )

        def value_priority(item):
            score = item['numeric_valid_count'] * 10
            score += item['numeric_ratio'] * 5
            if item['name_lower'] in {'value', 'values', 'значение', 'значения', 'y'}:
                score += 8
            if item.get('monotonic_numeric'):
                score -= 3
            if any(token in item['name_lower'] for token in ['date', 'time', 'дата', 'время', 'index', 'id', 'номер']):
                score -= 6
            return score

        sorted_value_candidates = sorted(numeric_candidates, key=value_priority, reverse=True)
        default_value_column = sorted_value_candidates[0]['name']

        if len(df.columns) == 1:
            return default_value_column, None

        if parent is None:
            if len(df.columns) == 2:
                both_columns_look_numeric = all(item['numeric_valid_count'] >= 2 for item in profiles)
                if not both_columns_look_numeric:
                    other_columns = [str(column) for column in df.columns if str(column) != default_value_column]
                    return default_value_column, (other_columns[0] if other_columns else None)

            default_index_column = self._guess_index_column(df, profiles, default_value_column)
            return default_value_column, default_index_column

        index_items = ['Нумерация строк'] + [str(column) for column in df.columns]
        default_index_column = self._guess_index_column(df, profiles, default_value_column)
        default_index_position = 0
        if default_index_column and default_index_column in index_items:
            default_index_position = index_items.index(default_index_column)

        selected_index_column, ok = themed_get_item(
            parent,
            'Выбор столбца индекса',
            'Столбец индекса (ось X):',
            index_items,
            default_index_position,
            False,
        )
        if not ok or not selected_index_column:
            raise RuntimeError(self.USER_CANCELLED_MESSAGE)

        if selected_index_column == 'Нумерация строк':
            selected_index_column = None

        value_items = [
            item['name']
            for item in sorted_value_candidates
            if item['name'] != selected_index_column
        ]
        if not value_items:
            raise ValueError(
                'После выбора столбца индекса не осталось числовых столбцов для значений. Выберите другой индекс.'
            )

        default_value_candidate = default_value_column
        if default_value_candidate == selected_index_column:
            default_value_candidate = value_items[0]
        if default_value_candidate not in value_items:
            default_value_candidate = value_items[0]

        selected_value_column, ok = themed_get_item(
            parent,
            'Выбор столбца значений',
            'Столбец со значениями временного ряда:',
            value_items,
            max(0, value_items.index(default_value_candidate)),
            False,
        )
        if not ok or not selected_value_column:
            raise RuntimeError(self.USER_CANCELLED_MESSAGE)

        return selected_value_column, selected_index_column

    @staticmethod
    def _guess_index_column(df: pd.DataFrame, profiles: list, value_column: str):
        other_profiles = [item for item in profiles if item['name'] != value_column]
        if not other_profiles:
            return None

        datetime_candidates = [item for item in other_profiles if item['datetime_ratio'] >= 0.8]
        if datetime_candidates:
            return max(datetime_candidates, key=lambda item: item['datetime_ratio'])['name']

        monotonic_numeric_candidates = [
            item for item in other_profiles if item['numeric_ratio'] >= 0.95 and item['monotonic_numeric']
        ]
        if monotonic_numeric_candidates:
            return max(monotonic_numeric_candidates, key=lambda item: item['numeric_valid_count'])['name']

        first_column_name = str(df.columns[0])
        if first_column_name != value_column:
            return first_column_name

        return other_profiles[0]['name']

    def _build_index(self, df: pd.DataFrame, index_column):
        if index_column is None:
            return pd.RangeIndex(start=0, stop=len(df), step=1)

        raw_index = df[index_column].copy()
        parsed_dates = pd.to_datetime(raw_index, errors='coerce', dayfirst=True)
        non_empty_mask = ~raw_index.map(self._is_missing_text)
        non_empty_count = int(non_empty_mask.sum())
        datetime_valid_count = int((non_empty_mask & ~parsed_dates.isna()).sum())
        use_datetime = non_empty_count > 0 and datetime_valid_count / non_empty_count >= 0.8

        prepared_index = []
        for row_number, value in enumerate(raw_index.tolist()):
            if self._is_missing_text(value):
                prepared_index.append(row_number)
                continue

            if use_datetime and pd.notna(parsed_dates.iloc[row_number]):
                prepared_index.append(parsed_dates.iloc[row_number])
            else:
                prepared_index.append(value)

        return prepared_index

    def _build_series(self, df: pd.DataFrame, value_column: str, index_column):
        value_series = df[value_column]
        numeric_values = self._normalize_numeric_series(value_series)
        non_empty_mask = ~value_series.map(self._is_missing_text)
        invalid_mask = non_empty_mask & numeric_values.isna()
        invalid_count = int(invalid_mask.sum())
        valid_numeric_count = int((~numeric_values.isna()).sum())

        if invalid_count > 0:
            raise ValueError(
                f'Столбец «{value_column}» содержит {invalid_count} некорректных нечисловых значений.'
            )

        if valid_numeric_count < 2:
            raise ValueError(
                f'В столбце «{value_column}» недостаточно числовых данных для построения временного ряда.'
            )

        index_values = self._build_index(df, index_column)
        return pd.Series(numeric_values.to_numpy(dtype=float), index=index_values)

    def load(self, file_path, parent=None):
        self.last_error = None
        self._reset_result()

        try:
            normalized_path = Path(file_path)
            if normalized_path.suffix.lower() not in self.SUPPORTED_SUFFIXES:
                return self._set_error('Поддерживаются только файлы CSV, XLSX и XLS.')

            df, sheet_name = self._read_dataframe(normalized_path, parent=parent)
            df = self._clean_dataframe(df)
            if df.empty or df.shape[1] == 0:
                return self._set_error('Файл не содержит табличных данных после удаления пустых строк и столбцов.')

            value_column, index_column = self._choose_value_and_index_columns(df, parent=parent)
            series = self._build_series(df, value_column, index_column)

            self.data = series
            self.file_path = str(normalized_path)
            self.last_sheet_name = sheet_name
            self.last_value_column = value_column
            self.last_index_column = index_column
            return True
        except RuntimeError as error:
            if str(error) == self.USER_CANCELLED_MESSAGE:
                return self._set_error(self.USER_CANCELLED_MESSAGE)
            return self._set_error(f'Ошибка загрузки: {error}')
        except Exception as error:
            return self._set_error(f'Ошибка загрузки: {error}')

    def load_from_dialog(self, parent=None):
        file_path, _ = themed_get_open_file_name(
            parent,
            'Выберите файл с временным рядом',
            '',
            'Поддерживаемые файлы (*.csv *.xlsx *.xls);;CSV files (*.csv);;Excel files (*.xlsx *.xls)',
        )

        if not file_path:
            return False, None, None

        success = self.load(file_path, parent=parent)
        return success, self.data, self.file_path

    def get_data(self):
        return self.data

    def get_file_path(self):
        return self.file_path

    def get_last_error(self):
        return self.last_error
