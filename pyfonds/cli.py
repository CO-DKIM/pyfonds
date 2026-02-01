"""Command-line interface for CSV Schema Validator."""

import argparse
import json
import sys
from pathlib import Path
from typing import Optional

from .parser.parser import parse_schema
from .validator.validator import validate, ValidatorConfig
from .reporting.errors import SchemaError, ValidationResult


def create_parser() -> argparse.ArgumentParser:
    """Create the argument parser."""
    parser = argparse.ArgumentParser(
        prog="pyfonds",
        description="Validate CSV files against CSV Schema (.csvs) files",
    )

    parser.add_argument(
        "--version", "-V",
        action="version",
        version="%(prog)s 0.1.0",
    )

    subparsers = parser.add_subparsers(dest="command", help="Commands")

    # Validate command
    validate_parser = subparsers.add_parser(
        "validate",
        help="Validate a CSV file against a schema",
    )
    validate_parser.add_argument(
        "csv_file",
        type=Path,
        help="Path to the CSV file to validate",
    )
    validate_parser.add_argument(
        "schema_file",
        type=Path,
        help="Path to the CSV Schema (.csvs) file",
    )
    validate_parser.add_argument(
        "--output", "-o",
        choices=["text", "json"],
        default="text",
        help="Output format (default: text)",
    )
    validate_parser.add_argument(
        "--max-errors", "-m",
        type=int,
        default=None,
        help="Maximum number of errors to report (default: unlimited)",
    )
    validate_parser.add_argument(
        "--fail-on-warning", "-w",
        action="store_true",
        help="Exit with error code if warnings are present",
    )

    # Check command (just validate schema syntax)
    check_parser = subparsers.add_parser(
        "check",
        help="Check schema syntax without validating data",
    )
    check_parser.add_argument(
        "schema_file",
        type=Path,
        help="Path to the CSV Schema (.csvs) file",
    )

    return parser


def format_text_output(result: ValidationResult, csv_path: Path, schema_path: Path) -> str:
    """Format validation result as human-readable text."""
    lines = []

    lines.append(f"Validating: {csv_path}")
    lines.append(f"Schema: {schema_path}")
    lines.append("")

    if result.errors:
        lines.append(f"ERRORS ({len(result.errors)}):")
        lines.append("-" * 40)
        for error in result.errors:
            lines.append(str(error))
        lines.append("")

    if result.warnings:
        lines.append(f"WARNINGS ({len(result.warnings)}):")
        lines.append("-" * 40)
        for warning in result.warnings:
            lines.append(str(warning))
        lines.append("")

    lines.append("-" * 40)
    lines.append(str(result))

    return "\n".join(lines)


def format_json_output(result: ValidationResult, csv_path: Path, schema_path: Path) -> str:
    """Format validation result as JSON."""
    output = {
        "csv_file": str(csv_path),
        "schema_file": str(schema_path),
        "valid": result.is_valid,
        "rows_processed": result.rows_processed,
        "error_count": len(result.errors),
        "warning_count": len(result.warnings),
        "errors": [
            {
                "row": e.row,
                "column": e.column,
                "value": e.value,
                "rule": e.rule,
                "message": e.message,
            }
            for e in result.errors
        ],
        "warnings": [
            {
                "row": w.row,
                "column": w.column,
                "value": w.value,
                "rule": w.rule,
                "message": w.message,
            }
            for w in result.warnings
        ],
    }
    return json.dumps(output, indent=2)


def cmd_validate(args: argparse.Namespace) -> int:
    """Run the validate command."""
    csv_path: Path = args.csv_file
    schema_path: Path = args.schema_file

    # Check files exist
    if not csv_path.exists():
        print(f"Error: CSV file not found: {csv_path}", file=sys.stderr)
        return 3

    if not schema_path.exists():
        print(f"Error: Schema file not found: {schema_path}", file=sys.stderr)
        return 3

    # Parse schema
    try:
        with open(schema_path, 'r', encoding='utf-8') as f:
            schema_text = f.read()
        schema = parse_schema(schema_text)
    except SchemaError as e:
        print(f"Schema error: {e}", file=sys.stderr)
        return 2

    # Configure validator
    config = ValidatorConfig(
        max_errors=args.max_errors,
        fail_on_warning=args.fail_on_warning,
    )

    # Run validation
    result = validate(csv_path, schema, config)

    # Output results
    if args.output == "json":
        print(format_json_output(result, csv_path, schema_path))
    else:
        print(format_text_output(result, csv_path, schema_path))

    # Determine exit code
    if not result.is_valid:
        return 1
    if args.fail_on_warning and result.warnings:
        return 1
    return 0


def cmd_check(args: argparse.Namespace) -> int:
    """Run the check command (schema syntax validation)."""
    schema_path: Path = args.schema_file

    if not schema_path.exists():
        print(f"Error: Schema file not found: {schema_path}", file=sys.stderr)
        return 3

    try:
        with open(schema_path, 'r', encoding='utf-8') as f:
            schema_text = f.read()
        schema = parse_schema(schema_text)
        print(f"Schema is valid (version {schema.version})")
        print(f"  Columns: {len(schema.columns)}")
        for col in schema.columns:
            rules = ", ".join(r.rule_name for r in col.rules) or "(no rules)"
            print(f"    - {col.name}: {rules}")
        return 0
    except SchemaError as e:
        print(f"Schema error: {e}", file=sys.stderr)
        return 2


def main(argv: Optional[list] = None) -> int:
    """Main entry point."""
    parser = create_parser()
    args = parser.parse_args(argv)

    if args.command is None:
        parser.print_help()
        return 0

    if args.command == "validate":
        return cmd_validate(args)
    elif args.command == "check":
        return cmd_check(args)

    return 0


if __name__ == "__main__":
    sys.exit(main())
