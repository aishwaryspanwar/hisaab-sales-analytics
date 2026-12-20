"""User management (admin only): add staff accounts, turn accounts on/off, reset passwords."""

import re

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import RedirectResponse

from ..database import get_collection, next_id
from ..utils import admin_required, flash, hash_password, render

router = APIRouter(prefix="/users")


@router.get("")
def list_users(request: Request, user=Depends(admin_required)):
    people = list(get_collection("users").find().sort("_id", 1))
    return render(request, "users.html", people=people)


@router.post("/new")
def create_user(request: Request, name: str = Form(""), username: str = Form(""), password: str = Form(""),
                role: str = Form("staff"), user=Depends(admin_required)):
    username = username.strip().lower()
    errors = []
    if len(name.strip()) < 2:
        errors.append("Enter the person's name.")
    if not re.fullmatch(r"[a-z0-9_.]{3,20}", username):
        errors.append("Username must be 3-20 small letters, numbers, dot or underscore.")
    elif get_collection("users").find_one({"username": username}):
        errors.append(f"The username {username} is already taken.")
    if len(password) < 6:
        errors.append("Password must have at least 6 characters.")
    if role not in ("admin", "staff"):
        errors.append("Choose a role.")
    if errors:
        people = list(get_collection("users").find().sort("_id", 1))
        return render(request, "users.html", people=people, errors=errors,
                      form={"name": name, "username": username, "role": role})
    get_collection("users").insert_one({"_id": next_id("users"), "name": name.strip(), "username": username,
                                        "password": hash_password(password), "role": role, "active": True})
    flash(request, f"Account {username} created.")
    return RedirectResponse("/users", status_code=303)


@router.post("/{user_id}/toggle")
def toggle_user(request: Request, user_id: int, user=Depends(admin_required)):
    target = get_collection("users").find_one({"_id": user_id})
    if not target:
        raise HTTPException(404)
    if target["_id"] == user["id"]:
        flash(request, "You cannot turn off your own account.", "error")
    else:
        active = not target.get("active", True)
        get_collection("users").update_one({"_id": user_id}, {"$set": {"active": active}})
        flash(request, f"Account {target['username']} turned {'on' if active else 'off'}.")
    return RedirectResponse("/users", status_code=303)


@router.post("/{user_id}/reset")
def reset_password(request: Request, user_id: int, password: str = Form(""), user=Depends(admin_required)):
    target = get_collection("users").find_one({"_id": user_id})
    if not target:
        raise HTTPException(404)
    if len(password) < 6:
        flash(request, "New password must have at least 6 characters.", "error")
    else:
        get_collection("users").update_one({"_id": user_id}, {"$set": {"password": hash_password(password)}})
        flash(request, f"Password for {target['username']} reset.")
    return RedirectResponse("/users", status_code=303)
