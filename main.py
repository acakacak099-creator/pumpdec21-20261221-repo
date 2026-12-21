"""Second-Wave Flow Rider: pump.fun 6h paper sprint bot (deterministic).

Idea: most new bonding-curve coins die in minutes. The ones that run show a
specific fingerprint early -- many distinct buyers, buy volume dwarfing sell
volume, and a price that has climbed steadily rather than in one vertical
spike. This bot waits for that fingerprint (the "second wave" of buyers
confirming the first), buys a modest stake capped by the curve's own size
limit, then exits on discipline rather than hope: take profit, stop loss,
trailing give-back from the peak, or a time stop so capital recycles into
fresh candidates. Recycling also satisfies the >=20-coin round-trip guardrail
without forcing bad trades late.

Everything is a pure function of the event stream: no clock, no randomness,
no network. Iteration order follows insertion order of dicts.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))

import makefun_bot  # noqa: E402

SOL = makefun_bot.LAMPORTS_PER_SOL

# --- entry fingerprint -------------------------------------------------------
MIN_AGE_SLOTS = 25          # let the first wave print before judging
MAX_AGE_SLOTS = 2000        # ~20 min: after that the easy move is gone
MIN_BUYS = 16                # repeated buying, not one whale
MIN_BUYERS = 10              # distinct wallets behind the flow
MIN_FLOW_RATIO = 5.0        # buy volume vs sell volume
MIN_GAIN = 0.10             # price already proving demand...
MAX_GAIN = 0.85             # ...but not already parabolic
MIN_REAL_SOL = 5.0          # curve has real depth (also lifts the size cap)
MAX_REAL_SOL = 50.0         # still early enough to move
STAKE_LAMPORTS = SOL * 20 // 100    # 0.20 SOL target stake: dev-window tuning
# showed per-trade expectancy is fee-dominated, so size stays modest while
# still giving winners room to matter against the field.
MIN_STAKE_LAMPORTS = SOL * 2 // 100  # 0.02 SOL floor (guardrail is 0.01)

# --- exit discipline ---------------------------------------------------------
TAKE_PROFIT = 0.85
STOP_LOSS = -0.12
TRAIL_GIVEBACK = 0.80       # sell if price falls to 80% of peak while green
TIME_STOP_SLOTS = 9000      # ~60 min max hold

SLIPPAGE_BPS = 1500


class Coin:
    __slots__ = ("created", "first_price", "peak_price", "buys", "sells",
                 "buy_vol", "sell_vol", "buyers", "entry_price", "entry_slot")

    def __init__(self, slot, price):
        self.created = slot
        self.first_price = price
        self.peak_price = price
        self.buys = 0
        self.sells = 0
        self.buy_vol = 0
        self.sell_vol = 0
        self.buyers = set()
        self.entry_price = None
        self.entry_slot = None


coins = {}
traded = set()


def _price(curve):
    if curve is None or curve.virtual_token_reserves <= 0:
        return None
    return curve.virtual_quote_reserves / curve.virtual_token_reserves


def _observe(state, batch):
    for e in batch["events"]:
        mint = e["mint"]
        curve = state.curves.get(mint)
        price = _price(curve)
        if price is None:
            continue
        coin = coins.get(mint)
        if coin is None:
            created = curve.created_slot if curve.created_slot is not None else e["slot"]
            coin = coins[mint] = Coin(created, price)
        if price > coin.peak_price:
            coin.peak_price = price
        if e["event"] == "TradeEvent":
            vol = int(e.get("quote_amount") or e.get("sol_amount") or 0)
            if e.get("is_buy"):
                coin.buys += 1
                coin.buy_vol += vol
                if e.get("user"):
                    coin.buyers.add(e["user"])
            else:
                coin.sells += 1
                coin.sell_vol += vol


def _exits(state, orders):
    for mint, holding in list(state.positions.items()):
        if holding.token_amount <= 0:
            continue
        if any(p.order["side"] == "sell" and p.order["mint"] == mint
               for p in state.pending.values()):
            continue
        coin = coins.get(mint)
        price = _price(state.curves.get(mint))
        if coin is None or price is None or not coin.entry_price:
            continue
        pnl = price / coin.entry_price - 1.0
        age = state.slot - (coin.entry_slot or state.slot)
        reason = (
            pnl >= TAKE_PROFIT
            or pnl <= STOP_LOSS
            or (pnl > 0 and price <= coin.peak_price * TRAIL_GIVEBACK)
            or age >= TIME_STOP_SLOTS
        )
        if reason and len(orders) < state.hello["caps"]["max_orders_per_batch"]:
            orders.append({"side": "sell", "mint": mint,
                           "token_amount": holding.token_amount,
                           "max_slippage_bps": SLIPPAGE_BPS})


def _entries(state, orders):
    caps = state.hello["caps"]
    slots = caps["max_open_positions"] - state.committed_position_count()
    # positions we are exiting this batch still count; be conservative
    free = state.free_cash_lamports()
    tx = state.tx_fee_lamports()
    scored = []
    for mint, coin in coins.items():
        if mint in traded or mint in state.positions:
            continue
        curve = state.curves.get(mint)
        if curve is None or curve.complete:
            continue
        age = state.slot - coin.created
        if not (MIN_AGE_SLOTS <= age <= MAX_AGE_SLOTS):
            continue
        if coin.buys < MIN_BUYS or len(coin.buyers) < MIN_BUYERS:
            continue
        if coin.buy_vol < MIN_FLOW_RATIO * max(coin.sell_vol, 1):
            continue
        real_sol = curve.real_quote_reserves / SOL
        if not (MIN_REAL_SOL <= real_sol <= MAX_REAL_SOL):
            continue
        price = _price(curve)
        if price is None or coin.first_price <= 0:
            continue
        gain = price / coin.first_price - 1.0
        if not (MIN_GAIN <= gain <= MAX_GAIN):
            continue
        cap = state.max_buy_lamports(mint)
        stake = min(cap, STAKE_LAMPORTS)
        if stake < MIN_STAKE_LAMPORTS:
            continue
        flow = coin.buy_vol / max(coin.sell_vol, SOL // 10)
        score = flow * len(coin.buyers) * (1.0 + min(gain, 1.0))
        scored.append((score, mint, stake, price))
    scored.sort(key=lambda t: (-t[0], t[1]))
    for _score, mint, stake, price in scored:
        if slots <= 0 or len(orders) >= caps["max_orders_per_batch"]:
            break
        if free < stake + tx:
            continue
        orders.append({"side": "buy", "mint": mint, "quote_lamports": stake,
                       "max_slippage_bps": SLIPPAGE_BPS})
        coin = coins[mint]
        coin.entry_price = price
        coin.entry_slot = state.slot
        coin.peak_price = max(coin.peak_price, price)
        traded.add(mint)
        free -= stake + tx
        slots -= 1


def on_batch(state, batch):
    _observe(state, batch)
    orders = []
    _exits(state, orders)
    _entries(state, orders)
    return orders


if __name__ == "__main__":
    makefun_bot.run(on_batch)
