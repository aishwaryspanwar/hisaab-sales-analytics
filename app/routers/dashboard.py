"""Dashboard: today's figures, this month vs last month, last 14 days chart, alerts."""

from datetime import timedelta

from fastapi import APIRouter, Depends, Request

from ..database import get_collection
from ..forecasting import add_months
from ..utils import login_required, render, today

router = APIRouter()


def totals_between(start, end):
    """Revenue, profit and number of bills between two dates (end not included)."""
    rows = list(get_collection("sales").aggregate([
        {"$match": {"date": {"$gte": start, "$lt": end}}},
        {"$group": {"_id": None, "revenue": {"$sum": "$total"},
                    "profit": {"$sum": "$profit"}, "bills": {"$sum": 1}}},
    ]))
    if rows:
        return rows[0]
    return {"revenue": 0, "profit": 0, "bills": 0}


def percent_change(new, old):
    if not old:
        return None
    return round((new - old) / old * 100, 1)


@router.get("/")
def dashboard(request: Request, user=Depends(login_required)):
    t = today()
    month_start = t.replace(day=1)
    y, m = add_months(t.year, t.month, -1)
    last_month_start = month_start.replace(year=y, month=m)
    # same number of days into last month, so the comparison is fair
    days_in = (t - month_start).days + 1
    last_month_same_point = last_month_start + timedelta(days=days_in)
    if last_month_same_point > month_start:
        last_month_same_point = month_start

    today_tot = totals_between(t, t + timedelta(days=1))
    month_tot = totals_between(month_start, t + timedelta(days=1))
    last_tot = totals_between(last_month_start, last_month_same_point)

    # last 14 days for the bar chart
    start14 = t - timedelta(days=13)
    by_day = {r["_id"]: r["revenue"] for r in get_collection("sales").aggregate([
        {"$match": {"date": {"$gte": start14, "$lt": t + timedelta(days=1)}}},
        {"$group": {"_id": {"$dateToString": {"format": "%Y-%m-%d", "date": "$date"}},
                    "revenue": {"$sum": "$total"}}},
    ])}
    days = []
    for i in range(14):
        d = start14 + timedelta(days=i)
        days.append({"date": d, "revenue": by_day.get(d.strftime("%Y-%m-%d"), 0)})
    peak = max([d["revenue"] for d in days] + [1])
    for d in days:
        d["pct"] = round(d["revenue"] / peak * 100, 1)

    top_products = list(get_collection("sales").aggregate([
        {"$match": {"date": {"$gte": month_start}}},
        {"$unwind": "$items"},
        {"$group": {"_id": "$items.name", "qty": {"$sum": "$items.qty"},
                    "amount": {"$sum": "$items.amount"}}},
        {"$sort": {"amount": -1}},
        {"$limit": 5},
    ]))
    top_peak = max([p["amount"] for p in top_products] + [1])
    for p in top_products:
        p["pct"] = round(p["amount"] / top_peak * 100, 1)

    low_stock = list(get_collection("products").find(
        {"$expr": {"$lte": ["$stock", "$reorder_level"]}}).sort("stock", 1).limit(8))
    recent = list(get_collection("sales").find().sort([("date", -1), ("_id", -1)]).limit(6))

    return render(
        request, "dashboard.html",
        today_tot=today_tot, month_tot=month_tot, last_tot=last_tot,
        change=percent_change(month_tot["revenue"], last_tot["revenue"]),
        avg_bill=(month_tot["revenue"] / month_tot["bills"]) if month_tot["bills"] else 0,
        days=days, peak=peak, top_products=top_products, low_stock=low_stock, recent=recent,
        product_count=get_collection("products").count_documents({}),
        customer_count=get_collection("customers").count_documents({}),
        today=t,
    )
