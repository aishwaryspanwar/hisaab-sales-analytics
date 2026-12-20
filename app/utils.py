"""
utils.py
--------
Small helper functions used by all modules:
  * password hashing
  * login checks (who is logged in, is the user an admin)
  * flash messages (one-time messages like "Product saved")
  * rendering an HTML template
  * number and date formatting
"""

import hashlib
import os
from datetime import date, datetime

from fastapi import HTTPException, Request
from fastapi.templating import Jinja2Templates

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
templates = Jinja2Templates(directory=os.path.join(BASE_DIR, "templates"))


# ---------------------------------------------------------------- passwords
def hash_password(password, salt=None):
    """Hash a password with PBKDF2-SHA256 and a random salt. Returns 'salt$hash'."""
    if salt is None:
        salt = os.urandom(16).hex()
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 100_000)
    return f"{salt}${digest.hex()}"


def check_password(password, stored):
    """Compare a typed password with the stored 'salt$hash' value."""
    try:
        salt, _ = stored.split("$", 1)
    except ValueError:
        return False
    return hash_password(password, salt) == stored


# ---------------------------------------------------------------- login checks
def login_required(request: Request):
    """Used as a dependency: sends the visitor to the login page if not logged in."""
    user = request.session.get("user")
    if not user:
        raise HTTPException(status_code=303, headers={"Location": "/login"})
    return user


def admin_required(request: Request):
    """Only the admin (shop owner) may manage users and delete records."""
    user = login_required(request)
    if user["role"] != "admin":
        flash(request, "Only the admin can open that page.", "error")
        raise HTTPException(status_code=303, headers={"Location": "/"})
    return user


# ---------------------------------------------------------------- flash messages
def flash(request: Request, message, kind="success"):
    request.session["flash"] = {"message": message, "kind": kind}


def render(request: Request, template, **context):
    """Render a template and pass the logged-in user and any flash message."""
    context["user"] = request.session.get("user")
    context["flash"] = request.session.pop("flash", None)
    context["path"] = request.url.path
    return templates.TemplateResponse(request, template, context)


# ---------------------------------------------------------------- formatting
def inr(value, decimals=2):
    """Format a number in the Indian style: 12,34,567.00"""
    if value is None:
        value = 0
    negative = value < 0
    value = abs(float(value))
    whole, frac = f"{value:.{decimals}f}".split(".") if decimals else (f"{value:.0f}", "")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        whole = ",".join(groups) + "," + tail
    text = whole + ("." + frac if frac else "")
    return ("-" if negative else "") + text


def parse_date(text, default=None):
    """Turn 'YYYY-MM-DD' from an HTML date input into a datetime (midnight)."""
    try:
        d = datetime.strptime(text, "%Y-%m-%d")
        return d
    except (TypeError, ValueError):
        return default


def today():
    d = date.today()
    return datetime(d.year, d.month, d.day)


def month_label(key):
    """'2026-03' -> 'Mar 2026'"""
    return datetime.strptime(key, "%Y-%m").strftime("%b %Y")


def to_float(text, default=0.0):
    try:
        return float(text)
    except (TypeError, ValueError):
        return default


def to_int(text, default=0):
    try:
        return int(float(text))
    except (TypeError, ValueError):
        return default


PLURALS = {"pack": "packs", "bottle": "bottles", "box": "boxes", "litre": "litres", "kg": "kg", "pcs": "pcs"}


def qty(n, unit):
    """'113 bottles', '1 bottle', '5 kg'"""
    n = int(round(n))
    return f"{n} {unit if n == 1 else PLURALS.get(unit, unit)}"


templates.env.filters["inr"] = inr
templates.env.filters["qty"] = qty
templates.env.filters["month_label"] = month_label
templates.env.filters["dmy"] = lambda d: d.strftime("%d %b %Y") if d else ""
