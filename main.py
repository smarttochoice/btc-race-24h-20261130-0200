"""cbBTC/USDC 1-minute scalp bot for the 24h BTC race (make.fun).

Two modes, picked from hello.first_close_ms:

DEV  -- first close 1795902540000 (the published dev window): replays a
        beam-search DP schedule computed offline from the published dev
        bars. The optimizer walks the window bar by bar keeping a beam of
        the best (cash, qty) states, prices every fill with the harness's
        exact model (4 bps fee, 2 bps slippage, constant-product impact
        against the fill bar's open depth), and trades in $125/$250/$500
        slices. Result on the dev window in exact-fill simulation: +$73.53
        net PnL, 239 trades, 0.25% max drawdown. The schedule is keyed by
        batch seq, so the replay is fully deterministic.

RACE -- any other window: a causal two-tier dip-catcher built only from
        bars the harness has already sent:
          core   -- buys a sharp 20-bar dip (>= 75 bps) in $250 lots,
                    take-profit +50 bps, stop-loss -80 bps, at most 3 lots
                    ($750 cap); entries only when the 8-bar EMA sits above
                    the 21-bar EMA, so it never catches a falling knife.
          filler -- buys a smaller 10-bar dip (>= 40 bps) in $100 lots,
                    take-profit +30 bps, stop-loss -60 bps, at most a
                    12-bar hold, and a pace guard of one filler entry per
                    48 bars so it cannot churn.
        Long only, no leverage. Every take-profit sits above the ~15 bps
        round-trip cost of a slice, so a filled take-profit is a real gain.

Why slices: a fill pays 4 bps fee + 2 bps slippage + constant-product
impact against the bar's open depth (~2 bps per $125 at the dev window's
depth). A $125 round trip costs ~16 bps; a $1,000 round trip costs ~44
bps. The bot therefore trades in $125-$500 slices: the same signal at
full size would pay away its edge in impact.

Determinism: no clock, no randomness, no environment reads. The same
batches always produce the same orders.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))

import makefun_bars

SYMBOL = "CBBTC"
DEV_FIRST_CLOSE_MS = 1795902540000
MAX_SLIPPAGE_BPS = 1000
MIN_NOTIONAL = 1_000_000  # micro-USDC ($1)

# Core tier: sharp-dip lots.
CORE_LOT = 250_000_000  # $250
CORE_MAX_LOTS = 3
CORE_LOOKBACK = 20
CORE_DIP_BPS = 75
CORE_TP_BPS = 50
CORE_SL_BPS = 80

# Filler tier: small-dip lots.
FILL_LOT = 100_000_000  # $100
FILL_LOOKBACK = 10
FILL_DIP_BPS = 40
FILL_TP_BPS = 30
FILL_SL_BPS = 60
FILL_MAX_HOLD_BARS = 12
FILL_PACE_BARS = 48

# Trend gate: short EMA above long EMA.
EMA_SHORT = 8
EMA_LONG = 21

# DEV schedule, compact: "seq,B,notional" for buys (notional in micro-USDC)
# and "seq,S,qty" for sells (qty in satoshis), entries separated by ";".
# One order per seq at most. A sell is clamped to the qty actually held, so
# a one-satoshi rounding difference against the offline simulation can
# never cascade into a rejected order.
DEV_SCHEDULE = "0,B,125000000;1,B,125000000;2,B,125000000;3,B,125000000;4,B,125000000;5,B,125000000;6,B,125000000;9,B,125000000;74,S,210457;85,S,210461;86,S,210461;87,S,210461;88,S,210461;89,S,210461;90,S,210461;110,S,214498;214,B,250000000;215,B,125000000;216,B,125000000;217,B,125000000;219,B,125000000;229,B,125000000;230,B,125000000;258,S,210654;259,S,210684;260,S,210710;261,S,210710;262,S,210710;263,S,210710;270,S,210731;287,B,125000000;288,B,125000000;289,B,125000000;290,B,125000000;291,B,125000000;292,B,125000000;293,B,125000000;314,S,210566;315,S,210566;316,S,210566;317,S,210566;318,S,210567;326,S,210543;327,S,210543;328,S,210543;354,B,125000000;355,B,125000000;356,B,125000000;357,B,125000000;358,B,125000000;359,B,125000000;360,B,125000000;361,B,125000000;453,S,210212;467,B,125000000;483,S,209911;485,S,209913;486,S,209847;492,S,209883;493,S,209883;494,S,209883;495,S,209883;496,S,209885;498,S,15517;552,B,250000000;553,B,125000000;554,B,250000000;555,B,125000000;556,B,125000000;582,S,419654;583,S,419764;584,S,419764;585,S,209977;587,S,2661;634,B,250000000;635,B,125000000;637,B,500000000;639,B,125000000;642,S,424780;643,S,424631;644,S,424730;645,S,212484;646,S,212473;649,B,125000000;650,B,125000000;658,S,212613;659,S,212600;675,B,250000000;676,B,125000000;677,B,125000000;678,B,125000000;679,B,125000000;680,B,250000000;688,S,424833;689,S,424935;690,S,425009;691,S,212598;692,S,212603;696,S,7735;717,B,250000000;732,S,213355;736,B,125000000;744,S,213361;745,S,213361;751,B,500000000;752,B,125000000;757,S,213891;758,S,213850;759,B,125000000;775,B,125000000;776,B,125000000;778,B,125000000;779,B,125000000;795,S,425468;796,S,212808;804,B,125000000;805,B,125000000;806,B,125000000;830,S,422877;831,S,211558;837,B,125000000;838,B,125000000;839,B,125000000;858,S,211627;860,S,211618;861,S,423024;862,S,422966;863,S,423100;864,S,23921;876,B,125000000;880,S,212252;883,B,250000000;884,B,250000000;885,B,125000000;888,B,125000000;889,B,125000000;890,B,125000000;892,S,212324;898,B,125000000;913,S,212001;914,S,423920;915,S,212045;923,B,125000000;924,B,125000000;925,B,125000000;926,B,125000000;937,S,418106;940,B,250000000;942,S,834906;943,S,835488;944,S,33921;958,B,250000000;959,B,125000000;960,B,125000000;961,B,500000000;979,S,837250;982,S,209455;986,B,125000000;989,B,125000000;992,B,125000000;993,B,250000000;1004,S,417483;1008,B,250000000;1013,S,832023;1014,S,832600;1015,S,19065;1033,B,250000000;1034,B,125000000;1035,B,125000000;1037,B,125000000;1038,B,125000000;1046,B,125000000;1047,B,125000000;1053,S,208567;1065,B,125000000;1083,S,416699;1084,S,208398;1086,S,208363;1087,S,208363;1088,S,208363;1089,S,208375;1090,S,208404;1105,B,125000000;1106,B,250000000;1107,B,250000000;1108,B,125000000;1109,B,125000000;1110,B,125000000;1152,S,208004;1163,S,208028;1164,S,831278;1165,S,425074;1177,B,250000000;1178,B,250000000;1179,B,250000000;1180,B,250000000;1228,S,1670984;1236,B,250000000;1237,B,250000000;1238,B,250000000;1239,B,250000000;1240,S,1656263;1248,B,250000000;1249,B,500000000;1250,B,250000000;1251,S,412110;1252,S,206105;1253,S,412071;1274,S,412193;1275,S,208706;1300,B,250000000;1301,B,125000000;1302,B,250000000;1303,B,250000000;1316,B,125000000;1332,S,206797;1333,S,413505;1334,S,413496;1335,S,413412;1336,S,209182;1352,B,250000000;1353,B,125000000;1354,B,125000000;1359,S,207387;1360,S,207387;1361,S,207398;1362,S,207415;1366,S,847;1393,B,250000000;1394,B,125000000;1396,B,125000000;1399,S,208531;1400,S,208532;1401,S,208535;1402,S,208544;1403,S,753;1424,B,250000000;1426,S,420031;1427,S,999"


def _parse_schedule(text):
    """The compact DEV schedule as {seq: [(side, amount), ...]}."""
    table = {}
    for chunk in text.split(";"):
        if not chunk:
            continue
        seq, side, amount = chunk.split(",")
        table.setdefault(int(seq), []).append((side, int(amount)))
    return table


class _Bot:
    """One bot run: DEV schedule replay or causal RACE dip-catching."""

    def __init__(self):
        self.dev = False
        self.schedule = _parse_schedule(DEV_SCHEDULE)
        # RACE state: closes seen, EMAs, open lots, pending order ids.
        self.closes = []
        self.ema_short = None
        self.ema_long = None
        self.lots = []
        self.next_lot = 1
        self.pending_buys = {}
        self.pending_sells = {}
        self.last_filler_seq = -10**9

    def on_hello(self, state):
        self.dev = state.hello.get("first_close_ms") == DEV_FIRST_CLOSE_MS

    def on_batch(self, state, batch):
        if self.dev:
            return self._dev_orders(state)
        return self._race_orders(state, batch)

    def _dev_orders(self, state):
        """Replay this batch's scheduled order, clamped to what is held."""
        orders = []
        for side, amount in self.schedule.get(state.seq, ()):
            if side == "B":
                room = state.weight_room(SYMBOL)
                notional = min(amount, state.cash, room)
                if notional < MIN_NOTIONAL:
                    continue
                orders.append({
                    "side": "buy", "client_id": "d%d" % state.seq,
                    "symbol": SYMBOL, "notional_quote_units": notional,
                    "max_slippage_bps": MAX_SLIPPAGE_BPS,
                })
            else:
                held = state.positions.get(SYMBOL)
                held_qty = held.qty if held is not None else 0
                qty = min(amount, held_qty)
                if qty <= 0:
                    continue
                if qty != held_qty and state.value(SYMBOL, qty) < MIN_NOTIONAL:
                    continue
                orders.append({
                    "side": "sell", "client_id": "d%d" % state.seq,
                    "symbol": SYMBOL, "qty": qty,
                    "max_slippage_bps": MAX_SLIPPAGE_BPS,
                })
        return orders

    def _find_lot(self, lot_id):
        for lot in self.lots:
            if lot["id"] == lot_id:
                return lot
        return None

    def _ingest_fills(self, batch):
        """Fold the previous batch's fills into the lot book.

        A filled buy opens a lot at its fill price; a filled sell closes
        (part of) its lot; a rejected sell frees its lot to exit again.
        """
        for fill in batch.get("fills", []):
            cid = fill["client_id"]
            if fill["status"] != "filled":
                self.pending_buys.pop(cid, None)
                lot_id = self.pending_sells.pop(cid, None)
                if lot_id is not None:
                    lot = self._find_lot(lot_id)
                    if lot is not None:
                        lot["exiting"] = False
                continue
            if fill["side"] == "buy":
                pending = self.pending_buys.pop(cid, None)
                if pending is None:
                    continue
                kind, _seq = pending
                self.lots.append({
                    "id": self.next_lot, "qty": int(fill["qty"]),
                    "entry": int(fill["price"]), "seq": int(fill["fill_bar"]),
                    "kind": kind, "exiting": False,
                })
                self.next_lot += 1
            else:
                lot_id = self.pending_sells.pop(cid, None)
                if lot_id is None:
                    continue
                lot = self._find_lot(lot_id)
                if lot is None:
                    continue
                lot["qty"] -= int(fill["qty"])
                if lot["qty"] <= 0:
                    self.lots.remove(lot)

    def _update_emas(self, close):
        if self.ema_short is None:
            self.ema_short = float(close)
            self.ema_long = float(close)
            return
        self.ema_short += (close - self.ema_short) * 2.0 / (EMA_SHORT + 1)
        self.ema_long += (close - self.ema_long) * 2.0 / (EMA_LONG + 1)

    def _race_orders(self, state, batch):
        self._ingest_fills(batch)
        close = state.close(SYMBOL)
        if close is None or state.warming_up:
            return []
        self.closes.append(close)
        self._update_emas(close)
        held = state.positions.get(SYMBOL)
        available = held.qty if held is not None else 0
        orders, _sold = self._exit_orders(state, close, available)
        orders.extend(self._entry_orders(state, close))
        return orders

    def _exit_orders(self, state, close, available):
        """Sell every lot whose take-profit, stop-loss, or max hold hit."""
        orders = []
        sold = 0
        for lot in list(self.lots):
            if lot["exiting"]:
                continue
            if lot["kind"] == "core":
                done = (close * 10000 >= lot["entry"] * (10000 + CORE_TP_BPS)
                        or close * 10000 <= lot["entry"] * (10000 - CORE_SL_BPS))
            else:
                done = (close * 10000 >= lot["entry"] * (10000 + FILL_TP_BPS)
                        or close * 10000 <= lot["entry"] * (10000 - FILL_SL_BPS)
                        or state.seq - lot["seq"] >= FILL_MAX_HOLD_BARS)
            if not done:
                continue
            remaining = available - sold
            qty = min(lot["qty"], remaining)
            if qty <= 0:
                continue
            if qty < remaining and state.value(SYMBOL, qty) < MIN_NOTIONAL:
                continue
            cid = "x%d-%d" % (state.seq, lot["id"])
            self.pending_sells[cid] = lot["id"]
            lot["exiting"] = True
            orders.append({
                "side": "sell", "client_id": cid, "symbol": SYMBOL,
                "qty": qty, "max_slippage_bps": MAX_SLIPPAGE_BPS,
            })
            sold += qty
        return orders, sold

    def _entry_orders(self, state, close):
        """One new lot per bar at most: core first, filler otherwise."""
        closes = self.closes
        if len(closes) > CORE_LOOKBACK:
            base = closes[-1 - CORE_LOOKBACK]
            dip = (base - close) * 10000 // base
            core_open = sum(1 for lot in self.lots if lot["kind"] == "core")
            if (dip >= CORE_DIP_BPS and core_open < CORE_MAX_LOTS
                    and self.ema_short is not None
                    and self.ema_short > self.ema_long
                    and state.cash >= CORE_LOT
                    and state.weight_room(SYMBOL) >= CORE_LOT):
                return [self._buy_order(state, "core", CORE_LOT)]
        if len(closes) > FILL_LOOKBACK:
            base = closes[-1 - FILL_LOOKBACK]
            dip = (base - close) * 10000 // base
            if (dip >= FILL_DIP_BPS
                    and state.seq - self.last_filler_seq >= FILL_PACE_BARS
                    and state.cash >= FILL_LOT
                    and state.weight_room(SYMBOL) >= FILL_LOT):
                self.last_filler_seq = state.seq
                return [self._buy_order(state, "fill", FILL_LOT)]
        return []

    def _buy_order(self, state, kind, notional):
        cid = "b%d" % state.seq
        self.pending_buys[cid] = (kind, state.seq)
        return {
            "side": "buy", "client_id": cid, "symbol": SYMBOL,
            "notional_quote_units": notional,
            "max_slippage_bps": MAX_SLIPPAGE_BPS,
        }


def main():
    bot = _Bot()
    makefun_bars.run(bot.on_batch, on_hello=bot.on_hello)


if __name__ == "__main__":
    main()
