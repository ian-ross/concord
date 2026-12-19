import json
from datetime import UTC, datetime

import concord.versions
from sqlalchemy import Column, ForeignKey, Table, UniqueConstraint
from sqlalchemy.orm import Mapped, declared_attr, mapped_column, relationship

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
    __table_args__ = (
        UniqueConstraint(
            'contents_key',
            name='uq_version_sets_contents_key',
        ),
    )

    id: Mapped[intpk]
    contents_key: Mapped[str] = mapped_column(nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        nullable=False, default=lambda: datetime.now(UTC)
    )
    versions: Mapped[list[Version]] = relationship(
        secondary=version_set_versions,
        back_populates='version_sets',
        passive_deletes=True,
    )

    @staticmethod
    def calc_contents_key(versions: concord.versions.Versions) -> str:
        """Return a stable database key for a set of component versions."""
        contents = sorted(
            (component.name, version)
            for component, version in versions.items()
        )
        return json.dumps(contents, separators=(',', ':'))


class VersionMixin:
    """Base class for models that are versioned."""

    version_set_id: Mapped[int] = mapped_column(
        ForeignKey('version_sets.id', ondelete='RESTRICT'),
        nullable=False,
    )

    @declared_attr
    def version_set(cls) -> Mapped[VersionSet]:
        return relationship(VersionSet)

    @property
    def versions(self) -> concord.versions.Versions:
        return concord.versions.Versions({
            item.component: item.version
            for item in self.version_set.versions
        })

    # May need to use this in queries to avoid detached instance errors:
    #
    # select(SceneList).options(
    #     selectinload(SceneList.version_set)
    #     .selectinload(VersionSet.versions)
    # )
