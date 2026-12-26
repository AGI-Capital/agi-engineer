---
name: create-strategy
description: Create a trading strategy in agi-engineer using agi.backtest.Strategy (raptorbt). Use when asked to build or implement a strategy for instruments, indicators, entry signals or exit rules, including requests like "Create me a strategy for X and Y with indicators, entry and exit" even when no framework is named. Skip standalone indicator calculations and requests only to run an existing backtest.
---

# Create a trading strategy

## Define the rules

Read the request and relevant strategy modules under `src/agi/engineer/strategies/`.
Identify the instrument or universe, bar interval, indicator inputs and periods,
entry and exit conditions, direction and sizing. Distinguish two independent
symbols from a pair traded on a shared signal. Ask one focused question if
missing details would materially change the trades. If the user delegates
design, state the chosen assumptions and proceed.

## Implement the requested strategy

- Use the `agi-capital` Conda environment. Check the installed signatures and
  indicator outputs before coding. Prefer the `agi.backtest` wrapper. It exposes
  `Strategy`, `StrategyContext` and the runners. The underlying
  [raptorbt](https://github.com/AGI-Capital/agi-raptorbt) supplies `Indicator`.
- Place the module in the matching strategy category unless the user specifies
  another location. Expose one named subclass with explicit keyword-only
  parameters and defaults, call `super().__init__()`, and keep state per instance.
- Register streaming indicators in `on_start`. The engine updates registered
  indicators before `on_bar`. Wait for warm-up and use only data available at
  the decision time. For a crossover, compare previous and current values,
  updating the previous values on every ready bar. A level condition alone
  can trigger repeatedly.
- For multiple instruments, use the portfolio runner and register separate
  indicators with `symbol=` for each instrument. Check symbol-specific readiness,
  positions and order routing. Verify how the engine handles simultaneous bars
  before implementing a shared signal.
- Use `enter_long`, `enter_short` and `close_position` according to the requested
  direction and position state. Check fill timing and prevent duplicate orders.
  Add reversals, stops or targets only when part of the strategy.

## Single-instrument example

This long-only example trades SMA levels. Adapt its rules and parameters to
the request. Its periods and sizing apply only to this example.

```python
from agi.backtest import Strategy, StrategyContext
from raptorbt import Indicator


class SmaTrend(Strategy):
    def __init__(self, *, fast: int = 5, slow: int = 20, size_frac: float = 0.5) -> None:
        super().__init__()
        self.fast_period = fast
        self.slow_period = slow
        self.size_frac = size_frac

    def on_start(self, ctx: StrategyContext) -> None:
        self.fast = self.register_indicator(Indicator.sma(self.fast_period))
        self.slow = self.register_indicator(Indicator.sma(self.slow_period))

    def on_bar(self, ctx: StrategyContext) -> None:
        if not self.indicators_initialized():
            return
        if ctx.is_flat and self.fast.value > self.slow.value:
            self.enter_long(size_frac=self.size_frac)
        elif not ctx.is_flat and self.fast.value < self.slow.value:
            self.close_position()
```

## Test the implemented strategy

After implementation, run `$test-playbook` to create or update automated
tests for the strategy and any indicators added or changed for it. Run the
relevant tests in `agi-capital` before proceeding to documentation.

Use the runner, bar timestamps and fill timing from the requested workflow
or matching script under `backtests/`. If the script uses `run_strategies`,
test that runner even for a single symbol. When no runner is specified,
use `agi.backtest.run_strategy_backtest` for one instrument or
`agi.backtest.run_portfolio_strategy` for a portfolio.

Use a fresh strategy instance per run and deterministic bars covering warm-up,
a no-entry case, each requested direction and the exit rules. Assert trade
direction, entry and exit bars, and exit reason using the runner's trade
records. An end-of-data liquidation cannot verify a signal exit.

## Document and hand over

After implementation and verification, run `$docs-playbook` on every file
created or modified by this strategy task, including new untracked files.
Pass the exact file paths and exclude unrelated working tree changes.
Complete the playbook's applicable checks before handing over and report
the documentation results.

Report the module path, show how to instantiate the strategy, and summarize
the rules, assumptions and observed test results. Identify any unverified
behavior. Keep synthetic checks separate from claims about performance.
