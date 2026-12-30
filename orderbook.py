"""The order book task: the rules, a correct version (the judge's oracle) and a version with planted bugs."""

SPEC = """- `new_book()` returns an empty book.
- `submit(book, order)` takes a dict with id (str), owner (str), side ("buy" or "sell"), type ("limit" or
  "market"), price (int, ignored for market orders) and qty (int > 0). It matches the order against the other
  side and returns a list of trades `(maker_id, taker_id, price, qty)` in the order they happen.
- Priority is best price first, then oldest first. A trade happens at the resting (maker) price.
- A limit buy matches sells priced at or below its limit; a limit sell matches buys at or above its limit.
- An order never trades with a resting order of the same owner: that resting order is cancelled and matching
  goes on.
- What is left of a limit order rests in the book. What is left of a market order is dropped.
- A partly filled resting order keeps its place in the queue.
- `cancel(book, order_id)` removes a resting order and returns True, or returns False if it is not resting.
- `depth(book, side)` returns `[(price, total_qty), ...]`, best price first."""

CORRECT = '''
def new_book():
    return {"buy": [], "sell": [], "seq": 0}


def submit(book, order):
    side = order["side"]
    other = "sell" if side == "buy" else "buy"
    left = order["qty"]
    trades = []
    while left > 0 and book[other]:
        best = min(book[other], key=lambda o: (o["price"] if other == "sell" else -o["price"], o["seq"]))
        if order["type"] == "limit":
            if side == "buy" and best["price"] > order["price"]:
                break
            if side == "sell" and best["price"] < order["price"]:
                break
        if best["owner"] == order["owner"]:
            book[other].remove(best)
            continue
        qty = min(left, best["qty"])
        trades.append((best["id"], order["id"], best["price"], qty))
        best["qty"] -= qty
        left -= qty
        if best["qty"] == 0:
            book[other].remove(best)
    if left > 0 and order["type"] == "limit":
        book["seq"] += 1
        book[side].append({"id": order["id"], "owner": order["owner"], "price": order["price"],
                           "qty": left, "seq": book["seq"]})
    return trades


def cancel(book, order_id):
    for side in ("buy", "sell"):
        for o in book[side]:
            if o["id"] == order_id:
                book[side].remove(o)
                return True
    return False


def depth(book, side):
    total = {}
    for o in book[side]:
        total[o["price"]] = total.get(o["price"], 0) + o["qty"]
    return sorted(total.items(), reverse=side == "buy")
'''

# Five planted bugs: newest first at equal price, self-trade stops matching, trade priced at the taker's
# limit, a partly filled order goes to the back of the queue, and sell depth listed worst first.
BUGGY = '''
def new_book():
    return {"buy": [], "sell": [], "seq": 0}


def submit(book, order):
    side = order["side"]
    other = "sell" if side == "buy" else "buy"
    left = order["qty"]
    trades = []
    while left > 0 and book[other]:
        best = min(book[other], key=lambda o: (o["price"] if other == "sell" else -o["price"], -o["seq"]))
        if order["type"] == "limit":
            if side == "buy" and best["price"] > order["price"]:
                break
            if side == "sell" and best["price"] < order["price"]:
                break
        if best["owner"] == order["owner"]:
            break
        qty = min(left, best["qty"])
        price = order["price"] if order["type"] == "limit" else best["price"]
        trades.append((best["id"], order["id"], price, qty))
        best["qty"] -= qty
        left -= qty
        if best["qty"] == 0:
            book[other].remove(best)
        else:
            book["seq"] += 1
            best["seq"] = book["seq"]
    if left > 0 and order["type"] == "limit":
        book["seq"] += 1
        book[side].append({"id": order["id"], "owner": order["owner"], "price": order["price"],
                           "qty": left, "seq": book["seq"]})
    return trades


def cancel(book, order_id):
    for side in ("buy", "sell"):
        for o in book[side]:
            if o["id"] == order_id:
                book[side].remove(o)
                return True
    return False


def depth(book, side):
    total = {}
    for o in book[side]:
        total[o["price"]] = total.get(o["price"], 0) + o["qty"]
    return sorted(total.items(), reverse=True)
'''
