"""Tests for the lexer/tokenizer."""

import pytest
from pyfonds.parser.lexer import Lexer, Token, TokenType, LexerError


class TestLexerBasics:
    """Test basic lexer functionality."""

    def test_empty_source(self):
        lexer = Lexer("")
        tokens = lexer.tokenize()
        assert len(tokens) == 1
        assert tokens[0].type == TokenType.EOF

    def test_version_declaration(self):
        lexer = Lexer("version 1.0")
        tokens = lexer.tokenize()
        assert tokens[0].type == TokenType.VERSION
        assert tokens[1].type == TokenType.NUMBER
        assert tokens[1].value == "1.0"

    def test_string_literal(self):
        lexer = Lexer('"hello world"')
        tokens = lexer.tokenize()
        assert tokens[0].type == TokenType.STRING
        assert tokens[0].value == "hello world"

    def test_string_escape_sequences(self):
        lexer = Lexer(r'"hello\nworld"')
        tokens = lexer.tokenize()
        assert tokens[0].value == "hello\nworld"

    def test_char_literal(self):
        lexer = Lexer("','")
        tokens = lexer.tokenize()
        assert tokens[0].type == TokenType.CHAR
        assert tokens[0].value == ","

    def test_number_literals(self):
        lexer = Lexer("123 -45.67 0")
        tokens = lexer.tokenize()
        assert tokens[0].type == TokenType.NUMBER
        assert tokens[0].value == "123"
        assert tokens[1].type == TokenType.NUMBER
        assert tokens[1].value == "-45.67"
        assert tokens[2].type == TokenType.NUMBER
        assert tokens[2].value == "0"

    def test_wildcard(self):
        lexer = Lexer("*")
        tokens = lexer.tokenize()
        assert tokens[0].type == TokenType.WILDCARD


class TestLexerKeywords:
    """Test keyword recognition."""

    def test_expression_keywords(self):
        keywords = [
            ("is", TokenType.IS),
            ("not", TokenType.NOT),
            ("in", TokenType.IN),
            ("starts", TokenType.STARTS),
            ("ends", TokenType.ENDS),
            ("regex", TokenType.REGEX),
            ("empty", TokenType.EMPTY),
            ("notEmpty", TokenType.NOT_EMPTY),
            ("unique", TokenType.UNIQUE),
            ("range", TokenType.RANGE),
            ("length", TokenType.LENGTH),
            ("uri", TokenType.URI),
            ("uuid4", TokenType.UUID4),
            ("positiveInteger", TokenType.POSITIVE_INTEGER),
        ]
        for text, expected_type in keywords:
            lexer = Lexer(text)
            tokens = lexer.tokenize()
            assert tokens[0].type == expected_type, f"Failed for {text}"

    def test_directive_keywords(self):
        directives = [
            ("@separator", TokenType.AT_SEPARATOR),
            ("@quoted", TokenType.AT_QUOTED),
            ("@totalColumns", TokenType.AT_TOTAL_COLUMNS),
            ("@permitEmpty", TokenType.AT_PERMIT_EMPTY),
            ("@noHeader", TokenType.AT_NO_HEADER),
            ("@optional", TokenType.AT_OPTIONAL),
            ("@warning", TokenType.AT_WARNING),
        ]
        for text, expected_type in directives:
            lexer = Lexer(text)
            tokens = lexer.tokenize()
            assert tokens[0].type == expected_type, f"Failed for {text}"

    def test_version_1_1_keywords(self):
        keywords = [
            ("any", TokenType.ANY),
            ("switch", TokenType.SWITCH),
            ("concat", TokenType.CONCAT),
            ("noExt", TokenType.NO_EXT),
            ("upperCase", TokenType.UPPER_CASE),
            ("lowerCase", TokenType.LOWER_CASE),
            ("identical", TokenType.IDENTICAL),
        ]
        for text, expected_type in keywords:
            lexer = Lexer(text)
            tokens = lexer.tokenize()
            assert tokens[0].type == expected_type, f"Failed for {text}"


class TestLexerSymbols:
    """Test symbol recognition."""

    def test_symbols(self):
        symbols = [
            ("(", TokenType.LPAREN),
            (")", TokenType.RPAREN),
            (",", TokenType.COMMA),
            (":", TokenType.COLON),
            ("$", TokenType.DOLLAR),
            ("/", TokenType.SLASH),
        ]
        for text, expected_type in symbols:
            lexer = Lexer(text)
            tokens = lexer.tokenize()
            assert tokens[0].type == expected_type, f"Failed for {text}"


class TestLexerComments:
    """Test comment handling."""

    def test_single_line_comment(self):
        lexer = Lexer("version // this is a comment\n1.0")
        tokens = lexer.tokenize()
        assert tokens[0].type == TokenType.VERSION
        assert tokens[1].type == TokenType.NEWLINE
        assert tokens[2].type == TokenType.NUMBER

    def test_multi_line_comment(self):
        lexer = Lexer("version /* this is\na comment */ 1.0")
        tokens = lexer.tokenize()
        assert tokens[0].type == TokenType.VERSION
        assert tokens[1].type == TokenType.NUMBER

    def test_unterminated_comment_raises_error(self):
        lexer = Lexer("version /* unterminated")
        with pytest.raises(LexerError) as exc_info:
            lexer.tokenize()
        assert "Unterminated" in str(exc_info.value)


class TestLexerIdentifiers:
    """Test identifier handling."""

    def test_simple_identifier(self):
        lexer = Lexer("column_name")
        tokens = lexer.tokenize()
        assert tokens[0].type == TokenType.IDENTIFIER
        assert tokens[0].value == "column_name"

    def test_identifier_with_hyphen(self):
        lexer = Lexer("column-name")
        tokens = lexer.tokenize()
        assert tokens[0].type == TokenType.IDENTIFIER
        assert tokens[0].value == "column-name"

    def test_identifier_with_period(self):
        lexer = Lexer("file.txt")
        tokens = lexer.tokenize()
        assert tokens[0].type == TokenType.IDENTIFIER
        assert tokens[0].value == "file.txt"


class TestLexerLineTracking:
    """Test line and column tracking."""

    def test_line_numbers(self):
        lexer = Lexer("version\n1.0\n@totalColumns")
        tokens = lexer.tokenize()
        assert tokens[0].line == 1  # version
        assert tokens[2].line == 2  # 1.0
        assert tokens[4].line == 3  # @totalColumns

    def test_column_numbers(self):
        lexer = Lexer("version 1.0")
        tokens = lexer.tokenize()
        assert tokens[0].column == 1  # version
        assert tokens[1].column == 9  # 1.0


class TestLexerErrors:
    """Test error handling."""

    def test_unterminated_string(self):
        lexer = Lexer('"unterminated')
        with pytest.raises(LexerError) as exc_info:
            lexer.tokenize()
        assert "Unterminated string" in str(exc_info.value)

    def test_unterminated_char(self):
        lexer = Lexer("'")
        with pytest.raises(LexerError) as exc_info:
            lexer.tokenize()
        assert "Unterminated character" in str(exc_info.value)

    def test_unexpected_character(self):
        lexer = Lexer("version 1.0 #")
        with pytest.raises(LexerError) as exc_info:
            lexer.tokenize()
        assert "Unexpected character" in str(exc_info.value)
