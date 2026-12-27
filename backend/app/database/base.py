from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """Kelas dasar untuk seluruh model tabel SQLAlchemy 2.0 agar terbaca oleh Alembic."""

    pass
