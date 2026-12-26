# Copyright (C) 2026 AGI Capital
"""
Strategy Catalog
================
*Created on 2026-12-23 by bari_is*
*Copyright (C) 2026 AGI Capital*
*For COPYING and LICENSE details, please refer to the LICENSE file*

Discover trading strategies in the package and in trusted external
directories. Python and MCP callers use the same identifiers to inspect
requirements and create configured strategy instances.
"""

import os
import sys
from collections.abc import Iterator
from dataclasses import dataclass
from functools import cache
from importlib import import_module
from importlib.machinery import ModuleSpec
from importlib.util import module_from_spec
from inspect import Parameter, isabstract, isclass, signature
from types import ModuleType
from typing import get_args
from uuid import uuid4

from agi.backtest import ParamSchema, ParamSpec, RequirementsError, Strategy

from agi.engineer import strategies

ParameterValue = bool | int | float | str | None
EXTRA_PATHS: list[str] = []


@dataclass(frozen=True)
class StrategyDescription:
    """Describe a discovered strategy without creating an account or running it.

    Attributes
    ----------
    id : str
        Catalog identifier derived from the module path.
    name : str
        Python class name of the concrete strategy.
    category : str
        Dotted category path preceding the module name. Files directly
        inside an extra directory use the category ``external``.
    frequency : str or None
        Required bar interval, or None if the strategy has no restriction.
    instruments : int or None
        Required number of symbols per run, or None for any nonempty selection.
    parameters : tuple[ParamSpec, ...]
        Constructor inputs in signature order, including defaults and bounds.
    """

    id: str
    name: str
    category: str
    frequency: str | None
    instruments: int | None
    parameters: tuple[ParamSpec, ...]


def constructor_parameters(strategy: type[Strategy]) -> tuple[ParamSpec, ...]:
    """Read scalar keyword arguments and defaults directly from the strategy.

    Parameters
    ----------
    strategy : type[Strategy]
        Strategy class with typed constructor arguments. Optional
        ``parameter_minimums`` supply lower bounds by argument name.

    Returns
    -------
    tuple[ParamSpec, ...]
        Engine parameter specifications in constructor order. A strategy
        that inherits the base constructor exposes no catalog parameters.
    """
    if strategy.__init__ is Strategy.__init__:
        return ()
    minimums = getattr(strategy, "parameter_minimums", {})
    specs = []
    for arg in signature(strategy, eval_str=True).parameters.values():
        types = get_args(arg.annotation) or (arg.annotation,)
        required = arg.default is Parameter.empty
        specs.append(
            ParamSpec(
                name=arg.name,
                type=types[0].__name__,
                nullable=type(None) in types,
                required=required,
                default=None if required else arg.default,
                min=minimums.get(arg.name),
            )
        )
    return tuple(specs)


def set_strategy_paths(*directories: str) -> None:
    """Replace this process's additional strategy directories, keeping the packaged strategies.

    Parameters
    ----------
    *directories : str
        Trusted directories containing strategy modules. Relative paths
        are resolved immediately and equivalent paths are scanned once.
        Omit all arguments to restore the packaged strategies alone.

    Raises
    ------
    ValueError
        If a supplied path is empty or does not identify a directory.
        In this case the previous directory selection remains active.

    Notes
    -----
    Configure paths before starting a server or a batch. Discovery imports
    Python code from these directories. Changing the paths clears class and
    description lookups but does not reload previously imported modules.
    """
    paths = []
    seen = {os.path.normcase(os.path.realpath(root)) for root in strategies.__path__}
    for directory in directories:
        root = os.path.realpath(os.path.expanduser(directory))
        if not directory or not os.path.isdir(root):
            raise ValueError(f"Expected an existing strategy directory, got {directory!r}.")
        key = os.path.normcase(root)
        if key not in seen:
            paths.append(root)
            seen.add(key)
    EXTRA_PATHS[:] = paths
    strategy_class.cache_clear()
    describe_strategy.cache_clear()


@cache
def external_package(root: str) -> str:
    """Give each root its own Python namespace for relative imports and shared category names.

    Parameters
    ----------
    root : str
        Absolute path to a trusted strategy directory. Repeated lookups of
        the same path reuse its import namespace.

    Returns
    -------
    str
        The package name for this directory in the current interpreter.
    """
    spec = ModuleSpec(f"_agi_strategies_{uuid4().hex}", loader=None, is_package=True)
    spec.submodule_search_locations = [root]
    sys.modules[spec.name] = module_from_spec(spec)
    return spec.name


def strategy_modules(root: str, package: str) -> Iterator[tuple[str, ModuleType]]:
    """Import public files from one configured root.

    Parameters
    ----------
    root : str
        Directory containing category folders and, for external sources,
        optionally strategy files directly at the root.
    package : str
        Import namespace associated with this directory.

    Yields
    ------
    tuple[str, ModuleType]
        Stable catalog ID and the module loaded within its own package.
    """
    for directory, folders, files in os.walk(root):
        folders[:] = sorted(name for name in folders if name.isidentifier() and not name.startswith("_"))
        if directory == root and package == strategies.__name__:
            continue
        category = os.path.relpath(directory, root).replace(os.sep, ".")
        for filename in sorted(files):
            name, extension = os.path.splitext(filename)
            if extension != ".py" or name.startswith("_") or not name.isidentifier():
                continue
            relative = name if directory == root else f"{category}.{name}"
            strategy_id = f"external.{name}" if directory == root else relative
            yield strategy_id, import_module(f"{package}.{relative}")


def discover_strategies() -> dict[str, type[Strategy]]:
    """Find public strategy classes defined in category modules.

    Returns
    -------
    dict[str, type[Strategy]]
        Classes keyed by their path within the package or an additional directory.

    Raises
    ------
    ValueError
        If a file defines multiple public concrete strategies or distinct
        modules produce the same strategy ID.

    Notes
    -----
    Discovery skips private names, abstract classes and re-exports.
    Import errors in a discovered module propagate to the caller.
    """
    catalog = {}
    roots = [(root, strategies.__name__) for root in strategies.__path__]
    roots.extend((root, external_package(root)) for root in EXTRA_PATHS)
    for root, package in roots:
        for strategy_id, module in strategy_modules(root, package):
            for cls in vars(module).values():
                if not isclass(cls) or cls.__module__ != module.__name__ or cls.__name__.startswith("_"):
                    continue
                if not issubclass(cls, Strategy) or isabstract(cls):
                    continue
                previous = catalog.get(strategy_id)
                if previous is not None and previous is not cls:
                    if previous.__module__ == module.__name__:
                        raise ValueError(f"{strategy_id} defines multiple strategies. Use one public Strategy subclass per file.")
                    raise ValueError(f"Duplicate strategy ID {strategy_id!r}. Rename one of the files or its category.")
                catalog[strategy_id] = cls
    return catalog


def list_strategies() -> list[str]:
    """Discover strategies, including files added since the last call.

    Returns
    -------
    list[str]
        Module identifiers in alphabetical order.
    """
    return sorted(discover_strategies())


@cache
def strategy_class(strategy_id: str) -> type[Strategy]:
    """Resolve a discovered ID without importing a caller-supplied path.

    Parameters
    ----------
    strategy_id : str
        Dotted identifier returned by ``list_strategies``.

    Returns
    -------
    type[Strategy]
        The registered class without constructing a strategy.

    Raises
    ------
    ValueError
        If the ID is absent from the catalog.
    """
    catalog = discover_strategies()
    if strategy_id not in catalog:
        raise ValueError(f"Unknown strategy {strategy_id!r}. Expected one of {sorted(catalog)}.")
    return catalog[strategy_id]


@cache
def describe_strategy(strategy_id: str) -> StrategyDescription:
    """Inspect a strategy without constructing it.

    Parameters
    ----------
    strategy_id : str
        Identifier of a discovered strategy, such as ``statarb.sevenfive``.

    Returns
    -------
    StrategyDescription
        Input requirements and parameter defaults for this ID.
    """
    strategy = strategy_class(strategy_id)
    return StrategyDescription(
        id=strategy_id,
        name=strategy.__name__,
        category=strategy_id.rsplit(".", 1)[0],
        frequency=getattr(strategy, "required_frequency", None),
        instruments=getattr(strategy, "required_instruments", None),
        parameters=constructor_parameters(strategy),
    )


def create_strategy(strategy_id: str, **parameters: ParameterValue) -> Strategy:
    """Validate supplied parameters against the engine schema.

    Parameters
    ----------
    strategy_id : str
        Identifier of a strategy in the active catalog.
    **parameters : ParameterValue
        Scalar constructor arguments. Omit optional arguments to use the
        strategy's defaults. Constructor checks still apply to combinations
        of otherwise valid arguments.

    Returns
    -------
    Strategy
        A fresh instance using constructor defaults for omitted arguments.

    Raises
    ------
    RequirementsError
        If a parameter name, type or bound is invalid.

    Notes
    -----
    If an argument has no matching instance attribute, the catalog
    records its value or default in ``instance.config.params`` unless
    the strategy already recorded a value there.
    """
    strategy = strategy_class(strategy_id)
    specs = describe_strategy(strategy_id).parameters
    issues = ParamSchema(specs).validate(parameters)
    if issues:
        raise RequirementsError(issues)
    instance = strategy(**parameters)
    for spec in specs:
        if not hasattr(instance, spec.name):
            instance.config.params.setdefault(spec.name, parameters.get(spec.name, spec.default))
    return instance
