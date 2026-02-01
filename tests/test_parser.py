"""Tests for the schema parser."""

import pytest
from pyfonds.parser.parser import parse_schema
from pyfonds.parser.ast import (
    IsExpression, NotExpression, AnyExpression, InExpression,
    StartsExpression, EndsExpression, RegexExpression,
    EmptyExpression, NotEmptyExpression, UniqueExpression,
    RangeExpression, LengthExpression, OrExpression, AndExpression,
    IfExpression, SwitchExpression,
    XDateExpression, UkDateExpression, Uuid4Expression,
    LiteralProvider, ColumnReferenceProvider,
)
from pyfonds.reporting.errors import SchemaError


class TestVersionParsing:
    """Test version declaration parsing."""

    def test_version_1_0(self):
        schema = parse_schema("version 1.0\ncol: notEmpty")
        assert schema.version == "1.0"

    def test_version_1_1(self):
        schema = parse_schema("version 1.1\ncol: notEmpty")
        assert schema.version == "1.1"

    def test_version_1_2(self):
        schema = parse_schema("version 1.2\ncol: notEmpty")
        assert schema.version == "1.2"

    def test_unsupported_version(self):
        with pytest.raises(SchemaError) as exc_info:
            parse_schema("version 2.0\ncol: notEmpty")
        assert "Unsupported version" in str(exc_info.value)

    def test_missing_version(self):
        with pytest.raises(SchemaError) as exc_info:
            parse_schema("col: notEmpty")
        assert "version" in str(exc_info.value).lower()


class TestGlobalDirectives:
    """Test global directive parsing."""

    def test_separator_tab(self):
        schema = parse_schema("version 1.0\n@separator TAB\ncol: notEmpty")
        assert schema.global_directives.separator == "\t"

    def test_separator_char(self):
        schema = parse_schema("version 1.0\n@separator ';'\ncol: notEmpty")
        assert schema.global_directives.separator == ";"

    def test_quoted(self):
        schema = parse_schema("version 1.0\n@quoted\ncol: notEmpty")
        assert schema.global_directives.quoted is True

    def test_total_columns(self):
        schema = parse_schema("version 1.0\n@totalColumns 3\na: notEmpty\nb: notEmpty\nc: notEmpty")
        assert schema.global_directives.total_columns == 3

    def test_permit_empty(self):
        schema = parse_schema("version 1.0\n@permitEmpty\ncol: notEmpty")
        assert schema.global_directives.permit_empty is True

    def test_no_header(self):
        schema = parse_schema("version 1.0\n@noHeader\n1: notEmpty")
        assert schema.global_directives.no_header is True

    def test_ignore_column_name_case(self):
        schema = parse_schema("version 1.0\n@ignoreColumnNameCase\ncol: notEmpty")
        assert schema.global_directives.ignore_column_name_case is True

    def test_mutually_exclusive_directives(self):
        with pytest.raises(SchemaError) as exc_info:
            parse_schema("version 1.0\n@noHeader\n@ignoreColumnNameCase\n1: notEmpty")
        assert "mutually exclusive" in str(exc_info.value).lower()


class TestColumnDefinitions:
    """Test column definition parsing."""

    def test_simple_column(self):
        schema = parse_schema("version 1.0\nname: notEmpty")
        assert len(schema.columns) == 1
        assert schema.columns[0].name == "name"

    def test_multiple_columns(self):
        schema = parse_schema("version 1.0\nname: notEmpty\nage: positiveInteger")
        assert len(schema.columns) == 2
        assert schema.columns[0].name == "name"
        assert schema.columns[1].name == "age"

    def test_quoted_column_name(self):
        schema = parse_schema('version 1.0\n"Column Name": notEmpty')
        assert schema.columns[0].name == "Column Name"

    def test_numeric_column_index(self):
        schema = parse_schema("version 1.0\n@noHeader\n1: notEmpty")
        assert schema.columns[0].name == "1"

    def test_column_optional_directive(self):
        schema = parse_schema("version 1.0\nname: notEmpty @optional")
        assert schema.columns[0].directives.optional is True

    def test_column_warning_directive(self):
        schema = parse_schema("version 1.0\nname: notEmpty @warning")
        assert schema.columns[0].directives.warning is True

    def test_column_ignore_case_directive(self):
        schema = parse_schema("version 1.0\nname: is(\"test\") @ignoreCase")
        assert schema.columns[0].directives.ignore_case is True

    def test_column_match_is_false_directive(self):
        schema = parse_schema("version 1.0\nname: is(\"forbidden\") @matchIsFalse")
        assert schema.columns[0].directives.match_is_false is True


class TestExpressionParsing:
    """Test validation expression parsing."""

    def test_is_expression(self):
        schema = parse_schema('version 1.0\ncol: is("value")')
        expr = schema.columns[0].rules[0]
        assert isinstance(expr, IsExpression)
        assert isinstance(expr.expected, LiteralProvider)
        assert expr.expected.value == "value"

    def test_not_expression(self):
        schema = parse_schema('version 1.0\ncol: not("forbidden")')
        expr = schema.columns[0].rules[0]
        assert isinstance(expr, NotExpression)

    def test_in_expression(self):
        schema = parse_schema('version 1.0\ncol: in("substring")')
        expr = schema.columns[0].rules[0]
        assert isinstance(expr, InExpression)

    def test_starts_expression(self):
        schema = parse_schema('version 1.0\ncol: starts("prefix")')
        expr = schema.columns[0].rules[0]
        assert isinstance(expr, StartsExpression)

    def test_ends_expression(self):
        schema = parse_schema('version 1.0\ncol: ends("suffix")')
        expr = schema.columns[0].rules[0]
        assert isinstance(expr, EndsExpression)

    def test_regex_expression(self):
        schema = parse_schema('version 1.0\ncol: regex("[a-z]+")')
        expr = schema.columns[0].rules[0]
        assert isinstance(expr, RegexExpression)
        assert expr.pattern == "[a-z]+"

    def test_empty_expression(self):
        schema = parse_schema("version 1.0\ncol: empty")
        expr = schema.columns[0].rules[0]
        assert isinstance(expr, EmptyExpression)

    def test_not_empty_expression(self):
        schema = parse_schema("version 1.0\ncol: notEmpty")
        expr = schema.columns[0].rules[0]
        assert isinstance(expr, NotEmptyExpression)

    def test_unique_expression(self):
        schema = parse_schema("version 1.0\ncol: unique")
        expr = schema.columns[0].rules[0]
        assert isinstance(expr, UniqueExpression)
        assert expr.columns is None

    def test_unique_composite_expression(self):
        schema = parse_schema("version 1.0\ncol: unique($a, $b)")
        expr = schema.columns[0].rules[0]
        assert isinstance(expr, UniqueExpression)
        assert expr.columns == ["a", "b"]

    def test_range_expression(self):
        schema = parse_schema("version 1.0\ncol: range(0, 100)")
        expr = schema.columns[0].rules[0]
        assert isinstance(expr, RangeExpression)
        assert expr.min_val == 0
        assert expr.max_val == 100

    def test_range_with_wildcards(self):
        schema = parse_schema("version 1.0\ncol: range(*, 100)")
        expr = schema.columns[0].rules[0]
        assert expr.min_val is None
        assert expr.max_val == 100

    def test_length_exact(self):
        schema = parse_schema("version 1.0\ncol: length(10)")
        expr = schema.columns[0].rules[0]
        assert isinstance(expr, LengthExpression)
        assert expr.min_len == 10
        assert expr.max_len == 10

    def test_length_range(self):
        schema = parse_schema("version 1.0\ncol: length(5, 20)")
        expr = schema.columns[0].rules[0]
        assert expr.min_len == 5
        assert expr.max_len == 20


class TestDateExpressions:
    """Test date/time expression parsing."""

    def test_xdate(self):
        schema = parse_schema("version 1.0\ncol: xDate")
        expr = schema.columns[0].rules[0]
        assert isinstance(expr, XDateExpression)

    def test_xdate_with_range(self):
        schema = parse_schema('version 1.0\ncol: xDate("2020-01-01", "2025-12-31")')
        expr = schema.columns[0].rules[0]
        assert expr.min_date == "2020-01-01"
        assert expr.max_date == "2025-12-31"

    def test_ukdate(self):
        schema = parse_schema("version 1.0\ncol: ukDate")
        expr = schema.columns[0].rules[0]
        assert isinstance(expr, UkDateExpression)

    def test_uuid4(self):
        schema = parse_schema("version 1.0\ncol: uuid4")
        expr = schema.columns[0].rules[0]
        assert isinstance(expr, Uuid4Expression)


class TestCombinatorialExpressions:
    """Test combinatorial expression parsing."""

    def test_or_expression(self):
        schema = parse_schema('version 1.0\ncol: is("a") or is("b")')
        expr = schema.columns[0].rules[0]
        assert isinstance(expr, OrExpression)
        assert isinstance(expr.left, IsExpression)
        assert isinstance(expr.right, IsExpression)

    def test_and_expression(self):
        schema = parse_schema("version 1.0\ncol: notEmpty and length(5, 10)")
        expr = schema.columns[0].rules[0]
        assert isinstance(expr, AndExpression)

    def test_implicit_and(self):
        schema = parse_schema("version 1.0\ncol: notEmpty length(5, 10)")
        # Multiple rules are stored separately, not as AndExpression
        assert len(schema.columns[0].rules) == 2


class TestConditionalExpressions:
    """Test conditional expression parsing."""

    def test_if_expression(self):
        schema = parse_schema('version 1.0\ncol: if(is("yes"), notEmpty, empty)')
        expr = schema.columns[0].rules[0]
        assert isinstance(expr, IfExpression)

    def test_if_without_else(self):
        schema = parse_schema('version 1.0\ncol: if(is("yes"), notEmpty)')
        expr = schema.columns[0].rules[0]
        assert isinstance(expr, IfExpression)
        assert expr.false_expr is None


class TestVersion11Features:
    """Test version 1.1 specific features."""

    def test_any_expression(self):
        schema = parse_schema('version 1.1\ncol: any("a", "b", "c")')
        expr = schema.columns[0].rules[0]
        assert isinstance(expr, AnyExpression)
        assert len(expr.values) == 3

    def test_any_not_in_1_0(self):
        with pytest.raises(SchemaError) as exc_info:
            parse_schema('version 1.0\ncol: any("a", "b")')
        assert "not available" in str(exc_info.value).lower()

    def test_switch_expression(self):
        schema = parse_schema('version 1.1\ncol: switch((is("a"), notEmpty), (is("b"), empty), empty)')
        expr = schema.columns[0].rules[0]
        assert isinstance(expr, SwitchExpression)
        assert len(expr.cases) == 2

    def test_switch_not_in_1_0(self):
        with pytest.raises(SchemaError) as exc_info:
            parse_schema('version 1.0\ncol: switch((is("a"), notEmpty))')
        assert "not available" in str(exc_info.value).lower()


class TestColumnReferences:
    """Test column reference parsing."""

    def test_column_reference_in_is(self):
        schema = parse_schema("version 1.0\ncol: is($other)")
        expr = schema.columns[0].rules[0]
        assert isinstance(expr, IsExpression)
        assert isinstance(expr.expected, ColumnReferenceProvider)
        assert expr.expected.column_name == "other"


class TestComments:
    """Test comment handling in parser."""

    def test_single_line_comment(self):
        schema = parse_schema("version 1.0\n// this is a comment\ncol: notEmpty")
        assert len(schema.columns) == 1

    def test_multi_line_comment(self):
        schema = parse_schema("version 1.0\n/* this is\na comment */\ncol: notEmpty")
        assert len(schema.columns) == 1
