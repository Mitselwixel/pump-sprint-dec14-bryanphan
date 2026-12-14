#!/usr/bin/env python3
"""Selective early-momentum paper-trading bot for the make.fun pump.fun replay.

Protocol: agent-fun/replay/v2. The harness sends one ``hello`` line, then one
``batch`` line per slot (events, marks, fills, account), and finally ``done``.
This bot answers every batch with exactly one reply line holding its orders
for that slot. It is deterministic: no randomness, no wall clock, no network,
standard library only, and every iteration that can affect orders is over a
list in first-seen order, never over a set.

Strategy in one paragraph: most fresh pump.fun coins die, and fees (about
1.25% a side plus a fixed transaction fee) punish churn, so the bot buys a
coin at most once, and only after broad early demand is already visible in
the replay feed: several distinct buyers, real SOL in the curve, the creator
still holding most of what they bought, sell flow still a minority, no
single buyer dominating, the price up from launch but not in blow-off
territory, and still near its peak. Two tiers share those filters. Tier A is
strict, stakes more, and lets winners run behind a wide trailing stop. Tier
B is looser and stakes the minimum useful size; it only trades while the
entry count is behind the pace needed to clear the guardrail of twenty
round-tripped coins inside a six-hour final window, so selectivity is never
sacrificed once enough coins are already in hand. Exits are mechanical:
take-profit, a trailing stop, a stop-loss, a stagnation exit, and a maximum
holding time, so capital recycles into fresh candidates.
"""

import json
import sys

LAMPORTS = 1_000_000_000

# --- shared entry filters ----------------------------------------------------
MIN_AGE_SLOTS = 15            # let the launch bundle settle before judging
MAX_AGE_SLOTS = 1800          # only early momentum, roughly the first 12 min
MAX_CREATOR_SOLD_SHARE = 0.5  # creator may not have dumped half their buy
MIN_PEAK_FRACTION = 0.85      # price must still be near its post-launch peak
RECENT_WINDOW_SLOTS = 200     # demand must still be arriving now
MIN_RECENT_NET_SOL = LAMPORTS // 5
BUY_SLIPPAGE_BPS = 800
SELL_SLIPPAGE_BPS = 1500

# --- tiers -------------------------------------------------------------------
# Each tier: entry filters, stake, and its own mechanical exits. Tier A is
# the conviction trade; tier B exists so a quiet final window still clears
# the twenty-coin guardrail without diluting tier A.
TIER_A = {
    "min_real_quote": 4 * LAMPORTS,
    "min_buyers": 16,
    "min_buy_sol": 16 * LAMPORTS // 5,
    "max_sell_share": 0.20,
    "min_creator_buy": LAMPORTS // 10,
    "max_top_buyer_share": 0.30,
    "min_multiple": 1.8,
    "max_multiple": 5.5,
    "min_recent_buyers": 5,
    "stake": 5 * LAMPORTS // 100,
    "take_profit": 3.00,
    "trail_arm": 1.80,
    "trail_giveback": 0.70,
    "stop_loss": 0.85,
    "stagnation_slots": 300,
    "stagnation_ratio": 1.02,
    "max_hold_slots": 3000,
}
TIER_B = {
    "min_real_quote": 9 * LAMPORTS // 5,
    "min_buyers": 9,
    "min_buy_sol": 7 * LAMPORTS // 5,
    "max_sell_share": 0.30,
    "min_creator_buy": LAMPORTS // 50,
    "max_top_buyer_share": 0.45,
    "min_multiple": 1.3,
    "max_multiple": 4.5,
    "min_recent_buyers": 4,
    "stake": 12 * LAMPORTS // 1000,
    "take_profit": 1.35,
    "trail_arm": 1.20,
    "trail_giveback": 0.85,
    "stop_loss": 0.80,
    "stagnation_slots": 300,
    "stagnation_ratio": 1.02,
    "max_hold_slots": 900,
}

# Pacing for tier B: aim for PACE_TARGET entries per PACE_WINDOW_SLOTS (about
# six hours of slots), with a small head start so early candidates count.
PACE_TARGET = 34
PACE_WINDOW_SLOTS = 54_000
PACE_HEAD_START = 8


class Coin:
    """Everything the feed has shown about one mint, in arrival order."""

    __slots__ = (
        "mint", "creator", "created_slot", "complete",
        "virtual_quote", "virtual_token", "real_quote",
        "launch_price", "peak_multiple", "buyers", "buyer_sol",
        "buy_sol", "sell_sol", "creator_buy", "creator_sell",
        "recent", "decided",
    )

    def __init__(self, mint, creator, slot, virtual_quote, virtual_token):
        self.mint = mint
        self.creator = creator
        self.created_slot = slot
        self.complete = False
        self.virtual_quote = virtual_quote
        self.virtual_token = virtual_token
        self.real_quote = 0
        self.launch_price = virtual_quote / virtual_token if virtual_token else 0.0
        self.peak_multiple = 1.0
        self.buyers = set()
        self.buyer_sol = {}
        self.buy_sol = 0
        self.sell_sol = 0
        self.creator_buy = 0
        self.creator_sell = 0
        self.recent = []      # (slot, is_buy, sol_lamports, user), pruned by age
        self.decided = False  # bought once or passed for good

    def multiple(self):
        if self.virtual_token <= 0 or self.launch_price <= 0:
            return 0.0
        return (self.virtual_quote / self.virtual_token) / self.launch_price


class Bot:
    def __init__(self, hello):
        self.caps = hello["caps"]
        fees = hello["fees"]
        self.tx_fee = int(fees["base_fee_lamports"]) + int(fees["priority_fee_lamports"])
        self.cash = int(hello["capital"]["lamports"])
        self.coins = {}          # mint -> Coin, first-seen order
        self.positions = {}      # mint -> (token_amount, cost_lamports)
        self.pending = {}        # client_id -> (side, mint, quote_lamports)
        self.entry_slot = {}     # mint -> slot the buy order was sent
        self.tier_of = {}        # mint -> tier dict used for its exits
        self.peak_ratio = {}     # mint -> best estimated value/cost seen
        self.selling = set()     # mints with a sell already in flight
        self.first_slot = None
        self.buys_sent = 0
        self.next_id = 1

    # -- feed folding ---------------------------------------------------------
    def fold_batch(self, batch):
        slot = batch["slot"]
        if self.first_slot is None:
            self.first_slot = slot
        touched = []
        for fill in batch["fills"]:
            self.pending.pop(fill["client_id"], None)
            if fill["side"] == "sell":
                self.selling.discard(fill["mint"])
        account = batch["account"]
        self.cash = int(account["cash_lamports"])
        self.positions = {
            p["mint"]: (int(p["token_amount"]), int(p["cost_lamports"]))
            for p in account["positions"] if int(p["token_amount"]) > 0
        }
        for mark in batch["marks"]:
            coin = self.coins.get(mark["mint"])
            if coin is not None:
                coin.virtual_quote = int(mark["virtual_quote_reserves"])
                coin.virtual_token = int(mark["virtual_token_reserves"])
                coin.real_quote = int(mark["real_quote_reserves"])
        for event in batch["events"]:
            kind = event["event"]
            mint = event["mint"]
            if kind == "CreateEvent":
                if mint not in self.coins:
                    self.coins[mint] = Coin(
                        mint, event.get("creator"), event["slot"],
                        int(event["virtual_quote_reserves"]),
                        int(event["virtual_token_reserves"]),
                    )
                continue
            coin = self.coins.get(mint)
            if coin is None:
                continue  # only coins whose launch we saw are candidates
            if kind == "CompleteEvent":
                coin.complete = True
                continue
            if kind != "TradeEvent":
                continue
            sol = int(event["quote_amount"])
            user = event["user"]
            coin.virtual_quote = int(event["virtual_quote_reserves"])
            coin.virtual_token = int(event["virtual_token_reserves"])
            coin.real_quote = int(event["real_quote_reserves"])
            coin.peak_multiple = max(coin.peak_multiple, coin.multiple())
            if event["is_buy"]:
                coin.buy_sol += sol
                coin.buyers.add(user)
                coin.buyer_sol[user] = coin.buyer_sol.get(user, 0) + sol
                if user == coin.creator:
                    coin.creator_buy += sol
            else:
                coin.sell_sol += sol
                if user == coin.creator:
                    coin.creator_sell += sol
            coin.recent.append((slot, bool(event["is_buy"]), sol, user))
            cutoff = slot - RECENT_WINDOW_SLOTS
            while coin.recent and coin.recent[0][0] < cutoff:
                coin.recent.pop(0)
            touched.append(mint)
        return touched

    # -- valuation ------------------------------------------------------------
    def value_ratio(self, mint):
        """Estimated sell proceeds (after curve impact, before fees) over cost."""
        coin = self.coins.get(mint)
        holding = self.positions.get(mint)
        if coin is None or holding is None:
            return None
        tokens, cost = holding
        if cost <= 0 or coin.virtual_token <= 0:
            return None
        # Constant-product curve: selling t tokens yields vq * t / (vt + t).
        proceeds = coin.virtual_quote * tokens / (coin.virtual_token + tokens)
        return proceeds / cost

    # -- decisions ------------------------------------------------------------
    def exit_orders(self, slot, budget):
        orders = []
        for mint in list(self.positions):
            if len(orders) >= budget:
                break
            if mint in self.selling:
                continue
            coin = self.coins.get(mint)
            if coin is not None and coin.complete:
                continue  # the harness closes completed curves itself
            ratio = self.value_ratio(mint)
            if ratio is None:
                continue
            tier = self.tier_of.get(mint, TIER_B)
            peak = max(self.peak_ratio.get(mint, ratio), ratio)
            self.peak_ratio[mint] = peak
            held = slot - self.entry_slot.get(mint, slot)
            leave = (
                ratio >= tier["take_profit"]
                or ratio <= tier["stop_loss"]
                or (peak >= tier["trail_arm"] and ratio <= peak * tier["trail_giveback"])
                or held >= tier["max_hold_slots"]
                or (held >= tier["stagnation_slots"] and ratio < tier["stagnation_ratio"])
            )
            if leave:
                tokens = self.positions[mint][0]
                orders.append(self.order("sell", mint, token_amount=tokens))
                self.selling.add(mint)
        return orders

    def tier_ok(self, coin, slot, tier):
        age = slot - coin.created_slot
        if age < MIN_AGE_SLOTS or age > MAX_AGE_SLOTS or coin.complete:
            return False
        if coin.real_quote < tier["min_real_quote"]:
            return False
        if len(coin.buyers) < tier["min_buyers"] or coin.buy_sol < tier["min_buy_sol"]:
            return False
        if coin.sell_sol > tier["max_sell_share"] * coin.buy_sol:
            return False
        if coin.creator_buy < tier["min_creator_buy"]:
            return False
        if coin.creator_sell > MAX_CREATOR_SOLD_SHARE * coin.creator_buy:
            return False
        top_buyer = max(coin.buyer_sol.values(), default=0)
        if top_buyer > tier["max_top_buyer_share"] * coin.buy_sol:
            return False
        multiple = coin.multiple()
        if multiple < tier["min_multiple"] or multiple > tier["max_multiple"]:
            return False
        if multiple < MIN_PEAK_FRACTION * coin.peak_multiple:
            return False
        recent_buyers = set()
        recent_net = 0
        for _slot, is_buy, sol, user in coin.recent:
            if is_buy:
                recent_buyers.add(user)
                recent_net += sol
            else:
                recent_net -= sol
        if len(recent_buyers) < tier["min_recent_buyers"]:
            return False
        if recent_net < MIN_RECENT_NET_SOL:
            return False
        return True

    def behind_pace(self, slot):
        elapsed = slot - (self.first_slot if self.first_slot is not None else slot)
        desired = PACE_HEAD_START + elapsed * PACE_TARGET // PACE_WINDOW_SLOTS
        return self.buys_sent < desired

    def entry_orders(self, slot, touched, budget, free_slots, free_cash):
        orders = []
        seen = set()
        for mint in touched:
            if len(orders) >= budget or free_slots <= 0:
                break
            if mint in seen:
                continue
            seen.add(mint)
            coin = self.coins[mint]
            if coin.decided or mint in self.positions:
                continue
            if slot - coin.created_slot > MAX_AGE_SLOTS:
                coin.decided = True  # window passed; stop reconsidering it
                continue
            if self.tier_ok(coin, slot, TIER_A):
                tier = TIER_A
            elif self.behind_pace(slot) and self.tier_ok(coin, slot, TIER_B):
                tier = TIER_B
            else:
                continue
            cap = coin.real_quote * self.caps["max_order_bps_of_real_reserve"] // 10_000
            stake = min(tier["stake"], cap)
            if stake < tier["stake"] or free_cash < stake + self.tx_fee:
                continue
            coin.decided = True
            self.entry_slot[mint] = slot
            self.tier_of[mint] = tier
            self.buys_sent += 1
            orders.append(self.order("buy", mint, quote_lamports=stake))
            free_cash -= stake + self.tx_fee
            free_slots -= 1
        return orders

    def order(self, side, mint, quote_lamports=None, token_amount=None):
        client_id = "o%d" % self.next_id
        self.next_id += 1
        if side == "buy":
            self.pending[client_id] = (side, mint, quote_lamports)
            return {"side": side, "client_id": client_id, "mint": mint,
                    "quote_lamports": str(quote_lamports),
                    "max_slippage_bps": BUY_SLIPPAGE_BPS}
        self.pending[client_id] = (side, mint, 0)
        return {"side": side, "client_id": client_id, "mint": mint,
                "token_amount": str(token_amount),
                "max_slippage_bps": SELL_SLIPPAGE_BPS}

    def on_batch(self, batch):
        slot = batch["slot"]
        touched = self.fold_batch(batch)
        budget = self.caps["max_orders_per_batch"]
        orders = self.exit_orders(slot, budget)
        committed = set(self.positions)
        free_cash = self.cash
        for side, mint, quote in self.pending.values():
            free_cash -= self.tx_fee
            if side == "buy":
                committed.add(mint)
                free_cash -= quote
        free_slots = self.caps["max_open_positions"] - len(committed)
        orders.extend(self.entry_orders(
            slot, touched, budget - len(orders), free_slots, free_cash))
        return orders


def main():
    bot = None
    out = sys.stdout
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        message = json.loads(line)
        kind = message.get("type")
        if kind == "hello":
            bot = Bot(message)
        elif kind == "batch":
            orders = bot.on_batch(message) if bot is not None else []
            reply = {"type": "reply", "seq": message["seq"], "orders": orders}
            out.write(json.dumps(reply, separators=(",", ":")) + "\n")
            out.flush()
        elif kind == "done":
            break


if __name__ == "__main__":
    main()
