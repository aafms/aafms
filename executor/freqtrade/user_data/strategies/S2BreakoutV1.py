"""S2-breakout v1 for freqtrade (Binance Spot, long only). See docs/STRATEGIES.md.

Rules (identical to backtest/strategies.py::s2_breakout with n=40, vol_mult=1.5, k=2.0, t_r=3.0):
  entry : daily uptrend (close>EMA200 and EMA50>EMA200, closed daily bars) AND
          4h close > max(high of previous 40 bars) AND volume >= 1.5 * mean(volume of previous 20 bars)
  stop  : signal close - 2*ATR(14)       (fixed, never moved down; placed ON the exchange)
  target: signal close + 3 * (2*ATR)     (3R)
  time  : exit after 30 bars (5 days)

Risk limits are enforced HERE in code, not by the language model:
  - risk per trade  = min(5 SAR, 0.5% of equity), converted at the SAR/USD peg 3.75
  - daily loss      = 10 SAR per Riyadh calendar day -> no new entries until next Riyadh day
  - total drawdown  = 30 SAR from peak realised equity -> no new entries until owner resets
  - one open position (max_open_trades=1 in config); pairs restricted by config whitelist
"""
from datetime import datetime, timedelta, timezone

import talib.abstract as ta
from pandas import DataFrame

from freqtrade.persistence import Trade
from freqtrade.strategy import IStrategy, informative, stoploss_from_absolute

SAR_PER_USD = 3.75            # SAMA peg; verify periodically
RISK_SAR = 5.0
RISK_PCT = 0.005
DAILY_LOSS_SAR = 10.0
TOTAL_DD_SAR = 30.0
START_EQUITY_SAR = 1000.0
FEE = 0.001
SLIP = 0.0005                 # conservative slippage allowance used in sizing
RIYADH = timezone(timedelta(hours=3))


class S2BreakoutV1(IStrategy):
    INTERFACE_VERSION = 3
    timeframe = "4h"
    can_short = False
    startup_candle_count = 250
    process_only_new_candles = True
    use_custom_stoploss = True
    stoploss = -0.25                  # hard backstop only; real stop comes from custom_stoploss
    minimal_roi = {"0": 100}          # disabled; exits via custom_exit
    trailing_stop = False
    use_exit_signal = True            # required: freqtrade only calls custom_exit when True
    order_types = {
        "entry": "limit", "exit": "limit",
        "stoploss": "limit", "stoploss_on_exchange": True,
        "stoploss_on_exchange_interval": 60,
        "stoploss_on_exchange_limit_ratio": 0.99,
    }

    # ------------------------------------------------------------ indicators
    @informative("1d")
    def populate_indicators_1d(self, df: DataFrame, metadata: dict) -> DataFrame:
        df["ema50"] = ta.EMA(df, timeperiod=50)
        df["ema200"] = ta.EMA(df, timeperiod=200)
        df["uptrend"] = (df["close"] > df["ema200"]) & (df["ema50"] > df["ema200"])
        return df

    def populate_indicators(self, df: DataFrame, metadata: dict) -> DataFrame:
        df["atr"] = ta.ATR(df, timeperiod=14)
        df["hh40"] = df["high"].rolling(40).max().shift(1)
        df["vma20"] = df["volume"].rolling(20).mean().shift(1)
        return df

    def populate_entry_trend(self, df: DataFrame, metadata: dict) -> DataFrame:
        cond = (df["uptrend_1d"] == True) & (df["close"] > df["hh40"]) & (df["volume"] >= 1.5 * df["vma20"])  # noqa: E712
        df.loc[cond, ["enter_long", "enter_tag"]] = (1, "S2v1")
        return df

    def populate_exit_trend(self, df: DataFrame, metadata: dict) -> DataFrame:
        return df

    # ------------------------------------------------------------ helpers
    def _signal_row(self, pair, open_date):
        df, _ = self.dp.get_analyzed_dataframe(pair, self.timeframe)
        sig = df[df["date"] < open_date - timedelta(hours=4) + timedelta(seconds=1)]
        return None if sig.empty else sig.iloc[-1]

    def _plan(self, trade: Trade):
        stop = trade.get_custom_data("stop")
        target = trade.get_custom_data("target")
        if stop is None:
            row = self._signal_row(trade.pair, trade.open_date_utc)
            if row is None:
                return None, None
            stop = float(row["close"] - 2 * row["atr"])
            target = float(row["close"] + 3 * 2 * row["atr"])
            trade.set_custom_data("stop", stop)
            trade.set_custom_data("target", target)
        return stop, target

    @staticmethod
    def _realised_sar(trades):
        return sum((t.close_profit_abs or 0.0) for t in trades) * SAR_PER_USD

    # ------------------------------------------------------------ risk gates (code-enforced)
    def confirm_trade_entry(self, pair, order_type, amount, rate, time_in_force, current_time,
                            entry_tag, side, **kwargs) -> bool:
        closed = Trade.get_trades_proxy(is_open=False)
        closed = sorted(closed, key=lambda t: t.close_date_utc)
        # total drawdown from peak realised equity
        eq = peak = START_EQUITY_SAR
        for t in closed:
            eq += (t.close_profit_abs or 0.0) * SAR_PER_USD
            peak = max(peak, eq)
        if peak - eq >= TOTAL_DD_SAR:
            self.dp.send_msg(f"⛔ حد التراجع الكلي بلغ {peak - eq:.2f} ريال. الدخول متوقف حتى يعيد المالك التفعيل.")
            return False
        # daily loss, Riyadh calendar day
        day_start = current_time.astimezone(RIYADH).replace(hour=0, minute=0, second=0, microsecond=0)
        today = [t for t in closed if t.close_date_utc >= day_start.astimezone(timezone.utc)]
        if -self._realised_sar(today) >= DAILY_LOSS_SAR:
            self.dp.send_msg("⛔ حد الخسارة اليومية بلغ. لا دخول حتى منتصف الليل بتوقيت الرياض.")
            return False
        return True

    def custom_stake_amount(self, pair, current_time, current_rate, proposed_stake, min_stake, max_stake,
                            leverage, entry_tag, side, **kwargs) -> float:
        df, _ = self.dp.get_analyzed_dataframe(pair, self.timeframe)
        row = df.iloc[-1]
        stop = float(row["close"] - 2 * row["atr"])
        if stop >= current_rate:
            return 0
        equity_sar = self.wallets.get_total_stake_amount() * SAR_PER_USD
        risk_usd = min(RISK_SAR, RISK_PCT * equity_sar) / SAR_PER_USD
        loss_per_usd = (current_rate - stop) / current_rate + 2 * FEE + 2 * SLIP
        stake = risk_usd / loss_per_usd
        if min_stake is not None and stake < min_stake:
            return 0            # never raise risk to meet the exchange minimum: skip the trade
        return min(stake, max_stake)

    # ------------------------------------------------------------ exits
    def custom_stoploss(self, pair, trade: Trade, current_time, current_rate, current_profit,
                        after_fill, **kwargs) -> float:
        stop, _ = self._plan(trade)
        if stop is None:
            return self.stoploss
        return stoploss_from_absolute(stop, current_rate, is_short=False)

    def custom_exit(self, pair, trade: Trade, current_time, current_rate, current_profit, **kwargs):
        _, target = self._plan(trade)
        if target is not None and current_rate >= target:
            return "target_3R"
        if current_time - trade.open_date_utc >= timedelta(hours=4 * 30):
            return "time_30_bars"
        return None
