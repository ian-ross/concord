import os
from collections.abc import Iterator
from uuid import uuid4

import pytest
from sqlalchemy import Engine, create_engine
from sqlalchemy.exc import SQLAlchemyError


def _database_url():
    if url := os.environ.get("CONCORD_TEST_DATABASE_URL"):
        return url

    pytest.skip(
        "Set CONCORD_TEST_DATABASE_URL to run PostgreSQL tests"
    )


@pytest.fixture
def postgres_engine() -> Iterator[Engine]:
    database_url = _database_url()
    admin_engine = create_engine(database_url)

    try:
        with admin_engine.connect():
            pass
    except SQLAlchemyError as error:
        admin_engine.dispose()
        pytest.skip(f"PostgreSQL is not available: {error}")

    schema = f"concord_test_{uuid4().hex}"
    with admin_engine.begin() as connection:
        connection.exec_driver_sql(f'CREATE SCHEMA "{schema}"')

    base_engine = create_engine(database_url)
    engine = base_engine.execution_options(schema_translate_map={None: schema})

    try:
        yield engine
    finally:
        base_engine.dispose()
        with admin_engine.begin() as connection:
            connection.exec_driver_sql(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE')
        admin_engine.dispose()
