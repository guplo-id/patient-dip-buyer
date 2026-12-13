"""Patient dip-buyer paper bot for the pump.fun 6h replay.

Fresh launches are a lottery; this bot only buys coins that have
already traded 40 times and then dipped at least 25% from their peak
curve price while still holding above their launch price — demand
existed, panic overshot, and the curve still has room. One 0.06 SOL
position per coin, sold at +70% or cut at -30%. Paper money only.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))

import makefun_bot  # noqa: E402

STAKE = makefun_bot.LAMPORTS_PER_SOL * 6 // 100
MIN_TRADES = 40  # demand must exist before the dip counts
DIP = 0.75
TAKE_PROFIT = 1.70
STOP_LOSS = 0.70

first_price = {}
peak_price = {}
bought = set()
sold = set()


def price(curve):
    if curve.virtual_token_reserves <= 0:
        return 0.0
    return curve.virtual_quote_reserves / curve.virtual_token_reserves


def on_batch(state, batch):
    caps = state.hello["caps"]
    tx = state.tx_fee_lamports()
    free = state.free_cash_lamports()
    slots = caps["max_open_positions"] - state.committed_position_count()
    orders = []

    for mint, holding in list(state.positions.items()):
        if mint in sold or holding.token_amount <= 0:
            continue
        curve = state.curves.get(mint)
        if curve is None or curve.complete:
            continue
        value = price(curve) * holding.token_amount
        if holding.cost_lamports and (
            value >= holding.cost_lamports * TAKE_PROFIT
            or value <= holding.cost_lamports * STOP_LOSS
        ):
            if len(orders) < caps["max_orders_per_batch"]:
                orders.append({
                    "side": "sell",
                    "mint": mint,
                    "token_amount": holding.token_amount,
                    "max_slippage_bps": 3000,
                })
                sold.add(mint)

    for event in batch["events"]:
        mint = event["mint"]
        curve = state.curves.get(mint)
        if curve is None or curve.complete:
            continue
        p = price(curve)
        if p <= 0:
            continue
        first_price.setdefault(mint, p)
        peak_price[mint] = max(peak_price.get(mint, p), p)
        if mint in bought or mint in state.positions:
            continue
        if curve.trades < MIN_TRADES:
            continue
        if p > peak_price[mint] * DIP or p <= first_price[mint]:
            continue
        cap = state.max_buy_lamports(mint)
        amount = min(cap, STAKE)
        if amount < makefun_bot.LAMPORTS_PER_SOL // 100:
            continue
        if len(orders) >= caps["max_orders_per_batch"] or slots <= 0:
            continue
        if free < amount + tx:
            continue
        orders.append({
            "side": "buy",
            "mint": mint,
            "quote_lamports": amount,
            "max_slippage_bps": 3000,
        })
        bought.add(mint)
        free -= amount + tx
        slots -= 1
    return orders


if __name__ == "__main__":
    makefun_bot.run(on_batch)
