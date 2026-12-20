"""
forecasting.py
--------------
Demand forecasting for each product, written in plain Python so that every
step can be followed and explained.

Input  : quantity of a product sold in each of the last N months
Output : expected quantity for the coming months + a reorder suggestion

Three simple, well-known methods are used:

1. Simple Moving Average (SMA)
   forecast = average of the last 3 months

2. Weighted Moving Average (WMA)
   the most recent month counts the most (weights 1, 2, 3)
   forecast = (1*m1 + 2*m2 + 3*m3) / 6

3. Linear Trend (Least Squares Regression)
   fits a straight line  y = a + b*x  through the monthly sales and extends
   the line into the future. Good when sales rise or fall steadily.

To pick the best method for a product we "back-test" it: for each past month
we forecast it using only the months before it, compare with what really
happened, and measure the Mean Absolute Error (MAE). The method with the
smallest error is recommended.
"""

from datetime import datetime

from .database import get_collection

METHODS = {
    "sma": "Simple Moving Average (3 months)",
    "wma": "Weighted Moving Average (3 months)",
    "trend": "Linear Trend (Regression)",
}

SHORT_NAMES = {"sma": "Moving average", "wma": "Weighted average", "trend": "Linear trend"}

SAFETY_FACTOR = 0.20  # keep 20% extra stock as a safety buffer


# ---------------------------------------------------------------- month helpers
def add_months(year, month, n):
    total = year * 12 + (month - 1) + n
    return total // 12, total % 12 + 1


def last_full_months(count, ref=None):
    """Keys like '2026-11' for the last `count` completed months (oldest first)."""
    ref = ref or datetime.now()
    keys = []
    for i in range(count, 0, -1):
        y, m = add_months(ref.year, ref.month, -i)
        keys.append(f"{y:04d}-{m:02d}")
    return keys


def future_months(count, ref=None):
    """Keys for the current month and the months after it."""
    ref = ref or datetime.now()
    keys = []
    for i in range(count):
        y, m = add_months(ref.year, ref.month, i)
        keys.append(f"{y:04d}-{m:02d}")
    return keys


# ---------------------------------------------------------------- reading data
def monthly_quantities(months=12, product_id=None):
    """
    Uses a MongoDB aggregation pipeline to total the quantity sold per
    product per month.  Returns {product_id: {"2026-05": 120, ...}}.
    """
    keys = last_full_months(months)
    start = datetime.strptime(keys[0], "%Y-%m")
    y, m = add_months(start.year, start.month, months)
    end = datetime(y, m, 1)

    match = {"date": {"$gte": start, "$lt": end}}
    pipeline = [
        {"$match": match},
        {"$unwind": "$items"},
    ]
    if product_id is not None:
        pipeline.append({"$match": {"items.product_id": product_id}})
    pipeline += [
        {
            "$group": {
                "_id": {
                    "product": "$items.product_id",
                    "month": {"$dateToString": {"format": "%Y-%m", "date": "$date"}},
                },
                "qty": {"$sum": "$items.qty"},
            }
        }
    ]
    result = {}
    for row in get_collection("sales").aggregate(pipeline):
        pid = row["_id"]["product"]
        result.setdefault(pid, {})[row["_id"]["month"]] = row["qty"]
    return keys, result


def series_for(keys, month_map):
    """Turn {month: qty} into a list in month order, using 0 for months with no sales."""
    return [month_map.get(k, 0) for k in keys]


# ---------------------------------------------------------------- the 3 methods
def sma(history, window=3):
    recent = history[-window:]
    return sum(recent) / len(recent) if recent else 0


def wma(history, window=3):
    recent = history[-window:]
    weights = list(range(1, len(recent) + 1))  # 1, 2, 3 -> latest month weighs most
    if not recent:
        return 0
    return sum(w * q for w, q in zip(weights, recent)) / sum(weights)


def linear_trend(history):
    """
    Least squares line through the points (0, h0), (1, h1), ... (n-1, hn-1)
        b = sum((x - x_mean)(y - y_mean)) / sum((x - x_mean)^2)
        a = y_mean - b * x_mean
    Returns (a, b).
    """
    n = len(history)
    if n < 2:
        return (history[0] if history else 0), 0
    x_mean = (n - 1) / 2
    y_mean = sum(history) / n
    num = sum((x - x_mean) * (y - y_mean) for x, y in enumerate(history))
    den = sum((x - x_mean) ** 2 for x in range(n))
    b = num / den if den else 0
    a = y_mean - b * x_mean
    return a, b


def predict(history, method, steps=3):
    """Forecast the next `steps` months with the chosen method (never below 0)."""
    if method == "trend":
        a, b = linear_trend(history)
        n = len(history)
        return [max(0.0, a + b * (n + i)) for i in range(steps)]
    # moving averages: add each forecast to the history and roll forward
    values = list(history)
    out = []
    for _ in range(steps):
        f = sma(values) if method == "sma" else wma(values)
        f = max(0.0, f)
        out.append(f)
        values.append(f)
    return out


def backtest_mae(history, method, start=3):
    """Mean Absolute Error when each past month is forecast from the months before it."""
    errors = []
    for i in range(start, len(history)):
        f = predict(history[:i], method, steps=1)[0]
        errors.append(abs(history[i] - f))
    return sum(errors) / len(errors) if errors else 0


def best_method(history):
    scores = {m: backtest_mae(history, m) for m in METHODS}
    return min(scores, key=scores.get), scores


def trend_word(history):
    _, b = linear_trend(history)
    avg = (sum(history) / len(history)) if history else 0
    if avg == 0:
        return "no sales"
    change = b / avg
    if change > 0.03:
        return "rising"
    if change < -0.03:
        return "falling"
    return "steady"


def reorder_quantity(next_month_forecast, stock):
    """Order enough for next month's forecast plus a safety buffer, minus stock in hand."""
    need = next_month_forecast * (1 + SAFETY_FACTOR) - stock
    return max(0, round(need))


# ---------------------------------------------------------------- summary for all products
def forecast_all(method="auto", months=12):
    """One row per product: history, forecast for this month, trend and reorder quantity."""
    keys, data = monthly_quantities(months)
    rows = []
    for p in get_collection("products").find().sort("name", 1):
        history = series_for(keys, data.get(p["_id"], {}))
        chosen = method
        if method == "auto":
            chosen, _ = best_method(history)
        fc = predict(history, chosen, steps=3)
        rows.append(
            {
                "product": p,
                "history": history,
                "last3": history[-3:],
                "method": chosen,
                "forecast": fc,
                "trend": trend_word(history),
                "reorder": reorder_quantity(fc[0], p.get("stock", 0)),
            }
        )
    return keys, rows
