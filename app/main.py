"""
main.py
-------
Starting point of the "Small Business Sales Analytics and Demand Forecasting
System".  It creates the FastAPI application, connects every module (router)
and serves the CSS file.

Run with:   uvicorn app.main:app --reload
Then open:  http://127.0.0.1:8000
"""

import os

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware

from .database import create_indexes, get_collection
from .routers import auth, customers, dashboard, forecast, products, reports, sales, users
from .utils import BASE_DIR, templates

app = FastAPI(title="Hisaab - Sales Analytics and Demand Forecasting")

# Sessions keep the user logged in (stored in a signed browser cookie).
app.add_middleware(
    SessionMiddleware,
    secret_key=os.getenv("SECRET_KEY", "change-this-secret-key-for-production"),
    max_age=60 * 60 * 8,  # 8 hours
)

app.mount("/static", StaticFiles(directory=os.path.join(BASE_DIR, "static")), name="static")

app.include_router(auth.router)
app.include_router(dashboard.router)
app.include_router(products.router)
app.include_router(customers.router)
app.include_router(sales.router)
app.include_router(reports.router)
app.include_router(forecast.router)
app.include_router(users.router)


@app.on_event("startup")
def startup():
    try:
        # First run on an empty database (for example a new MongoDB Atlas cluster):
        # load the sample data so the app can be used and logged into straight away.
        if get_collection("users").count_documents({}) == 0 and os.getenv("AUTO_SEED", "1") == "1":
            import seed_data
            print("Empty database found: loading sample data ...")
            seed_data.main()
        create_indexes()
    except Exception as exc:  # MongoDB not running
        print("WARNING: could not connect to MongoDB ->", exc)


@app.exception_handler(404)
def not_found(request: Request, exc):
    return templates.TemplateResponse(
        request,
        "message.html",
        {"user": request.session.get("user"), "flash": None, "path": "",
         "title": "Page not found",
         "text": "That page or record does not exist. It may have been deleted."},
        status_code=404,
    )
