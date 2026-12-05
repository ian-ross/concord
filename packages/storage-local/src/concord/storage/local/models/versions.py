from datetime import datetime

import concord.versions
from sqlalchemy import ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base, intpk


class Version(Base):
    """Pydantic model representing a versioned component of the system."""
    __tablename__ = 'versions'

    id: Mapped[intpk]
    component: Mapped[concord.versions.VersionedComponent]
    version: Mapped[concord.versions.Version]
    version_set_id: Mapped[int] = mapped_column(ForeignKey('version_sets.id', ondelete='CASCADE'))
    version_set = relationship('VersionSet', back_populates='versions')


class VersionSet(Base):
    """Pydantic model representing a set of versions of various components."""
    __tablename__ = 'version_sets'

    id: Mapped[intpk]
    created_at: Mapped[datetime] = mapped_column(nullable=False)
    updated_at: Mapped[datetime] = mapped_column(nullable=False)
    versions = relationship(
        'Version',
        backref='version_set',
        cascade='all, delete',
        passive_deletes=True
    )
