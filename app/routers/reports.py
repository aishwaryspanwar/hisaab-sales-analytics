"""
Reports module: sales analytics for any date range.
All the numbers come from MongoDB aggregation pipelines ($match, $unwind, $group, $sort).
"""

import csv
import io
from datetime import timedelta

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse

from ..database import get_collection
from ..utils import login_required, parse_date, render, today

router = APIRouter(prefix="/reports")

WEEKDAYS = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"]


def date_range(start, end):
    t = today()
    # default: from the 1st of the month three months ago, up to today
    default_start = (t.replace(day=1) - timedelta(days=80)).replace(day=1)
    start_d = parse_date(start, default_start)
    end_d = parse_date(end, t)
    if end_d < start_d:
        start_d, end_d = end_d, start_d
    return start_d, end_d


def with_pct(rows, key):
    peak = max([r[key] for r in rows] + [1])
    for r in rows:
        r["pct"] = round(r[key] / peak * 100, 1)
    return rows


@router.get("")
def report(request: Request, start: str = "", end: str = "", user=Depends(login_required)):
    start_d, end_d = date_range(start, end)
    match = {"$match": {"date": {"$gte": start_d, "$lt": end_d + timedelta(days=1)}}}
    sales = get_collection("sales")

    summary = list(sales.aggregate([match, {"$group": {
        "_id": None, "revenue": {"$sum": "$total"}, "profit": {"$sum": "$profit"},
        "discount": {"$sum": "$discount"}, "bills": {"$sum": 1}}}]))
    summary = summary[0] if summary else {"revenue": 0, "profit": 0, "discount": 0, "bills": 0}
    items_sold = list(sales.aggregate([match, {"$unwind": "$items"},
                                       {"$group": {"_id": None, "qty": {"$sum": "$items.qty"}}}]))
    summary["items"] = items_sold[0]["qty"] if items_sold else 0
    days = (end_d - start_d).days + 1
    summary["per_day"] = summary["revenue"] / days
    summary["margin"] = (summary["profit"] / summary["revenue"] * 100) if summary["revenue"] else 0

    # sales trend: by day for short ranges, by month for long ranges
    fmt = "%Y-%m-%d" if days <= 45 else "%Y-%m"
    trend = list(sales.aggregate([match, {"$group": {
        "_id": {"$dateToString": {"format": fmt, "date": "$date"}},
        "revenue": {"$sum": "$total"}, "profit": {"$sum": "$profit"}, "bills": {"$sum": 1}}},
        {"$sort": {"_id": 1}}]))
    with_pct(trend, "revenue")

    by_category = list(sales.aggregate([match, {"$unwind": "$items"}, {"$group": {
        "_id": "$items.category", "amount": {"$sum": "$items.amount"}, "qty": {"$sum": "$items.qty"}}},
        {"$sort": {"amount": -1}}]))
    cat_total = sum(c["amount"] for c in by_category) or 1
    for c in by_category:
        c["share"] = round(c["amount"] / cat_total * 100, 1)
    with_pct(by_category, "amount")

    top_products = with_pct(list(sales.aggregate([match, {"$unwind": "$items"}, {"$group": {
        "_id": "$items.name", "qty": {"$sum": "$items.qty"}, "amount": {"$sum": "$items.amount"},
        "profit": {"$sum": {"$multiply": ["$items.qty", {"$subtract": ["$items.price", "$items.cost"]}]}}}},
        {"$sort": {"amount": -1}}, {"$limit": 10}])), "amount")

    slow_products = list(sales.aggregate([match, {"$unwind": "$items"}, {"$group": {
        "_id": "$items.name", "qty": {"$sum": "$items.qty"}, "amount": {"$sum": "$items.amount"}}},
        {"$sort": {"qty": 1}}, {"$limit": 5}]))

    top_customers = list(sales.aggregate([match, {"$match": {"customer_id": {"$ne": None}}}, {"$group": {
        "_id": "$customer_name", "total": {"$sum": "$total"}, "bills": {"$sum": 1}}},
        {"$sort": {"total": -1}}, {"$limit": 5}]))

    payments = list(sales.aggregate([match, {"$group": {
        "_id": "$payment_mode", "total": {"$sum": "$total"}, "bills": {"$sum": 1}}}, {"$sort": {"total": -1}}]))
    pay_total = sum(p["total"] for p in payments) or 1
    for p in payments:
        p["share"] = round(p["total"] / pay_total * 100, 1)

    weekday_rows = {r["_id"]: r for r in sales.aggregate([match, {"$group": {
        "_id": {"$dayOfWeek": "$date"}, "revenue": {"$sum": "$total"}, "bills": {"$sum": 1}}}])}
    weekdays = []
    for i, name in enumerate(WEEKDAYS, start=1):
        r = weekday_rows.get(i, {"revenue": 0, "bills": 0})
        count = sum(1 for k in range(days) if (start_d + timedelta(days=k)).isoweekday() % 7 + 1 == i) or 1
        weekdays.append({"name": name, "avg": r["revenue"] / count, "bills": r["bills"]})
    with_pct(weekdays, "avg")
    busiest = max(weekdays, key=lambda w: w["avg"]) if summary["bills"] else None

    return render(request, "reports.html", start=start_d.strftime("%Y-%m-%d"), end=end_d.strftime("%Y-%m-%d"),
                  summary=summary, trend=trend, by_month=(fmt == "%Y-%m"), by_category=by_category,
                  top_products=top_products, slow_products=slow_products, top_customers=top_customers,
                  payments=payments, weekdays=weekdays, busiest=busiest, days=days)


@router.get("/export")
def export_csv(start: str = "", end: str = "", user=Depends(login_required)):
    """Download every bill line in the date range as a CSV file (opens in Excel)."""
    start_d, end_d = date_range(start, end)
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["Invoice", "Date", "Customer", "Payment", "Product", "Category", "Qty", "Price", "Amount"])
    for s in get_collection("sales").find({"date": {"$gte": start_d, "$lt": end_d + timedelta(days=1)}}).sort("date", 1):
        for it in s["items"]:
            writer.writerow([s["invoice_no"], s["date"].strftime("%Y-%m-%d"), s["customer_name"], s["payment_mode"],
                             it["name"], it["category"], it["qty"], it["price"], it["amount"]])
    out.seek(0)
    name = f"sales_{start_d:%Y%m%d}_{end_d:%Y%m%d}.csv"
    return StreamingResponse(iter([out.getvalue()]), media_type="text/csv",
                             headers={"Content-Disposition": f"attachment; filename={name}"})
