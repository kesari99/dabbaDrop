"""Create all tables that don't exist yet.

Run from the server/ folder:
    python -m app.database.create_tables

Note: create_all() only creates missing tables — it never alters or drops
existing ones. Use Alembic once the schema starts changing.
"""

import app.models  # noqa: F401  (registers every model on Base.metadata)
from app.database.base import Base
from app.database.session import engine


def create_tables() -> None:
    Base.metadata.create_all(bind=engine)


if __name__ == "__main__":
    create_tables()
    print("Tables:", ", ".join(sorted(Base.metadata.tables)))
