# Copyright (C) 2026 AGI Capital
"""
AGI Engineer MCP Server
=======================
*Created on 2026-12-23 by bari_is*
*Copyright (C) 2026 AGI Capital*
*For COPYING and LICENSE details, please refer to the LICENSE file*

Run the combined data and backtest tools over standard I/O.
Server operators can add trusted strategy directories at startup.
"""

import argparse
import logging
import sys

import structlog
from mcp.server.fastmcp import FastMCP

from agi.engineer.mcp import register_tools
from agi.engineer.strategies import set_strategy_paths


def main() -> None:
    """Start the combined server with the configured strategy directories.

    Notes
    -----
    Repeat ``--strategy-path DIR`` to include multiple trusted directories.
    Invalid directory arguments stop startup. Standard output carries the
    MCP protocol, and provider logs go to standard error.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--strategy-path", action="append", default=[], metavar="DIR", help="Additional trusted strategy directory. Repeatable."
    )
    args = parser.parse_args()
    try:
        set_strategy_paths(*args.strategy_path)
    except ValueError as error:
        parser.error(str(error))

    logging.getLogger("httpx").setLevel(logging.WARNING)
    structlog.configure(
        logger_factory=structlog.PrintLoggerFactory(file=sys.stderr), wrapper_class=structlog.make_filtering_bound_logger(logging.CRITICAL)
    )
    server = FastMCP(
        "AGI Engineer",
        instructions=(
            "Discover strategies with strategy_list and strategy_describe. Use data_fetch_ohlcv on this server, "
            "check data_describe for coverage, then pass the dataset_id to backtest_run. "
            "Reuse backtest_id and run_id for summaries, trades and equity without repeating the simulation."
        ),
    )
    register_tools(server)
    server.run(transport="stdio")


if __name__ == "__main__":
    main()
