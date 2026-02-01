"""CSV reader with schema directive support."""

import csv
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterator, List, Optional, TextIO, Union

from ..schema.schema import GlobalDirectives


@dataclass
class CSVRow:
    """A row from a CSV file with metadata."""
    row_number: int  # 1-indexed (header is row 1 if present)
    data: Dict[str, str]  # Column name -> value mapping
    raw_values: List[str]  # Original values in order


class CSVReader:
    """
    CSV reader that respects schema global directives.

    Handles:
    - Custom separators (including TAB)
    - Quoted fields
    - Header row presence/absence
    - Column name case sensitivity
    """

    def __init__(
        self,
        directives: GlobalDirectives,
        column_names: Optional[List[str]] = None,
    ):
        """
        Initialize the CSV reader.

        Args:
            directives: Global directives from the schema
            column_names: Column names from schema (used if @noHeader)
        """
        self.directives = directives
        self.schema_column_names = column_names or []

    def read_file(self, file_path: Union[str, Path]) -> Iterator[CSVRow]:
        """
        Read a CSV file and yield rows.

        Args:
            file_path: Path to the CSV file

        Yields:
            CSVRow objects for each data row
        """
        path = Path(file_path)
        with open(path, 'r', newline='', encoding='utf-8') as f:
            yield from self.read_stream(f)

    def read_stream(self, stream: TextIO) -> Iterator[CSVRow]:
        """
        Read CSV from a text stream and yield rows.

        Args:
            stream: Text stream to read from

        Yields:
            CSVRow objects for each data row
        """
        # Configure CSV reader based on directives
        dialect_kwargs = {
            'delimiter': self.directives.separator,
            'quotechar': '"',
            'doublequote': True,
        }

        if self.directives.quoted:
            dialect_kwargs['quoting'] = csv.QUOTE_ALL
        else:
            dialect_kwargs['quoting'] = csv.QUOTE_MINIMAL

        reader = csv.reader(stream, **dialect_kwargs)

        # Handle header row
        column_names: List[str]
        row_number = 0

        if self.directives.no_header:
            # Use schema column names or numeric indices
            if self.schema_column_names:
                column_names = self.schema_column_names
            else:
                # Will be set on first row
                column_names = []
        else:
            # Read header row
            try:
                header_row = next(reader)
                row_number = 1

                if self.directives.ignore_column_name_case:
                    column_names = [name.lower() for name in header_row]
                else:
                    column_names = header_row
            except StopIteration:
                # Empty file
                if not self.directives.permit_empty:
                    raise ValueError("CSV file is empty (no header row)")
                return

        # Read data rows
        for raw_values in reader:
            row_number += 1

            # Set column names from first row if not set
            if not column_names:
                # Generate numeric column names (1-indexed as per spec)
                column_names = [str(i + 1) for i in range(len(raw_values))]

            # Skip empty rows
            if not raw_values or all(v == '' for v in raw_values):
                continue

            # Build row data dictionary
            data = {}
            for i, value in enumerate(raw_values):
                if i < len(column_names):
                    col_name = column_names[i]
                    if self.directives.ignore_column_name_case:
                        col_name = col_name.lower()
                    data[col_name] = value
                else:
                    # Extra column beyond schema
                    data[str(i + 1)] = value

            yield CSVRow(
                row_number=row_number,
                data=data,
                raw_values=raw_values,
            )

    def get_column_names(self, file_path: Union[str, Path]) -> List[str]:
        """
        Get column names from a CSV file.

        Args:
            file_path: Path to the CSV file

        Returns:
            List of column names
        """
        path = Path(file_path)

        if self.directives.no_header:
            if self.schema_column_names:
                return self.schema_column_names
            # Need to read first row to determine column count
            with open(path, 'r', newline='', encoding='utf-8') as f:
                reader = csv.reader(f, delimiter=self.directives.separator)
                try:
                    first_row = next(reader)
                    return [str(i + 1) for i in range(len(first_row))]
                except StopIteration:
                    return []

        with open(path, 'r', newline='', encoding='utf-8') as f:
            reader = csv.reader(f, delimiter=self.directives.separator)
            try:
                header_row = next(reader)
                if self.directives.ignore_column_name_case:
                    return [name.lower() for name in header_row]
                return header_row
            except StopIteration:
                return []
