"""Products module: add, view, search, edit and delete products and their stock."""

import re

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse

from ..database import get_collection, next_id
from ..utils import admin_required, flash, login_required, render, to_float, to_int

router = APIRouter(prefix="/products")

CATEGORIES = ["Groceries", "Beverages", "Snacks", "Dairy", "Personal Care", "Household", "Stationery"]
UNITS = ["pcs", "pack", "kg", "litre", "bottle", "box"]


def read_form(form):
    return {
        "code": form.get("code", "").strip().upper(),
        "name": form.get("name", "").strip(),
        "category": form.get("category", "").strip(),
        "unit": form.get("unit", "pcs"),
        "cost_price": round(to_float(form.get("cost_price"), -1), 2),
        "selling_price": round(to_float(form.get("selling_price"), -1), 2),
        "stock": to_int(form.get("stock"), -1),
        "reorder_level": to_int(form.get("reorder_level"), -1),
    }


def validate(data, product_id=None):
    """Returns a list of problems with the form. An empty list means the data is fine."""
    errors = []
    if not re.fullmatch(r"[A-Z0-9-]{2,12}", data["code"]):
        errors.append("Product code must be 2-12 letters, numbers or dashes.")
    if len(data["name"]) < 2:
        errors.append("Enter the product name.")
    if data["category"] not in CATEGORIES:
        errors.append("Choose a category.")
    if data["cost_price"] < 0 or data["selling_price"] <= 0:
        errors.append("Cost price must be 0 or more and selling price must be more than 0.")
    elif data["selling_price"] < data["cost_price"]:
        errors.append("Selling price is lower than cost price. Check both prices.")
    if data["stock"] < 0 or data["reorder_level"] < 0:
        errors.append("Stock and reorder level must be whole numbers, 0 or more.")
    same_code = get_collection("products").find_one({"code": data["code"]})
    if same_code and same_code["_id"] != product_id:
        errors.append(f"Another product already uses the code {data['code']}.")
    return errors


@router.get("")
def list_products(request: Request, q: str = "", category: str = "", user=Depends(login_required)):
    query = {}
    if q:
        pattern = re.escape(q.strip())
        query["$or"] = [{"name": {"$regex": pattern, "$options": "i"}},
                        {"code": {"$regex": pattern, "$options": "i"}}]
    if category:
        query["category"] = category
    items = list(get_collection("products").find(query).sort("name", 1))
    stock_value = sum(p["stock"] * p["cost_price"] for p in items)
    return render(request, "products.html", products=items, q=q, category=category,
                  categories=CATEGORIES, stock_value=stock_value)


@router.get("/new")
def new_product(request: Request, user=Depends(login_required)):
    return render(request, "product_form.html", product={"unit": "pcs", "reorder_level": 10},
                  categories=CATEGORIES, units=UNITS)


@router.post("/new")
async def create_product(request: Request, user=Depends(login_required)):
    data = read_form(await request.form())
    errors = validate(data)
    if errors:
        return render(request, "product_form.html", product=data, errors=errors,
                      categories=CATEGORIES, units=UNITS)
    data["_id"] = next_id("products")
    get_collection("products").insert_one(data)
    flash(request, f"Product {data['name']} added.")
    return RedirectResponse("/products", status_code=303)


@router.get("/{product_id}/edit")
def edit_product(request: Request, product_id: int, user=Depends(login_required)):
    product = get_collection("products").find_one({"_id": product_id})
    if not product:
        raise HTTPException(404)
    return render(request, "product_form.html", product=product, categories=CATEGORIES, units=UNITS)


@router.post("/{product_id}/edit")
async def update_product(request: Request, product_id: int, user=Depends(login_required)):
    if not get_collection("products").find_one({"_id": product_id}):
        raise HTTPException(404)
    data = read_form(await request.form())
    errors = validate(data, product_id)
    if errors:
        data["_id"] = product_id
        return render(request, "product_form.html", product=data, errors=errors,
                      categories=CATEGORIES, units=UNITS)
    get_collection("products").update_one({"_id": product_id}, {"$set": data})
    flash(request, f"Product {data['name']} updated.")
    return RedirectResponse("/products", status_code=303)


@router.post("/{product_id}/delete")
def delete_product(request: Request, product_id: int, user=Depends(admin_required)):
    product = get_collection("products").find_one({"_id": product_id})
    if not product:
        raise HTTPException(404)
    if get_collection("sales").count_documents({"items.product_id": product_id}, limit=1):
        flash(request, f"{product['name']} appears on old bills, so it cannot be deleted. "
                       "Set its stock to 0 instead.", "error")
    else:
        get_collection("products").delete_one({"_id": product_id})
        flash(request, f"Product {product['name']} deleted.")
    return RedirectResponse("/products", status_code=303)
