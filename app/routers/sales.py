"""Sales module: make a new bill, list bills, print a bill, cancel a bill."""

from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse

from ..database import get_collection, next_id
from ..utils import admin_required, flash, login_required, parse_date, render, to_float, to_int, today

router = APIRouter(prefix="/sales")

ITEM_ROWS = 6  # number of product lines shown on the bill form
PAYMENT_MODES = ["Cash", "UPI", "Card"]


def form_lists():
    products = list(get_collection("products").find({"stock": {"$gt": 0}}).sort("name", 1))
    customers = list(get_collection("customers").find().sort("name", 1))
    return products, customers


@router.get("")
def list_sales(request: Request, start: str = "", end: str = "", user=Depends(login_required)):
    t = today()
    start_d = parse_date(start, t - timedelta(days=6))
    end_d = parse_date(end, t)
    bills = list(get_collection("sales").find(
        {"date": {"$gte": start_d, "$lt": end_d + timedelta(days=1)}}).sort([("date", -1), ("_id", -1)]))
    return render(request, "sales.html", bills=bills, start=start_d.strftime("%Y-%m-%d"),
                  end=end_d.strftime("%Y-%m-%d"), total=sum(b["total"] for b in bills))


@router.get("/new")
def new_sale(request: Request, user=Depends(login_required)):
    products, customers = form_lists()
    return render(request, "sale_form.html", products=products, customers=customers,
                  rows=[{} for _ in range(ITEM_ROWS)], payment_modes=PAYMENT_MODES,
                  sale={"date": today().strftime("%Y-%m-%d"), "payment_mode": "Cash"})


@router.post("/new")
async def create_sale(request: Request, user=Depends(login_required)):
    form = await request.form()
    errors = []

    # ---- read the product lines that were filled in
    rows, wanted = [], {}
    for i in range(ITEM_ROWS):
        pid = to_int(form.get(f"product_{i}"), 0)
        qty = to_int(form.get(f"qty_{i}"), 0)
        rows.append({"product_id": pid, "qty": form.get(f"qty_{i}", "")})
        if not pid and not form.get(f"qty_{i}"):
            continue
        if not pid:
            errors.append(f"Line {i + 1}: choose a product.")
        elif qty <= 0:
            errors.append(f"Line {i + 1}: quantity must be 1 or more.")
        else:
            wanted[pid] = wanted.get(pid, 0) + qty
    if not wanted and not errors:
        errors.append("Add at least one product to the bill.")

    # ---- check stock and build the item list
    items, subtotal, profit = [], 0.0, 0.0
    for pid, qty in wanted.items():
        p = get_collection("products").find_one({"_id": pid})
        if not p:
            errors.append("One of the chosen products no longer exists.")
            continue
        if qty > p["stock"]:
            errors.append(f"Only {p['stock']} {p['unit']} of {p['name']} in stock; the bill asks for {qty}.")
            continue
        amount = round(qty * p["selling_price"], 2)
        items.append({"product_id": pid, "code": p["code"], "name": p["name"], "category": p["category"],
                      "unit": p["unit"], "qty": qty, "price": p["selling_price"], "cost": p["cost_price"],
                      "amount": amount})
        subtotal += amount
        profit += qty * (p["selling_price"] - p["cost_price"])

    sale_date = parse_date(form.get("date"))
    if not sale_date:
        errors.append("Choose the bill date.")
    elif sale_date > today():
        errors.append("The bill date cannot be in the future.")
    discount = round(to_float(form.get("discount"), 0), 2)
    if discount < 0 or discount > subtotal:
        errors.append("Discount must be between 0 and the bill amount.")
    mode = form.get("payment_mode")
    if mode not in PAYMENT_MODES:
        errors.append("Choose how the customer paid.")

    customer_id = to_int(form.get("customer_id"), 0) or None
    customer = get_collection("customers").find_one({"_id": customer_id}) if customer_id else None

    if errors:
        products, customers = form_lists()
        return render(request, "sale_form.html", products=products, customers=customers, rows=rows,
                      payment_modes=PAYMENT_MODES, errors=errors,
                      sale={"date": form.get("date"), "payment_mode": mode, "discount": form.get("discount"),
                            "customer_id": customer_id})

    # ---- reduce stock (only if enough stock is still there), undo on failure
    done = []
    for it in items:
        res = get_collection("products").update_one(
            {"_id": it["product_id"], "stock": {"$gte": it["qty"]}}, {"$inc": {"stock": -it["qty"]}})
        if res.modified_count == 0:
            for prev in done:
                get_collection("products").update_one({"_id": prev["product_id"]}, {"$inc": {"stock": prev["qty"]}})
            flash(request, f"Stock of {it['name']} changed while you were billing. Check the bill again.", "error")
            return RedirectResponse("/sales/new", status_code=303)
        done.append(it)

    sale_id = next_id("sales")
    sale = {
        "_id": sale_id,
        "invoice_no": f"INV-{sale_id:05d}",
        "date": sale_date,
        "customer_id": customer["_id"] if customer else None,
        "customer_name": customer["name"] if customer else "Walk-in customer",
        "items": items,
        "subtotal": round(subtotal, 2),
        "discount": discount,
        "total": round(subtotal - discount, 2),
        "profit": round(profit - discount, 2),
        "payment_mode": mode,
        "created_by": user["username"],
    }
    get_collection("sales").insert_one(sale)
    flash(request, f"Bill {sale['invoice_no']} saved.")
    return RedirectResponse(f"/sales/{sale_id}", status_code=303)


@router.get("/{sale_id}")
def view_sale(request: Request, sale_id: int, user=Depends(login_required)):
    sale = get_collection("sales").find_one({"_id": sale_id})
    if not sale:
        raise HTTPException(404)
    customer = get_collection("customers").find_one({"_id": sale["customer_id"]}) if sale["customer_id"] else None
    return render(request, "sale_view.html", sale=sale, customer=customer)


@router.post("/{sale_id}/delete")
def cancel_sale(request: Request, sale_id: int, user=Depends(admin_required)):
    sale = get_collection("sales").find_one({"_id": sale_id})
    if not sale:
        raise HTTPException(404)
    for it in sale["items"]:  # put the items back in stock
        get_collection("products").update_one({"_id": it["product_id"]}, {"$inc": {"stock": it["qty"]}})
    get_collection("sales").delete_one({"_id": sale_id})
    flash(request, f"Bill {sale['invoice_no']} cancelled and stock returned.")
    return RedirectResponse("/sales", status_code=303)
