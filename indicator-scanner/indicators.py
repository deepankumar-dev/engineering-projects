"""20+ technical indicators, each a pure function: DataFrame (open/high/low/close/volume) -> Series or dict of Series."""
from __future__ import annotations

import numpy as np
import pandas as pd


def sma(df: pd.DataFrame, n: int = 20) -> pd.Series:
    return df["close"].rolling(n).mean()


def ema(df: pd.DataFrame, n: int = 20) -> pd.Series:
    return df["close"].ewm(span=n, adjust=False).mean()


def rsi(df: pd.DataFrame, n: int = 14) -> pd.Series:
    delta = df["close"].diff()
    gain = delta.clip(lower=0).rolling(n).mean()
    loss = (-delta.clip(upper=0)).rolling(n).mean()
    rs = gain / loss.replace(0, np.nan)
    result = 100 - (100 / (1 + rs))
    result[(loss == 0) & (gain > 0)] = 100.0
    result[(loss == 0) & (gain == 0)] = 50.0
    return result


def macd(df: pd.DataFrame, fast: int = 12, slow: int = 26, signal: int = 9) -> dict[str, pd.Series]:
    fast_ema = df["close"].ewm(span=fast, adjust=False).mean()
    slow_ema = df["close"].ewm(span=slow, adjust=False).mean()
    line = fast_ema - slow_ema
    sig = line.ewm(span=signal, adjust=False).mean()
    return {"macd_line": line, "macd_signal": sig, "macd_hist": line - sig}


def bollinger_bands(df: pd.DataFrame, n: int = 20, n_std: float = 2.0) -> dict[str, pd.Series]:
    mid = sma(df, n)
    std = df["close"].rolling(n).std()
    return {"bb_mid": mid, "bb_upper": mid + n_std * std, "bb_lower": mid - n_std * std}


def atr(df: pd.DataFrame, n: int = 14) -> pd.Series:
    high, low, close = df["high"], df["low"], df["close"]
    prev_close = close.shift(1)
    tr = pd.concat([high - low, (high - prev_close).abs(), (low - prev_close).abs()], axis=1).max(axis=1)
    return tr.rolling(n).mean()


def stochastic(df: pd.DataFrame, n: int = 14, d: int = 3) -> dict[str, pd.Series]:
    low_n = df["low"].rolling(n).min()
    high_n = df["high"].rolling(n).max()
    k = 100 * (df["close"] - low_n) / (high_n - low_n)
    return {"stoch_k": k, "stoch_d": k.rolling(d).mean()}


def adx(df: pd.DataFrame, n: int = 14) -> pd.Series:
    high, low, close = df["high"], df["low"], df["close"]
    up_move = high.diff()
    down_move = -low.diff()
    plus_dm = np.where((up_move > down_move) & (up_move > 0), up_move, 0.0)
    minus_dm = np.where((down_move > up_move) & (down_move > 0), down_move, 0.0)
    tr = pd.concat([high - low, (high - close.shift(1)).abs(), (low - close.shift(1)).abs()], axis=1).max(axis=1)
    atr_n = tr.rolling(n).mean()
    plus_di = 100 * pd.Series(plus_dm, index=df.index).rolling(n).mean() / atr_n
    minus_di = 100 * pd.Series(minus_dm, index=df.index).rolling(n).mean() / atr_n
    dx = 100 * (plus_di - minus_di).abs() / (plus_di + minus_di)
    return dx.rolling(n).mean()


def obv(df: pd.DataFrame) -> pd.Series:
    """Standard On-Balance Volume: seeded with day 0's volume, then +/- volume on each up/down day."""
    direction = np.sign(df["close"].diff()).fillna(0)
    signed_volume = direction * df["volume"]
    signed_volume.iloc[0] = df["volume"].iloc[0]
    return signed_volume.cumsum()


def cci(df: pd.DataFrame, n: int = 20) -> pd.Series:
    typical = (df["high"] + df["low"] + df["close"]) / 3
    sma_tp = typical.rolling(n).mean()
    mean_dev = typical.rolling(n).apply(lambda x: np.abs(x - x.mean()).mean(), raw=True)
    return (typical - sma_tp) / (0.015 * mean_dev)


def williams_r(df: pd.DataFrame, n: int = 14) -> pd.Series:
    high_n = df["high"].rolling(n).max()
    low_n = df["low"].rolling(n).min()
    return -100 * (high_n - df["close"]) / (high_n - low_n)


def roc(df: pd.DataFrame, n: int = 12) -> pd.Series:
    return df["close"].pct_change(n) * 100


def mfi(df: pd.DataFrame, n: int = 14) -> pd.Series:
    typical = (df["high"] + df["low"] + df["close"]) / 3
    money_flow = typical * df["volume"]
    direction = np.sign(typical.diff())
    pos_flow = money_flow.where(direction > 0, 0.0).rolling(n).sum()
    neg_flow = money_flow.where(direction < 0, 0.0).rolling(n).sum()
    ratio = pos_flow / neg_flow.replace(0, np.nan)
    return 100 - (100 / (1 + ratio))


def vwap(df: pd.DataFrame) -> pd.Series:
    typical = (df["high"] + df["low"] + df["close"]) / 3
    return (typical * df["volume"]).cumsum() / df["volume"].cumsum()


def donchian_channel(df: pd.DataFrame, n: int = 20) -> dict[str, pd.Series]:
    return {"donchian_upper": df["high"].rolling(n).max(), "donchian_lower": df["low"].rolling(n).min()}


def momentum(df: pd.DataFrame, n: int = 10) -> pd.Series:
    return df["close"].diff(n)


def rolling_stddev(df: pd.DataFrame, n: int = 20) -> pd.Series:
    return df["close"].rolling(n).std()


def volume_sma(df: pd.DataFrame, n: int = 20) -> pd.Series:
    return df["volume"].rolling(n).mean()


def parabolic_sar(df: pd.DataFrame, af_step: float = 0.02, af_max: float = 0.2) -> pd.Series:
    """Simplified Wilder parabolic SAR."""
    high, low = df["high"].values, df["low"].values
    n = len(df)
    sar = np.zeros(n)
    if n == 0:
        return pd.Series(sar, index=df.index)
    trend_up = True
    af = af_step
    ep = high[0]
    sar[0] = low[0]
    for i in range(1, n):
        prev_sar = sar[i - 1]
        sar[i] = prev_sar + af * (ep - prev_sar)
        if trend_up:
            sar[i] = min(sar[i], low[i - 1], low[max(i - 2, 0)])
            if high[i] > ep:
                ep = high[i]
                af = min(af + af_step, af_max)
            if low[i] < sar[i]:
                trend_up = False
                sar[i] = ep
                ep = low[i]
                af = af_step
        else:
            sar[i] = max(sar[i], high[i - 1], high[max(i - 2, 0)])
            if low[i] < ep:
                ep = low[i]
                af = min(af + af_step, af_max)
            if high[i] > sar[i]:
                trend_up = True
                sar[i] = ep
                ep = high[i]
                af = af_step
    return pd.Series(sar, index=df.index)


def ichimoku(df: pd.DataFrame, tenkan_n: int = 9, kijun_n: int = 26) -> dict[str, pd.Series]:
    tenkan = (df["high"].rolling(tenkan_n).max() + df["low"].rolling(tenkan_n).min()) / 2
    kijun = (df["high"].rolling(kijun_n).max() + df["low"].rolling(kijun_n).min()) / 2
    return {"tenkan_sen": tenkan, "kijun_sen": kijun}


def compute_all(df: pd.DataFrame) -> pd.DataFrame:
    """Run every indicator and merge results into one DataFrame alongside the OHLCV columns."""
    out = df.copy()
    out["sma_20"] = sma(df, 20)
    out["sma_50"] = sma(df, 50)
    out["ema_20"] = ema(df, 20)
    out["rsi_14"] = rsi(df, 14)
    for k, v in macd(df).items():
        out[k] = v
    for k, v in bollinger_bands(df).items():
        out[k] = v
    out["atr_14"] = atr(df, 14)
    for k, v in stochastic(df).items():
        out[k] = v
    out["adx_14"] = adx(df, 14)
    out["obv"] = obv(df)
    out["cci_20"] = cci(df, 20)
    out["williams_r_14"] = williams_r(df, 14)
    out["roc_12"] = roc(df, 12)
    out["mfi_14"] = mfi(df, 14)
    out["vwap"] = vwap(df)
    for k, v in donchian_channel(df).items():
        out[k] = v
    out["momentum_10"] = momentum(df, 10)
    out["stddev_20"] = rolling_stddev(df, 20)
    out["volume_sma_20"] = volume_sma(df, 20)
    out["parabolic_sar"] = parabolic_sar(df)
    for k, v in ichimoku(df).items():
        out[k] = v
    return out
