import sqlite3  # expect: ARCH001
from app.infrastructure.db import Session  # expect: ARCH001  # pyright: ignore[reportMissingImports]  # deliberate layer violation; module absent by design
from ..api import routes  # expect: ARCH001  # pyright: ignore[reportMissingImports]  # deliberate layer violation; module absent by design


class Order:
    pass
