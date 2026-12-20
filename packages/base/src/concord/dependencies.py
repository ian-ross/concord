"""Lightweight, context-local dependency injection by type.

This module allows functions to declare dependencies that can either be
supplied explicitly by the caller or resolved implicitly from a surrounding
context. The intention is to allow functions to be used independently as part
of the Concord toolkit, while avoiding the need to pass common dependencies
through multiple layers of application code.

# Usage

Decorate a function with `@inject` and mark injectable parameters using
`injected()` as their default value. The type annotation of each such parameter
determines the key used to look up its dependency.

```
    @inject
    def list_scenes(
        platform: str,
        day: date,
        transit_finder: TransitFinder = injected(),
        laads: LAADSClient = injected(),
    ) -> list[Scene]:
        ...
```

The function can be called normally with explicit arguments, independently of
any dependency context. This is how toolkit users will use the function in most
cases.

```
    scenes = list_scenes("NOAA-20", day, finder, client)
```

Alternatively, establish a dependency context using `provide()`, passing a
mapping from types to instances.

```
    with provide({TransitFinder: finder, LAADSClient: client}):
        scenes = list_scenes("NOAA-20", day)
```

The context is dynamically scoped. It is available to any decorated function
called directly or indirectly within the `with` block.

Explicit arguments always take precedence over injected dependencies, whether
supplied positionally or by keyword.

```
    with provide({TransitFinder: finder, LAADSClient: client}):
        scenes = list_scenes("NOAA-20", day, laads=other_client)
```

Contexts can be nested. An inner context inherits all the bindings of its
parent and can add or override individual bindings.

```
    with provide({LAADSClient: client}):
        for platform in platforms:
            finder = make_transit_finder(platform)
            with provide({TransitFinder: finder}):
                scenes = list_scenes(platform, day)
```

Exiting a context restores the previous bindings, including when an exception
is raised.

# Dependency resolution

Only parameters explicitly marked with `injected()` participate in dependency
injection. All other parameters retain their normal Python calling semantics.

Dependencies are looked up by exact type annotation, independently of the
parameter name. No subclass matching or automatic construction of dependencies
is performed. To supply an implementation of an abstract base class, register
the instance under the abstract base class used in the parameter annotation.

If an injectable argument is omitted and no corresponding binding exists in the
current context, `MissingDependencyError` is raised.

Type annotations are resolved at decoration time using
`typing.get_type_hints()` and must therefore be available at runtime.

# Concurrency

Both synchronous and asynchronous functions are supported. The same `provide()`
context manager can be used in synchronous and asynchronous code.

Dependency bindings are stored in a `contextvars.ContextVar`. Newly created
asyncio tasks inherit the current bindings by default. Subsequent changes to
bindings in one task do not affect other tasks.

For asynchronous functions, dependencies are resolved when the coroutine starts
executing, using the context active at that point.

Context isolation applies to bindings only. The underlying dependency instances
may be shared between tasks and must support the intended pattern of concurrent
access.

# Resource management

The caller is responsible for constructing dependencies and managing their
lifetimes. Entering and leaving a dependency context only establishes and
restores bindings. It does not open, close or otherwise manage the resources
associated with dependency instances.

```
    async with LAADSClient(...) as client:
        with provide({LAADSClient: client}):
            await process_scenes()
```

# Static typing

Decorated functions retain their original signatures and type annotations.
Injectable parameters have their declared types within the function body and
can be omitted at the call site.

The availability of dependencies and the correspondence between registered
types and instances are not checked statically.
"""

import inspect
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps
from typing import Any, ParamSpec, TypeVar, cast, get_type_hints

P = ParamSpec('P')
R = TypeVar('R')


class MissingDependencyError(LookupError):
    """A required dependency is missing from the current context."""


class _Injected:
    def __repr__(self) -> str:
        return 'injected()'


_INJECTED = _Injected()

_dependencies: ContextVar[Mapping[type, Any]] = ContextVar(
    'dependencies', default={}
)


def injected() -> Any:
    """Mark a parameter for type-based dependency injection."""
    return _INJECTED


@contextmanager
def provide(dependencies: Mapping[type, Any]) -> Iterator[None]:
    """Establish or extend the current dependency context."""
    token = _dependencies.set({
        **_dependencies.get(),
        **dependencies,
    })

    try:
        yield
    finally:
        _dependencies.reset(token)


def inject(func: Callable[P, R]) -> Callable[P, R]:
    """Inject omitted, explicitly marked arguments by type."""
    signature = inspect.signature(func)
    hints = get_type_hints(func)

    injectable: dict[str, type] = {}

    for name, param in signature.parameters.items():
        if param.default is not _INJECTED:
            continue

        if name not in hints:
            raise TypeError(
                f'{func.__qualname__}(): injectable parameter '
                f'{name!r} requires a type annotation'
            )

        injectable[name] = hints[name]

    def resolve(
        args: tuple[Any, ...],
        kwargs: dict[str, Any],
    ) -> inspect.BoundArguments:
        bound = signature.bind(*args, **kwargs)
        dependencies = _dependencies.get()

        for name, key in injectable.items():
            if name in bound.arguments:
                continue

            try:
                bound.arguments[name] = dependencies[key]
            except KeyError:
                raise MissingDependencyError(
                    f'{func.__qualname__}(): missing dependency '
                    f'{key!r} for parameter {name!r}'
                ) from None

        return bound

    if inspect.iscoroutinefunction(func):

        @wraps(func)
        async def async_wrapper(
            *args: P.args,
            **kwargs: P.kwargs,
        ) -> Any:
            bound = resolve(args, kwargs)
            return await func(*bound.args, **bound.kwargs)

        return cast(Callable[P, R], async_wrapper)

    @wraps(func)
    def sync_wrapper(
        *args: P.args,
        **kwargs: P.kwargs,
    ) -> R:
        bound = resolve(args, kwargs)
        return func(*bound.args, **bound.kwargs)

    return sync_wrapper


T = TypeVar('T')


def dependency(key: type[T]) -> T:
    """Retrieve a dependency from the current context."""
    try:
        return _dependencies.get()[key]
    except KeyError:
        raise MissingDependencyError(
            f'Missing dependency {key!r}'
        ) from None
