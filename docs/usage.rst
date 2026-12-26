=====
Usage
=====

To use agi.engineer in a project::

	import agi.engineer

Compare strategies on a shared dataset
======================================

Use the ``agi-capital`` environment and Python 3.14. For the provider and
MCP examples, install the ``mcp`` extra. When developing against local
checkouts, install the matching editable versions of ``agi-data`` and
``agi-backtest`` as well. The data package must expose the dataset lookup
returned by ``agi.data.mcp.register_tools``, and ``prepare_bars`` must
support ``stamp_at_close``.

The following example uses locally generated prices and needs no API key.
Each strategy receives a separate account. The strategy list and the returned
runs have the same order.

.. code-block:: python

    from datetime import date

    from agi.backtest import BacktestConfig
    from agi.data import fetch_bars
    from agi.engineer.runtime import execute_strategies
    from agi.engineer.strategies import create_strategy, describe_strategy, list_strategies
    from agi.engineer.strategies.other import Monkey

    print(list_strategies())
    print(describe_strategy("statarb.sevenfive"))

    start = date(2025, 2, 18)
    end = date(2025, 4, 17)
    prices = fetch_bars("synthetic", ["MSFT"], start, end)
    runs = execute_strategies(
        strategies=[
            create_strategy("statarb.sevenfive", n_days=20),
            create_strategy("statarb.sevenfive", n_days=30),
            Monkey(seed=42),
        ],
        prices=prices,
        start=start,
        end=end,
        calendar="NASDAQ",
        config=BacktestConfig(
            initial_capital=10_000,
            fees=0.001,
            slippage=0.0005,
            apply_slippage=True,
            fill_timing="next_bar_open",
            periods_per_year=252,
        ),
    )
    for run in runs:
        print(run.strategy_id, run.parameters, run.result.metrics.total_return_pct)

Pass a fresh instance per run. You can also use an unregistered Python
``Strategy`` or select instruments per strategy with a pair such as
``(SevenFive(n_days=20), ["MSFT"])``. By default each strategy sees all
symbols. SevenFive requires a single instrument, daily bars and at least
``n_days + 1`` closes to produce its first signal.

The Polars frame must contain complete exchange sessions for the inclusive
dates with timezone-aware timestamps, symbols and OHLCV values. Daily bars
use session dates. Specify ``bar_stamp="open"`` for open-stamped intraday
bars. The executor converts opening timestamps to scheduled closing times
before execution, including the final short interval of a session.
The native portfolio is available at ``run.portfolio``, with trades
and equity at ``run.result.trades()`` and ``run.result.equity_curve()``.

Test a strategy on shuffled prices
----------------------------------

Pass a completed run from the example above with its original prices and
dates. Each simulation reruns the strategy with fresh indicators, the
recorded parameters and the same account settings. All symbols share one
shuffle order. Each bar keeps its OHLCV values together while the timestamps
stay in place. Reordering price levels can create large jumps between bars.

.. code-block:: python

    from agi.engineer.ensemble.screening import run_shuffle_strategy

    (result,) = run_shuffle_strategy(
        prices, start, end, actual_runs=runs[0],
        method="block_shuffle", block_size=5, nsim=500, seed=42,
    )
    print(result.strategy_return_pct, result.mean_return_pct, result.p_value)

The default ``permutation`` uses every bar once. ``block_shuffle`` permutes
non-overlapping blocks and keeps any short final block intact. ``bootstrap``
draws individual bars with replacement. ``block_bootstrap`` draws contiguous
windows with replacement and trims the last window to fit.

Pass ``actual_runs=runs`` to get one comparison per strategy in input order.
The one-sided p-value is ``(exceedances + 1) / (nsim + 1)``. An exceedance
is a simulated net return that matches or beats the original return.

If a custom strategy needs setup that the run did not record, implement
``fresh_instance()`` on the strategy. It should return a new strategy with
the original settings and no state from the completed backtest.

Add a strategy to the catalog
-----------------------------

Place one public, concrete ``agi.backtest.Strategy`` subclass in a Python
file under ``src/agi/engineer/strategies/<category>/``. For example,
``trend/breakout.py`` becomes ``trend.breakout``. Python and MCP discover
new files on the next listing or first lookup. No registry entry, decorator
or ``__init__.py`` export is required. Restart the process after editing
or replacing an already imported module.

Discovery imports modules, so keep downloads and example runs outside the
strategy package. Private files and directories starting with an underscore,
private classes, abstract base classes and imported classes are ignored.

Use typed scalar keyword parameters with defaults in the constructor.
For strategies with input restrictions, declare ``required_frequency``,
``required_instruments`` or ``parameter_minimums`` on the strategy class.
For example, SevenFive requires daily bars, one instrument and a minimum
``n_days`` of two. Other strategies can omit all three declarations.

Include external strategy directories
-------------------------------------

Use ``set_strategy_paths`` to include additional directories alongside the
packaged strategies. Configure only trusted directories because discovery
imports Python modules and executes their top-level code.

.. code-block:: python

    from agi.engineer.strategies import create_strategy, list_strategies, set_strategy_paths

    set_strategy_paths(r"D:\Research\Strategies", r"E:\Team Strategies")
    print(list_strategies())
    strategy = create_strategy("trend.breakout")

For example, ``D:\Research\Strategies\trend\breakout.py`` supplies
``trend.breakout``. A file directly in a configured directory, such as
``E:\Team Strategies\baseline.py``, supplies ``external.baseline``. Different
directories may extend the same category. Duplicate strategy IDs raise an
error. Each directory has its own import namespace, so a strategy can use
``from ._helpers import signal`` to import a sibling module.

Each call replaces the process's extra directories. Call
``set_strategy_paths()`` to return to the packaged strategies alone.
For a standalone MCP server, repeat ``--strategy-path`` at startup.

.. code-block:: powershell

    agi-engineer-mcp --strategy-path "D:\Research\Strategies" --strategy-path "E:\Team Strategies"

The directories are configured on the server. MCP clients refer to
strategies by ID.

Use the combined MCP server
---------------------------

Start ``agi-engineer-mcp`` or ``python -m agi.engineer.mcp`` over standard
I/O. Call ``strategy_list`` and ``strategy_describe`` to discover the
registered IDs, types, defaults and data requirements.

Call ``data_fetch_ohlcv`` on this same server with the following arguments.

.. code-block:: json

    {
      "provider": "synthetic",
      "symbols": ["MSFT"],
      "start": "2025-02-18",
      "end": "2025-04-17",
      "frequency": "daily"
    }

Pass the returned ID to ``backtest_run``. Fees and slippage use fractions.
The example charges 10 basis points in fees and applies 5 basis points
of slippage. Each repetition increments the initial seed by one.

.. code-block:: json

    {
      "dataset_id": "<returned dataset_id>",
      "calendar": "NASDAQ",
      "strategies": [
        {"id": "statarb.sevenfive", "parameters": {"n_days": 20}},
        {"id": "other.monkey", "repetitions": 100, "seed": 42}
      ],
      "config": {
        "initial_capital": 10000,
        "fees": 0.001,
        "slippage": 0.0005,
        "fill_timing": "next_bar_open",
        "periods_per_year": 252
      }
    }

The response contains the first 20 runs and full return statistics for
each repeated request. Pass ``backtest_id`` to ``backtest_summary``.
Include the matching ``run_id`` for ``backtest_trades`` and
``backtest_equity``. Supply ``next_offset`` as the next request's
``offset`` until it is null. Pages contain up to 100 rows.

Each request accepts up to 100 strategy specifications, 1,000 expanded
runs and 1,000,000 input rows counted across all runs. The latest eight
datasets and eight completed batches are cached independently in memory.
IDs expire after eviction or restart. Clients connected to the same
server instance share the caches.

Monkey test
===========

How often would random trades do as well as your strategy? The Monkey test
gives you a baseline for answering that question. With both actions enabled,
the strategy flips a coin on each bar. While flat, it enters half the time.
While holding a position, it closes half the time. Each entry uses
``size_frac=0.5``. By default, long and short entries are equally likely.

Run one reproducible backtest
-----------------------------

Use the same OHLCV arrays as your strategy. This example assumes that
``timestamps`` contains bar closing times in nanoseconds.

.. code-block:: python

    from agi.backtest import run_strategy_backtest
    from agi.engineer.strategies.other.monkey import Monkey

    result = run_strategy_backtest(
        strategy=Monkey(entries=True, exits=True, seed=42),
        timestamps=timestamps,
        open=open_,
        high=high,
        low=low,
        close=close,
        volume=volume,
        bar_stamp="close",
    )
    print(len(result.trades()))

Interpret the results
---------------------

Choose a metric such as net return before running the comparison. Repeat
the backtest with a fresh ``Monkey`` instance and a different seed each time.
Keep the data, fees, position sizing and permitted directions consistent.
For a long-only strategy, use ``Monkey(entries=True, exits=True, short=False)``.

Count how many runs match or exceed your strategy's net return. For example,
if 80 of 1,000 runs do so, 8% of the random runs performed at least as well.
Check trade counts and time in the market too. Differences in trading costs
or exposure can affect the comparison. A single winning run tells you little
about whether your signals add value.

Disabling an action supplies no alternative signal. With ``entries=False``,
a strategy starting flat stays flat. With ``exits=False``, the strategy
never requests a close, though the engine can close an open position at
the end of the data.
