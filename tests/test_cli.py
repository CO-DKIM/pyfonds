"""Tests for the command-line interface."""

import pytest
from pathlib import Path
import tempfile
import json

from pyfonds.cli import main


@pytest.fixture
def temp_dir():
    """Create a temporary directory for test files."""
    with tempfile.TemporaryDirectory() as tmpdir:
        yield Path(tmpdir)


def write_file(path: Path, content: str) -> Path:
    """Write content to a file."""
    with open(path, 'w') as f:
        f.write(content)
    return path


class TestValidateCommand:
    """Test the validate command."""

    def test_valid_csv_exit_code(self, temp_dir):
        csv_path = write_file(temp_dir / "data.csv", "name,age\nAlice,30\n")
        schema_path = write_file(
            temp_dir / "schema.csvs",
            "version 1.0\nname: notEmpty\nage: positiveInteger"
        )

        exit_code = main(["validate", str(csv_path), str(schema_path)])

        assert exit_code == 0

    def test_invalid_csv_exit_code(self, temp_dir):
        csv_path = write_file(temp_dir / "data.csv", "name,age\nAlice,thirty\n")
        schema_path = write_file(
            temp_dir / "schema.csvs",
            "version 1.0\nname: notEmpty\nage: positiveInteger"
        )

        exit_code = main(["validate", str(csv_path), str(schema_path)])

        assert exit_code == 1

    def test_schema_error_exit_code(self, temp_dir):
        csv_path = write_file(temp_dir / "data.csv", "name\nAlice\n")
        schema_path = write_file(temp_dir / "schema.csvs", "invalid schema syntax")

        exit_code = main(["validate", str(csv_path), str(schema_path)])

        assert exit_code == 2

    def test_file_not_found_exit_code(self, temp_dir):
        schema_path = write_file(temp_dir / "schema.csvs", "version 1.0\nname: notEmpty")

        exit_code = main(["validate", str(temp_dir / "nonexistent.csv"), str(schema_path)])

        assert exit_code == 3

    def test_json_output(self, temp_dir, capsys):
        csv_path = write_file(temp_dir / "data.csv", "name\nAlice\n")
        schema_path = write_file(temp_dir / "schema.csvs", "version 1.0\nname: notEmpty")

        exit_code = main(["validate", str(csv_path), str(schema_path), "--output", "json"])
        captured = capsys.readouterr()

        assert exit_code == 0
        output = json.loads(captured.out)
        assert output["valid"] is True
        assert output["rows_processed"] == 1

    def test_fail_on_warning(self, temp_dir):
        csv_path = write_file(temp_dir / "data.csv", "name\n123\n")
        schema_path = write_file(
            temp_dir / "schema.csvs",
            'version 1.0\nname: regex("[a-z]+") @warning'
        )

        # Without --fail-on-warning
        exit_code = main(["validate", str(csv_path), str(schema_path)])
        assert exit_code == 0

        # With --fail-on-warning
        exit_code = main(["validate", str(csv_path), str(schema_path), "--fail-on-warning"])
        assert exit_code == 1


class TestCheckCommand:
    """Test the check command (schema syntax validation)."""

    def test_valid_schema(self, temp_dir, capsys):
        schema_path = write_file(
            temp_dir / "schema.csvs",
            "version 1.0\n@totalColumns 2\nname: notEmpty\nage: positiveInteger"
        )

        exit_code = main(["check", str(schema_path)])
        captured = capsys.readouterr()

        assert exit_code == 0
        assert "valid" in captured.out.lower()
        assert "version 1.0" in captured.out

    def test_invalid_schema(self, temp_dir, capsys):
        schema_path = write_file(temp_dir / "schema.csvs", "not a valid schema")

        exit_code = main(["check", str(schema_path)])
        captured = capsys.readouterr()

        assert exit_code == 2
        assert "error" in captured.err.lower()

    def test_schema_not_found(self, temp_dir, capsys):
        exit_code = main(["check", str(temp_dir / "nonexistent.csvs")])
        captured = capsys.readouterr()

        assert exit_code == 3
        assert "not found" in captured.err.lower()


class TestNoCommand:
    """Test behavior with no command."""

    def test_no_command_shows_help(self, capsys):
        exit_code = main([])

        assert exit_code == 0
        # Just checking it doesn't crash


class TestMaxErrors:
    """Test --max-errors option."""

    def test_max_errors(self, temp_dir):
        # Use actual data rows (not empty lines which get skipped)
        csv_path = write_file(temp_dir / "data.csv", "value\nbad1\nbad2\nbad3\nbad4\n")
        schema_path = write_file(temp_dir / "schema.csvs", 'version 1.0\nvalue: is("good")')

        exit_code = main([
            "validate", str(csv_path), str(schema_path),
            "--max-errors", "2"
        ])

        assert exit_code == 1  # Has errors, but stopped at 2
