"""A small HTML table reader for the reference pages that the validation suite downloads.

CCCBDB pages leave many cells unclosed (``<TD>`` with no ``</TD>``), so a cell also ends at
the next cell, row or table tag. A ``<div title="...">`` before a table names it, which is how
CCCBDB labels its boxes.
"""

from dataclasses import dataclass, field
from html.parser import HTMLParser


@dataclass
class Table:
    title: str | None
    rows: list[list[str]] = field(default_factory=list)


class _TableReader(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.tables: list[Table] = []
        self.open: list[Table] = []
        self._cell: list[str] | None = None
        self._title: str | None = None

    def handle_starttag(self, tag, attrs):
        if tag == "div":
            title = dict(attrs).get("title")
            if title:
                self._title = title
        elif tag == "table":
            self.end_cell()
            self.open.append(Table(self._title))
            self._title = None  # a title names only the table that follows it
        elif tag == "tr" and self.open:
            self.end_cell()
            self.open[-1].rows.append([])
        elif tag in ("td", "th") and self.open:
            self.end_cell()
            if not self.open[-1].rows:
                self.open[-1].rows.append([])
            self._cell = []

    def handle_endtag(self, tag):
        if tag in ("td", "th", "tr"):
            self.end_cell()
        elif tag == "table" and self.open:
            self.end_cell()
            self.tables.append(self.open.pop())

    def handle_data(self, data):
        if self._cell is not None:
            self._cell.append(data)

    def end_cell(self) -> None:
        if self._cell is not None and self.open:
            self.open[-1].rows[-1].append(" ".join("".join(self._cell).split()))
        self._cell = None


def read_tables(html: str) -> list[Table]:
    """Return every table in ``html`` in the order it closes, each row as a list of cell texts
    with runs of whitespace collapsed to one space."""
    reader = _TableReader()
    reader.feed(html)
    reader.close()
    while reader.open:  # a table the page never closed
        reader.end_cell()
        reader.tables.append(reader.open.pop())
    return reader.tables
