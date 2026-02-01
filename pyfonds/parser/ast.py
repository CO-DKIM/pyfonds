"""Abstract Syntax Tree node definitions for CSV Schema."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import List, Optional, Tuple, Union, TYPE_CHECKING

if TYPE_CHECKING:
    import regex
    from ..validator.context import ValidationContext


# =============================================================================
# String Providers
# =============================================================================

class StringProvider(ABC):
    """Base class for string value providers."""

    @abstractmethod
    def resolve(self, context: "ValidationContext") -> str:
        """Resolve the string value given the current validation context."""
        pass


@dataclass
class LiteralProvider(StringProvider):
    """Provides a literal string value."""
    value: str

    def resolve(self, context: "ValidationContext") -> str:
        return self.value


@dataclass
class ColumnReferenceProvider(StringProvider):
    """Provides a value from another column: $column_name"""
    column_name: str

    def resolve(self, context: "ValidationContext") -> str:
        return context.get_column_value(self.column_name)


@dataclass
class ConcatProvider(StringProvider):
    """Concatenates multiple string providers: concat($col1, "text", $col2)"""
    providers: List[StringProvider]

    def resolve(self, context: "ValidationContext") -> str:
        return ''.join(p.resolve(context) for p in self.providers)


@dataclass
class NoExtProvider(StringProvider):
    """Removes file extension: noExt($filename)"""
    provider: StringProvider

    def resolve(self, context: "ValidationContext") -> str:
        value = self.provider.resolve(context)
        # Remove extension (last . and everything after)
        dot_pos = value.rfind('.')
        if dot_pos > 0:  # Don't remove if dot is at start (hidden files)
            return value[:dot_pos]
        return value


@dataclass
class UriDecodeProvider(StringProvider):
    """Decodes percent-encoded URI: uriDecode($col)"""
    provider: StringProvider
    encoding: str = "utf-8"

    def resolve(self, context: "ValidationContext") -> str:
        from urllib.parse import unquote
        value = self.provider.resolve(context)
        return unquote(value, encoding=self.encoding)


# =============================================================================
# Expressions
# =============================================================================

class Expression(ABC):
    """Base class for all validation expressions."""

    @abstractmethod
    def evaluate(self, value: str, context: "ValidationContext") -> Tuple[bool, str]:
        """
        Evaluate the expression against a value.

        Returns:
            Tuple of (success: bool, error_message: str)
            If success is True, error_message should be empty.
        """
        pass

    @property
    def rule_name(self) -> str:
        """Human-readable name of this rule for error messages."""
        return self.__class__.__name__.replace("Expression", "").lower()


# -----------------------------------------------------------------------------
# String Matching Expressions
# -----------------------------------------------------------------------------

@dataclass
class IsExpression(Expression):
    """Exact match: is("value")"""
    expected: StringProvider

    def evaluate(self, value: str, context: "ValidationContext") -> Tuple[bool, str]:
        expected = self.expected.resolve(context)
        if value == expected:
            return True, ""
        return False, f"Expected '{expected}', got '{value}'"

    @property
    def rule_name(self) -> str:
        return "is"


@dataclass
class NotExpression(Expression):
    """Must not match: not("value")"""
    forbidden: StringProvider

    def evaluate(self, value: str, context: "ValidationContext") -> Tuple[bool, str]:
        forbidden = self.forbidden.resolve(context)
        if value != forbidden:
            return True, ""
        return False, f"Value must not be '{forbidden}'"

    @property
    def rule_name(self) -> str:
        return "not"


@dataclass
class AnyExpression(Expression):
    """Match any of the values: any("val1", "val2", ...)"""
    values: List[StringProvider]

    def evaluate(self, value: str, context: "ValidationContext") -> Tuple[bool, str]:
        allowed = [v.resolve(context) for v in self.values]
        if value in allowed:
            return True, ""
        return False, f"Value '{value}' not in allowed values: {allowed}"

    @property
    def rule_name(self) -> str:
        return "any"


@dataclass
class InExpression(Expression):
    """Contains substring: in("value")"""
    substring: StringProvider

    def evaluate(self, value: str, context: "ValidationContext") -> Tuple[bool, str]:
        substring = self.substring.resolve(context)
        if substring in value:
            return True, ""
        return False, f"Value '{value}' does not contain '{substring}'"

    @property
    def rule_name(self) -> str:
        return "in"


@dataclass
class StartsExpression(Expression):
    """Starts with: starts("value")"""
    prefix: StringProvider

    def evaluate(self, value: str, context: "ValidationContext") -> Tuple[bool, str]:
        prefix = self.prefix.resolve(context)
        if value.startswith(prefix):
            return True, ""
        return False, f"Value '{value}' does not start with '{prefix}'"

    @property
    def rule_name(self) -> str:
        return "starts"


@dataclass
class EndsExpression(Expression):
    """Ends with: ends("value")"""
    suffix: StringProvider

    def evaluate(self, value: str, context: "ValidationContext") -> Tuple[bool, str]:
        suffix = self.suffix.resolve(context)
        if value.endswith(suffix):
            return True, ""
        return False, f"Value '{value}' does not end with '{suffix}'"

    @property
    def rule_name(self) -> str:
        return "ends"


# -----------------------------------------------------------------------------
# Pattern Expressions
# -----------------------------------------------------------------------------

@dataclass
class RegexExpression(Expression):
    """Regex pattern match: regex("pattern")"""
    pattern: str
    timeout: float = 1.0  # Timeout in seconds to prevent ReDoS
    _compiled: Optional["regex.Pattern"] = field(default=None, repr=False, compare=False)

    def __post_init__(self):
        import regex
        try:
            self._compiled = regex.compile(self.pattern)
        except regex.error as e:
            raise ValueError(f"Invalid regex pattern '{self.pattern}': {e}")

    def evaluate(self, value: str, context: "ValidationContext") -> Tuple[bool, str]:
        import regex
        try:
            if self._compiled.fullmatch(value, timeout=self.timeout):
                return True, ""
            return False, f"Value '{value}' does not match pattern '{self.pattern}'"
        except TimeoutError:
            return False, f"Regex pattern '{self.pattern}' timed out (possible ReDoS)"

    @property
    def rule_name(self) -> str:
        return "regex"


@dataclass
class UpperCaseExpression(Expression):
    """All characters must be uppercase."""

    def evaluate(self, value: str, context: "ValidationContext") -> Tuple[bool, str]:
        if not value or value.upper() == value:
            return True, ""
        return False, f"Value '{value}' is not uppercase"

    @property
    def rule_name(self) -> str:
        return "upperCase"


@dataclass
class LowerCaseExpression(Expression):
    """All characters must be lowercase."""

    def evaluate(self, value: str, context: "ValidationContext") -> Tuple[bool, str]:
        if not value or value.lower() == value:
            return True, ""
        return False, f"Value '{value}' is not lowercase"

    @property
    def rule_name(self) -> str:
        return "lowerCase"


# -----------------------------------------------------------------------------
# Range and Length Expressions
# -----------------------------------------------------------------------------

@dataclass
class RangeExpression(Expression):
    """Numeric range: range(min, max) - supports * for unbounded."""
    min_val: Optional[float]  # None means unbounded (*)
    max_val: Optional[float]  # None means unbounded (*)

    def evaluate(self, value: str, context: "ValidationContext") -> Tuple[bool, str]:
        try:
            num = float(value)
        except ValueError:
            return False, f"Value '{value}' is not a valid number"

        if self.min_val is not None and num < self.min_val:
            return False, f"Value {num} is less than minimum {self.min_val}"
        if self.max_val is not None and num > self.max_val:
            return False, f"Value {num} is greater than maximum {self.max_val}"
        return True, ""

    @property
    def rule_name(self) -> str:
        return "range"


@dataclass
class LengthExpression(Expression):
    """Length validation: length(n), length(min, max), length(min, *), length(*, max)"""
    min_len: Optional[int]  # None means unbounded (*)
    max_len: Optional[int]  # None means unbounded (*), or same as min for exact

    def evaluate(self, value: str, context: "ValidationContext") -> Tuple[bool, str]:
        length = len(value)

        if self.min_len is not None and length < self.min_len:
            return False, f"Length {length} is less than minimum {self.min_len}"
        if self.max_len is not None and length > self.max_len:
            return False, f"Length {length} is greater than maximum {self.max_len}"
        return True, ""

    @property
    def rule_name(self) -> str:
        return "length"


# -----------------------------------------------------------------------------
# Content Expressions
# -----------------------------------------------------------------------------

@dataclass
class EmptyExpression(Expression):
    """Value must be empty."""

    def evaluate(self, value: str, context: "ValidationContext") -> Tuple[bool, str]:
        if value == "":
            return True, ""
        return False, f"Value '{value}' is not empty"

    @property
    def rule_name(self) -> str:
        return "empty"


@dataclass
class NotEmptyExpression(Expression):
    """Value must not be empty."""

    def evaluate(self, value: str, context: "ValidationContext") -> Tuple[bool, str]:
        if value != "":
            return True, ""
        return False, "Value is empty"

    @property
    def rule_name(self) -> str:
        return "notEmpty"


@dataclass
class UniqueExpression(Expression):
    """Value must be unique within column(s): unique or unique($col1, $col2)"""
    columns: Optional[List[str]] = None  # None means current column only

    def evaluate(self, value: str, context: "ValidationContext") -> Tuple[bool, str]:
        # Get the composite key if multiple columns specified
        if self.columns:
            key_parts = [context.get_column_value(col) for col in self.columns]
            key = tuple(key_parts)
            unique_key = f"unique:{','.join(self.columns)}"
        else:
            key = value
            unique_key = f"unique:{context.column_name}"

        # Check if we've seen this value before
        seen = context.get_unique_tracker(unique_key)
        if key in seen:
            if self.columns:
                return False, f"Duplicate composite key {key} in columns {self.columns}"
            return False, f"Duplicate value '{value}'"

        seen.add(key)
        return True, ""

    @property
    def rule_name(self) -> str:
        return "unique"


@dataclass
class IdenticalExpression(Expression):
    """All values in column must be identical."""

    def evaluate(self, value: str, context: "ValidationContext") -> Tuple[bool, str]:
        tracker_key = f"identical:{context.column_name}"
        first_value = context.get_identical_tracker(tracker_key)

        if first_value is None:
            context.set_identical_tracker(tracker_key, value)
            return True, ""

        if value == first_value:
            return True, ""

        return False, f"Value '{value}' differs from first value '{first_value}'"

    @property
    def rule_name(self) -> str:
        return "identical"


# -----------------------------------------------------------------------------
# Type Expressions
# -----------------------------------------------------------------------------

@dataclass
class UriExpression(Expression):
    """RFC 3986 URI validation."""

    def evaluate(self, value: str, context: "ValidationContext") -> Tuple[bool, str]:
        from urllib.parse import urlparse
        try:
            result = urlparse(value)
            # Must have at least a scheme
            if result.scheme:
                return True, ""
            return False, f"Value '{value}' is not a valid URI (no scheme)"
        except Exception as e:
            return False, f"Value '{value}' is not a valid URI: {e}"

    @property
    def rule_name(self) -> str:
        return "uri"


@dataclass
class Uuid4Expression(Expression):
    """Version 4 UUID validation (lowercase hex required)."""
    _pattern = None

    def evaluate(self, value: str, context: "ValidationContext") -> Tuple[bool, str]:
        import re
        if Uuid4Expression._pattern is None:
            # UUID v4: xxxxxxxx-xxxx-4xxx-[89ab]xxx-xxxxxxxxxxxx
            Uuid4Expression._pattern = re.compile(
                r'^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$'
            )

        if Uuid4Expression._pattern.match(value):
            return True, ""
        return False, f"Value '{value}' is not a valid UUID v4 (lowercase)"

    @property
    def rule_name(self) -> str:
        return "uuid4"


@dataclass
class PositiveIntegerExpression(Expression):
    """Non-negative integer validation."""

    def evaluate(self, value: str, context: "ValidationContext") -> Tuple[bool, str]:
        try:
            num = int(value)
            if num >= 0:
                return True, ""
            return False, f"Value {num} is negative"
        except ValueError:
            return False, f"Value '{value}' is not a valid integer"

    @property
    def rule_name(self) -> str:
        return "positiveInteger"


# -----------------------------------------------------------------------------
# Date/Time Expressions
# -----------------------------------------------------------------------------

@dataclass
class XDateExpression(Expression):
    """XML Schema date: yyyy-mm-dd with optional timezone and range."""
    min_date: Optional[str] = None
    max_date: Optional[str] = None
    _pattern = None

    def evaluate(self, value: str, context: "ValidationContext") -> Tuple[bool, str]:
        import re
        from datetime import date

        if XDateExpression._pattern is None:
            XDateExpression._pattern = re.compile(
                r'^(-?\d{4})-(\d{2})-(\d{2})(Z|[+-]\d{2}:\d{2})?$'
            )

        match = XDateExpression._pattern.match(value)
        if not match:
            return False, f"Value '{value}' is not a valid xDate (yyyy-mm-dd)"

        try:
            year, month, day = int(match.group(1)), int(match.group(2)), int(match.group(3))
            d = date(year, month, day)

            # Check range if specified
            if self.min_date:
                min_match = XDateExpression._pattern.match(self.min_date)
                if min_match:
                    min_d = date(int(min_match.group(1)), int(min_match.group(2)), int(min_match.group(3)))
                    if d < min_d:
                        return False, f"Date {value} is before minimum {self.min_date}"

            if self.max_date:
                max_match = XDateExpression._pattern.match(self.max_date)
                if max_match:
                    max_d = date(int(max_match.group(1)), int(max_match.group(2)), int(max_match.group(3)))
                    if d > max_d:
                        return False, f"Date {value} is after maximum {self.max_date}"

            return True, ""
        except ValueError as e:
            return False, f"Invalid date '{value}': {e}"

    @property
    def rule_name(self) -> str:
        return "xDate"


@dataclass
class XDateTimeExpression(Expression):
    """XML Schema datetime with optional timezone."""
    min_datetime: Optional[str] = None
    max_datetime: Optional[str] = None
    _pattern = None

    @staticmethod
    def _parse_datetime(value: str) -> Optional["datetime"]:
        """Parse an xDateTime string to a datetime object."""
        from datetime import datetime, timezone, timedelta
        import re

        if XDateTimeExpression._pattern is None:
            XDateTimeExpression._pattern = re.compile(
                r'^(-?\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2}):(\d{2})(\.\d+)?(Z|[+-]\d{2}:\d{2})?$'
            )

        match = XDateTimeExpression._pattern.match(value)
        if not match:
            return None

        try:
            year = int(match.group(1))
            month = int(match.group(2))
            day = int(match.group(3))
            hour = int(match.group(4))
            minute = int(match.group(5))
            second = int(match.group(6))

            # Handle fractional seconds
            microsecond = 0
            if match.group(7):
                frac = match.group(7)[1:]  # Remove leading dot
                microsecond = int(frac.ljust(6, '0')[:6])

            # Handle timezone
            tz = None
            tz_str = match.group(8)
            if tz_str:
                if tz_str == 'Z':
                    tz = timezone.utc
                else:
                    sign = 1 if tz_str[0] == '+' else -1
                    tz_hours = int(tz_str[1:3])
                    tz_minutes = int(tz_str[4:6])
                    tz = timezone(timedelta(hours=sign * tz_hours, minutes=sign * tz_minutes))

            return datetime(year, month, day, hour, minute, second, microsecond, tzinfo=tz)
        except ValueError:
            return None

    def evaluate(self, value: str, context: "ValidationContext") -> Tuple[bool, str]:
        dt = self._parse_datetime(value)
        if dt is None:
            return False, f"Value '{value}' is not a valid xDateTime"

        # Range checking
        if self.min_datetime:
            min_dt = self._parse_datetime(self.min_datetime)
            if min_dt:
                # Compare naive to naive, aware to aware
                if (dt.tzinfo is None) == (min_dt.tzinfo is None):
                    if dt < min_dt:
                        return False, f"DateTime {value} is before minimum {self.min_datetime}"
                elif dt.replace(tzinfo=None) < min_dt.replace(tzinfo=None):
                    return False, f"DateTime {value} is before minimum {self.min_datetime}"

        if self.max_datetime:
            max_dt = self._parse_datetime(self.max_datetime)
            if max_dt:
                if (dt.tzinfo is None) == (max_dt.tzinfo is None):
                    if dt > max_dt:
                        return False, f"DateTime {value} is after maximum {self.max_datetime}"
                elif dt.replace(tzinfo=None) > max_dt.replace(tzinfo=None):
                    return False, f"DateTime {value} is after maximum {self.max_datetime}"

        return True, ""

    @property
    def rule_name(self) -> str:
        return "xDateTime"


@dataclass
class XDateTimeTzExpression(Expression):
    """XML Schema datetime with mandatory timezone."""
    min_datetime: Optional[str] = None
    max_datetime: Optional[str] = None
    _pattern = None

    @staticmethod
    def _parse_datetime(value: str) -> Optional["datetime"]:
        """Parse an xDateTimeTz string to a timezone-aware datetime object."""
        from datetime import datetime, timezone, timedelta
        import re

        if XDateTimeTzExpression._pattern is None:
            XDateTimeTzExpression._pattern = re.compile(
                r'^(-?\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2}):(\d{2})(\.\d+)?(Z|[+-]\d{2}:\d{2})$'
            )

        match = XDateTimeTzExpression._pattern.match(value)
        if not match:
            return None

        try:
            year = int(match.group(1))
            month = int(match.group(2))
            day = int(match.group(3))
            hour = int(match.group(4))
            minute = int(match.group(5))
            second = int(match.group(6))

            # Handle fractional seconds
            microsecond = 0
            if match.group(7):
                frac = match.group(7)[1:]
                microsecond = int(frac.ljust(6, '0')[:6])

            # Handle timezone (required for this expression)
            tz_str = match.group(8)
            if tz_str == 'Z':
                tz = timezone.utc
            else:
                sign = 1 if tz_str[0] == '+' else -1
                tz_hours = int(tz_str[1:3])
                tz_minutes = int(tz_str[4:6])
                tz = timezone(timedelta(hours=sign * tz_hours, minutes=sign * tz_minutes))

            return datetime(year, month, day, hour, minute, second, microsecond, tzinfo=tz)
        except ValueError:
            return None

    def evaluate(self, value: str, context: "ValidationContext") -> Tuple[bool, str]:
        dt = self._parse_datetime(value)
        if dt is None:
            return False, f"Value '{value}' is not a valid xDateTimeTz (timezone required)"

        # Range checking - compare in UTC for timezone-aware datetimes
        if self.min_datetime:
            min_dt = self._parse_datetime(self.min_datetime)
            if min_dt and dt < min_dt:
                return False, f"DateTime {value} is before minimum {self.min_datetime}"

        if self.max_datetime:
            max_dt = self._parse_datetime(self.max_datetime)
            if max_dt and dt > max_dt:
                return False, f"DateTime {value} is after maximum {self.max_datetime}"

        return True, ""

    @property
    def rule_name(self) -> str:
        return "xDateTimeTz"


@dataclass
class XTimeExpression(Expression):
    """XML Schema time."""
    min_time: Optional[str] = None
    max_time: Optional[str] = None
    _pattern = None

    @staticmethod
    def _parse_time(value: str) -> Optional["time"]:
        """Parse an xTime string to a time object."""
        from datetime import time, timezone, timedelta
        import re

        if XTimeExpression._pattern is None:
            XTimeExpression._pattern = re.compile(
                r'^(\d{2}):(\d{2}):(\d{2})(\.\d+)?(Z|[+-]\d{2}:\d{2})?$'
            )

        match = XTimeExpression._pattern.match(value)
        if not match:
            return None

        try:
            hour = int(match.group(1))
            minute = int(match.group(2))
            second = int(match.group(3))

            # Handle fractional seconds
            microsecond = 0
            if match.group(4):
                frac = match.group(4)[1:]
                microsecond = int(frac.ljust(6, '0')[:6])

            # Handle timezone
            tz = None
            tz_str = match.group(5)
            if tz_str:
                if tz_str == 'Z':
                    tz = timezone.utc
                else:
                    sign = 1 if tz_str[0] == '+' else -1
                    tz_hours = int(tz_str[1:3])
                    tz_minutes = int(tz_str[4:6])
                    tz = timezone(timedelta(hours=sign * tz_hours, minutes=sign * tz_minutes))

            return time(hour, minute, second, microsecond, tzinfo=tz)
        except ValueError:
            return None

    def evaluate(self, value: str, context: "ValidationContext") -> Tuple[bool, str]:
        t = self._parse_time(value)
        if t is None:
            return False, f"Value '{value}' is not a valid xTime"

        # Range checking
        if self.min_time:
            min_t = self._parse_time(self.min_time)
            if min_t:
                # Compare naive to naive, aware to aware
                if (t.tzinfo is None) == (min_t.tzinfo is None):
                    if t < min_t:
                        return False, f"Time {value} is before minimum {self.min_time}"
                elif t.replace(tzinfo=None) < min_t.replace(tzinfo=None):
                    return False, f"Time {value} is before minimum {self.min_time}"

        if self.max_time:
            max_t = self._parse_time(self.max_time)
            if max_t:
                if (t.tzinfo is None) == (max_t.tzinfo is None):
                    if t > max_t:
                        return False, f"Time {value} is after maximum {self.max_time}"
                elif t.replace(tzinfo=None) > max_t.replace(tzinfo=None):
                    return False, f"Time {value} is after maximum {self.max_time}"

        return True, ""

    @property
    def rule_name(self) -> str:
        return "xTime"


@dataclass
class UkDateExpression(Expression):
    """UK date format: dd/mm/yyyy with optional range."""
    min_date: Optional[str] = None
    max_date: Optional[str] = None
    _pattern = None

    def evaluate(self, value: str, context: "ValidationContext") -> Tuple[bool, str]:
        import re
        from datetime import date

        if UkDateExpression._pattern is None:
            UkDateExpression._pattern = re.compile(r'^(\d{2})/(\d{2})/(\d{4})$')

        match = UkDateExpression._pattern.match(value)
        if not match:
            return False, f"Value '{value}' is not a valid UK date (dd/mm/yyyy)"

        try:
            day, month, year = int(match.group(1)), int(match.group(2)), int(match.group(3))
            d = date(year, month, day)

            # Range checking similar to XDateExpression
            if self.min_date:
                min_match = UkDateExpression._pattern.match(self.min_date)
                if min_match:
                    min_d = date(int(min_match.group(3)), int(min_match.group(2)), int(min_match.group(1)))
                    if d < min_d:
                        return False, f"Date {value} is before minimum {self.min_date}"

            if self.max_date:
                max_match = UkDateExpression._pattern.match(self.max_date)
                if max_match:
                    max_d = date(int(max_match.group(3)), int(max_match.group(2)), int(max_match.group(1)))
                    if d > max_d:
                        return False, f"Date {value} is after maximum {self.max_date}"

            return True, ""
        except ValueError as e:
            return False, f"Invalid date '{value}': {e}"

    @property
    def rule_name(self) -> str:
        return "ukDate"


@dataclass
class PartUkDateExpression(Expression):
    """Partial UK date: allows ? for illegible digits, * for unknown."""

    def evaluate(self, value: str, context: "ValidationContext") -> Tuple[bool, str]:
        import re
        # Pattern allows digits, ?, or * in date positions
        pattern = re.compile(r'^[\d\?\*]{2}/[\d\?\*]{2}/[\d\?\*]{4}$')

        if pattern.match(value):
            return True, ""
        return False, f"Value '{value}' is not a valid partial UK date"

    @property
    def rule_name(self) -> str:
        return "partUkDate"


@dataclass
class DateExpression(Expression):
    """Composite date from multiple columns: date($year, $month, $day)"""
    year_col: str
    month_col: str
    day_col: str

    def evaluate(self, value: str, context: "ValidationContext") -> Tuple[bool, str]:
        from datetime import date

        try:
            year = int(context.get_column_value(self.year_col))
            month = int(context.get_column_value(self.month_col))
            day = int(context.get_column_value(self.day_col))
            date(year, month, day)  # Validate it's a real date
            return True, ""
        except (ValueError, KeyError) as e:
            return False, f"Invalid composite date: {e}"

    @property
    def rule_name(self) -> str:
        return "date"


@dataclass
class PartDateExpression(Expression):
    """Partial composite date: partDate($year, $month, $day)"""
    year_col: str
    month_col: str
    day_col: str

    def evaluate(self, value: str, context: "ValidationContext") -> Tuple[bool, str]:
        # Partial dates allow wildcards, so just check columns exist
        try:
            context.get_column_value(self.year_col)
            context.get_column_value(self.month_col)
            context.get_column_value(self.day_col)
            return True, ""
        except KeyError as e:
            return False, f"Missing column for partial date: {e}"

    @property
    def rule_name(self) -> str:
        return "partDate"


# -----------------------------------------------------------------------------
# File Expressions
# -----------------------------------------------------------------------------

@dataclass
class FileExistsExpression(Expression):
    """Check file exists: fileExists or fileExists("root_path")

    Per spec: fileExists ("(" StringProvider ")")?
    The cell value is the file path. Optional StringProvider is the root/base path.
    """
    root_path: Optional[StringProvider] = None

    def evaluate(self, value: str, context: "ValidationContext") -> Tuple[bool, str]:
        from pathlib import Path

        file_path = value

        if self.root_path:
            root = self.root_path.resolve(context)
            full_path = Path(root) / file_path
        else:
            full_path = Path(file_path)

        # Register file reference for integrityCheck
        if context is not None:
            context.register_file_reference(str(full_path.resolve()))

        if full_path.exists():
            return True, ""
        return False, f"File does not exist: {full_path}"

    @property
    def rule_name(self) -> str:
        return "fileExists"


@dataclass
class ChecksumExpression(Expression):
    """Verify file checksum: checksum(file($path), "algorithm")

    Per spec: checksum(FileExpr, StringLiteral)
    Where FileExpr = file((basePath,)? path)
    """
    file_path: StringProvider
    algorithm: str
    file_base_path: Optional[StringProvider] = None

    def evaluate(self, value: str, context: "ValidationContext") -> Tuple[bool, str]:
        import hashlib
        from pathlib import Path

        path_str = self.file_path.resolve(context)
        if self.file_base_path:
            base = self.file_base_path.resolve(context)
            file_path = Path(base) / path_str
        else:
            file_path = Path(path_str)

        # Register file reference for integrityCheck
        if context is not None:
            context.register_file_reference(str(file_path.resolve()))

        if not file_path.exists():
            return False, f"File does not exist: {file_path}"

        try:
            algo = self.algorithm.lower().replace("-", "")
            if algo == "md5":
                h = hashlib.md5()
            elif algo == "sha1":
                h = hashlib.sha1()
            elif algo == "sha256":
                h = hashlib.sha256()
            elif algo == "sha512":
                h = hashlib.sha512()
            else:
                return False, f"Unsupported checksum algorithm: {self.algorithm}"

            with open(file_path, 'rb') as f:
                for chunk in iter(lambda: f.read(8192), b''):
                    h.update(chunk)

            actual = h.hexdigest()
            if actual.lower() == value.lower():
                return True, ""
            return False, f"Checksum mismatch: expected {value}, got {actual}"
        except Exception as e:
            return False, f"Error calculating checksum: {e}"

    @property
    def rule_name(self) -> str:
        return "checksum"


@dataclass
class FileCountExpression(Expression):
    """Verify folder file count: fileCount(file($path))

    Per spec: fileCount(FileExpr)
    Where FileExpr = file((basePath,)? path)
    """
    file_path: StringProvider
    file_base_path: Optional[StringProvider] = None

    def evaluate(self, value: str, context: "ValidationContext") -> Tuple[bool, str]:
        from pathlib import Path

        path_str = self.file_path.resolve(context)
        if self.file_base_path:
            base = self.file_base_path.resolve(context)
            dir_path = Path(base) / path_str
        else:
            dir_path = Path(path_str)

        if not dir_path.exists():
            return False, f"Directory does not exist: {dir_path}"
        if not dir_path.is_dir():
            return False, f"Path is not a directory: {dir_path}"

        try:
            expected_count = int(value)
            actual_count = len(list(dir_path.iterdir()))

            if actual_count == expected_count:
                return True, ""
            return False, f"File count mismatch: expected {expected_count}, got {actual_count}"
        except ValueError:
            return False, f"Invalid file count value: {value}"

    @property
    def rule_name(self) -> str:
        return "fileCount"


@dataclass
class IntegrityCheckExpression(Expression):
    """Verify all files in directory are referenced.

    Usage: integrityCheck("includeFolder"|"excludeFolder")

    The cell value is the directory path to check. After all rows are processed,
    verifies that every file in that directory was referenced by fileExists,
    checksum, or similar file expressions.

    - "includeFolder": subdirectories count as entries that must be referenced
    - "excludeFolder": only files (not subdirectories) must be referenced
    """
    include_folder: bool = False

    def evaluate(self, value: str, context: "ValidationContext") -> Tuple[bool, str]:
        # The actual integrity check runs as post-validation in the Validator.
        # Here we validate the directory and register for post-validation check.
        from pathlib import Path

        dir_path = Path(value)
        if not dir_path.exists():
            return False, f"Directory does not exist: {dir_path}"
        if not dir_path.is_dir():
            return False, f"Path is not a directory: {dir_path}"

        # Register for post-validation integrity check
        if context is not None:
            context.register_integrity_check(
                str(dir_path.resolve()),
                self.include_folder,
            )

        return True, ""

    def check_integrity(
        self,
        directory: str,
        referenced_files: set,
    ) -> Tuple[bool, str]:
        """
        Perform the actual integrity check after all rows are processed.

        Args:
            directory: Path to the directory to check
            referenced_files: Set of absolute file paths that were referenced

        Returns:
            Tuple of (success, error_message)
        """
        from pathlib import Path

        dir_path = Path(directory).resolve()
        if not dir_path.exists() or not dir_path.is_dir():
            return False, f"Directory not accessible: {dir_path}"

        # Get all entries in the directory
        unreferenced = []
        for entry in dir_path.iterdir():
            # Skip directories if excludeFolder mode
            if entry.is_dir() and not self.include_folder:
                continue

            # Check if this file was referenced
            abs_path = str(entry.resolve())
            if abs_path not in referenced_files:
                unreferenced.append(entry.name)

        if unreferenced:
            files_list = ", ".join(sorted(unreferenced)[:10])
            if len(unreferenced) > 10:
                files_list += f" (and {len(unreferenced) - 10} more)"
            return False, f"Unreferenced files in {dir_path}: {files_list}"

        return True, ""

    @property
    def rule_name(self) -> str:
        return "integrityCheck"


# -----------------------------------------------------------------------------
# Combinatorial Expressions
# -----------------------------------------------------------------------------

@dataclass
class OrExpression(Expression):
    """Logical OR: expr1 or expr2"""
    left: Expression
    right: Expression

    def evaluate(self, value: str, context: "ValidationContext") -> Tuple[bool, str]:
        left_ok, left_msg = self.left.evaluate(value, context)
        if left_ok:
            return True, ""

        right_ok, right_msg = self.right.evaluate(value, context)
        if right_ok:
            return True, ""

        return False, f"({left_msg}) OR ({right_msg})"

    @property
    def rule_name(self) -> str:
        return "or"


@dataclass
class AndExpression(Expression):
    """Logical AND: expr1 and expr2 (implicit when sequential)"""
    left: Expression
    right: Expression

    def evaluate(self, value: str, context: "ValidationContext") -> Tuple[bool, str]:
        left_ok, left_msg = self.left.evaluate(value, context)
        if not left_ok:
            return False, left_msg

        right_ok, right_msg = self.right.evaluate(value, context)
        if not right_ok:
            return False, right_msg

        return True, ""

    @property
    def rule_name(self) -> str:
        return "and"


# -----------------------------------------------------------------------------
# Conditional Expressions
# -----------------------------------------------------------------------------

@dataclass
class IfExpression(Expression):
    """Conditional: if(condition, true_expr, false_expr)"""
    condition: Expression
    true_expr: Expression
    false_expr: Optional[Expression] = None

    def evaluate(self, value: str, context: "ValidationContext") -> Tuple[bool, str]:
        cond_ok, _ = self.condition.evaluate(value, context)

        if cond_ok:
            return self.true_expr.evaluate(value, context)
        elif self.false_expr:
            return self.false_expr.evaluate(value, context)
        else:
            return True, ""  # No false branch means pass if condition is false

    @property
    def rule_name(self) -> str:
        return "if"


@dataclass
class SwitchCase:
    """A case in a switch expression."""
    condition: Expression
    result: Expression


@dataclass
class SwitchExpression(Expression):
    """Switch: switch((cond1, result1), (cond2, result2), default)"""
    cases: List[SwitchCase]
    default: Optional[Expression] = None

    def evaluate(self, value: str, context: "ValidationContext") -> Tuple[bool, str]:
        for case in self.cases:
            cond_ok, _ = case.condition.evaluate(value, context)
            if cond_ok:
                return case.result.evaluate(value, context)

        if self.default:
            return self.default.evaluate(value, context)

        return True, ""  # No matching case and no default means pass

    @property
    def rule_name(self) -> str:
        return "switch"


# -----------------------------------------------------------------------------
# Context Expression
# -----------------------------------------------------------------------------

@dataclass
class ExplicitContextExpression(Expression):
    """Reference another column's value: $column/expression"""
    column_name: str
    expression: Expression

    def evaluate(self, value: str, context: "ValidationContext") -> Tuple[bool, str]:
        other_value = context.get_column_value(self.column_name)
        return self.expression.evaluate(other_value, context)

    @property
    def rule_name(self) -> str:
        return f"${self.column_name}/"
