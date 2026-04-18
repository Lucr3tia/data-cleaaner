from pathlib import Path

import pandas as pd
from ..ui.dialogs.processing_dialogs import native_get_save_file_name


class FileSaver:
    SUPPORTED_SUFFIXES = {'.csv', '.xlsx'}

    def __init__(self):
        self.last_saved_path = None

    def _normalize_path(self, file_path):
        if not file_path:
            return None

        normalized_path = Path(file_path)
        suffix = normalized_path.suffix.lower()
        if suffix == '.xls':
            normalized_path = normalized_path.with_suffix('.xlsx')
        elif suffix not in self.SUPPORTED_SUFFIXES:
            normalized_path = normalized_path.with_suffix('.csv')
        return str(normalized_path)

    def save_to_path(self, data, file_path):
        normalized_path = self._normalize_path(file_path)
        if data is None or normalized_path is None:
            return False, None

        df = pd.DataFrame({
            'index': data.index,
            'value': data.values,
        })

        suffix = Path(normalized_path).suffix.lower()
        if suffix == '.xlsx':
            df.to_excel(normalized_path, index=False)
        else:
            df.to_csv(normalized_path, index=False)

        self.last_saved_path = normalized_path
        return True, normalized_path

    def save(self, data, current_file_path=None, parent=None):
        if current_file_path:
            return self.save_to_path(data, current_file_path)
        return self.save_as(data, parent)

    def save_as(self, data, parent=None):
        file_path, _ = native_get_save_file_name(
            parent,
            'Сохранить файл',
            '',
            'CSV files (*.csv);;Excel files (*.xlsx)',
        )

        if not file_path:
            return False, None

        return self.save_to_path(data, file_path)

    def get_last_saved_path(self):
        return self.last_saved_path
