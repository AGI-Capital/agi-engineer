# Copyright (C) 2026 AGI Capital
"""
Strategy Discovery and Backtesting over MCP
===========================================
*Created on 2026-12-23 by bari_is*
*Copyright (C) 2026 AGI Capital*
*For COPYING and LICENSE details, please refer to the LICENSE file*

Connect the strategy catalog to OHLCV datasets cached on the same
MCP server. Clients can compare runs and inspect individual trades
and equity curves without repeating a backtest.
"""

import asyncio
import secrets
from datetime import datetime
from statistics import mean, median
from typing import Annotated, Literal

from agi.backtest import BacktestConfig
from agi.data.mcp import register_tools as register_data_tools
from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations
from pydantic import Field
from raptorbt import BacktestResult

from agi.engineer.runtime import execute_strategies
from agi.engineer.strategies import describe_strategy, list_strategies
from agi.engineer.strategies.catalog import StrategyDescription

from .requests import ExecutionConfig, StrategyRequest
from .results import BacktestSummary, EquityPage, ReturnDistribution, RunSummary, Trade, TradePage

Offset = Annotated[int, Field(ge=0)]
Limit = Annotated[int, Field(ge=1, le=100)]


def register_tools(server: FastMCP) -> None:
    """Register market data, strategy discovery and backtesting on one server.

    Parameters
    ----------
    server : FastMCP
        Server that will host all tools. Register only once per instance.
        Clients sharing this instance also share the dataset and result
        caches. Each cache retains its eight most recent entries.

    Raises
    ------
    RuntimeError
        If the installed data package cannot share cached datasets.
    """
    lookup = register_data_tools(server)
    if lookup is None:
        raise RuntimeError("Update agi-data to a version whose MCP registration returns the dataset lookup.")
    batches: dict[str, tuple[BacktestSummary, dict[str, BacktestResult]]] = {}
    local = ToolAnnotations(readOnlyHint=True, openWorldHint=False)

    def batch(backtest_id: str) -> tuple[BacktestSummary, dict[str, BacktestResult]]:
        """Look up one batch on the current server.

        Parameters
        ----------
        backtest_id : str
            Handle returned by ``backtest_run``.

        Returns
        -------
        tuple[BacktestSummary, dict[str, BacktestResult]]
            Full summary and native account results indexed by run ID.

        Raises
        ------
        ValueError
            If the batch ID is unknown or has expired.
        """
        if backtest_id not in batches:
            raise ValueError("Unknown or expired backtest_id. Repeat backtest_run on this server.")
        return batches[backtest_id]

    def result(backtest_id: str, run_id: str) -> BacktestResult:
        """Resolve a run within its original batch.

        Parameters
        ----------
        backtest_id : str
            Handle of the cached batch.
        run_id : str
            Run identifier from a summary for that batch.

        Returns
        -------
        BacktestResult
            Native account result used to retrieve trades or equity.

        Raises
        ------
        ValueError
            If the selected batch has no matching run.
        """
        _, results = batch(backtest_id)
        if run_id not in results:
            raise ValueError("Unknown run_id. Use a run_id from backtest_summary for this backtest_id.")
        return results[run_id]

    @server.tool(annotations=local)
    def strategy_list() -> list[str]:
        """Discover registered strategies.

        Returns
        -------
        list[str]
            IDs accepted by strategy_describe and backtest_run.
        """
        return list_strategies()

    @server.tool(annotations=local)
    def strategy_describe(strategy_id: str) -> StrategyDescription:
        """Show constructor parameters and requirements.

        Parameters
        ----------
        strategy_id : str
            Catalog ID returned by ``strategy_list``.

        Returns
        -------
        StrategyDescription
            Names, defaults, types and bounds. Null frequency or instruments means unrestricted.
        """
        return describe_strategy(strategy_id)

    @server.tool(annotations=local)
    async def backtest_run(
        dataset_id: str,
        strategies: Annotated[list[StrategyRequest], Field(min_length=1, max_length=100)],
        config: ExecutionConfig,
        calendar: str = "NASDAQ",
        bar_stamp: Literal["open", "close"] = "close",
    ) -> BacktestSummary:
        """Run independent accounts against a complete data_fetch_ohlcv dataset on this server.

        Parameters
        ----------
        dataset_id : str
            Handle from ``data_fetch_ohlcv`` on this server. Use inclusive
            calendar dates and a dataset covering every requested symbol.
        strategies : list[StrategyRequest]
            One to 100 selections in execution order. Each repetition uses
            a fresh strategy and increments any supplied seed by one.
        config : ExecutionConfig
            Account settings shared by the batch. Express fees and
            slippage as fractions of one.
        calendar : str, default "NASDAQ"
            Exchange calendar matching the source's trading sessions.
        bar_stamp : {"open", "close"}, default "close"
            Use ``"close"`` for daily data. For intraday data, match the
            provider's timestamp convention, such as ``"open"`` for Yahoo.

        Returns
        -------
        BacktestSummary
            First 20 run summaries, the settings and identifiers needed
            for later queries, and statistics for all repeated selections.

        Raises
        ------
        ValueError
            If the source lacks OHLCV bars, symbols or inclusive dates, or
            the workload exceeds 1,000 runs or 1,000,000 input rows.
            Each repetition counts the full dataset toward the row limit.
        """
        source, prices = lookup(dataset_id)
        if source.operation != "ohlcv" or not source.frequency:
            raise ValueError("Expected a dataset_id from data_fetch_ohlcv.")
        if source.missing_symbols:
            raise ValueError(f"Dataset is missing requested symbols {source.missing_symbols}. Fetch complete data.")
        if not source.start or not source.end or isinstance(source.start, datetime) or isinstance(source.end, datetime):
            raise ValueError("Expected inclusive start and end dates. Fetch OHLCV using YYYY-MM-DD bounds.")
        count = sum(request.repetitions for request in strategies)
        if count > 1000 or count * prices.height > 1_000_000:
            raise ValueError("Reduce the batch to at most 1,000 runs and 1,000,000 total input rows across runs.")

        runs = await asyncio.to_thread(
            execute_strategies,
            strategies=[item for request in strategies for item in request.instances()],
            prices=prices,
            start=source.start,
            end=source.end,
            frequency=source.frequency,
            calendar=calendar,
            bar_stamp=bar_stamp,
            config=BacktestConfig(**config.model_dump()),
        )
        summaries = []
        results = {}
        for index, run in enumerate(runs, start=1):
            run_id = f"run_{index:03d}"
            results[run_id] = run.result
            metrics = run.result.metrics
            summaries.append(
                RunSummary(
                    run_id=run_id,
                    strategy=run.strategy_id,
                    parameters=run.parameters,
                    symbols=run.symbols,
                    total_return_pct=metrics.total_return_pct,
                    sharpe_ratio=metrics.sharpe_ratio,
                    max_drawdown_pct=metrics.max_drawdown_pct,
                    total_fees_paid=metrics.total_fees_paid,
                    trades=metrics.total_trades,
                )
            )

        distributions = []
        offset = 0
        for request in strategies:
            stop = offset + request.repetitions
            if request.repetitions > 1:
                returns = [row.total_return_pct for row in summaries[offset:stop]]
                distributions.append(
                    ReturnDistribution(
                        strategy=request.id,
                        first_run_id=summaries[offset].run_id,
                        repetitions=request.repetitions,
                        mean_pct=mean(returns),
                        median_pct=median(returns),
                        min_pct=min(returns),
                        max_pct=max(returns),
                    )
                )
            offset = stop
        summary = BacktestSummary(
            backtest_id=secrets.token_urlsafe(18),
            dataset_id=dataset_id,
            provider=source.provider,
            start=source.start,
            end=source.end,
            frequency=source.frequency,
            calendar=calendar,
            bar_stamp=bar_stamp,
            config=config,
            runs=len(runs),
            summary=summaries,
            distributions=distributions,
        )
        if len(batches) == 8:
            del batches[next(iter(batches))]
        batches[summary.backtest_id] = summary, results
        return summary.page(0, 20)

    @server.tool(annotations=local)
    def backtest_summary(backtest_id: str, offset: Offset = 0, limit: Limit = 20) -> BacktestSummary:
        """Compare cached runs in input order.

        Parameters
        ----------
        backtest_id : str
            Handle returned by ``backtest_run`` on this server.
        offset : int, default 0
            Zero-based index of the first run to include.
        limit : int, default 20
            Maximum number of rows to return, from 1 to 100.

        Returns
        -------
        BacktestSummary
            A page of metrics. Continue with next_offset until null.
        """
        summary, _ = batch(backtest_id)
        return summary.page(offset, limit)

    @server.tool(annotations=local)
    def backtest_trades(backtest_id: str, run_id: str, offset: Offset = 0, limit: Limit = 20) -> TradePage:
        """Read a page of trades.

        Parameters
        ----------
        backtest_id : str
            Handle returned by ``backtest_run`` on this server.
        run_id : str
            Run identifier from the specified batch.
        offset : int, default 0
            Zero-based index of the first trade to include.
        limit : int, default 20
            Maximum number of rows to return, from 1 to 100.

        Returns
        -------
        TradePage
            Fills with UTC times in nanoseconds and zero-based bar indices.
        """
        trades = result(backtest_id, run_id).trades()
        stop = offset + limit
        return TradePage(
            trades=[Trade(**{field: getattr(trade, field) for field in Trade.model_fields}) for trade in trades[offset:stop]],
            total_rows=len(trades),
            next_offset=stop if stop < len(trades) else None,
        )

    @server.tool(annotations=local)
    def backtest_equity(backtest_id: str, run_id: str, offset: Offset = 0, limit: Limit = 100) -> EquityPage:
        """Read account equity in bar order.

        Parameters
        ----------
        backtest_id : str
            Handle returned by ``backtest_run`` on this server.
        run_id : str
            Run identifier from the specified batch.
        offset : int, default 0
            Zero-based index of the first bar to include.
        limit : int, default 100
            Maximum number of rows to return, from 1 to 100.

        Returns
        -------
        EquityPage
            Account values. Add each position to offset to match trade indices.
        """
        equity = result(backtest_id, run_id).equity_curve()
        stop = offset + limit
        return EquityPage(
            offset=offset,
            equity=equity[offset:stop].tolist(),
            total_rows=len(equity),
            next_offset=stop if stop < len(equity) else None,
        )
