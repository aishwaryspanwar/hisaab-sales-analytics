"""Customers module: add, view, search, edit and delete customers, and see their purchase history."""

import re

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse

from ..database import get_collection, next_id
from ..utils import admin_required, flash, login_required, render, today

router = APIRouter(prefix="/customers")


def read_form(form):
    return {
        "name": form.get("name", "").strip(),
        "phone": form.get("phone", "").strip(),
        "email": form.get("email", "").strip().lower(),
        "city": form.get("city", "").strip(),
    }


def validate(data, customer_id=None):
    errors = []
    if len(data["name"]) < 2:
        errors.append("Enter the customer's name.")
    if not re.fullmatch(r"[6-9]\d{9}", data["phone"]):
        errors.append("Phone number must be a 10-digit Indian mobile number.")
    if data["email"] and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[a-z]{2,}", data["email"]):
        errors.append("Email address is not valid. Leave it empty if the customer has none.")
    same = get_collection("customers").find_one({"phone": data["phone"]})
    if same and same["_id"] != customer_id:
        errors.append(f"{same['name']} already uses this phone number.")
    return errors


@router.get("")
def list_customers(request: Request, q: str = "", user=Depends(login_required)):
    query = {}
    if q:
        pattern = re.escape(q.strip())
        query["$or"] = [{"name": {"$regex": pattern, "$options": "i"}},
                        {"phone": {"$regex": pattern}},
                        {"city": {"$regex": pattern, "$options": "i"}}]
    items = list(get_collection("customers").find(query).sort("name", 1))
    # total spend of every customer with one aggregation
    spend = {r["_id"]: r for r in get_collection("sales").aggregate([
        {"$match": {"customer_id": {"$ne": None}}},
        {"$group": {"_id": "$customer_id", "total": {"$sum": "$total"}, "bills": {"$sum": 1},
                    "last": {"$max": "$date"}}},
    ])}
    return render(request, "customers.html", customers=items, spend=spend, q=q)


@router.get("/new")
def new_customer(request: Request, user=Depends(login_required)):
    return render(request, "customer_form.html", customer={})


@router.post("/new")
async def create_customer(request: Request, user=Depends(login_required)):
    data = read_form(await request.form())
    errors = validate(data)
    if errors:
        return render(request, "customer_form.html", customer=data, errors=errors)
    data["_id"] = next_id("customers")
    data["joined"] = today()
    get_collection("customers").insert_one(data)
    flash(request, f"Customer {data['name']} added.")
    return RedirectResponse("/customers", status_code=303)


@router.get("/{customer_id}")
def view_customer(request: Request, customer_id: int, user=Depends(login_required)):
    customer = get_collection("customers").find_one({"_id": customer_id})
    if not customer:
        raise HTTPException(404)
    bills = list(get_collection("sales").find({"customer_id": customer_id}).sort("date", -1))
    favourites = list(get_collection("sales").aggregate([
        {"$match": {"customer_id": customer_id}},
        {"$unwind": "$items"},
        {"$group": {"_id": "$items.name", "qty": {"$sum": "$items.qty"}}},
        {"$sort": {"qty": -1}},
        {"$limit": 5},
    ]))
    total = sum(b["total"] for b in bills)
    return render(request, "customer_view.html", customer=customer, bills=bills,
                  favourites=favourites, total=total)


@router.get("/{customer_id}/edit")
def edit_customer(request: Request, customer_id: int, user=Depends(login_required)):
    customer = get_collection("customers").find_one({"_id": customer_id})
    if not customer:
        raise HTTPException(404)
    return render(request, "customer_form.html", customer=customer)


@router.post("/{customer_id}/edit")
async def update_customer(request: Request, customer_id: int, user=Depends(login_required)):
    if not get_collection("customers").find_one({"_id": customer_id}):
        raise HTTPException(404)
    data = read_form(await request.form())
    errors = validate(data, customer_id)
    if errors:
        data["_id"] = customer_id
        return render(request, "customer_form.html", customer=data, errors=errors)
    get_collection("customers").update_one({"_id": customer_id}, {"$set": data})
    # keep the name on old bills up to date
    get_collection("sales").update_many({"customer_id": customer_id}, {"$set": {"customer_name": data["name"]}})
    flash(request, f"Customer {data['name']} updated.")
    return RedirectResponse(f"/customers/{customer_id}", status_code=303)


@router.post("/{customer_id}/delete")
def delete_customer(request: Request, customer_id: int, user=Depends(admin_required)):
    customer = get_collection("customers").find_one({"_id": customer_id})
    if not customer:
        raise HTTPException(404)
    if get_collection("sales").count_documents({"customer_id": customer_id}, limit=1):
        flash(request, f"{customer['name']} has bills on record, so they cannot be deleted.", "error")
        return RedirectResponse(f"/customers/{customer_id}", status_code=303)
    get_collection("customers").delete_one({"_id": customer_id})
    flash(request, f"Customer {customer['name']} deleted.")
    return RedirectResponse("/customers", status_code=303)
