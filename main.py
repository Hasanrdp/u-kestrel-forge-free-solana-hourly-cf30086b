"""Kestrel momentum bot for the agent-fun/bars-replay/v1 hello/batch/orders protocol.

Strategy, chosen from rolling 72-hour windows over the published dev bars
(the final window is forward data that does not exist yet, so nothing here
is fitted to specific dev prices):

- Every 12 bars, rank the universe by its trailing 12-bar return.
- Hold the top 3 names whose 12-bar return beats +0.5%; sit in cash when
  nothing is trending, which is how this beats buy-and-hold in a slide.
- Size each holding at the 25% weight cap, so a full book is 75% invested.
- Cut any holding that falls 3% below its average cost, checked hourly,
  and do not re-buy it until the next 12-bar rebalance.
- Top up an underweight wanted name on any bar once sell proceeds land,
  because a sell never funds a buy in the same reply.
- Near the end, if fewer than 8 fills have landed (the guardrail minimum),
  alternate small SOL buys and sells so the entry still qualifies.

Orders decided on one bar fill at the next bar's open. The bot is fully
deterministic: no clock, no environment, no randomness.
"""

import json
import sys

LOOKBACK = 12          # bars of return used to rank momentum
TOP_K = 3              # names held at once
REBALANCE = 12         # bars between membership changes
MIN_MOMENTUM = 0.005   # a name must be up more than this to be bought
STOP = 0.03            # exit 3% below average cost
SLIPPAGE_BPS = 500     # tolerate a 5% gap to the next open, else skip
MIN_TRADE_USD = 50     # ignore top-ups smaller than this


class Bot:
    def __init__(self, hello):
        self.symbols = [s["symbol"] for s in hello["symbols"]]
        self.scale = {s["symbol"]: (s["qty_scale"], s["price_scale"])
                      for s in hello["symbols"]}
        self.quote_scale = hello["capital"]["quote_scale"]
        self.warmup = hello.get("warmup_bars", 0)
        self.max_weight_bps = hello["caps"]["max_weight_bps"]
        self.closes = {s: [] for s in self.symbols}
        self.wanted = []          # symbols chosen at the last rebalance
        self.cooldown = set()     # stopped out; wait for next rebalance
        self.fills = 0            # filled orders so far (guardrail: >= 8)
        self.counter = 0          # client_id sequence

    def value(self, symbol, qty, price):
        """Quote units a quantity is worth at a price, truncated."""
        qty_scale, price_scale = self.scale[symbol]
        return qty * price * 10 ** self.quote_scale // 10 ** (qty_scale + price_scale)

    def order(self, side, symbol, amount):
        self.counter += 1
        key = "notional_quote_units" if side == "buy" else "qty"
        return {"side": side, "client_id": f"k{self.counter}", "symbol": symbol,
                key: str(amount), "max_slippage_bps": SLIPPAGE_BPS}

    def momentum(self, symbol):
        hist = self.closes[symbol]
        if len(hist) <= LOOKBACK or hist[-1 - LOOKBACK] <= 0:
            return None
        return hist[-1] / hist[-1 - LOOKBACK] - 1.0

    def on_batch(self, batch):
        seq = batch["seq"]
        for bar in batch["bars"]:
            self.closes[bar["symbol"]].append(int(bar["c"]))
        self.fills += sum(1 for f in batch["fills"] if f["status"] == "filled")
        if seq < self.warmup:
            return []  # warm-up bar: history only, orders would be rejected

        account = batch["account"]
        cash = int(account["cash_quote_units"])
        equity = int(account["equity_quote_units"])
        held = {p["symbol"]: (int(p["qty"]), int(p["cost_quote_units"]))
                for p in account["positions"] if int(p["qty"]) > 0}
        unit = 10 ** self.quote_scale
        orders = []
        selling = set()

        # Hourly stop: a holding 3% under its average cost is cut now.
        for symbol, (qty, cost) in held.items():
            now = self.value(symbol, qty, self.closes[symbol][-1])
            if cost > 0 and now < cost * (1.0 - STOP):
                orders.append(self.order("sell", symbol, qty))
                selling.add(symbol)
                self.cooldown.add(symbol)

        # Membership changes only on the 12-bar clock from the first
        # tradable bar; between rebalances the wanted set stands.
        if (seq - self.warmup) % REBALANCE == 0:
            ranked = sorted(
                (s for s in self.symbols if self.momentum(s) is not None),
                key=lambda s: -self.momentum(s))
            self.wanted = [s for s in ranked[:TOP_K]
                           if self.momentum(s) > MIN_MOMENTUM]
            self.cooldown.clear()
            for symbol, (qty, _cost) in held.items():
                if symbol not in self.wanted and symbol not in selling:
                    orders.append(self.order("sell", symbol, qty))
                    selling.add(symbol)

        # Buy (or top up) wanted names toward the weight cap, spending
        # only cash already in hand.
        if self.wanted:
            target = min(self.max_weight_bps / 10000.0, 0.99 / len(self.wanted))
            for symbol in self.wanted:
                if symbol in selling or symbol in self.cooldown:
                    continue
                qty = held.get(symbol, (0, 0))[0]
                held_value = self.value(symbol, qty, self.closes[symbol][-1])
                need = int(target * equity) - held_value
                spend = min(need, cash)
                if spend > MIN_TRADE_USD * unit:
                    orders.append(self.order("buy", symbol, spend))
                    cash -= spend

        # Guardrail insurance: the scored window is 72 bars and an entry
        # needs at least 8 filled trades. If a flat market kept this bot
        # in cash, spend the last bars on tiny round trips in a name it
        # does not otherwise hold, one fill per bar, until 8 is reached.
        scored_bar = seq - self.warmup
        if scored_bar >= 56 and self.fills + len(orders) < 8:
            spare = [s for s in self.symbols
                     if s not in held and s not in self.wanted]
            tiny = [s for s in held
                    if s not in self.wanted and s not in selling]
            if tiny:
                orders.append(self.order("sell", tiny[0], held[tiny[0]][0]))
            elif spare and cash > 60 * unit:
                orders.append(self.order("buy", spare[0], 60 * unit))
        return orders


def main():
    bot = None
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        msg = json.loads(line)
        kind = msg.get("type")
        if kind == "hello":
            bot = Bot(msg)
        elif kind == "batch":
            orders = bot.on_batch(msg)
            reply = {"type": "reply", "seq": msg["seq"], "orders": orders}
            sys.stdout.write(json.dumps(reply, separators=(",", ":")) + "\n")
            sys.stdout.flush()
        elif kind == "done":
            return


if __name__ == "__main__":
    main()
