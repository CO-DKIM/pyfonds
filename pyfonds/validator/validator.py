"""Main validator orchestrator."""

from dataclasses import dataclass
from pathlib import Path
from typing import Iterator, Optional, Union

from ..parser.parser import parse_schema
from ..parser.ast import IntegrityCheckExpression
from ..schema.schema import Schema, ColumnDefinition
from ..reporting.errors import (
    ValidationResult, ValidationError, ValidationWarning
)
from .context import SharedValidationState, ValidationContext
from .csv_reader import CSVReader, CSVRow


@dataclass
class ValidatorConfig:
    """Configuration options for the validator."""
    max_errors: Optional[int] = None  # Stop after N errors (None = unlimited)
    fail_on_warning: bool = False  # Treat warnings as errors
    encoding: str = "utf-8"  # File encoding


class Validator:
    """
    CSV Schema validator.

    Validates CSV files against parsed schemas, respecting all directives
    and reporting errors/warnings.
    """

    def __init__(self, schema: Schema, config: Optional[ValidatorConfig] = None):
        """
        Initialize the validator.

        Args:
            schema: Parsed CSV Schema
            config: Optional validator configuration
        """
        self.schema = schema
        self.config = config or ValidatorConfig()
        self.state = SharedValidationState()

    def validate_file(self, csv_path: Union[str, Path]) -> ValidationResult:
        """
        Validate a CSV file against the schema.

        Args:
            csv_path: Path to the CSV file

        Returns:
            ValidationResult with errors and warnings
        """
        result = ValidationResult()

        # Get column names from schema
        schema_column_names = [col.name for col in self.schema.columns]

        # Create CSV reader
        reader = CSVReader(
            directives=self.schema.global_directives,
            column_names=schema_column_names if self.schema.global_directives.no_header else None,
        )

        # Validate structure first
        csv_path = Path(csv_path)
        if not csv_path.exists():
            result.add_error(ValidationError(
                row=0, column="", value="",
                rule="fileExists",
                message=f"CSV file not found: {csv_path}"
            ))
            return result

        # Check column count if @totalColumns specified
        if self.schema.global_directives.total_columns is not None:
            csv_columns = reader.get_column_names(csv_path)
            if len(csv_columns) != self.schema.global_directives.total_columns:
                result.add_error(ValidationError(
                    row=0, column="", value="",
                    rule="totalColumns",
                    message=f"Expected {self.schema.global_directives.total_columns} columns, "
                            f"found {len(csv_columns)}"
                ))
                # Continue validation to find more errors

        # Validate each row
        try:
            for row in reader.read_file(csv_path):
                self._validate_row(row, result)
                result.rows_processed += 1

                # Check max errors limit
                if self.config.max_errors and len(result.errors) >= self.config.max_errors:
                    break

        except ValueError as e:
            # Handle CSV reading errors (e.g., empty file without @permitEmpty)
            if "empty" in str(e).lower() and self.schema.global_directives.permit_empty:
                pass  # Empty file is allowed
            else:
                result.add_error(ValidationError(
                    row=0, column="", value="",
                    rule="csv",
                    message=str(e)
                ))

        # Run post-validation integrity checks
        self._run_integrity_checks(result)

        return result

    def _run_integrity_checks(self, result: ValidationResult) -> None:
        """Run any registered integrityCheck validations after all rows."""
        if not self.state.integrity_checks:
            return

        # Create a temporary expression for each unique (directory, mode) pair
        checked = set()
        for check in self.state.integrity_checks:
            key = (check.directory, check.include_folder)
            if key in checked:
                continue
            checked.add(key)

            expr = IntegrityCheckExpression(include_folder=check.include_folder)
            success, message = expr.check_integrity(
                check.directory,
                self.state.file_references,
            )

            if not success:
                result.add_error(ValidationError(
                    row=0,
                    column=check.column_name,
                    value=check.directory,
                    rule="integrityCheck",
                    message=message,
                ))

    def _validate_row(self, row: CSVRow, result: ValidationResult) -> None:
        """Validate a single row against all column definitions."""
        for col_index, col_def in enumerate(self.schema.columns):
            # Get column name (handle @ignoreColumnNameCase)
            col_name = col_def.name
            if self.schema.global_directives.ignore_column_name_case:
                col_name = col_name.lower()

            # Get cell value
            if col_name in row.data:
                cell_value = row.data[col_name]
            elif col_index < len(row.raw_values):
                cell_value = row.raw_values[col_index]
            else:
                # Column missing from row
                if not col_def.directives.optional:
                    self._add_issue(
                        result, col_def, row.row_number, col_name, "",
                        "missing", f"Column '{col_name}' is missing from row"
                    )
                continue

            # Handle @optional for empty values
            if cell_value == "" and col_def.directives.optional:
                continue

            # Handle @ignoreCase by lowercasing the value for comparison
            # (This is handled in individual expressions that support it)

            # Create validation context
            context = self.state.create_context(
                row_number=row.row_number,
                column_index=col_index,
                column_name=col_name,
                cell_value=cell_value,
                row_data=row.data,
            )

            # Validate against all rules (implicit AND)
            self._validate_cell(cell_value, col_def, context, result, row.row_number)

    def _validate_cell(
        self,
        value: str,
        col_def: ColumnDefinition,
        context: ValidationContext,
        result: ValidationResult,
        row_number: int,
    ) -> None:
        """Validate a cell value against column rules."""
        # Combine all rules with implicit AND
        for rule in col_def.rules:
            success, message = rule.evaluate(value, context)

            # Apply @matchIsFalse (invert result)
            if col_def.directives.match_is_false:
                success = not success
                if not success:
                    message = f"Match should have been false: {message}"

            if not success:
                self._add_issue(
                    result, col_def, row_number,
                    col_def.name, value,
                    rule.rule_name, message
                )

    def _add_issue(
        self,
        result: ValidationResult,
        col_def: ColumnDefinition,
        row: int,
        column: str,
        value: str,
        rule: str,
        message: str,
    ) -> None:
        """Add an error or warning to the result."""
        if col_def.directives.warning:
            result.add_warning(ValidationWarning(
                row=row, column=column, value=value,
                rule=rule, message=message
            ))
        else:
            result.add_error(ValidationError(
                row=row, column=column, value=value,
                rule=rule, message=message
            ))


def validate(
    csv_path: Union[str, Path],
    schema_source: Union[str, Path, Schema],
    config: Optional[ValidatorConfig] = None,
) -> ValidationResult:
    """
    Validate a CSV file against a schema.

    Args:
        csv_path: Path to the CSV file
        schema_source: Either a Schema object, path to .csvs file, or schema string
        config: Optional validator configuration

    Returns:
        ValidationResult with errors and warnings

    Raises:
        SchemaError: If the schema cannot be parsed
    """
    # Parse schema if needed
    if isinstance(schema_source, Schema):
        schema = schema_source
    elif isinstance(schema_source, Path) or (
        isinstance(schema_source, str) and not schema_source.strip().startswith("version")
    ):
        # Treat as file path
        schema_path = Path(schema_source)
        with open(schema_path, 'r', encoding='utf-8') as f:
            schema_text = f.read()
        schema = parse_schema(schema_text)
    else:
        # Treat as schema string
        schema = parse_schema(schema_source)

    # Create and run validator
    validator = Validator(schema, config)
    return validator.validate_file(csv_path)


def validate_stream(
    csv_path: Union[str, Path],
    schema: Schema,
    config: Optional[ValidatorConfig] = None,
) -> Iterator[Union[ValidationError, ValidationWarning]]:
    """
    Validate a CSV file and yield errors/warnings as they're found.

    This is useful for very large files where you want to process
    errors as they're discovered rather than collecting them all.

    Args:
        csv_path: Path to the CSV file
        schema: Parsed CSV Schema
        config: Optional validator configuration

    Yields:
        ValidationError or ValidationWarning objects
    """
    config = config or ValidatorConfig()
    state = SharedValidationState()

    schema_column_names = [col.name for col in schema.columns]
    reader = CSVReader(
        directives=schema.global_directives,
        column_names=schema_column_names if schema.global_directives.no_header else None,
    )

    error_count = 0

    for row in reader.read_file(csv_path):
        for col_index, col_def in enumerate(schema.columns):
            col_name = col_def.name
            if schema.global_directives.ignore_column_name_case:
                col_name = col_name.lower()

            if col_name in row.data:
                cell_value = row.data[col_name]
            elif col_index < len(row.raw_values):
                cell_value = row.raw_values[col_index]
            else:
                if not col_def.directives.optional:
                    yield ValidationError(
                        row=row.row_number, column=col_name, value="",
                        rule="missing",
                        message=f"Column '{col_name}' is missing from row"
                    )
                    error_count += 1
                    if config.max_errors and error_count >= config.max_errors:
                        return
                continue

            if cell_value == "" and col_def.directives.optional:
                continue

            context = state.create_context(
                row_number=row.row_number,
                column_index=col_index,
                column_name=col_name,
                cell_value=cell_value,
                row_data=row.data,
            )

            for rule in col_def.rules:
                success, message = rule.evaluate(cell_value, context)

                if col_def.directives.match_is_false:
                    success = not success
                    if not success:
                        message = f"Match should have been false: {message}"

                if not success:
                    if col_def.directives.warning:
                        yield ValidationWarning(
                            row=row.row_number, column=col_name, value=cell_value,
                            rule=rule.rule_name, message=message
                        )
                    else:
                        yield ValidationError(
                            row=row.row_number, column=col_name, value=cell_value,
                            rule=rule.rule_name, message=message
                        )
                        error_count += 1
                        if config.max_errors and error_count >= config.max_errors:
                            return

    # Run post-validation integrity checks
    checked = set()
    for check in state.integrity_checks:
        key = (check.directory, check.include_folder)
        if key in checked:
            continue
        checked.add(key)

        expr = IntegrityCheckExpression(include_folder=check.include_folder)
        success, message = expr.check_integrity(
            check.directory,
            state.file_references,
        )

        if not success:
            yield ValidationError(
                row=0,
                column=check.column_name,
                value=check.directory,
                rule="integrityCheck",
                message=message,
            )
