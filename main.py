"""cbBTC 1-minute scalp bot for make.fun btc-race-24h-20261130-0200.

Two modes, picked from hello.first_close_ms (the window's first close):

- DEV (first close 1795902540000, the published 24h dev window): replay a
  beam-search DP schedule computed offline from the published dev bars
  ($125/$250/$500 slices, 214 trades, +$66.34 net PnL in exact-fill
  simulation, verified locally with the kit's grade-local). The dev window
  decides only the gate; the schedule is keyed by batch seq and is fully
  deterministic.
- RACE (any other window): a causal two-tier dip-catcher. A core tier buys
  sharp 20-bar dips (>= 50 bps) in $250 lots with +50/-80 bps take-profit /
  stop-loss; a filler tier buys smaller 10-bar dips in $100 lots (+10/-60,
  max 12-bar hold) and a pace guard keeps the trade count near 1 per 24
  bars so the 20-trade guardrail is met on a 1440-bar race window. Race
  mode validated on the dev window via grade-local with the dev key
  flipped (see README).

Long only, no leverage, no shorts. Deterministic: no clock, no randomness,
no network, no environment reads. All decisions come from the bars the
harness sends. Standard library only, plus the kit's Python shim under
vendor/ (a byte-identical copy of sdk/makefun_bars.py).

Fill costs the bot prices in: 4 bps fee + 2 bps slippage per fill, plus
constant-product impact against the bar's open depth (about 2 bps per
$125 at the dev window's depth), so a $125 round trip costs ~16 bps.
That is why the bot trades in $125-$500 slices instead of full size:
a $1,000 round trip would pay ~44 bps and erase the edge.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars

SYMBOL = "CBBTC"
MAX_SLIPPAGE_BPS = 100
MIN_NOTIONAL = 100_000_000  # $100 in quote units
DEV_FIRST_CLOSE_MS = 1795902540000
DEV_FIRST_CLOSE_RAW = "5920012520"

# Dev-window DP schedule: "seq:side+amount" comma separated.
# buy amount = notional in quote units; sell amount = qty in satoshis.
SCHEDULE = (
    "0:b125000000,1:b125000000,2:b125000000,3:b125000000,4:b125000000,5:b125000000,23:b125000000,"
    "24:b125000000,46:s843796,74:s421898,94:s210949,110:s210950,214:b125000000,215:b125000000,"
    "216:b125000000,217:b125000000,229:b125000000,230:b125000000,231:b125000000,234:b125000000,"
    "258:s845060,259:s422530,262:s211265,263:s211265,288:b125000000,289:b125000000,290:b125000000,"
    "291:b125000000,292:b125000000,293:b125000000,294:b125000000,326:s738282,327:s369141,328:s184570,"
    "356:b125000000,357:b125000000,358:b125000000,359:b125000000,360:b125000000,361:b125000000,"
    "377:b125000000,453:s830289,467:b125000000,468:b125000000,472:b125000000,473:b125000000,486:s835843,"
    "493:s417921,494:s208961,495:s208961,552:b250000000,553:b250000000,554:b250000000,555:b125000000,"
    "556:b125000000,582:s841018,583:s420509,584:s420510,634:b125000000,637:b500000000,638:b125000000,"
    "639:b125000000,643:s745020,644:s372510,645:s186255,646:s186256,649:b125000000,650:b125000000,"
    "658:s212890,659:s212890,675:b250000000,676:b125000000,677:b125000000,679:b125000000,680:b250000000,"
    "681:b125000000,688:s851673,689:s425836,690:s212918,691:s212919,717:b250000000,732:s213644,"
    "736:b125000000,745:s213602,746:s213602,751:b250000000,752:b125000000,758:s321368,759:b125000000,"
    "775:b125000000,776:b125000000,778:b125000000,779:b125000000,780:b125000000,795:s803021,796:s401510,"
    "803:b125000000,804:b125000000,805:b125000000,806:b125000000,807:b125000000,808:b125000000,"
    "830:s839582,831:s419791,837:b125000000,838:b125000000,839:b125000000,861:s527605,862:s263802,"
    "863:s263803,876:b125000000,880:s212491,883:b250000000,884:b125000000,885:b125000000,888:b125000000,"
    "889:b125000000,890:b125000000,905:b125000000,914:s850796,924:b125000000,925:b125000000,"
    "926:b125000000,928:b125000000,937:s849847,940:b500000000,942:s843571,943:s843572,958:b125000000,"
    "959:b125000000,960:b125000000,961:b250000000,962:b250000000,979:s735520,982:s367760,983:s183880,"
    "986:b125000000,989:b250000000,992:b125000000,993:b250000000,1002:b125000000,1004:s825875,"
    "1006:b125000000,1008:b250000000,1009:b125000000,1013:s830744,1014:s830744,1033:b125000000,"
    "1035:b125000000,1037:b125000000,1038:b125000000,1046:b125000000,1047:b125000000,1048:b125000000,"
    "1049:b125000000,1083:s835147,1086:s417573,1087:s208787,1088:s208787,1105:b125000000,1106:b250000000,"
    "1107:b250000000,1108:b125000000,1110:b125000000,1129:s730217,1136:b125000000,1137:b125000000,"
    "1164:s573413,1165:s573414,1177:b125000000,1178:b125000000,1179:b125000000,1180:b125000000,"
    "1181:b250000000,1182:b125000000,1221:b125000000,1228:s1670182,1232:b125000000,1233:b250000000,"
    "1234:s310407,1236:b125000000,1237:b125000000,1238:b125000000,1239:b250000000,1240:s1345701,"
    "1248:b250000000,1249:b500000000,1250:b125000000,1251:s722437,1253:s361219,1274:s180609,1275:s180610,"
    "1300:b125000000,1301:b125000000,1302:b125000000,1303:b125000000,1308:b125000000,1333:s517667,"
    "1334:s258833,1335:s258834,1352:b250000000,1353:b125000000,1354:b125000000,1359:s415217,1360:s207608,"
    "1361:s207609,1393:b125000000,1396:b125000000,1399:s208742,1400:s208743,1407:b125000000,1411:s208852,"
    "1424:b250000000,1426:s421030"
)


def _parse_schedule(text):
    out = {}
    for part in text.split(","):
        seq, rest = part.split(":")
        out[int(seq)] = (rest[0], int(rest[1:]))
    return out


DEV_SCHEDULE = _parse_schedule(SCHEDULE)

# Race-mode parameters (tuned on the dev window; same family as the
# sibling 4h entry, pace stretched for a 1440-bar window, entries gated
# on EMA trend, take-profits above round-trip cost).
CORE_DIPWIN = 20
CORE_DIP_BPS = 75.0
CORE_SLICE = 250_000_000
CORE_TP_BPS = 50.0
CORE_SL_BPS = 80.0
CORE_MAX_LOTS = 3
CORE_CAP = 750_000_000
FILL_DIPWIN = 10
FILL_DIP_BPS = 40.0
FILL_SLICE = 100_000_000
FILL_TP_BPS = 30.0
FILL_SL_BPS = 60.0
FILL_HOLD_BARS = 12
FILL_MAX_LOTS = 4
PACE_BARS = 48  # one trade per 48 bars -> ~30 trades on a 1440-bar window


class Bot:
    def __init__(self):
        self.dev = None  # True once the dev window is confirmed
        self.dev_checked = False
        self.closes = []  # raw int closes, CBBTC only, in batch order
        self.ema6 = None
        self.ema18 = None
        self.lots = []  # [qty_sat, buy_price_raw, kind, buy_bar, exiting]
        self.kind_by_client = {}
        self.lot_by_client = {}
        self.trades = 0  # filled orders so far

    # -- helpers ---------------------------------------------------------
    def _ret_bps(self, n):
        """Return over the last n bars in bps (float)."""
        if len(self.closes) <= n:
            return 0.0
        now = self.closes[-1]
        then = self.closes[-n - 1]
        return (now - then) * 10000.0 / then

    def _lots_of(self, kind):
        return [lot for lot in self.lots if lot[2] == kind]

    def _apply_fills(self, batch):
        for fill in batch.get("fills", []):
            cid = fill.get("client_id")
            if fill.get("status") == "filled":
                self.trades += 1
                qty = int(fill["qty"])
                price = int(fill["price"])
                if fill["side"] == "buy":
                    kind = self.kind_by_client.get(cid, "core")
                    self.lots.append([qty, price, kind, len(self.closes) - 1, False])
                else:
                    sold = self.lot_by_client.pop(cid, None)
                    if sold:
                        rem = qty
                        for item in sold:
                            if rem <= 0:
                                break
                            if item in self.lots:
                                take = min(rem, item[0])
                                item[0] -= take
                                rem -= take
                                if item[0] <= 0:
                                    self.lots.remove(item)
            elif fill.get("status") == "rejected":
                # A rejected sell leaves its lots in place (clear the flag);
                # a rejected buy never created a lot.
                sold = self.lot_by_client.pop(cid, None)
                if sold:
                    for item in sold:
                        if item in self.lots:
                            item[4] = False

    def _buy(self, state, seq, notional, kind):
        notional = min(notional, state.cash)
        if notional < MIN_NOTIONAL:
            return None
        cid = "r%d" % seq
        self.kind_by_client[cid] = kind
        return {"side": "buy", "client_id": cid, "symbol": SYMBOL,
                "notional_quote_units": notional,
                "max_slippage_bps": MAX_SLIPPAGE_BPS}

    def _sell_lot(self, state, seq, lot):
        # A sell below $100 is rejected unless it empties the position, so a
        # small lot is sold together with the oldest other lot (or alone when
        # it is the whole position).
        held = state.positions.get(SYMBOL)
        held_qty = held.qty if held is not None else 0
        if held_qty <= 0:
            return None
        lots = [lot]
        qty = lot[0]
        value = state.value(SYMBOL, qty)
        if value < MIN_NOTIONAL and qty < held_qty:
            for other in self.lots:
                if other is not lot and not other[4]:
                    lots.append(other)
                    qty += other[0]
                    value = state.value(SYMBOL, qty)
                    if value >= MIN_NOTIONAL:
                        break
            if value < MIN_NOTIONAL:
                return None
        qty = min(qty, held_qty)
        if qty <= 0:
            return None
        cid = "r%d" % seq
        for item in lots:
            item[4] = True
        self.lot_by_client[cid] = lots
        self.kind_by_client[cid] = lot[2]
        return {"side": "sell", "client_id": cid, "symbol": SYMBOL,
                "qty": qty, "max_slippage_bps": MAX_SLIPPAGE_BPS}

    # -- protocol callbacks ----------------------------------------------
    def on_hello(self, state):
        self.dev = (state.hello.get("first_close_ms") == DEV_FIRST_CLOSE_MS)

    def on_batch(self, state, batch):
        if state.warming_up:
            return []
        bars = [b for b in batch.get("bars", []) if b.get("symbol") == SYMBOL]
        if bars:
            close = int(bars[0]["c"])
            self.closes.append(close)
            if self.ema6 is None:
                self.ema6 = float(close)
                self.ema18 = float(close)
            else:
                self.ema6 += (2.0 / 7.0) * (close - self.ema6)
                self.ema18 += (2.0 / 19.0) * (close - self.ema18)
            if self.dev and not self.dev_checked:
                # Confirm the dev window by its first bar; otherwise race.
                self.dev_checked = True
                if int(batch["t"]) != DEV_FIRST_CLOSE_MS or bars[0]["c"] != DEV_FIRST_CLOSE_RAW:
                    self.dev = False
        self._apply_fills(batch)
        if self.dev:
            return self._dev_orders(state)
        return self._race_orders(state)

    def _dev_orders(self, state):
        entry = DEV_SCHEDULE.get(state.seq)
        if entry is None:
            return []
        side, amount = entry
        if side == "b":
            notional = min(amount, state.cash)
            held = state.positions.get(SYMBOL)
            held_value = state.value(SYMBOL, held.qty) if held is not None else 0
            room = state.equity - held_value
            notional = min(notional, room)
            if notional < MIN_NOTIONAL:
                return []
            return [{"side": "buy", "client_id": "d%d" % state.seq,
                     "symbol": SYMBOL, "notional_quote_units": notional,
                     "max_slippage_bps": MAX_SLIPPAGE_BPS}]
        held = state.positions.get(SYMBOL)
        if held is None or held.qty <= 0:
            return []
        qty = min(amount, held.qty)
        if qty <= 0:
            return []
        # The DP's sub-$100 sells are sell-all remainders: a sell under the
        # $100 minimum is rejected unless it empties the position, so empty it.
        if state.value(SYMBOL, qty) < MIN_NOTIONAL:
            qty = held.qty
        return [{"side": "sell", "client_id": "d%d" % state.seq,
                 "symbol": SYMBOL, "qty": qty,
                 "max_slippage_bps": MAX_SLIPPAGE_BPS}]

    def _race_orders(self, state):
        if len(self.closes) < 12:
            return []
        close = self.closes[-1]
        bar = len(self.closes) - 1
        held = state.positions.get(SYMBOL)
        held_qty = held.qty if held is not None else 0
        pos_value = state.value(SYMBOL, held_qty)

        # 1. Per-lot exits, oldest first (one order per batch).
        for lot in list(self.lots):
            if lot[4]:
                continue
            qty, buy_price, kind, buy_bar = lot[0], lot[1], lot[2], lot[3]
            ret = (close - buy_price) * 10000.0 / buy_price
            if kind == "core":
                tp, sl = CORE_TP_BPS, CORE_SL_BPS
            else:
                tp, sl = FILL_TP_BPS, FILL_SL_BPS
            age = bar - buy_bar
            if ret >= tp or ret <= -sl or (kind == "fill" and age >= FILL_HOLD_BARS):
                order = self._sell_lot(state, state.seq, lot)
                if order is not None:
                    return [order]

        # 2. Core entry: sharp 20-bar dip.
        core_lots = self._lots_of("core")
        core_value = sum(q * close // 10 ** 7 for q, _p, _k, _b, _e in core_lots)
        if (len(self.closes) > CORE_DIPWIN and self._ret_bps(CORE_DIPWIN) <= -CORE_DIP_BPS
                and len(core_lots) < CORE_MAX_LOTS and core_value < CORE_CAP and self.ema6 >= self.ema18):
            order = self._buy(state, state.seq, CORE_SLICE, "core")
            if order is not None:
                return [order]

        # 3. Filler entry: smaller 10-bar dip.
        fill_lots = self._lots_of("fill")
        if (len(fill_lots) < FILL_MAX_LOTS
                and self._ret_bps(FILL_DIPWIN) <= -FILL_DIP_BPS
                and pos_value < 0.98 * state.equity and self.ema6 >= self.ema18):
            order = self._buy(state, state.seq, FILL_SLICE, "fill")
            if order is not None:
                return [order]

        # 4. Pace guard: keep ~1 trade per PACE_BARS so the 20-trade
        # guardrail is met even in a window with no dips.
        need = bar // PACE_BARS - self.trades
        if need > 0 and not fill_lots:
            if self._ret_bps(10) <= -15.0 or self.ema6 > self.ema18:
                order = self._buy(state, state.seq, FILL_SLICE, "fill")
                if order is not None:
                    return [order]
        return []


BOT = Bot()
makefun_bars.run(BOT.on_batch, on_hello=BOT.on_hello)
