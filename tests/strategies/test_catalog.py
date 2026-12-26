# Copyright (C) 2026 AGI Capital
"""
Strategy Catalog Tests
======================
*Created on 2026-12-23 by bari_is*
*Copyright (C) 2026 AGI Capital*
*For COPYING and LICENSE details, please refer to the LICENSE file*

Verify that Python and MCP discover strategies from trusted directories.
Check that changing directories refreshes lookups and that ambiguous
strategy identifiers fail clearly.
"""

import asyncio
import os
from collections.abc import Iterator
from textwrap import dedent

import pytest
from mcp.server.fastmcp import FastMCP
from mcp.shared.memory import create_connected_server_and_client_session

from agi.engineer import strategies
from agi.engineer.mcp import register_tools

pytestmark = pytest.mark.usefixtures("reset_strategy_paths")


def write_module(directory: str, filename: str, source: str) -> None:
    """Write a temporary strategy or support module for discovery.

    Parameters
    ----------
    directory : str
        Existing directory in the temporary strategy tree.
    filename : str
        Python module filename, including the extension.
    source : str
        Python source with any common indentation removed before writing.
    """
    with open(os.path.join(directory, filename), "w", encoding="utf-8") as file:
        print(dedent(source), file=file)


@pytest.fixture
def reset_strategy_paths() -> Iterator[None]:
    """Restore packaged strategy discovery after each catalog test.

    Yields
    ------
    None
        Control to the test while its extra directories are configured.
    """
    yield
    strategies.set_strategy_paths()


def test_new_category_discovered_by_running_server(tmp_path: os.PathLike[str]) -> None:
    """Discover and execute a strategy added after the MCP server starts.

    Parameters
    ----------
    tmp_path : os.PathLike[str]
        Isolated directory for the test's strategy modules.
    """
    strategies.set_strategy_paths(os.fspath(tmp_path))

    async def workflow() -> None:
        """Compare live catalog listings and backtest the newly discovered class."""
        server = FastMCP("Discovery")
        register_tools(server)
        async with create_connected_server_and_client_session(server) as client:
            before = (await client.call_tool("strategy_list")).structuredContent["result"]
            assert {"statarb.sevenfive", "other.monkey"} <= set(before)
            category = os.path.join(tmp_path, "research")
            os.mkdir(category)
            write_module(
                category,
                "entry.py",
                """
                    from abc import ABC, abstractmethod
                    from agi.backtest import Strategy
                    from agi.engineer.strategies.other import Monkey

                    class AbstractEntry(Strategy, ABC):
                        @abstractmethod
                        def on_bar(self, ctx): ...

                    class _Helper(Strategy):
                        pass

                    class Entry(AbstractEntry):
                        def __init__(self, *, size: float = 0.25):
                            super().__init__()
                            self.position_size = size

                        def on_bar(self, ctx):
                            if ctx.is_flat:
                                self.enter_long(size_frac=self.position_size)
                """,
            )
            after = (await client.call_tool("strategy_list")).structuredContent["result"]
            assert after == sorted([*before, "research.entry"])
            info = strategies.describe_strategy("research.entry")
            assert info.category == "research"
            assert info.name == "Entry"
            assert info.parameters[0].default == pytest.approx(0.25)
            assert strategies.create_strategy(info.id, size=0.4).position_size == pytest.approx(0.4)
            request = {"provider": "synthetic", "symbols": ["MSFT"], "start": "2025-02-03", "end": "2025-02-14"}
            prices = await client.call_tool("data_fetch_ohlcv", request)
            response = await client.call_tool(
                "backtest_run",
                {
                    "dataset_id": prices.structuredContent["dataset_id"],
                    "strategies": [{"id": info.id, "parameters": {"size": 0.4}}],
                    "config": {},
                },
            )
            assert not response.isError, response.content
            row = response.structuredContent["summary"][0]
            assert row["strategy"] == info.id
            assert row["parameters"] == {"size": 0.4}
            assert row["trades"] == 1

    asyncio.run(workflow())


def test_direct_lookup_skips_helpers_and_aliases(tmp_path: os.PathLike[str]) -> None:
    """Verify direct lookup without loading private helpers or listing re-exports.

    Parameters
    ----------
    tmp_path : os.PathLike[str]
        Isolated directory for the test's strategy modules.
    """
    strategies.set_strategy_paths(os.fspath(tmp_path))
    category = os.path.join(tmp_path, "experimental")
    os.mkdir(category)
    write_module(category, "_support.py", "raise RuntimeError('Private modules must not be imported')")
    write_module(category, "idle.py", "from agi.backtest import Strategy\nclass Idle(Strategy): pass")
    write_module(category, "exports.py", "from .idle import Idle")
    assert strategies.describe_strategy("experimental.idle").parameters == ()
    assert type(strategies.create_strategy("experimental.idle")).__name__ == "Idle"
    assert "experimental.exports" not in strategies.list_strategies()


def test_ambiguous_module_names_the_conflict(tmp_path: os.PathLike[str]) -> None:
    """Require a diagnostic naming the module that defines two concrete strategies.

    Parameters
    ----------
    tmp_path : os.PathLike[str]
        Isolated directory for the test's strategy modules.
    """
    strategies.set_strategy_paths(os.fspath(tmp_path))
    category = os.path.join(tmp_path, "ambiguous")
    os.mkdir(category)
    write_module(category, "pair.py", "from agi.backtest import Strategy\nclass Long(Strategy): pass\nclass Short(Strategy): pass")
    with pytest.raises(ValueError, match=r"ambiguous\.pair defines multiple strategies"):
        strategies.list_strategies()


def test_extra_directories_can_extend_the_same_package_category(tmp_path: os.PathLike[str]) -> None:
    """Check that roots sharing a category resolve their own relative imports.

    Parameters
    ----------
    tmp_path : os.PathLike[str]
        Isolated directory for the test's strategy modules.
    """
    first = os.path.join(tmp_path, "first folder")
    second = os.path.join(tmp_path, "second")
    for root, name in ((first, "alpha"), (second, "beta")):
        category = os.path.join(root, "statarb")
        os.makedirs(category)
        write_module(category, "_defaults.py", f"NAME = {name!r}")
        write_module(
            category, name + ".py", "from agi.backtest import Strategy\nfrom ._defaults import NAME\nclass Test(Strategy): label = NAME"
        )
    write_module(first, "single.py", "from agi.backtest import Strategy\nclass Single(Strategy): pass")
    strategies.set_strategy_paths(first, second, os.path.join(first, "."))
    assert {"statarb.alpha", "statarb.beta", "statarb.sevenfive", "external.single"} <= set(strategies.list_strategies())
    assert strategies.create_strategy("statarb.alpha").label == "alpha"
    assert strategies.create_strategy("statarb.beta").label == "beta"
    assert strategies.describe_strategy("external.single").category == "external"


def test_replacing_and_clearing_paths_invalidates_cached_lookups(tmp_path: os.PathLike[str]) -> None:
    """Verify that replacing a directory changes the class behind a cached ID.

    Parameters
    ----------
    tmp_path : os.PathLike[str]
        Isolated directory for the test's strategy modules.
    """
    for name in ("First", "Second"):
        root = os.path.join(tmp_path, name)
        os.mkdir(root)
        write_module(root, "entry.py", f"from agi.backtest import Strategy\nclass {name}(Strategy): pass")
        strategies.set_strategy_paths(root)
        assert strategies.describe_strategy("external.entry").name == name
        assert type(strategies.create_strategy("external.entry")).__name__ == name
    strategies.set_strategy_paths()
    with pytest.raises(ValueError, match="Unknown strategy"):
        strategies.describe_strategy("external.entry")
    with pytest.raises(ValueError, match="Unknown strategy"):
        strategies.create_strategy("external.entry")


def test_extra_paths_cannot_shadow_builtins(tmp_path: os.PathLike[str]) -> None:
    """Reject an external module that claims an existing packaged strategy ID.

    Parameters
    ----------
    tmp_path : os.PathLike[str]
        Isolated directory for the test's strategy modules.
    """
    strategies.describe_strategy("other.monkey")
    category = os.path.join(tmp_path, "other")
    os.mkdir(category)
    write_module(category, "monkey.py", "from agi.backtest import Strategy\nclass Duplicate(Strategy): pass")
    strategies.set_strategy_paths(os.fspath(tmp_path))
    with pytest.raises(ValueError, match=r"Duplicate strategy ID 'other\.monkey'"):
        strategies.create_strategy("other.monkey")


def test_invalid_directory_does_not_replace_valid_paths(tmp_path: os.PathLike[str]) -> None:
    """Preserve the previous search paths when a directory argument fails validation.

    Parameters
    ----------
    tmp_path : os.PathLike[str]
        Isolated directory for the test's strategy modules.
    """
    root = os.fspath(tmp_path)
    write_module(root, "sample.py", "from agi.backtest import Strategy\nclass Sample(Strategy): pass")
    strategies.set_strategy_paths(root)
    for invalid in ("", os.path.join(root, "missing"), os.path.join(root, "sample.py")):
        with pytest.raises(ValueError, match="directory"):
            strategies.set_strategy_paths(invalid)
    assert "external.sample" in strategies.list_strategies()
