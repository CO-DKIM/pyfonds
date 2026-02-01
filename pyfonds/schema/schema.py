"""Schema object model."""

from dataclasses import dataclass, field
from typing import List, Literal, Optional

from ..parser.ast import Expression


@dataclass
class GlobalDirectives:
    """Global directives that control CSV processing."""
    separator: str = ","
    quoted: bool = False
    total_columns: Optional[int] = None
    permit_empty: bool = False
    no_header: bool = False
    ignore_column_name_case: bool = False


@dataclass
class ColumnDirectives:
    """Per-column directives that modify validation behavior."""
    optional: bool = False
    match_is_false: bool = False
    ignore_case: bool = False
    warning: bool = False


@dataclass
class ColumnDefinition:
    """Definition of a single column in the schema."""
    name: str  # Column name or numeric index (as string for @noHeader)
    rules: List[Expression] = field(default_factory=list)
    directives: ColumnDirectives = field(default_factory=ColumnDirectives)

    @property
    def is_numeric_index(self) -> bool:
        """Check if this column uses a numeric index (for @noHeader)."""
        return self.name.isdigit()


@dataclass
class Schema:
    """A parsed CSV Schema."""
    version: Literal["1.0", "1.1", "1.2"]
    global_directives: GlobalDirectives = field(default_factory=GlobalDirectives)
    columns: List[ColumnDefinition] = field(default_factory=list)

    def get_column_by_name(self, name: str) -> Optional[ColumnDefinition]:
        """Get a column definition by name."""
        search_name = name.lower() if self.global_directives.ignore_column_name_case else name
        for col in self.columns:
            col_name = col.name.lower() if self.global_directives.ignore_column_name_case else col.name
            if col_name == search_name:
                return col
        return None

    def get_column_by_index(self, index: int) -> Optional[ColumnDefinition]:
        """Get a column definition by index (0-based)."""
        if 0 <= index < len(self.columns):
            return self.columns[index]
        return None

    def validate_structure(self) -> List[str]:
        """Validate the schema structure and return any errors."""
        errors = []

        # Check mutual exclusivity of @noHeader and @ignoreColumnNameCase
        if self.global_directives.no_header and self.global_directives.ignore_column_name_case:
            errors.append("@noHeader and @ignoreColumnNameCase are mutually exclusive")

        # Check total_columns matches column count if specified
        if self.global_directives.total_columns is not None:
            if self.global_directives.total_columns != len(self.columns):
                errors.append(
                    f"@totalColumns is {self.global_directives.total_columns} but "
                    f"{len(self.columns)} columns defined"
                )

        return errors
