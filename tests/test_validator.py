"""Tests for the validator."""

import pytest
from pathlib import Path
import tempfile
import os

from pyfonds import validate, parse_schema
from pyfonds.validator.validator import Validator, ValidatorConfig, validate_stream
from pyfonds.reporting.errors import ValidationError, ValidationWarning


@pytest.fixture
def temp_dir():
    """Create a temporary directory for test files."""
    with tempfile.TemporaryDirectory() as tmpdir:
        yield Path(tmpdir)


def write_csv(path: Path, content: str) -> Path:
    """Write CSV content to a file."""
    with open(path, 'w', newline='') as f:
        f.write(content)
    return path


def write_schema(path: Path, content: str) -> Path:
    """Write schema content to a file."""
    with open(path, 'w') as f:
        f.write(content)
    return path


class TestBasicValidation:
    """Test basic validation functionality."""

    def test_valid_csv(self, temp_dir):
        csv_path = write_csv(temp_dir / "data.csv", "name,age\nAlice,30\nBob,25\n")
        schema = parse_schema("version 1.0\nname: notEmpty\nage: positiveInteger")

        result = validate(csv_path, schema)

        assert result.is_valid
        assert len(result.errors) == 0
        assert result.rows_processed == 2

    def test_invalid_csv(self, temp_dir):
        csv_path = write_csv(temp_dir / "data.csv", "name,age\nAlice,thirty\nBob,25\n")
        schema = parse_schema("version 1.0\nname: notEmpty\nage: positiveInteger")

        result = validate(csv_path, schema)

        assert not result.is_valid
        assert len(result.errors) == 1
        assert result.errors[0].row == 2
        assert result.errors[0].column == "age"

    def test_multiple_errors(self, temp_dir):
        csv_path = write_csv(temp_dir / "data.csv", "name,age\n,thirty\n,invalid\n")
        schema = parse_schema("version 1.0\nname: notEmpty\nage: positiveInteger")

        result = validate(csv_path, schema)

        assert not result.is_valid
        assert len(result.errors) == 4  # 2 empty names + 2 invalid ages

    def test_validate_with_schema_path(self, temp_dir):
        csv_path = write_csv(temp_dir / "data.csv", "name\nAlice\n")
        schema_path = write_schema(temp_dir / "schema.csvs", "version 1.0\nname: notEmpty")

        result = validate(csv_path, schema_path)

        assert result.is_valid


class TestDirectives:
    """Test directive handling in validation."""

    def test_optional_empty_value(self, temp_dir):
        csv_path = write_csv(temp_dir / "data.csv", "name,email\nAlice,\nBob,bob@test.com\n")
        schema = parse_schema("version 1.0\nname: notEmpty\nemail: notEmpty @optional")

        result = validate(csv_path, schema)

        assert result.is_valid

    def test_warning_directive(self, temp_dir):
        csv_path = write_csv(temp_dir / "data.csv", "name\ninvalid123\n")
        schema = parse_schema('version 1.0\nname: regex("[a-z]+") @warning')

        result = validate(csv_path, schema)

        assert result.is_valid  # Warnings don't make it invalid
        assert len(result.warnings) == 1
        assert len(result.errors) == 0

    def test_separator_tab(self, temp_dir):
        csv_path = write_csv(temp_dir / "data.csv", "name\tage\nAlice\t30\n")
        schema = parse_schema("version 1.0\n@separator TAB\nname: notEmpty\nage: positiveInteger")

        result = validate(csv_path, schema)

        assert result.is_valid

    def test_separator_semicolon(self, temp_dir):
        csv_path = write_csv(temp_dir / "data.csv", "name;age\nAlice;30\n")
        schema = parse_schema("version 1.0\n@separator ';'\nname: notEmpty\nage: positiveInteger")

        result = validate(csv_path, schema)

        assert result.is_valid

    def test_no_header(self, temp_dir):
        csv_path = write_csv(temp_dir / "data.csv", "Alice,30\nBob,25\n")
        schema = parse_schema("version 1.0\n@noHeader\n1: notEmpty\n2: positiveInteger")

        result = validate(csv_path, schema)

        assert result.is_valid

    def test_total_columns_mismatch(self, temp_dir):
        csv_path = write_csv(temp_dir / "data.csv", "name,age,extra\nAlice,30,foo\n")
        schema = parse_schema("version 1.0\n@totalColumns 2\nname: notEmpty\nage: positiveInteger")

        result = validate(csv_path, schema)

        assert not result.is_valid
        assert any("column" in str(e.message).lower() for e in result.errors)


class TestExpressionValidation:
    """Test specific expression validation."""

    def test_is_expression(self, temp_dir):
        csv_path = write_csv(temp_dir / "data.csv", "status\nactive\npending\n")
        schema = parse_schema('version 1.0\nstatus: is("active")')

        result = validate(csv_path, schema)

        assert not result.is_valid
        assert len(result.errors) == 1
        assert result.errors[0].row == 3

    def test_any_expression(self, temp_dir):
        csv_path = write_csv(temp_dir / "data.csv", "status\nactive\npending\nunknown\n")
        schema = parse_schema('version 1.1\nstatus: any("active", "pending", "inactive")')

        result = validate(csv_path, schema)

        assert not result.is_valid
        assert len(result.errors) == 1
        assert result.errors[0].value == "unknown"

    def test_regex_expression(self, temp_dir):
        csv_path = write_csv(temp_dir / "data.csv", "code\nABC123\n123ABC\n")
        schema = parse_schema('version 1.0\ncode: regex("[A-Z]{3}[0-9]{3}")')

        result = validate(csv_path, schema)

        assert not result.is_valid
        assert len(result.errors) == 1
        assert result.errors[0].row == 3

    def test_range_expression(self, temp_dir):
        csv_path = write_csv(temp_dir / "data.csv", "score\n50\n150\n")
        schema = parse_schema("version 1.0\nscore: range(0, 100)")

        result = validate(csv_path, schema)

        assert not result.is_valid
        assert len(result.errors) == 1
        assert result.errors[0].value == "150"

    def test_unique_expression(self, temp_dir):
        csv_path = write_csv(temp_dir / "data.csv", "id\n1\n2\n1\n")
        schema = parse_schema("version 1.0\nid: unique")

        result = validate(csv_path, schema)

        assert not result.is_valid
        assert len(result.errors) == 1
        assert result.errors[0].row == 4  # Duplicate on row 4

    def test_or_expression(self, temp_dir):
        csv_path = write_csv(temp_dir / "data.csv", "value\nyes\nno\nmaybe\n")
        schema = parse_schema('version 1.0\nvalue: is("yes") or is("no")')

        result = validate(csv_path, schema)

        assert not result.is_valid
        assert len(result.errors) == 1
        assert result.errors[0].value == "maybe"


class TestColumnReferences:
    """Test column reference functionality."""

    def test_column_reference(self, temp_dir):
        csv_path = write_csv(temp_dir / "data.csv", "a,b\nfoo,foo\nbar,baz\n")
        schema = parse_schema("version 1.0\na: notEmpty\nb: is($a)")

        result = validate(csv_path, schema)

        assert not result.is_valid
        assert len(result.errors) == 1
        assert result.errors[0].row == 3


class TestMaxErrors:
    """Test max_errors configuration."""

    def test_max_errors_limit(self, temp_dir):
        # Use actual data rows (not empty lines which get skipped)
        csv_path = write_csv(temp_dir / "data.csv", "value\nbad1\nbad2\nbad3\nbad4\n")
        schema = parse_schema('version 1.0\nvalue: is("good")')
        config = ValidatorConfig(max_errors=2)

        result = validate(csv_path, schema, config)

        assert not result.is_valid
        assert len(result.errors) == 2  # Stopped at 2


class TestEdgeCases:
    """Test edge cases."""

    def test_empty_csv_without_permit_empty(self, temp_dir):
        csv_path = write_csv(temp_dir / "data.csv", "")
        schema = parse_schema("version 1.0\nname: notEmpty")

        result = validate(csv_path, schema)

        assert not result.is_valid

    def test_empty_csv_with_permit_empty(self, temp_dir):
        # With @permitEmpty, an empty file is acceptable
        csv_path = write_csv(temp_dir / "data.csv", "name\n")  # Just header, no data
        schema = parse_schema("version 1.0\n@permitEmpty\nname: notEmpty")

        result = validate(csv_path, schema)

        assert result.is_valid  # No data rows to validate
        assert result.rows_processed == 0

    def test_csv_file_not_found(self, temp_dir):
        schema = parse_schema("version 1.0\nname: notEmpty")

        result = validate(temp_dir / "nonexistent.csv", schema)

        assert not result.is_valid
        assert len(result.errors) == 1
        assert "not found" in result.errors[0].message.lower()

    def test_unicode_content(self, temp_dir):
        csv_path = write_csv(temp_dir / "data.csv", "name\n日本語\nEmoji: 🎉\n")
        schema = parse_schema("version 1.0\nname: notEmpty")

        result = validate(csv_path, schema)

        assert result.is_valid


class TestValidationResult:
    """Test ValidationResult methods."""

    def test_str_valid(self, temp_dir):
        csv_path = write_csv(temp_dir / "data.csv", "name\nAlice\n")
        schema = parse_schema("version 1.0\nname: notEmpty")

        result = validate(csv_path, schema)

        assert "VALID" in str(result)
        assert "1 rows processed" in str(result)

    def test_str_invalid(self, temp_dir):
        csv_path = write_csv(temp_dir / "data.csv", "name\nbad_value\n")
        schema = parse_schema('version 1.0\nname: is("good")')

        result = validate(csv_path, schema)

        assert "INVALID" in str(result)


class TestIntegrityCheck:
    """Test integrityCheck functionality."""

    def test_integrity_check_all_files_referenced(self, temp_dir):
        """All files in directory are referenced via fileExists."""
        # Create directory with files
        data_dir = temp_dir / "data"
        data_dir.mkdir()
        (data_dir / "file1.txt").write_text("content1")
        (data_dir / "file2.txt").write_text("content2")

        # CSV references all files
        csv_content = f"filepath,check_dir\n"
        csv_content += f"{data_dir / 'file1.txt'},{data_dir}\n"
        csv_content += f"{data_dir / 'file2.txt'},{data_dir}\n"
        csv_path = write_csv(temp_dir / "manifest.csv", csv_content)

        schema = parse_schema('''version 1.1
filepath: fileExists
check_dir: integrityCheck("excludeFolder")
''')

        result = validate(csv_path, schema)

        assert result.is_valid, f"Expected valid, got errors: {result.errors}"

    def test_integrity_check_missing_reference(self, temp_dir):
        """Unreferenced file in directory causes error."""
        # Create directory with files
        data_dir = temp_dir / "data"
        data_dir.mkdir()
        (data_dir / "file1.txt").write_text("content1")
        (data_dir / "file2.txt").write_text("content2")
        (data_dir / "unreferenced.txt").write_text("not in CSV")

        # CSV only references some files
        csv_content = f"filepath,check_dir\n"
        csv_content += f"{data_dir / 'file1.txt'},{data_dir}\n"
        csv_content += f"{data_dir / 'file2.txt'},{data_dir}\n"
        csv_path = write_csv(temp_dir / "manifest.csv", csv_content)

        schema = parse_schema('''version 1.1
filepath: fileExists
check_dir: integrityCheck("excludeFolder")
''')

        result = validate(csv_path, schema)

        assert not result.is_valid
        assert len(result.errors) == 1
        assert "unreferenced.txt" in result.errors[0].message

    def test_integrity_check_exclude_folder(self, temp_dir):
        """excludeFolder mode ignores subdirectories."""
        data_dir = temp_dir / "data"
        data_dir.mkdir()
        (data_dir / "file1.txt").write_text("content1")
        subdir = data_dir / "subdir"
        subdir.mkdir()  # This subdirectory should be ignored

        csv_content = f"filepath,check_dir\n"
        csv_content += f"{data_dir / 'file1.txt'},{data_dir}\n"
        csv_path = write_csv(temp_dir / "manifest.csv", csv_content)

        schema = parse_schema('''version 1.1
filepath: fileExists
check_dir: integrityCheck("excludeFolder")
''')

        result = validate(csv_path, schema)

        assert result.is_valid, f"Expected valid, got: {result.errors}"

    def test_integrity_check_include_folder(self, temp_dir):
        """includeFolder mode requires subdirectories to be referenced."""
        data_dir = temp_dir / "data"
        data_dir.mkdir()
        (data_dir / "file1.txt").write_text("content1")
        subdir = data_dir / "subdir"
        subdir.mkdir()

        csv_content = f"filepath,check_dir\n"
        csv_content += f"{data_dir / 'file1.txt'},{data_dir}\n"
        csv_path = write_csv(temp_dir / "manifest.csv", csv_content)

        schema = parse_schema('''version 1.1
filepath: fileExists
check_dir: integrityCheck("includeFolder")
''')

        result = validate(csv_path, schema)

        assert not result.is_valid
        assert "subdir" in result.errors[0].message

    def test_integrity_check_with_checksum(self, temp_dir):
        """Files referenced via checksum count as referenced."""
        import hashlib

        data_dir = temp_dir / "data"
        data_dir.mkdir()
        file1 = data_dir / "file1.txt"
        file1.write_text("content1")
        hash1 = hashlib.sha256(b"content1").hexdigest()

        csv_content = f"hash,filepath,check_dir\n"
        csv_content += f"{hash1},{file1},{data_dir}\n"
        csv_path = write_csv(temp_dir / "manifest.csv", csv_content)

        schema = parse_schema(f'''version 1.1
hash: checksum(file($filepath), "sha256")
filepath: notEmpty
check_dir: integrityCheck("excludeFolder")
''')

        result = validate(csv_path, schema)

        assert result.is_valid, f"Expected valid, got: {result.errors}"

    def test_integrity_check_stream_mode(self, temp_dir):
        """integrityCheck works in stream mode too."""
        data_dir = temp_dir / "data"
        data_dir.mkdir()
        (data_dir / "file1.txt").write_text("content1")
        (data_dir / "file2.txt").write_text("content2")  # Unreferenced

        csv_content = f"filepath,check_dir\n"
        csv_content += f"{data_dir / 'file1.txt'},{data_dir}\n"
        csv_path = write_csv(temp_dir / "manifest.csv", csv_content)

        schema = parse_schema('''version 1.1
filepath: fileExists
check_dir: integrityCheck("excludeFolder")
''')

        errors = list(validate_stream(csv_path, schema))

        assert len(errors) == 1
        assert errors[0].rule == "integrityCheck"
        assert "file2.txt" in errors[0].message
