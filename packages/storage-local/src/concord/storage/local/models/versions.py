from datetime import datetime

import concord.versions
from sqlalchemy import Column, ForeignKey, Table, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base, intpk

version_set_versions = Table(
    'version_set_versions',
    Base.metadata,
    Column(
        'version_set_id',
        ForeignKey('version_sets.id', ondelete='CASCADE'),
        primary_key=True,
    ),
    Column(
        'version_id',
        ForeignKey('versions.id', ondelete='CASCADE'),
        primary_key=True,
    ),
)


class Version(Base):
    """Database model for a versioned component of the system."""
    __tablename__ = 'versions'
    __table_args__ = (UniqueConstraint('component', 'version'),)

    id: Mapped[intpk]
    component: Mapped[concord.versions.VersionedComponent]
    version: Mapped[concord.versions.Version]
    version_sets: Mapped[list['VersionSet']] = relationship(
        secondary=version_set_versions,
        back_populates='versions',
        passive_deletes=True,
    )


class VersionSet(Base):
    """Database model for a set of component versions."""
    __tablename__ = 'version_sets'

    id: Mapped[intpk]
    created_at: Mapped[datetime] = mapped_column(nullable=False)
    updated_at: Mapped[datetime] = mapped_column(nullable=False)
    versions: Mapped[list[Version]] = relationship(
        secondary=version_set_versions,
        back_populates='version_sets',
        passive_deletes=True,
    )
