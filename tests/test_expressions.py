"""Tests for expression evaluation."""

import pytest
from pyfonds.parser.ast import (
    IsExpression, NotExpression, AnyExpression, InExpression,
    StartsExpression, EndsExpression, RegexExpression,
    EmptyExpression, NotEmptyExpression, UniqueExpression, IdenticalExpression,
    RangeExpression, LengthExpression, OrExpression, AndExpression,
    UpperCaseExpression, LowerCaseExpression,
    UriExpression, Uuid4Expression, PositiveIntegerExpression,
    XDateExpression, XDateTimeExpression, XDateTimeTzExpression, XTimeExpression,
    UkDateExpression,
    LiteralProvider, ColumnReferenceProvider,
)
from pyfonds.validator.context import ValidationContext, SharedValidationState


def make_context(value: str = "", row_data: dict = None, column_name: str = "test") -> ValidationContext:
    """Create a validation context for testing."""
    state = SharedValidationState()
    return state.create_context(
        row_number=1,
        column_index=0,
        column_name=column_name,
        cell_value=value,
        row_data=row_data or {},
    )


class TestStringExpressions:
    """Test string matching expressions."""

    def test_is_exact_match(self):
        expr = IsExpression(LiteralProvider("hello"))
        ok, msg = expr.evaluate("hello", make_context())
        assert ok is True

    def test_is_no_match(self):
        expr = IsExpression(LiteralProvider("hello"))
        ok, msg = expr.evaluate("world", make_context())
        assert ok is False

    def test_is_with_column_reference(self):
        expr = IsExpression(ColumnReferenceProvider("other"))
        context = make_context(row_data={"other": "hello"})
        ok, msg = expr.evaluate("hello", context)
        assert ok is True

    def test_not_expression(self):
        expr = NotExpression(LiteralProvider("forbidden"))
        ok, _ = expr.evaluate("allowed", make_context())
        assert ok is True
        ok, _ = expr.evaluate("forbidden", make_context())
        assert ok is False

    def test_in_expression(self):
        expr = InExpression(LiteralProvider("sub"))
        ok, _ = expr.evaluate("substring", make_context())
        assert ok is True
        ok, _ = expr.evaluate("other", make_context())
        assert ok is False

    def test_starts_expression(self):
        expr = StartsExpression(LiteralProvider("pre"))
        ok, _ = expr.evaluate("prefix", make_context())
        assert ok is True
        ok, _ = expr.evaluate("suffix", make_context())
        assert ok is False

    def test_ends_expression(self):
        expr = EndsExpression(LiteralProvider("fix"))
        ok, _ = expr.evaluate("suffix", make_context())
        assert ok is True
        ok, _ = expr.evaluate("other", make_context())
        assert ok is False

    def test_any_expression(self):
        expr = AnyExpression([
            LiteralProvider("a"),
            LiteralProvider("b"),
            LiteralProvider("c"),
        ])
        ok, _ = expr.evaluate("b", make_context())
        assert ok is True
        ok, _ = expr.evaluate("d", make_context())
        assert ok is False


class TestPatternExpressions:
    """Test pattern matching expressions."""

    def test_regex_match(self):
        expr = RegexExpression(r"[a-z]+")
        ok, _ = expr.evaluate("hello", make_context())
        assert ok is True

    def test_regex_no_match(self):
        expr = RegexExpression(r"[a-z]+")
        ok, _ = expr.evaluate("123", make_context())
        assert ok is False

    def test_regex_full_match_required(self):
        expr = RegexExpression(r"[a-z]+")
        ok, _ = expr.evaluate("abc123", make_context())
        assert ok is False  # fullmatch required

    def test_invalid_regex(self):
        with pytest.raises(ValueError):
            RegexExpression(r"[invalid")

    def test_uppercase(self):
        expr = UpperCaseExpression()
        ok, _ = expr.evaluate("HELLO", make_context())
        assert ok is True
        ok, _ = expr.evaluate("Hello", make_context())
        assert ok is False

    def test_lowercase(self):
        expr = LowerCaseExpression()
        ok, _ = expr.evaluate("hello", make_context())
        assert ok is True
        ok, _ = expr.evaluate("Hello", make_context())
        assert ok is False


class TestRangeExpressions:
    """Test range and length expressions."""

    def test_range_in_bounds(self):
        expr = RangeExpression(0, 100)
        ok, _ = expr.evaluate("50", make_context())
        assert ok is True

    def test_range_at_bounds(self):
        expr = RangeExpression(0, 100)
        ok, _ = expr.evaluate("0", make_context())
        assert ok is True
        ok, _ = expr.evaluate("100", make_context())
        assert ok is True

    def test_range_out_of_bounds(self):
        expr = RangeExpression(0, 100)
        ok, _ = expr.evaluate("101", make_context())
        assert ok is False
        ok, _ = expr.evaluate("-1", make_context())
        assert ok is False

    def test_range_unbounded_min(self):
        expr = RangeExpression(None, 100)
        ok, _ = expr.evaluate("-999", make_context())
        assert ok is True

    def test_range_unbounded_max(self):
        expr = RangeExpression(0, None)
        ok, _ = expr.evaluate("999999", make_context())
        assert ok is True

    def test_range_invalid_number(self):
        expr = RangeExpression(0, 100)
        ok, msg = expr.evaluate("not a number", make_context())
        assert ok is False
        assert "not a valid number" in msg

    def test_length_exact(self):
        expr = LengthExpression(5, 5)
        ok, _ = expr.evaluate("hello", make_context())
        assert ok is True
        ok, _ = expr.evaluate("hi", make_context())
        assert ok is False

    def test_length_range(self):
        expr = LengthExpression(3, 10)
        ok, _ = expr.evaluate("hello", make_context())
        assert ok is True
        ok, _ = expr.evaluate("hi", make_context())
        assert ok is False

    def test_length_unbounded_max(self):
        expr = LengthExpression(3, None)
        ok, _ = expr.evaluate("a" * 1000, make_context())
        assert ok is True


class TestContentExpressions:
    """Test content validation expressions."""

    def test_empty(self):
        expr = EmptyExpression()
        ok, _ = expr.evaluate("", make_context())
        assert ok is True
        ok, _ = expr.evaluate("x", make_context())
        assert ok is False

    def test_not_empty(self):
        expr = NotEmptyExpression()
        ok, _ = expr.evaluate("x", make_context())
        assert ok is True
        ok, _ = expr.evaluate("", make_context())
        assert ok is False

    def test_unique(self):
        state = SharedValidationState()

        # First occurrence
        ctx1 = state.create_context(1, 0, "id", "A", {"id": "A"})
        expr = UniqueExpression()
        ok, _ = expr.evaluate("A", ctx1)
        assert ok is True

        # Second occurrence of same value
        ctx2 = state.create_context(2, 0, "id", "A", {"id": "A"})
        ok, _ = expr.evaluate("A", ctx2)
        assert ok is False

        # Different value
        ctx3 = state.create_context(3, 0, "id", "B", {"id": "B"})
        ok, _ = expr.evaluate("B", ctx3)
        assert ok is True

    def test_identical(self):
        state = SharedValidationState()
        expr = IdenticalExpression()

        # First value sets the expected value
        ctx1 = state.create_context(1, 0, "status", "active", {"status": "active"})
        ok, _ = expr.evaluate("active", ctx1)
        assert ok is True

        # Same value passes
        ctx2 = state.create_context(2, 0, "status", "active", {"status": "active"})
        ok, _ = expr.evaluate("active", ctx2)
        assert ok is True

        # Different value fails
        ctx3 = state.create_context(3, 0, "status", "inactive", {"status": "inactive"})
        ok, _ = expr.evaluate("inactive", ctx3)
        assert ok is False


class TestTypeExpressions:
    """Test type validation expressions."""

    def test_uri_valid(self):
        expr = UriExpression()
        ok, _ = expr.evaluate("https://example.com", make_context())
        assert ok is True
        ok, _ = expr.evaluate("file:///path/to/file", make_context())
        assert ok is True

    def test_uri_invalid(self):
        expr = UriExpression()
        ok, _ = expr.evaluate("not a uri", make_context())
        assert ok is False

    def test_uuid4_valid(self):
        expr = Uuid4Expression()
        ok, _ = expr.evaluate("550e8400-e29b-41d4-a716-446655440000", make_context())
        assert ok is True

    def test_uuid4_invalid(self):
        expr = Uuid4Expression()
        # Wrong version (not 4)
        ok, _ = expr.evaluate("550e8400-e29b-31d4-a716-446655440000", make_context())
        assert ok is False
        # Uppercase (spec requires lowercase)
        ok, _ = expr.evaluate("550E8400-E29B-41D4-A716-446655440000", make_context())
        assert ok is False

    def test_positive_integer_valid(self):
        expr = PositiveIntegerExpression()
        ok, _ = expr.evaluate("0", make_context())
        assert ok is True
        ok, _ = expr.evaluate("42", make_context())
        assert ok is True

    def test_positive_integer_invalid(self):
        expr = PositiveIntegerExpression()
        ok, _ = expr.evaluate("-1", make_context())
        assert ok is False
        ok, _ = expr.evaluate("3.14", make_context())
        assert ok is False


class TestDateExpressions:
    """Test date/time expressions."""

    def test_xdate_valid(self):
        expr = XDateExpression()
        ok, _ = expr.evaluate("2024-01-15", make_context())
        assert ok is True
        ok, _ = expr.evaluate("2024-01-15Z", make_context())
        assert ok is True
        ok, _ = expr.evaluate("2024-01-15+05:30", make_context())
        assert ok is True

    def test_xdate_invalid(self):
        expr = XDateExpression()
        ok, _ = expr.evaluate("15/01/2024", make_context())
        assert ok is False
        ok, _ = expr.evaluate("2024-13-01", make_context())
        assert ok is False  # Invalid month

    def test_xdate_range(self):
        expr = XDateExpression("2024-01-01", "2024-12-31")
        ok, _ = expr.evaluate("2024-06-15", make_context())
        assert ok is True
        ok, _ = expr.evaluate("2023-12-31", make_context())
        assert ok is False

    def test_ukdate_valid(self):
        expr = UkDateExpression()
        ok, _ = expr.evaluate("15/01/2024", make_context())
        assert ok is True

    def test_ukdate_invalid(self):
        expr = UkDateExpression()
        ok, _ = expr.evaluate("2024-01-15", make_context())
        assert ok is False

    def test_xdatetime_valid(self):
        expr = XDateTimeExpression()
        ok, _ = expr.evaluate("2024-01-15T10:30:00", make_context())
        assert ok is True
        ok, _ = expr.evaluate("2024-01-15T10:30:00Z", make_context())
        assert ok is True
        ok, _ = expr.evaluate("2024-01-15T10:30:00+05:30", make_context())
        assert ok is True
        ok, _ = expr.evaluate("2024-01-15T10:30:00.123", make_context())
        assert ok is True

    def test_xdatetime_invalid(self):
        expr = XDateTimeExpression()
        ok, _ = expr.evaluate("2024-01-15", make_context())
        assert ok is False
        ok, _ = expr.evaluate("10:30:00", make_context())
        assert ok is False

    def test_xdatetime_range(self):
        expr = XDateTimeExpression("2024-01-01T00:00:00", "2024-12-31T23:59:59")
        ok, _ = expr.evaluate("2024-06-15T12:00:00", make_context())
        assert ok is True
        ok, _ = expr.evaluate("2023-12-31T23:59:59", make_context())
        assert ok is False
        ok, _ = expr.evaluate("2025-01-01T00:00:00", make_context())
        assert ok is False

    def test_xdatetime_range_with_timezone(self):
        expr = XDateTimeExpression("2024-01-01T00:00:00Z", "2024-12-31T23:59:59Z")
        ok, _ = expr.evaluate("2024-06-15T12:00:00Z", make_context())
        assert ok is True
        ok, _ = expr.evaluate("2023-12-31T23:59:59Z", make_context())
        assert ok is False

    def test_xdatetimetz_valid(self):
        expr = XDateTimeTzExpression()
        ok, _ = expr.evaluate("2024-01-15T10:30:00Z", make_context())
        assert ok is True
        ok, _ = expr.evaluate("2024-01-15T10:30:00+05:30", make_context())
        assert ok is True
        ok, _ = expr.evaluate("2024-01-15T10:30:00-08:00", make_context())
        assert ok is True

    def test_xdatetimetz_invalid_no_timezone(self):
        expr = XDateTimeTzExpression()
        ok, _ = expr.evaluate("2024-01-15T10:30:00", make_context())
        assert ok is False

    def test_xdatetimetz_range(self):
        expr = XDateTimeTzExpression("2024-01-01T00:00:00Z", "2024-12-31T23:59:59Z")
        ok, _ = expr.evaluate("2024-06-15T12:00:00Z", make_context())
        assert ok is True
        ok, _ = expr.evaluate("2023-12-31T23:59:59Z", make_context())
        assert ok is False

    def test_xtime_valid(self):
        expr = XTimeExpression()
        ok, _ = expr.evaluate("10:30:00", make_context())
        assert ok is True
        ok, _ = expr.evaluate("10:30:00Z", make_context())
        assert ok is True
        ok, _ = expr.evaluate("10:30:00.123456", make_context())
        assert ok is True

    def test_xtime_invalid(self):
        expr = XTimeExpression()
        ok, _ = expr.evaluate("10:30", make_context())
        assert ok is False
        ok, _ = expr.evaluate("25:00:00", make_context())
        assert ok is False

    def test_xtime_range(self):
        expr = XTimeExpression("09:00:00", "17:00:00")
        ok, _ = expr.evaluate("12:00:00", make_context())
        assert ok is True
        ok, _ = expr.evaluate("08:59:59", make_context())
        assert ok is False
        ok, _ = expr.evaluate("17:00:01", make_context())
        assert ok is False


class TestCombinatorialExpressions:
    """Test combinatorial expressions."""

    def test_or_first_true(self):
        expr = OrExpression(
            IsExpression(LiteralProvider("a")),
            IsExpression(LiteralProvider("b")),
        )
        ok, _ = expr.evaluate("a", make_context())
        assert ok is True

    def test_or_second_true(self):
        expr = OrExpression(
            IsExpression(LiteralProvider("a")),
            IsExpression(LiteralProvider("b")),
        )
        ok, _ = expr.evaluate("b", make_context())
        assert ok is True

    def test_or_none_true(self):
        expr = OrExpression(
            IsExpression(LiteralProvider("a")),
            IsExpression(LiteralProvider("b")),
        )
        ok, _ = expr.evaluate("c", make_context())
        assert ok is False

    def test_and_both_true(self):
        expr = AndExpression(
            NotEmptyExpression(),
            LengthExpression(1, 10),
        )
        ok, _ = expr.evaluate("hello", make_context())
        assert ok is True

    def test_and_first_false(self):
        expr = AndExpression(
            EmptyExpression(),
            LengthExpression(0, 10),
        )
        ok, _ = expr.evaluate("hello", make_context())
        assert ok is False

    def test_and_second_false(self):
        expr = AndExpression(
            NotEmptyExpression(),
            LengthExpression(100, 200),
        )
        ok, _ = expr.evaluate("hello", make_context())
        assert ok is False
