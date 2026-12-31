"""Shared base for all database models."""

from datetime import datetime
from enum import StrEnum

from sqlalchemy import BigInteger, DateTime, Enum, MetaData, Text, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

# Predictable constraint names, so later migrations can refer to them.
NAMING_CONVENTION = {
    "pk": "pk_%(table_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ix": "ix_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
}


class Base(DeclarativeBase):
    """Parent of every model. Its metadata describes the whole schema."""

    metadata = MetaData(naming_convention=NAMING_CONVENTION)
    # Which PostgreSQL type each Python type becomes.
    type_annotation_map = {
        int: BigInteger,
        str: Text,
        datetime: DateTime(timezone=True),
    }
    # Fetch database-generated values as part of each INSERT and UPDATE. Async
    # code cannot load them later just by reading the attribute.
    __mapper_args__ = {"eager_defaults": True}


class TimestampMixin:
    """Adds created_at and updated_at columns."""

    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    # onupdate is applied by SQLAlchemy, so hand-written SQL must set it itself.
    updated_at: Mapped[datetime] = mapped_column(
        server_default=func.now(), onupdate=func.now()
    )


def text_enum(enum: type[StrEnum], name: str) -> Enum:
    """Store an enum as text with a CHECK constraint listing the allowed values.

    PostgreSQL also has its own enum types, but values are hard to remove from
    them. A CHECK constraint can simply be replaced in a migration.
    """
    return Enum(
        enum,
        name=name,
        native_enum=False,
        create_constraint=True,
        length=20,
        values_callable=lambda members: [member.value for member in members],
    )
