# Copyright (C) 2026 AGI Capital
"""
MCP Backtest Integration Tests
==============================
*Created on 2026-12-23 by bari_is*
*Copyright (C) 2026 AGI Capital*
*For COPYING and LICENSE details, please refer to the LICENSE file*

Exercise discovery, execution and paginated result retrieval through
an MCP client. Check that invalid settings and incomplete market data
are rejected before a batch can run.
"""

import asyncio
from statistics import mean, median
from unittest.mock import patch

import pandas as pd
import pytest
import yfinance as yf
from mcp.server.fastmcp import FastMCP
from mcp.shared.memory import create_connected_server_and_client_session

from agi.engineer.mcp import register_tools


def test_discovery_execution_pagination_and_replay() -> None:
    """Verify that a cached batch can be inspected, replayed and eventually evicted."""
    async def workflow() -> None:
        """Run a synthetic-data comparison and reconcile pages, fees and returns."""
        server = FastMCP("Research")
        register_tools(server)
        async with create_connected_server_and_client_session(server) as client:
            tools = {tool.name: tool for tool in (await client.list_tools()).tools}
            for name in (
                "strategy_list",
                "strategy_describe",
                "data_fetch_ohlcv",
                "backtest_run",
                "backtest_summary",
                "backtest_trades",
                "backtest_equity",
            ):
                assert tools[name].outputSchema
            available = await client.call_tool("strategy_list")
            assert "statarb.sevenfive" in available.structuredContent["result"]
            info = await client.call_tool("strategy_describe", {"strategy_id": "statarb.sevenfive"})
            assert info.structuredContent["parameters"][0]["min"] == 2
            request = {"provider": "synthetic", "symbols": ["MSFT"], "start": "2025-02-03", "end": "2025-02-14"}
            prices = await client.call_tool("data_fetch_ohlcv", request)
            assert not prices.isError, prices.content
            inputs = {
                "dataset_id": prices.structuredContent["dataset_id"],
                "strategies": [
                    {"id": "statarb.sevenfive", "parameters": {"n_days": 3, "short": False}},
                    {"id": "other.monkey", "repetitions": 21, "seed": 1},
                ],
                "config": {"initial_capital": 12000, "fees": 0.001, "slippage": 0.0005, "periods_per_year": 252},
            }
            response = await client.call_tool("backtest_run", inputs)
            assert not response.isError, response.content
            page = response.structuredContent
            assert page["runs"] == 22
            assert page["config"]["fill_timing"] == "next_bar_open"
            assert page["dataset_id"] == inputs["dataset_id"]
            assert page["summary"][0]["parameters"] == {"long": True, "short": False, "n_days": 3}
            assert len(page["summary"]) == page["next_offset"] == 20
            batch = {"backtest_id": page["backtest_id"]}
            tail = await client.call_tool("backtest_summary", {**batch, "offset": page["next_offset"]})
            assert tail.structuredContent["next_offset"] is None
            monkeys = page["summary"][1:] + tail.structuredContent["summary"]
            assert [row["parameters"]["seed"] for row in monkeys] == list(range(1, 22))
            returns = [row["total_return_pct"] for row in monkeys]
            distribution = page["distributions"][0]
            assert distribution["mean_pct"] == pytest.approx(mean(returns))
            assert distribution["median_pct"] == pytest.approx(median(returns))
            run = {**batch, "run_id": monkeys[0]["run_id"]}
            trades = await client.call_tool("backtest_trades", {**run, "limit": 1})
            assert not trades.isError, trades.content
            assert trades.structuredContent["total_rows"] == monkeys[0]["trades"]
            assert trades.structuredContent["trades"][0]["symbol"] == "MSFT"
            assert trades.structuredContent["trades"][0]["fees"] > 0
            assert trades.structuredContent["next_offset"] == 1
            first = await client.call_tool("backtest_equity", {**run, "limit": 4})
            last = await client.call_tool("backtest_equity", {**run, "offset": first.structuredContent["next_offset"]})
            equity = first.structuredContent["equity"] + last.structuredContent["equity"]
            assert len(equity) == prices.structuredContent["rows"] == 10
            assert equity[0] == 12000
            assert (equity[-1] / equity[0] - 1) * 100 == pytest.approx(returns[0])
            assert last.structuredContent["next_offset"] is None

            replay = await client.call_tool("backtest_run", inputs)
            assert replay.structuredContent["summary"] == page["summary"]
            assert replay.structuredContent["backtest_id"] != page["backtest_id"]
            assert (await client.call_tool("backtest_trades", {**batch, "run_id": "missing"})).isError
            assert (await client.call_tool("backtest_summary", {**batch, "limit": 101})).isError
            for _ in range(7):
                rerun = await client.call_tool("backtest_run", {**inputs, "strategies": [{"id": "other.monkey", "seed": 1}]})
                assert not rerun.isError, rerun.content
            expired = await client.call_tool("backtest_summary", batch)
            assert expired.isError
            assert "expired backtest_id" in expired.content[0].text

    asyncio.run(workflow())


def test_reject_invalid_settings_and_partial_market_data() -> None:
    """Check request errors and partial downloads through the MCP client."""
    async def workflow() -> None:
        """Submit invalid selections and a Yahoo response missing a requested symbol."""
        server = FastMCP("Validation")
        register_tools(server)
        async with create_connected_server_and_client_session(server) as client:
            request = {"provider": "synthetic", "symbols": ["MSFT"], "start": "2025-02-03", "end": "2025-02-14"}
            prices = await client.call_tool("data_fetch_ohlcv", request)
            inputs = {"dataset_id": prices.structuredContent["dataset_id"], "config": {}, "strategies": [{"id": "other.monkey"}]}
            for overrides, expected in [
                ({"dataset_id": "missing"}, "expired dataset_id"),
                ({"config": {"fee": 0.1}}, "fee"),
                ({"strategies": [{"id": "custom.path"}]}, "Unknown strategy"),
                ({"strategies": [{"id": "statarb.sevenfive", "parameters": {"n_days": "3"}}]}, "expected int"),
                ({"strategies": [{"id": "statarb.sevenfive", "seed": 1}]}, "seed"),
                ({"strategies": [{"id": "other.monkey", "seed": 0, "parameters": {"seed": 1}}]}, "Specify seed once"),
                ({"strategies": [{"id": "other.monkey", "repetitions": 1001}]}, "1,000 runs"),
            ]:
                failure = await client.call_tool("backtest_run", {**inputs, **overrides})
                assert failure.isError, failure.content
                assert expected in failure.content[0].text, failure.content

            frame = pd.DataFrame(
                [[100, 105, 99, 101, 200]],
                index=pd.DatetimeIndex(["2025-02-03"], name="Date"),
                columns=pd.MultiIndex.from_product([["Open", "High", "Low", "Close", "Volume"], ["MSFT"]]),
            )
            with patch.object(yf, "download", return_value=frame):
                partial = await client.call_tool("data_fetch_ohlcv", {**request, "provider": "yahoo", "symbols": ["MSFT", "ABSENT"]})
            failure = await client.call_tool("backtest_run", {**inputs, "dataset_id": partial.structuredContent["dataset_id"]})
            assert failure.isError
            assert "ABSENT" in failure.content[0].text

    asyncio.run(workflow())
