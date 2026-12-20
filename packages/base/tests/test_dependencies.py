import asyncio
import inspect

import pytest
from concord.dependencies import (
    MissingDependencyError,
    dependency,
    inject,
    injected,
    provide,
)


class Database:
    pass


class Cache:
    pass


class DerivedDatabase(Database):
    pass


@inject
def use_dependencies(
    value: str,
    database: Database = injected(),  # noqa: B008
    *,
    cache: Cache = injected(),  # noqa: B008
    retries: int = 3,
):
    return value, database, cache, retries


@inject
async def use_database_async(database: Database = injected()):  # noqa: B008
    await asyncio.sleep(0)
    return database


def test_inject_resolves_marked_parameters_and_leaves_regular_defaults_alone():
    database = Database()
    cache = Cache()

    with provide({Database: database, Cache: cache, int: 99}):
        result = use_dependencies("value")

    assert result == ("value", database, cache, 3)


def test_explicit_arguments_override_provided_dependencies():
    provided_database = Database()
    provided_cache = Cache()
    explicit_database = Database()
    explicit_cache = Cache()

    with provide({Database: provided_database, Cache: provided_cache}):
        result = use_dependencies(
            "value",
            explicit_database,
            cache=explicit_cache,
            retries=5,
        )

    assert result == ("value", explicit_database, explicit_cache, 5)


def test_missing_injected_dependency_has_a_useful_error():
    with provide({Database: Database()}), pytest.raises(
        MissingDependencyError,
        match=r"missing dependency .*Cache.* parameter 'cache'",
    ):
        use_dependencies("value")


def test_provide_nests_overrides_and_restores_bindings_after_an_exception():
    outer_database = Database()
    inner_database = Database()
    cache = Cache()

    with provide({Database: outer_database, Cache: cache}):
        assert dependency(Database) is outer_database
        assert dependency(Cache) is cache

        with pytest.raises(RuntimeError, match="stop"), provide(
            {Database: inner_database}
        ):
            assert dependency(Database) is inner_database
            assert dependency(Cache) is cache
            raise RuntimeError("stop")

        assert dependency(Database) is outer_database
        assert dependency(Cache) is cache

    with pytest.raises(MissingDependencyError, match="Missing dependency"):
        dependency(Database)


def test_dependency_lookup_uses_the_exact_registered_type():
    database = DerivedDatabase()

    with provide({DerivedDatabase: database}), pytest.raises(
        MissingDependencyError, match="Database"
    ):
        dependency(Database)

    with provide({Database: database}):
        assert dependency(Database) is database


def test_inject_rejects_markers_without_type_annotations():
    with pytest.raises(TypeError, match="requires a type annotation"):

        @inject
        def invalid(value=injected()):  # noqa: B008
            return value


def test_inject_preserves_function_metadata_and_signature():
    signature = inspect.signature(use_dependencies)

    assert use_dependencies.__name__ == "use_dependencies"
    assert list(signature.parameters) == [
        "value",
        "database",
        "cache",
        "retries",
    ]
    assert signature.parameters["database"].default is injected()


def test_async_dependencies_resolve_when_the_coroutine_runs():
    database = Database()

    async def run():
        coroutine = use_database_async()
        with provide({Database: database}):
            return await coroutine

    assert asyncio.run(run()) is database


def test_asyncio_tasks_inherit_the_context_active_when_created():
    database = Database()

    async def run():
        with provide({Database: database}):
            task = asyncio.create_task(use_database_async())
        return await task

    assert asyncio.run(run()) is database
