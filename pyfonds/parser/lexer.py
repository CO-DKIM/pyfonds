"""Lexer/tokenizer for CSV Schema files."""

from dataclasses import dataclass
from enum import Enum, auto
from typing import Iterator, Optional


class TokenType(Enum):
    """Token types for CSV Schema language."""
    # Literals
    STRING = auto()          # "..."
    CHAR = auto()            # '.'
    NUMBER = auto()          # 123, -45.67
    DATETIME_LITERAL = auto()  # 2012-01-01, 2012-01-01T00:00:00, 2012-01-01T00:00:00+00:00
    WILDCARD = auto()        # *

    # Keywords - version
    VERSION = auto()

    # Keywords - directives (global)
    AT_SEPARATOR = auto()
    AT_QUOTED = auto()
    AT_TOTAL_COLUMNS = auto()
    AT_PERMIT_EMPTY = auto()
    AT_NO_HEADER = auto()
    AT_IGNORE_COLUMN_NAME_CASE = auto()

    # Keywords - directives (column)
    AT_OPTIONAL = auto()
    AT_MATCH_IS_FALSE = auto()
    AT_IGNORE_CASE = auto()
    AT_WARNING = auto()

    # Keywords - combinators
    OR = auto()
    AND = auto()

    # Keywords - conditionals
    IF = auto()
    SWITCH = auto()          # 1.1+

    # Keywords - expressions
    IS = auto()
    NOT = auto()
    IN = auto()
    STARTS = auto()
    ENDS = auto()
    ANY = auto()             # 1.1+
    REGEX = auto()
    RANGE = auto()
    LENGTH = auto()
    EMPTY = auto()
    NOT_EMPTY = auto()
    UNIQUE = auto()
    IDENTICAL = auto()       # 1.1+
    URI = auto()
    UUID4 = auto()
    POSITIVE_INTEGER = auto()
    UPPER_CASE = auto()      # 1.1+
    LOWER_CASE = auto()      # 1.1+

    # Keywords - date/time
    X_DATE_TIME = auto()
    X_DATE_TIME_TZ = auto()  # 1.1+
    X_DATE = auto()
    X_TIME = auto()
    UK_DATE = auto()
    DATE = auto()
    PART_UK_DATE = auto()
    PART_DATE = auto()

    # Keywords - file operations
    FILE_EXISTS = auto()
    CHECKSUM = auto()
    FILE_COUNT = auto()
    INTEGRITY_CHECK = auto()  # 1.1+
    FILE = auto()

    # Keywords - string providers
    CONCAT = auto()          # 1.1+
    NO_EXT = auto()          # 1.1+
    URI_DECODE = auto()      # 1.2+

    # Keywords - special
    TAB = auto()

    # Symbols
    LPAREN = auto()          # (
    RPAREN = auto()          # )
    COMMA = auto()           # ,
    COLON = auto()           # :
    DOLLAR = auto()          # $
    SLASH = auto()           # /

    # Identifiers
    IDENTIFIER = auto()      # column names, etc.
    QUOTED_IDENTIFIER = auto()  # "column name"

    # Special
    NEWLINE = auto()
    EOF = auto()


# Keywords mapping (case-sensitive)
KEYWORDS = {
    "version": TokenType.VERSION,
    "or": TokenType.OR,
    "and": TokenType.AND,
    "if": TokenType.IF,
    "switch": TokenType.SWITCH,
    "is": TokenType.IS,
    "not": TokenType.NOT,
    "in": TokenType.IN,
    "starts": TokenType.STARTS,
    "ends": TokenType.ENDS,
    "any": TokenType.ANY,
    "regex": TokenType.REGEX,
    "range": TokenType.RANGE,
    "length": TokenType.LENGTH,
    "empty": TokenType.EMPTY,
    "notEmpty": TokenType.NOT_EMPTY,
    "unique": TokenType.UNIQUE,
    "identical": TokenType.IDENTICAL,
    "uri": TokenType.URI,
    "uuid4": TokenType.UUID4,
    "positiveInteger": TokenType.POSITIVE_INTEGER,
    "upperCase": TokenType.UPPER_CASE,
    "lowerCase": TokenType.LOWER_CASE,
    "xDateTime": TokenType.X_DATE_TIME,
    "xDateTimeTz": TokenType.X_DATE_TIME_TZ,
    "xDate": TokenType.X_DATE,
    "xTime": TokenType.X_TIME,
    "ukDate": TokenType.UK_DATE,
    "date": TokenType.DATE,
    "partUkDate": TokenType.PART_UK_DATE,
    "partDate": TokenType.PART_DATE,
    "fileExists": TokenType.FILE_EXISTS,
    "checksum": TokenType.CHECKSUM,
    "fileCount": TokenType.FILE_COUNT,
    "integrityCheck": TokenType.INTEGRITY_CHECK,
    "file": TokenType.FILE,
    "concat": TokenType.CONCAT,
    "noExt": TokenType.NO_EXT,
    "uriDecode": TokenType.URI_DECODE,
    "TAB": TokenType.TAB,
}

# Directive keywords (prefixed with @)
DIRECTIVES = {
    "@separator": TokenType.AT_SEPARATOR,
    "@quoted": TokenType.AT_QUOTED,
    "@totalColumns": TokenType.AT_TOTAL_COLUMNS,
    "@permitEmpty": TokenType.AT_PERMIT_EMPTY,
    "@noHeader": TokenType.AT_NO_HEADER,
    "@ignoreColumnNameCase": TokenType.AT_IGNORE_COLUMN_NAME_CASE,
    "@optional": TokenType.AT_OPTIONAL,
    "@matchIsFalse": TokenType.AT_MATCH_IS_FALSE,
    "@ignoreCase": TokenType.AT_IGNORE_CASE,
    "@warning": TokenType.AT_WARNING,
}


@dataclass
class Token:
    """A token from the CSV Schema lexer."""
    type: TokenType
    value: str
    line: int
    column: int

    def __repr__(self) -> str:
        return f"Token({self.type.name}, {self.value!r}, {self.line}:{self.column})"


class LexerError(Exception):
    """Error during lexical analysis."""
    def __init__(self, message: str, line: int, column: int):
        self.message = message
        self.line = line
        self.column = column
        super().__init__(f"Lexer error at line {line}, column {column}: {message}")


class Lexer:
    """Tokenizer for CSV Schema files."""

    def __init__(self, source: str):
        self.source = source
        self.pos = 0
        self.line = 1
        self.column = 1
        self._tokens: Optional[list[Token]] = None

    @property
    def current_char(self) -> Optional[str]:
        """Get the current character or None if at end."""
        if self.pos >= len(self.source):
            return None
        return self.source[self.pos]

    def peek(self, offset: int = 1) -> Optional[str]:
        """Peek at a character ahead without consuming."""
        pos = self.pos + offset
        if pos >= len(self.source):
            return None
        return self.source[pos]

    def advance(self) -> Optional[str]:
        """Consume and return the current character."""
        char = self.current_char
        if char is not None:
            self.pos += 1
            if char == '\n':
                self.line += 1
                self.column = 1
            else:
                self.column += 1
        return char

    def skip_whitespace(self) -> None:
        """Skip whitespace except newlines."""
        while self.current_char is not None and self.current_char in ' \t\r':
            self.advance()

    def skip_comment(self) -> bool:
        """Skip a comment if present. Returns True if a comment was skipped."""
        if self.current_char != '/':
            return False

        next_char = self.peek()

        if next_char == '/':
            # Single-line comment
            while self.current_char is not None and self.current_char != '\n':
                self.advance()
            return True

        if next_char == '*':
            # Multi-line comment
            self.advance()  # skip /
            self.advance()  # skip *
            while True:
                if self.current_char is None:
                    raise LexerError("Unterminated multi-line comment", self.line, self.column)
                if self.current_char == '*' and self.peek() == '/':
                    self.advance()  # skip *
                    self.advance()  # skip /
                    break
                self.advance()
            return True

        return False

    def read_string(self) -> Token:
        """Read a double-quoted string literal."""
        start_line = self.line
        start_column = self.column
        self.advance()  # skip opening quote

        value = []
        while self.current_char is not None and self.current_char != '"':
            if self.current_char == '\\':
                self.advance()
                escape_char = self.current_char
                if escape_char is None:
                    raise LexerError("Unterminated string", start_line, start_column)
                # Handle escape sequences
                escape_map = {'n': '\n', 't': '\t', 'r': '\r', '\\': '\\', '"': '"'}
                value.append(escape_map.get(escape_char, escape_char))
                self.advance()
            else:
                value.append(self.current_char)
                self.advance()

        if self.current_char is None:
            raise LexerError("Unterminated string", start_line, start_column)

        self.advance()  # skip closing quote
        return Token(TokenType.STRING, ''.join(value), start_line, start_column)

    def read_char(self) -> Token:
        """Read a single-quoted character literal."""
        start_line = self.line
        start_column = self.column
        self.advance()  # skip opening quote

        if self.current_char is None:
            raise LexerError("Unterminated character literal", start_line, start_column)

        if self.current_char == '\\':
            self.advance()
            escape_char = self.current_char
            if escape_char is None:
                raise LexerError("Unterminated character literal", start_line, start_column)
            escape_map = {'n': '\n', 't': '\t', 'r': '\r', '\\': '\\', "'": "'"}
            char = escape_map.get(escape_char, escape_char)
            self.advance()
        else:
            char = self.current_char
            self.advance()

        if self.current_char != "'":
            raise LexerError("Unterminated character literal", start_line, start_column)

        self.advance()  # skip closing quote
        return Token(TokenType.CHAR, char, start_line, start_column)

    def read_number(self) -> Token:
        """Read a numeric literal."""
        start_line = self.line
        start_column = self.column
        value = []

        # Handle negative numbers
        if self.current_char == '-':
            value.append(self.current_char)
            self.advance()

        # Integer part
        while self.current_char is not None and self.current_char.isdigit():
            value.append(self.current_char)
            self.advance()

        # Decimal part
        if self.current_char == '.' and self.peek() is not None and self.peek().isdigit():
            value.append(self.current_char)
            self.advance()
            while self.current_char is not None and self.current_char.isdigit():
                value.append(self.current_char)
                self.advance()

        return Token(TokenType.NUMBER, ''.join(value), start_line, start_column)

    def read_datetime_literal(self) -> Token:
        """Read an ISO 8601 datetime literal (unquoted).

        Supports formats like:
        - 2012-01-01 (date)
        - 2012-01-01T00:00:00 (datetime)
        - 2012-01-01T00:00:00Z (datetime with UTC)
        - 2012-01-01T00:00:00+00:00 (datetime with timezone)
        - 00:00:00 (time only)
        """
        start_line = self.line
        start_column = self.column
        value = []

        # Read the datetime - valid characters are digits, -, :, T, Z, +
        while self.current_char is not None and (
            self.current_char.isdigit() or
            self.current_char in '-:TZ+.'
        ):
            value.append(self.current_char)
            self.advance()

        return Token(TokenType.DATETIME_LITERAL, ''.join(value), start_line, start_column)

    def looks_like_datetime(self) -> bool:
        """Check if the current position looks like the start of a datetime literal.

        Returns True if we see a pattern like YYYY-MM or HH:MM that indicates
        a datetime/time literal rather than a plain number.
        """
        # Save position for lookahead
        saved_pos = self.pos
        saved_line = self.line
        saved_column = self.column

        try:
            # Read digits
            digits = []
            while self.current_char is not None and self.current_char.isdigit():
                digits.append(self.current_char)
                self.advance()

            if not digits:
                return False

            # Check what follows the digits
            # For dates: YYYY-MM... (4 digits followed by -)
            # For times: HH:MM... (2 digits followed by :)
            if self.current_char == '-' and len(digits) == 4:
                # Look ahead to confirm it's a date (should have 2 more digits for month)
                self.advance()  # skip -
                month_digits = []
                while self.current_char is not None and self.current_char.isdigit():
                    month_digits.append(self.current_char)
                    self.advance()
                return len(month_digits) == 2

            if self.current_char == ':' and len(digits) == 2:
                # Look ahead to confirm it's a time (should have 2 more digits for minutes)
                self.advance()  # skip :
                minute_digits = []
                while self.current_char is not None and self.current_char.isdigit():
                    minute_digits.append(self.current_char)
                    self.advance()
                return len(minute_digits) == 2

            return False
        finally:
            # Restore position
            self.pos = saved_pos
            self.line = saved_line
            self.column = saved_column

    def read_identifier_or_keyword(self) -> Token:
        """Read an identifier or keyword."""
        start_line = self.line
        start_column = self.column
        value = []

        # Check for directive (@...)
        if self.current_char == '@':
            value.append(self.current_char)
            self.advance()

        # Read identifier characters: alphanumeric, underscore, hyphen, period
        while self.current_char is not None and (
            self.current_char.isalnum() or self.current_char in '_-.'
        ):
            value.append(self.current_char)
            self.advance()

        text = ''.join(value)

        # Check for directives first
        if text in DIRECTIVES:
            return Token(DIRECTIVES[text], text, start_line, start_column)

        # Check for keywords
        if text in KEYWORDS:
            return Token(KEYWORDS[text], text, start_line, start_column)

        return Token(TokenType.IDENTIFIER, text, start_line, start_column)

    def next_token(self) -> Token:
        """Get the next token from the source."""
        while True:
            self.skip_whitespace()

            if self.current_char is None:
                return Token(TokenType.EOF, '', self.line, self.column)

            # Skip comments
            if self.skip_comment():
                continue

            start_line = self.line
            start_column = self.column
            char = self.current_char

            # Newline
            if char == '\n':
                self.advance()
                return Token(TokenType.NEWLINE, '\n', start_line, start_column)

            # String literal
            if char == '"':
                return self.read_string()

            # Character literal
            if char == "'":
                return self.read_char()

            # Number or datetime literal
            if char.isdigit() or (char == '-' and self.peek() is not None and self.peek().isdigit()):
                # Check if this looks like a datetime literal (YYYY-MM-DD or HH:MM:SS)
                if self.looks_like_datetime():
                    return self.read_datetime_literal()
                return self.read_number()

            # Wildcard
            if char == '*':
                self.advance()
                return Token(TokenType.WILDCARD, '*', start_line, start_column)

            # Symbols
            if char == '(':
                self.advance()
                return Token(TokenType.LPAREN, '(', start_line, start_column)
            if char == ')':
                self.advance()
                return Token(TokenType.RPAREN, ')', start_line, start_column)
            if char == ',':
                self.advance()
                return Token(TokenType.COMMA, ',', start_line, start_column)
            if char == ':':
                self.advance()
                return Token(TokenType.COLON, ':', start_line, start_column)
            if char == '$':
                self.advance()
                return Token(TokenType.DOLLAR, '$', start_line, start_column)
            if char == '/':
                self.advance()
                return Token(TokenType.SLASH, '/', start_line, start_column)

            # Identifier, keyword, or directive
            if char.isalpha() or char == '_' or char == '@':
                return self.read_identifier_or_keyword()

            raise LexerError(f"Unexpected character: {char!r}", start_line, start_column)

    def tokenize(self) -> list[Token]:
        """Tokenize the entire source and return a list of tokens."""
        if self._tokens is not None:
            return self._tokens

        tokens = []
        while True:
            token = self.next_token()
            tokens.append(token)
            if token.type == TokenType.EOF:
                break

        self._tokens = tokens
        return tokens

    def __iter__(self) -> Iterator[Token]:
        """Iterate over tokens."""
        return iter(self.tokenize())
