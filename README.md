# PyFonds

A Python implementation of [The National Archives' CSV Schema Language](https://digital-preservation.github.io/csv-schema/) validator.

## Features

- Supports CSV Schema versions 1.0, 1.1, and 1.2
- Validates CSV files against `.csvs` schema files
- Provides both CLI and Python library interfaces
- Stream-based validation for large files
- Comprehensive error reporting

## Installation

```bash
pip install pyfonds
```

Or install from source:

```bash
pip install -e .
```

## Quick Start

### Command Line

```bash
# Validate a CSV file
pyfonds validate data.csv schema.csvs

# Check schema syntax
pyfonds check schema.csvs

# Output as JSON
pyfonds validate data.csv schema.csvs --output json
```

### Python Library

```python
from pyfonds import validate, parse_schema

# Simple validation
result = validate("data.csv", "schema.csvs")

if result.is_valid:
    print("CSV is valid!")
else:
    for error in result.errors:
        print(f"Row {error.row}, Column {error.column}: {error.message}")

# Parse schema for reuse
schema = parse_schema("""
version 1.0
@totalColumns 3
name: notEmpty
age: positiveInteger range(0, 150)
email: regex("[^@]+@[^@]+\\.[^@]+") @optional
""")

result = validate("data.csv", schema)
```

## Schema Language

CSV Schema is a declarative language for defining CSV validation rules. Example:

```
version 1.1
@totalColumns 4

id: unique positiveInteger
name: notEmpty length(1, 100)
status: any("active", "inactive", "pending")
created_date: xDate
```

### Global Directives

| Directive | Description |
|-----------|-------------|
| `@separator` | Column delimiter (default: comma). Use `TAB` or a character literal. |
| `@quoted` | All columns are quoted |
| `@totalColumns` | Expected number of columns |
| `@permitEmpty` | Allow empty CSV files |
| `@noHeader` | CSV has no header row |
| `@ignoreColumnNameCase` | Case-insensitive column name matching |

### Column Directives

| Directive | Description |
|-----------|-------------|
| `@optional` | Column may be empty |
| `@warning` | Convert errors to warnings |
| `@ignoreCase` | Case-insensitive string matching |
| `@matchIsFalse` | Invert the validation result |

### Validation Expressions

#### String Matching
- `is("value")` - Exact match
- `not("value")` - Must not match
- `any("a", "b", "c")` - Match any value (v1.1+)
- `in("substring")` - Contains substring
- `starts("prefix")` - Starts with
- `ends("suffix")` - Ends with

#### Patterns
- `regex("pattern")` - Regular expression match
- `upperCase` - All uppercase (v1.1+)
- `lowerCase` - All lowercase (v1.1+)

#### Numeric
- `range(min, max)` - Numeric range (use `*` for unbounded)
- `length(n)` or `length(min, max)` - Character length
- `positiveInteger` - Non-negative integer

#### Content
- `empty` - Must be empty
- `notEmpty` - Must not be empty
- `unique` - Unique within column
- `identical` - All values must be identical (v1.1+)

#### Types
- `uri` - Valid URI
- `uuid4` - Version 4 UUID (lowercase)

#### Date/Time
- `xDate` - XML Schema date (yyyy-mm-dd)
- `xDateTime` - XML Schema datetime
- `xTime` - XML Schema time
- `ukDate` - UK date format (dd/mm/yyyy)

#### Combinators
- `expr1 or expr2` - Either expression
- `expr1 and expr2` - Both expressions

#### Conditionals
- `if(condition, true_expr, false_expr)`
- `switch((cond1, result1), (cond2, result2), default)` (v1.1+)

## Version Compatibility

| Feature | 1.0 | 1.1 | 1.2 |
|---------|-----|-----|-----|
| Core expressions | ✓ | ✓ | ✓ |
| `any()` | | ✓ | ✓ |
| `switch()` | | ✓ | ✓ |
| `concat()`, `noExt()` | | ✓ | ✓ |
| `upperCase`, `lowerCase` | | ✓ | ✓ |
| `identical` | | ✓ | ✓ |
| `uriDecode()` | | | ✓ |

## Development

```bash
# Install with dev dependencies
pip install -e ".[dev]"

# Run tests
pytest

# Run tests with coverage
pytest --cov=pyfonds
```

## References

- [CSV Schema 1.0 Specification](https://digital-preservation.github.io/csv-schema/csv-schema-1.0.html)
- [CSV Schema 1.1 Specification](https://digital-preservation.github.io/csv-schema/csv-schema-1.1.html)
- [CSV Schema 1.2 Specification](https://digital-preservation.github.io/csv-schema/csv-schema-1.2.html)
- [TNA CSV Validator (Java)](https://github.com/digital-preservation/csv-validator)

## License

[Mozilla Public License Version 2.0](https://www.mozilla.org/en-US/MPL/2.0/)
