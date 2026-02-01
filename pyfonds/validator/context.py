"""Validation context for tracking state during CSV validation."""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Set


@dataclass
class ValidationContext:
    """
    Context for validation, providing access to row data and tracking state.

    This context is passed to expression evaluators to give them access to:
    - Current cell value and position
    - Other column values in the same row
    - Unique value tracking across the file
    - Identical value tracking across the file
    - File reference tracking for integrityCheck
    """
    row_number: int  # 1-indexed row number
    column_index: int  # 0-indexed column index
    column_name: str  # Name of the current column
    cell_value: str  # Value being validated
    row_data: Dict[str, str] = field(default_factory=dict)  # All row columns

    # Shared state trackers (passed by reference from validator)
    _unique_trackers: Dict[str, Set[Any]] = field(default_factory=dict)
    _identical_trackers: Dict[str, Optional[str]] = field(default_factory=dict)
    _file_references: Set[str] = field(default_factory=set)
    _integrity_checks: List["IntegrityCheckInfo"] = field(default_factory=list)

    def get_column_value(self, column_name: str) -> str:
        """
        Get the value of another column in the current row.

        Args:
            column_name: Name of the column to retrieve

        Returns:
            The value of the specified column

        Raises:
            KeyError: If the column doesn't exist
        """
        if column_name not in self.row_data:
            raise KeyError(f"Column '{column_name}' not found in row data")
        return self.row_data[column_name]

    def get_unique_tracker(self, key: str) -> Set[Any]:
        """
        Get or create a unique value tracker for a given key.

        The key typically includes the column name(s) being tracked.
        Returns a set that persists across all rows for tracking uniqueness.
        """
        if key not in self._unique_trackers:
            self._unique_trackers[key] = set()
        return self._unique_trackers[key]

    def get_identical_tracker(self, key: str) -> Optional[str]:
        """
        Get the first value seen for an identical check.

        Returns None if no value has been recorded yet.
        """
        return self._identical_trackers.get(key)

    def set_identical_tracker(self, key: str, value: str) -> None:
        """Record the first value for an identical check."""
        self._identical_trackers[key] = value

    def register_file_reference(self, path: str) -> None:
        """
        Register a file reference for integrityCheck validation.

        Called by file expressions (fileExists, checksum, fileCount) to track
        which files have been referenced in the CSV.
        """
        self._file_references.add(path)

    def register_integrity_check(
        self,
        directory: str,
        include_folder: bool,
    ) -> None:
        """
        Register a directory for post-validation integrity check.

        Called by IntegrityCheckExpression to queue a directory check.
        """
        # Access the shared state's integrity_checks list
        # This is a bit of a workaround since we need to share state
        if hasattr(self, '_integrity_checks'):
            self._integrity_checks.append(
                IntegrityCheckInfo(directory, include_folder, self.column_name)
            )


class IntegrityCheckInfo:
    """Information about an integrityCheck to run post-validation."""

    def __init__(self, directory: str, include_folder: bool, column_name: str):
        self.directory = directory
        self.include_folder = include_folder
        self.column_name = column_name


class SharedValidationState:
    """
    Shared state that persists across all rows during validation.

    This is used for:
    - unique() checks: tracking all values seen in a column
    - identical() checks: tracking the first value seen
    - integrityCheck(): tracking all file references and directories to check
    """

    def __init__(self):
        self.unique_trackers: Dict[str, Set[Any]] = {}
        self.identical_trackers: Dict[str, Optional[str]] = {}
        self.file_references: Set[str] = set()
        self.integrity_checks: List[IntegrityCheckInfo] = []

    def create_context(
        self,
        row_number: int,
        column_index: int,
        column_name: str,
        cell_value: str,
        row_data: Dict[str, str],
    ) -> ValidationContext:
        """Create a validation context for a specific cell."""
        return ValidationContext(
            row_number=row_number,
            column_index=column_index,
            column_name=column_name,
            cell_value=cell_value,
            row_data=row_data,
            _unique_trackers=self.unique_trackers,
            _identical_trackers=self.identical_trackers,
            _file_references=self.file_references,
            _integrity_checks=self.integrity_checks,
        )

    def add_file_reference(self, path: str) -> None:
        """Track a file reference for integrity checks."""
        self.file_references.add(path)

    def add_integrity_check(
        self,
        directory: str,
        include_folder: bool,
        column_name: str,
    ) -> None:
        """Register a directory for post-validation integrity check."""
        self.integrity_checks.append(
            IntegrityCheckInfo(directory, include_folder, column_name)
        )
