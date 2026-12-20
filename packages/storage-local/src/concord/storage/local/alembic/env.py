import os
from logging.config import fileConfig
from pathlib import Path

import concord.storage.local.models
from alembic import context
from concord.config import SystemConfig
from concord.storage.local.models.types import AreaInfoJSON, TimeListJSON
from geoalchemy2 import alembic_helpers
from sqlalchemy import create_engine, pool

# this is the Alembic Config object, which provides
# access to the values within the .ini file in use.
config = context.config

# Interpret the config file for Python logging.
# This line sets up loggers basically.
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# add your model's MetaData object here
# for 'autogenerate' support
# from myapp import mymodel
# target_metadata = mymodel.Base.metadata
target_metadata = concord.storage.local.models.Base.metadata

# Read system configuration from configuration file whose path is given in the
# CONCORD_CONFIG environment variable and use it to construct a local storage
# configuration that can be used to build a database URL.
migration_config = SystemConfig.from_toml(
    Path(os.environ['CONCORD_CONFIG'])
)


# Exclude PostGIS spatial_ref_sys table from migrations. (Other PostGIS
# entities are implemented as views, so Alembic normally won't touch them.)
def include_object(obj, name, type_, reflected, compare_to):
    if (
        type_ == 'table' and reflected and compare_to is None and
        name == 'spatial_ref_sys' and obj.schema in (None, 'public')
    ):
        return False
    return alembic_helpers.include_object(
        obj, name, type_, reflected, compare_to
    )


def render_item(type_, obj, autogen_context):
    if type_ == 'type' and isinstance(obj, TimeListJSON):
        autogen_context.imports.add(
            'from concord.storage.local.models.types import TimeListJSON'
        )
        return "TimeListJSON()"
    if type_ == 'type' and isinstance(obj, AreaInfoJSON):
        autogen_context.imports.add(
            'from concord.storage.local.models.types import AreaInfoJSON'
        )
        return "AreaInfoJSON()"
    return alembic_helpers.render_item(type_, obj, autogen_context)


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode.

    This configures the context with just a URL
    and not an Engine, though an Engine is acceptable
    here as well.  By skipping the Engine creation
    we don't even need a DBAPI to be available.

    Calls to context.execute() here emit the given string to the
    script output.

    """
    context.configure(
        url=migration_config.storage.local.db_url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={'paramstyle': 'named'},
        include_object=include_object,
        render_item=render_item,
        process_revision_directives=alembic_helpers.writer
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode.

    In this scenario we need to create an Engine
    and associate a connection with the context.

    """
    connectable = create_engine(
        migration_config.storage.local.db_url,
        poolclass=pool.NullPool
    )

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            include_object=include_object,
            render_item=render_item,
            process_revision_directives=alembic_helpers.writer
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
