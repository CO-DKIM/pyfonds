"""Parser for CSV Schema files."""

from typing import List, Optional, Set, Tuple

from .lexer import Lexer, Token, TokenType, LexerError
from .ast import (
    Expression, StringProvider, LiteralProvider, ColumnReferenceProvider,
    ConcatProvider, NoExtProvider, UriDecodeProvider,
    IsExpression, NotExpression, AnyExpression, InExpression, StartsExpression, EndsExpression,
    RegexExpression, UpperCaseExpression, LowerCaseExpression,
    RangeExpression, LengthExpression,
    EmptyExpression, NotEmptyExpression, UniqueExpression, IdenticalExpression,
    UriExpression, Uuid4Expression, PositiveIntegerExpression,
    XDateExpression, XDateTimeExpression, XDateTimeTzExpression, XTimeExpression,
    UkDateExpression, PartUkDateExpression, DateExpression, PartDateExpression,
    FileExistsExpression, ChecksumExpression, FileCountExpression, IntegrityCheckExpression,
    OrExpression, AndExpression, IfExpression, SwitchExpression, SwitchCase,
    ExplicitContextExpression,
)
from ..schema.schema import Schema, GlobalDirectives, ColumnDirectives, ColumnDefinition
from ..reporting.errors import SchemaError


# Features introduced in each version
VERSION_1_1_FEATURES = {
    TokenType.ANY, TokenType.SWITCH, TokenType.CONCAT, TokenType.NO_EXT,
    TokenType.UPPER_CASE, TokenType.LOWER_CASE, TokenType.IDENTICAL,
    TokenType.X_DATE_TIME_TZ, TokenType.INTEGRITY_CHECK,
}

VERSION_1_2_FEATURES = {
    TokenType.URI_DECODE,
}


class Parser:
    """Parser for CSV Schema language."""

    def __init__(self, source: str):
        self.lexer = Lexer(source)
        self.tokens = self.lexer.tokenize()
        self.pos = 0
        self.version: Optional[str] = None

    @property
    def current(self) -> Token:
        """Get the current token."""
        if self.pos < len(self.tokens):
            return self.tokens[self.pos]
        return self.tokens[-1]  # EOF

    def peek(self, offset: int = 1) -> Token:
        """Peek at a token ahead without consuming."""
        pos = self.pos + offset
        if pos < len(self.tokens):
            return self.tokens[pos]
        return self.tokens[-1]  # EOF

    def advance(self) -> Token:
        """Consume and return the current token."""
        token = self.current
        if self.pos < len(self.tokens) - 1:
            self.pos += 1
        return token

    def skip_newlines(self) -> None:
        """Skip any newline tokens."""
        while self.current.type == TokenType.NEWLINE:
            self.advance()

    def expect(self, token_type: TokenType, message: Optional[str] = None) -> Token:
        """Expect the current token to be of a specific type."""
        if self.current.type != token_type:
            msg = message or f"Expected {token_type.name}, got {self.current.type.name}"
            raise SchemaError(msg, self.current.line, self.current.column)
        return self.advance()

    def check_version_feature(self, token: Token, features: Set[TokenType], min_version: str) -> None:
        """Check if a feature is available in the current schema version."""
        if token.type in features:
            if self.version == "1.0" or (min_version == "1.2" and self.version == "1.1"):
                raise SchemaError(
                    f"'{token.value}' is not available in version {self.version} "
                    f"(requires {min_version}+)",
                    token.line, token.column
                )

    def parse(self) -> Schema:
        """Parse the entire schema."""
        self.skip_newlines()

        # Parse version declaration
        version = self.parse_version()
        self.version = version
        self.skip_newlines()

        # Parse global directives
        global_directives = self.parse_global_directives()
        self.skip_newlines()

        # Parse column definitions
        columns = self.parse_columns()

        schema = Schema(
            version=version,
            global_directives=global_directives,
            columns=columns,
        )

        # Validate schema structure
        errors = schema.validate_structure()
        if errors:
            raise SchemaError("; ".join(errors), 0, 0)

        return schema

    def parse_version(self) -> str:
        """Parse version declaration: version 1.0|1.1|1.2"""
        self.expect(TokenType.VERSION, "Schema must start with 'version' declaration")

        version_token = self.current
        if version_token.type != TokenType.NUMBER:
            raise SchemaError(
                f"Expected version number, got {version_token.type.name}",
                version_token.line, version_token.column
            )

        version = version_token.value
        if version not in ("1.0", "1.1", "1.2"):
            raise SchemaError(
                f"Unsupported version: {version}. Supported versions: 1.0, 1.1, 1.2",
                version_token.line, version_token.column
            )

        self.advance()
        return version

    def parse_global_directives(self) -> GlobalDirectives:
        """Parse global directives."""
        directives = GlobalDirectives()

        while self.current.type in (
            TokenType.AT_SEPARATOR, TokenType.AT_QUOTED, TokenType.AT_TOTAL_COLUMNS,
            TokenType.AT_PERMIT_EMPTY, TokenType.AT_NO_HEADER, TokenType.AT_IGNORE_COLUMN_NAME_CASE,
        ):
            token = self.advance()

            if token.type == TokenType.AT_SEPARATOR:
                # @separator can be TAB, character literal, or special values
                if self.current.type == TokenType.TAB:
                    directives.separator = '\t'
                    self.advance()
                elif self.current.type == TokenType.CHAR:
                    directives.separator = self.current.value
                    self.advance()
                else:
                    raise SchemaError(
                        "Expected TAB or character literal after @separator",
                        self.current.line, self.current.column
                    )

            elif token.type == TokenType.AT_QUOTED:
                directives.quoted = True

            elif token.type == TokenType.AT_TOTAL_COLUMNS:
                if self.current.type != TokenType.NUMBER:
                    raise SchemaError(
                        "Expected number after @totalColumns",
                        self.current.line, self.current.column
                    )
                directives.total_columns = int(self.current.value)
                self.advance()

            elif token.type == TokenType.AT_PERMIT_EMPTY:
                directives.permit_empty = True

            elif token.type == TokenType.AT_NO_HEADER:
                directives.no_header = True

            elif token.type == TokenType.AT_IGNORE_COLUMN_NAME_CASE:
                directives.ignore_column_name_case = True

            self.skip_newlines()

        return directives

    def parse_columns(self) -> List[ColumnDefinition]:
        """Parse column definitions."""
        columns = []

        while self.current.type not in (TokenType.EOF,):
            self.skip_newlines()
            if self.current.type == TokenType.EOF:
                break

            column = self.parse_column_definition()
            columns.append(column)
            self.skip_newlines()

        return columns

    def parse_column_definition(self) -> ColumnDefinition:
        """Parse a single column definition: name: rules @directives"""
        # Parse column identifier
        # Keywords can also be used as column names (e.g., "date", "range", etc.)
        if self.current.type == TokenType.IDENTIFIER:
            name = self.current.value
            self.advance()
        elif self.current.type == TokenType.STRING:
            # Quoted identifier
            name = self.current.value
            self.advance()
        elif self.current.type == TokenType.NUMBER:
            # Numeric index for @noHeader
            name = self.current.value
            self.advance()
        elif self.current.value and self.peek().type == TokenType.COLON:
            # Allow keywords as column names if followed by colon
            name = self.current.value
            self.advance()
        else:
            raise SchemaError(
                f"Expected column identifier, got {self.current.type.name}",
                self.current.line, self.current.column
            )

        self.expect(TokenType.COLON, "Expected ':' after column identifier")

        # Parse rules (expressions)
        rules = self.parse_expression_list()

        # Parse column directives
        directives = self.parse_column_directives()

        return ColumnDefinition(name=name, rules=rules, directives=directives)

    def parse_column_directives(self) -> ColumnDirectives:
        """Parse column-level directives."""
        directives = ColumnDirectives()

        while self.current.type in (
            TokenType.AT_OPTIONAL, TokenType.AT_MATCH_IS_FALSE,
            TokenType.AT_IGNORE_CASE, TokenType.AT_WARNING,
        ):
            token = self.advance()

            if token.type == TokenType.AT_OPTIONAL:
                directives.optional = True
            elif token.type == TokenType.AT_MATCH_IS_FALSE:
                directives.match_is_false = True
            elif token.type == TokenType.AT_IGNORE_CASE:
                directives.ignore_case = True
            elif token.type == TokenType.AT_WARNING:
                directives.warning = True

        return directives

    def parse_expression_list(self) -> List[Expression]:
        """Parse a list of expressions (implicit AND between them)."""
        expressions = []

        while True:
            # Check for end of expression list
            if self.current.type in (
                TokenType.NEWLINE, TokenType.EOF,
                TokenType.AT_OPTIONAL, TokenType.AT_MATCH_IS_FALSE,
                TokenType.AT_IGNORE_CASE, TokenType.AT_WARNING,
                TokenType.RPAREN, TokenType.COMMA,
            ):
                break

            expr = self.parse_or_expression()
            expressions.append(expr)

        return expressions

    def parse_or_expression(self) -> Expression:
        """Parse OR expression: expr1 or expr2"""
        left = self.parse_and_expression()

        while self.current.type == TokenType.OR:
            self.advance()
            right = self.parse_and_expression()
            left = OrExpression(left, right)

        return left

    def parse_and_expression(self) -> Expression:
        """Parse AND expression: expr1 and expr2"""
        left = self.parse_unary_expression()

        while self.current.type == TokenType.AND:
            self.advance()
            right = self.parse_unary_expression()
            left = AndExpression(left, right)

        return left

    def parse_unary_expression(self) -> Expression:
        """Parse unary/primary expression."""
        token = self.current

        # Check version-specific features
        self.check_version_feature(token, VERSION_1_1_FEATURES, "1.1")
        self.check_version_feature(token, VERSION_1_2_FEATURES, "1.2")

        # Column reference with explicit context: $column/expression
        if token.type == TokenType.DOLLAR:
            return self.parse_context_expression()

        # Parenthesized expression
        if token.type == TokenType.LPAREN:
            self.advance()
            expr = self.parse_or_expression()
            self.expect(TokenType.RPAREN, "Expected ')' after expression")
            return expr

        # Conditional expressions
        if token.type == TokenType.IF:
            return self.parse_if_expression()
        if token.type == TokenType.SWITCH:
            return self.parse_switch_expression()

        # Simple expressions (no arguments)
        if token.type == TokenType.EMPTY:
            self.advance()
            return EmptyExpression()
        if token.type == TokenType.NOT_EMPTY:
            self.advance()
            return NotEmptyExpression()
        if token.type == TokenType.URI:
            self.advance()
            return UriExpression()
        if token.type == TokenType.UUID4:
            self.advance()
            return Uuid4Expression()
        if token.type == TokenType.POSITIVE_INTEGER:
            self.advance()
            return PositiveIntegerExpression()
        if token.type == TokenType.UPPER_CASE:
            self.advance()
            return UpperCaseExpression()
        if token.type == TokenType.LOWER_CASE:
            self.advance()
            return LowerCaseExpression()
        if token.type == TokenType.IDENTICAL:
            self.advance()
            return IdenticalExpression()

        # Expressions with arguments
        if token.type == TokenType.IS:
            return self.parse_is_expression()
        if token.type == TokenType.NOT:
            return self.parse_not_expression()
        if token.type == TokenType.ANY:
            return self.parse_any_expression()
        if token.type == TokenType.IN:
            return self.parse_in_expression()
        if token.type == TokenType.STARTS:
            return self.parse_starts_expression()
        if token.type == TokenType.ENDS:
            return self.parse_ends_expression()
        if token.type == TokenType.REGEX:
            return self.parse_regex_expression()
        if token.type == TokenType.RANGE:
            return self.parse_range_expression()
        if token.type == TokenType.LENGTH:
            return self.parse_length_expression()
        if token.type == TokenType.UNIQUE:
            return self.parse_unique_expression()

        # Date/time expressions
        if token.type == TokenType.X_DATE:
            return self.parse_xdate_expression()
        if token.type == TokenType.X_DATE_TIME:
            return self.parse_xdatetime_expression()
        if token.type == TokenType.X_DATE_TIME_TZ:
            return self.parse_xdatetimetz_expression()
        if token.type == TokenType.X_TIME:
            return self.parse_xtime_expression()
        if token.type == TokenType.UK_DATE:
            return self.parse_ukdate_expression()
        if token.type == TokenType.PART_UK_DATE:
            self.advance()
            return PartUkDateExpression()
        if token.type == TokenType.DATE:
            return self.parse_date_expression()
        if token.type == TokenType.PART_DATE:
            return self.parse_partdate_expression()

        # File expressions
        if token.type == TokenType.FILE_EXISTS:
            return self.parse_fileexists_expression()
        if token.type == TokenType.CHECKSUM:
            return self.parse_checksum_expression()
        if token.type == TokenType.FILE_COUNT:
            return self.parse_filecount_expression()
        if token.type == TokenType.INTEGRITY_CHECK:
            return self.parse_integritycheck_expression()

        raise SchemaError(
            f"Unexpected token: {token.type.name} ({token.value!r})",
            token.line, token.column
        )

    def parse_string_provider(self) -> StringProvider:
        """Parse a string provider (literal, column ref, or function)."""
        token = self.current

        # Check version-specific features
        self.check_version_feature(token, VERSION_1_1_FEATURES, "1.1")
        self.check_version_feature(token, VERSION_1_2_FEATURES, "1.2")

        # String literal
        if token.type == TokenType.STRING:
            self.advance()
            return LiteralProvider(token.value)

        # Column reference: $column_name
        if token.type == TokenType.DOLLAR:
            self.advance()
            if self.current.type not in (TokenType.IDENTIFIER, TokenType.STRING):
                raise SchemaError(
                    "Expected column name after '$'",
                    self.current.line, self.current.column
                )
            col_name = self.current.value
            self.advance()
            return ColumnReferenceProvider(col_name)

        # concat() function
        if token.type == TokenType.CONCAT:
            self.advance()
            self.expect(TokenType.LPAREN)
            providers = []
            while True:
                providers.append(self.parse_string_provider())
                if self.current.type == TokenType.COMMA:
                    self.advance()
                else:
                    break
            self.expect(TokenType.RPAREN)
            return ConcatProvider(providers)

        # noExt() function
        if token.type == TokenType.NO_EXT:
            self.advance()
            self.expect(TokenType.LPAREN)
            inner = self.parse_string_provider()
            self.expect(TokenType.RPAREN)
            return NoExtProvider(inner)

        # uriDecode() function
        if token.type == TokenType.URI_DECODE:
            self.advance()
            self.expect(TokenType.LPAREN)
            inner = self.parse_string_provider()
            encoding = "utf-8"
            if self.current.type == TokenType.COMMA:
                self.advance()
                if self.current.type != TokenType.STRING:
                    raise SchemaError(
                        "Expected encoding string",
                        self.current.line, self.current.column
                    )
                encoding = self.current.value
                self.advance()
            self.expect(TokenType.RPAREN)
            return UriDecodeProvider(inner, encoding)

        raise SchemaError(
            f"Expected string provider, got {token.type.name}",
            token.line, token.column
        )

    def parse_context_expression(self) -> Expression:
        """Parse explicit context expression: $column/expression"""
        self.expect(TokenType.DOLLAR)

        if self.current.type not in (TokenType.IDENTIFIER, TokenType.STRING):
            raise SchemaError(
                "Expected column name after '$'",
                self.current.line, self.current.column
            )
        col_name = self.current.value
        self.advance()

        self.expect(TokenType.SLASH, "Expected '/' after column name in context expression")

        expr = self.parse_unary_expression()

        return ExplicitContextExpression(col_name, expr)

    def parse_is_expression(self) -> IsExpression:
        """Parse: is("value") or is($column)"""
        self.advance()  # consume 'is'
        self.expect(TokenType.LPAREN)
        provider = self.parse_string_provider()
        self.expect(TokenType.RPAREN)
        return IsExpression(provider)

    def parse_not_expression(self) -> NotExpression:
        """Parse: not("value")"""
        self.advance()
        self.expect(TokenType.LPAREN)
        provider = self.parse_string_provider()
        self.expect(TokenType.RPAREN)
        return NotExpression(provider)

    def parse_any_expression(self) -> AnyExpression:
        """Parse: any("val1", "val2", ...)"""
        self.advance()
        self.expect(TokenType.LPAREN)
        values = []
        while True:
            values.append(self.parse_string_provider())
            if self.current.type == TokenType.COMMA:
                self.advance()
            else:
                break
        self.expect(TokenType.RPAREN)
        return AnyExpression(values)

    def parse_in_expression(self) -> InExpression:
        """Parse: in("substring")"""
        self.advance()
        self.expect(TokenType.LPAREN)
        provider = self.parse_string_provider()
        self.expect(TokenType.RPAREN)
        return InExpression(provider)

    def parse_starts_expression(self) -> StartsExpression:
        """Parse: starts("prefix")"""
        self.advance()
        self.expect(TokenType.LPAREN)
        provider = self.parse_string_provider()
        self.expect(TokenType.RPAREN)
        return StartsExpression(provider)

    def parse_ends_expression(self) -> EndsExpression:
        """Parse: ends("suffix")"""
        self.advance()
        self.expect(TokenType.LPAREN)
        provider = self.parse_string_provider()
        self.expect(TokenType.RPAREN)
        return EndsExpression(provider)

    def parse_regex_expression(self) -> RegexExpression:
        """Parse: regex("pattern")"""
        self.advance()
        self.expect(TokenType.LPAREN)
        if self.current.type != TokenType.STRING:
            raise SchemaError(
                "Expected regex pattern string",
                self.current.line, self.current.column
            )
        pattern = self.current.value
        self.advance()
        self.expect(TokenType.RPAREN)
        return RegexExpression(pattern)

    def parse_range_expression(self) -> RangeExpression:
        """Parse: range(min, max) with * for unbounded.

        Per spec: range((NumericOrAny, NumericLiteral | NumericLiteral, NumericOrAny))
        At least one bound must be a numeric literal (not *).
        """
        start_token = self.current
        self.advance()
        self.expect(TokenType.LPAREN)

        # Parse min
        if self.current.type == TokenType.WILDCARD:
            min_val = None
            self.advance()
        elif self.current.type == TokenType.NUMBER:
            min_val = float(self.current.value)
            self.advance()
        else:
            raise SchemaError(
                "Expected number or * for range minimum",
                self.current.line, self.current.column
            )

        self.expect(TokenType.COMMA)

        # Parse max
        if self.current.type == TokenType.WILDCARD:
            max_val = None
            self.advance()
        elif self.current.type == TokenType.NUMBER:
            max_val = float(self.current.value)
            self.advance()
        else:
            raise SchemaError(
                "Expected number or * for range maximum",
                self.current.line, self.current.column
            )

        self.expect(TokenType.RPAREN)

        # Per spec, at least one bound must be a numeric literal
        if min_val is None and max_val is None:
            raise SchemaError(
                "range() requires at least one numeric bound (both cannot be *)",
                start_token.line, start_token.column
            )

        return RangeExpression(min_val, max_val)

    def parse_length_expression(self) -> LengthExpression:
        """Parse: length(n) or length(min, max) with * for unbounded."""
        self.advance()
        self.expect(TokenType.LPAREN)

        # Parse first argument
        if self.current.type == TokenType.WILDCARD:
            min_len = None
            self.advance()
        elif self.current.type == TokenType.NUMBER:
            min_len = int(self.current.value)
            self.advance()
        else:
            raise SchemaError(
                "Expected number or * for length",
                self.current.line, self.current.column
            )

        # Check for second argument
        if self.current.type == TokenType.COMMA:
            self.advance()
            if self.current.type == TokenType.WILDCARD:
                max_len = None
                self.advance()
            elif self.current.type == TokenType.NUMBER:
                max_len = int(self.current.value)
                self.advance()
            else:
                raise SchemaError(
                    "Expected number or * for length maximum",
                    self.current.line, self.current.column
                )
        else:
            # Single argument: exact length
            max_len = min_len

        self.expect(TokenType.RPAREN)
        return LengthExpression(min_len, max_len)

    def parse_unique_expression(self) -> UniqueExpression:
        """Parse: unique or unique($col1, $col2, ...)"""
        self.advance()

        columns = None
        if self.current.type == TokenType.LPAREN:
            self.advance()
            columns = []
            while True:
                self.expect(TokenType.DOLLAR)
                if self.current.type not in (TokenType.IDENTIFIER, TokenType.STRING):
                    raise SchemaError(
                        "Expected column name",
                        self.current.line, self.current.column
                    )
                columns.append(self.current.value)
                self.advance()
                if self.current.type == TokenType.COMMA:
                    self.advance()
                else:
                    break
            self.expect(TokenType.RPAREN)

        return UniqueExpression(columns)

    def parse_xdate_expression(self) -> XDateExpression:
        """Parse: xDate or xDate(min, max)"""
        self.advance()
        min_date = None
        max_date = None

        if self.current.type == TokenType.LPAREN:
            self.advance()
            if self.current.type in (TokenType.STRING, TokenType.DATETIME_LITERAL):
                min_date = self.current.value
                self.advance()
            if self.current.type == TokenType.COMMA:
                self.advance()
                if self.current.type in (TokenType.STRING, TokenType.DATETIME_LITERAL):
                    max_date = self.current.value
                    self.advance()
            self.expect(TokenType.RPAREN)

        return XDateExpression(min_date, max_date)

    def parse_xdatetime_expression(self) -> XDateTimeExpression:
        """Parse: xDateTime or xDateTime(min, max)"""
        self.advance()
        min_dt = None
        max_dt = None

        if self.current.type == TokenType.LPAREN:
            self.advance()
            if self.current.type in (TokenType.STRING, TokenType.DATETIME_LITERAL):
                min_dt = self.current.value
                self.advance()
            if self.current.type == TokenType.COMMA:
                self.advance()
                if self.current.type in (TokenType.STRING, TokenType.DATETIME_LITERAL):
                    max_dt = self.current.value
                    self.advance()
            self.expect(TokenType.RPAREN)

        return XDateTimeExpression(min_dt, max_dt)

    def parse_xdatetimetz_expression(self) -> XDateTimeTzExpression:
        """Parse: xDateTimeTz or xDateTimeTz(min, max)"""
        self.advance()
        min_dt = None
        max_dt = None

        if self.current.type == TokenType.LPAREN:
            self.advance()
            if self.current.type in (TokenType.STRING, TokenType.DATETIME_LITERAL):
                min_dt = self.current.value
                self.advance()
            if self.current.type == TokenType.COMMA:
                self.advance()
                if self.current.type in (TokenType.STRING, TokenType.DATETIME_LITERAL):
                    max_dt = self.current.value
                    self.advance()
            self.expect(TokenType.RPAREN)

        return XDateTimeTzExpression(min_dt, max_dt)

    def parse_xtime_expression(self) -> XTimeExpression:
        """Parse: xTime or xTime(min, max)"""
        self.advance()
        min_time = None
        max_time = None

        if self.current.type == TokenType.LPAREN:
            self.advance()
            if self.current.type in (TokenType.STRING, TokenType.DATETIME_LITERAL):
                min_time = self.current.value
                self.advance()
            if self.current.type == TokenType.COMMA:
                self.advance()
                if self.current.type in (TokenType.STRING, TokenType.DATETIME_LITERAL):
                    max_time = self.current.value
                    self.advance()
            self.expect(TokenType.RPAREN)

        return XTimeExpression(min_time, max_time)

    def parse_ukdate_expression(self) -> UkDateExpression:
        """Parse: ukDate or ukDate(min, max)"""
        self.advance()
        min_date = None
        max_date = None

        if self.current.type == TokenType.LPAREN:
            self.advance()
            if self.current.type in (TokenType.STRING, TokenType.DATETIME_LITERAL):
                min_date = self.current.value
                self.advance()
            if self.current.type == TokenType.COMMA:
                self.advance()
                if self.current.type in (TokenType.STRING, TokenType.DATETIME_LITERAL):
                    max_date = self.current.value
                    self.advance()
            self.expect(TokenType.RPAREN)

        return UkDateExpression(min_date, max_date)

    def parse_date_expression(self) -> DateExpression:
        """Parse: date($year, $month, $day)"""
        self.advance()
        self.expect(TokenType.LPAREN)

        self.expect(TokenType.DOLLAR)
        year_col = self.current.value
        self.advance()

        self.expect(TokenType.COMMA)
        self.expect(TokenType.DOLLAR)
        month_col = self.current.value
        self.advance()

        self.expect(TokenType.COMMA)
        self.expect(TokenType.DOLLAR)
        day_col = self.current.value
        self.advance()

        self.expect(TokenType.RPAREN)

        return DateExpression(year_col, month_col, day_col)

    def parse_partdate_expression(self) -> PartDateExpression:
        """Parse: partDate($year, $month, $day)"""
        self.advance()
        self.expect(TokenType.LPAREN)

        self.expect(TokenType.DOLLAR)
        year_col = self.current.value
        self.advance()

        self.expect(TokenType.COMMA)
        self.expect(TokenType.DOLLAR)
        month_col = self.current.value
        self.advance()

        self.expect(TokenType.COMMA)
        self.expect(TokenType.DOLLAR)
        day_col = self.current.value
        self.advance()

        self.expect(TokenType.RPAREN)

        return PartDateExpression(year_col, month_col, day_col)

    def parse_file_expression(self) -> Tuple[Optional[StringProvider], StringProvider]:
        """Parse: file((basePath,)? path)

        Per spec: FileExpr ::= "file(" (StringProvider ",")? StringProvider ")"
        Returns (base_path, file_path) tuple.
        """
        self.expect(TokenType.FILE)
        self.expect(TokenType.LPAREN)

        first = self.parse_string_provider()

        if self.current.type == TokenType.COMMA:
            # Two arguments: file(basePath, path)
            self.advance()
            second = self.parse_string_provider()
            self.expect(TokenType.RPAREN)
            return (first, second)
        else:
            # One argument: file(path)
            self.expect(TokenType.RPAREN)
            return (None, first)

    def parse_fileexists_expression(self) -> FileExistsExpression:
        """Parse: fileExists or fileExists("rootPath")

        Per spec: FileExistsExpr ::= "fileExists" ("(" StringProvider ")")?
        The cell value is the file path. Optional StringProvider is the root path.
        """
        self.advance()
        root_path = None

        if self.current.type == TokenType.LPAREN:
            self.advance()
            root_path = self.parse_string_provider()
            self.expect(TokenType.RPAREN)

        return FileExistsExpression(root_path)

    def parse_checksum_expression(self) -> ChecksumExpression:
        """Parse: checksum(file($path), "algorithm")

        Per spec: ChecksumExpr ::= "checksum(" FileExpr "," StringLiteral ")"
        """
        self.advance()
        self.expect(TokenType.LPAREN)

        base_path, file_path = self.parse_file_expression()

        self.expect(TokenType.COMMA)

        if self.current.type != TokenType.STRING:
            raise SchemaError(
                "Expected algorithm string",
                self.current.line, self.current.column
            )
        algorithm = self.current.value
        self.advance()

        self.expect(TokenType.RPAREN)

        return ChecksumExpression(file_path, algorithm, base_path)

    def parse_filecount_expression(self) -> FileCountExpression:
        """Parse: fileCount(file($path))

        Per spec: FileCountExpr ::= "fileCount(" FileExpr ")"
        """
        self.advance()
        self.expect(TokenType.LPAREN)

        base_path, file_path = self.parse_file_expression()

        self.expect(TokenType.RPAREN)

        return FileCountExpression(file_path, base_path)

    def parse_integritycheck_expression(self) -> IntegrityCheckExpression:
        """Parse: integrityCheck("includeFolder"|"excludeFolder")"""
        self.advance()
        self.expect(TokenType.LPAREN)

        if self.current.type != TokenType.STRING:
            raise SchemaError(
                "Expected 'includeFolder' or 'excludeFolder'",
                self.current.line, self.current.column
            )
        mode = self.current.value
        self.advance()

        include_folder = mode == "includeFolder"

        self.expect(TokenType.RPAREN)

        return IntegrityCheckExpression(include_folder)

    def parse_if_expression(self) -> IfExpression:
        """Parse: if(condition, true_expr, false_expr?)"""
        self.advance()
        self.expect(TokenType.LPAREN)

        condition = self.parse_or_expression()
        self.expect(TokenType.COMMA)

        true_expr = self.parse_or_expression()

        false_expr = None
        if self.current.type == TokenType.COMMA:
            self.advance()
            false_expr = self.parse_or_expression()

        self.expect(TokenType.RPAREN)

        return IfExpression(condition, true_expr, false_expr)

    def parse_switch_expression(self) -> SwitchExpression:
        """Parse: switch((cond1, result1), (cond2, result2), ..., default?)"""
        self.advance()
        self.expect(TokenType.LPAREN)

        cases = []
        default = None

        while True:
            if self.current.type == TokenType.LPAREN:
                # Parse case: (condition, result)
                self.advance()
                condition = self.parse_or_expression()
                self.expect(TokenType.COMMA)
                result = self.parse_or_expression()
                self.expect(TokenType.RPAREN)
                cases.append(SwitchCase(condition, result))

                if self.current.type == TokenType.COMMA:
                    self.advance()
                else:
                    break
            else:
                # Default case (not in parentheses)
                default = self.parse_or_expression()
                break

        self.expect(TokenType.RPAREN)

        return SwitchExpression(cases, default)


def parse_schema(source: str) -> Schema:
    """Parse a CSV Schema from source text."""
    try:
        parser = Parser(source)
        return parser.parse()
    except LexerError as e:
        raise SchemaError(e.message, e.line, e.column)
