"""Login, logout and change password."""

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import RedirectResponse

from ..database import get_collection
from ..utils import check_password, flash, hash_password, login_required, render

router = APIRouter()


@router.get("/login")
def login_page(request: Request):
    if request.session.get("user"):
        return RedirectResponse("/", status_code=303)
    return render(request, "login.html")


@router.post("/login")
def login(request: Request, username: str = Form(...), password: str = Form(...)):
    user = get_collection("users").find_one({"username": username.strip().lower()})
    if not user or not check_password(password, user["password"]):
        return render(request, "login.html", error="Wrong username or password. Check both and try again.",
                      username=username)
    if not user.get("active", True):
        return render(request, "login.html", error="This account has been turned off by the admin.",
                      username=username)
    request.session["user"] = {"id": user["_id"], "username": user["username"],
                               "name": user["name"], "role": user["role"]}
    return RedirectResponse("/", status_code=303)


@router.get("/logout")
def logout(request: Request):
    request.session.clear()
    return RedirectResponse("/login", status_code=303)


@router.get("/password")
def password_page(request: Request, user=Depends(login_required)):
    return render(request, "password.html")


@router.post("/password")
def change_password(request: Request, old_password: str = Form(...), new_password: str = Form(...),
                    confirm_password: str = Form(...), user=Depends(login_required)):
    record = get_collection("users").find_one({"_id": user["id"]})
    if not record or not check_password(old_password, record["password"]):
        return render(request, "password.html", error="Your current password is not correct.")
    if len(new_password) < 6:
        return render(request, "password.html", error="The new password must have at least 6 characters.")
    if new_password != confirm_password:
        return render(request, "password.html", error="The two new passwords do not match.")
    get_collection("users").update_one({"_id": user["id"]}, {"$set": {"password": hash_password(new_password)}})
    flash(request, "Password changed.")
    return RedirectResponse("/", status_code=303)
