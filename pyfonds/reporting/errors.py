"""Error and result types for validation reporting."""

from dataclasses import dataclass, field
from typing import List, Optional


@dataclass
class SchemaError(Exception):
    """Error in schema syntax or structure."""
    message: str
    line: int = 0
    column: int = 0

    def __str__(self) -> str:
        if self.line > 0:
            return f"Schema error at line {self.line}, column {self.column}: {self.message}"
        return f"Schema error: {self.message}"


@dataclass
class ValidationError:
    """Data validation failure."""
    row: int
    column: str
    value: str
    rule: str
    message: str

    def __str__(self) -> str:
        return f"Row {self.row}, Column '{self.column}': {self.message} (value: '{self.value}')"


@dataclass
class ValidationWarning:
    """Non-fatal validation issue (from @warning directive)."""
    row: int
    column: str
    value: str
    rule: str
    message: str

    def __str__(self) -> str:
        return f"Warning - Row {self.row}, Column '{self.column}': {self.message} (value: '{self.value}')"


@dataclass
class ValidationResult:
    """Result of validating a CSV file against a schema."""
    errors: List[ValidationError] = field(default_factory=list)
    warnings: List[ValidationWarning] = field(default_factory=list)
    rows_processed: int = 0

    @property
    def is_valid(self) -> bool:
        """Returns True if no validation errors occurred."""
        return len(self.errors) == 0

    def add_error(self, error: ValidationError) -> None:
        """Add a validation error."""
        self.errors.append(error)

    def add_warning(self, warning: ValidationWarning) -> None:
        """Add a validation warning."""
        self.warnings.append(warning)

    def __str__(self) -> str:
        if self.is_valid:
            status = "VALID"
        else:
            status = "INVALID"
        return (
            f"{status}: {self.rows_processed} rows processed, "
            f"{len(self.errors)} errors, {len(self.warnings)} warnings"
        )
