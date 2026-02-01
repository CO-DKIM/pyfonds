"""
CSV Schema Validator - A Python implementation of The National Archives' CSV Schema Language.

Supports CSV Schema versions 1.0, 1.1, and 1.2.
"""

from .validator.validator import validate, validate_stream
from .parser.parser import parse_schema
from .schema.schema import Schema
from .reporting.errors import ValidationResult, ValidationError, ValidationWarning, SchemaError

__version__ = "0.1.0"
__all__ = [
    "validate",
    "validate_stream",
    "parse_schema",
    "Schema",
    "ValidationResult",
    "ValidationError",
    "ValidationWarning",
    "SchemaError",
]
