"""The warning type of the projection (SPEC 9.4)."""


class Warn(str):
    """A warning that is its own text and also says what happened: `kind`, `year` and `data` (Decimal figures, names), so a
    view never parses the string. Equal to the plain string it replaces."""

    def __new__(cls, text: str, kind: str, year: int, data: dict | None = None):
        self = super().__new__(cls, text)
        self.kind, self.year, self.data = kind, year, data or {}
        return self

    def __getnewargs__(self):  # copy and pickle
        return str(self), self.kind, self.year, self.data
