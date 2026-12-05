from datetime import UTC, datetime

from concord.storage.local.implementation import Store
from concord.storage.local.models import Version as VersionModel
from concord.storage.local.models import VersionSet as VersionSetModel
from concord.storage.local.models.versions import version_set_versions
from concord.versions import Versions
from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import selectinload


def ensure_version(store: Store, version: Versions) -> VersionSetModel:
    requested_versions = dict(version.root)

    with store.session() as session:
        version_count = (
            select(func.count(version_set_versions.c.version_id))
            .where(
                version_set_versions.c.version_set_id == VersionSetModel.id
            )
            .correlate(VersionSetModel)
            .scalar_subquery()
        )
        matches = [
            select(version_set_versions.c.version_id)
            .join(
                VersionModel,
                VersionModel.id == version_set_versions.c.version_id,
            )
            .where(
                version_set_versions.c.version_set_id == VersionSetModel.id,
                VersionModel.component == component,
                VersionModel.version == value,
            )
            .correlate(VersionSetModel)
            .exists()
            for component, value in requested_versions.items()
        ]
        statement = (
            select(VersionSetModel)
            .options(selectinload(VersionSetModel.versions))
            .where(version_count == len(requested_versions), *matches)
            .order_by(VersionSetModel.id)
            .limit(1)
        )
        version_set = session.scalar(statement)
        if version_set is not None:
            return version_set

        version_conditions = [
            and_(
                VersionModel.component == component,
                VersionModel.version == value,
            )
            for component, value in requested_versions.items()
        ]
        existing_versions = (
            session.scalars(
                select(VersionModel).where(or_(*version_conditions))
            ).all()
            if version_conditions
            else []
        )
        version_models = {
            (existing.component, existing.version): existing
            for existing in existing_versions
        }
        for component, value in requested_versions.items():
            key = (component, value)
            if key not in version_models:
                version_models[key] = VersionModel(
                    component=component,
                    version=value,
                )

        now = datetime.now(UTC)
        version_set = VersionSetModel(
            created_at=now,
            updated_at=now,
            versions=list(version_models.values()),
        )
        session.add(version_set)
        session.commit()
        session.refresh(version_set)
        # Load the collection before the session closes so the returned model
        # can be inspected without another database query.
        list(version_set.versions)
        return version_set
