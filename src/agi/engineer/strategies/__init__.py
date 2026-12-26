"""
Trading Strategies and Catalog Access
=====================================
*Created on 2026-12-22 by Ismail Baris*
*Copyright (C) 2026*
*For COPYING and LICENSE details, please refer to the LICENSE file*

Expose the built-in strategy categories and the catalog functions used
to discover, inspect and construct strategies from configured directories.
"""

from . import other as other
from . import statarb as statarb
from .catalog import create_strategy, describe_strategy, list_strategies, set_strategy_paths
