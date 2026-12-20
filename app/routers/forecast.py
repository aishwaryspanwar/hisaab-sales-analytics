"""Demand forecasting pages: a table for all products, and a detail page for one product."""

from fastapi import APIRouter, Depends, HTTPException, Request

from .. import forecasting as fc
from ..database import get_collection
from ..utils import login_required, render

router = APIRouter(prefix="/forecast")


@router.get("")
def forecast_table(request: Request, method: str = "auto", only: str = "", user=Depends(login_required)):
    if method not in fc.METHODS and method != "auto":
        method = "auto"
    keys, rows = fc.forecast_all(method)
    if only == "reorder":
        rows = [r for r in rows if r["reorder"] > 0]
    rows.sort(key=lambda r: (-r["reorder"], r["product"]["name"]))
    next_months = fc.future_months(3)
    return render(request, "forecast.html", rows=rows, keys=keys, last3=keys[-3:], method=method,
                  methods=fc.METHODS, short=fc.SHORT_NAMES, next_months=next_months, only=only,
                  safety=int(fc.SAFETY_FACTOR * 100),
                  reorder_count=sum(1 for r in rows if r["reorder"] > 0),
                  forecast_units=round(sum(r["forecast"][0] for r in rows)),
                  forecast_value=sum(r["forecast"][0] * r["product"]["selling_price"] for r in rows))


@router.get("/{product_id}")
def forecast_product(request: Request, product_id: int, user=Depends(login_required)):
    product = get_collection("products").find_one({"_id": product_id})
    if not product:
        raise HTTPException(404)
    keys, data = fc.monthly_quantities(12, product_id)
    history = fc.series_for(keys, data.get(product_id, {}))
    best, scores = fc.best_method(history)
    next_months = fc.future_months(3)
    results = {m: fc.predict(history, m, 3) for m in fc.METHODS}
    a, b = fc.linear_trend(history)

    # bars for the chart: 12 months of real sales, then 3 months forecast by the best method
    bars = [{"key": k, "qty": q, "kind": "actual"} for k, q in zip(keys, history)]
    bars += [{"key": k, "qty": round(q, 1), "kind": "forecast"} for k, q in zip(next_months, results[best])]
    peak = max([x["qty"] for x in bars] + [1])
    for x in bars:
        x["pct"] = round(x["qty"] / peak * 100, 1)

    # worked example of each method so the calculation can be checked by hand
    last3 = history[-3:]
    return render(request, "forecast_product.html", product=product, keys=keys, history=history,
                  bars=bars, best=best, scores=scores, results=results, methods=fc.METHODS,
                  next_months=next_months, last3=last3, a=a, b=b, n=len(history),
                  trend=fc.trend_word(history), safety=int(fc.SAFETY_FACTOR * 100),
                  reorder=fc.reorder_quantity(results[best][0], product["stock"]),
                  total=sum(history), avg=sum(history) / len(history) if history else 0)
