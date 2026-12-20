# Hisaab: Small Business Sales Analytics and Demand Forecasting System

Final year BCA project by **Tanvi Pawar**.

A web application for a small shop (sample data: *Sharma General Store*) to make bills,
manage products, stock and customers, study sales with reports, and forecast how much
of each product will sell next month so the owner knows what to reorder.

| Part      | Technology                                   |
|-----------|----------------------------------------------|
| Front end | HTML5 and CSS3 only (no JavaScript)          |
| Back end  | Python 3.10+ with FastAPI, Jinja2 templates  |
| Database  | MongoDB (accessed with PyMongo)              |

## Modules

1. **Login and user accounts:** admin and staff roles, hashed passwords (PBKDF2-SHA256), sessions.
2. **Dashboard:** today's and this month's sales and profit, comparison with last month, 14-day chart, best sellers, low-stock alerts.
3. **Products and stock:** add, edit, search, delete; stock reduces automatically with each bill.
4. **Customers:** add, edit, search; purchase history and favourite products of each customer.
5. **Billing (sales):** make a bill with up to 6 products, discount, payment mode; printable invoice; cancel a bill (stock is returned).
6. **Sales reports:** any date range: totals, profit margin, daily/monthly trend, category share, top and slow products, top customers, payment modes, busiest weekday, CSV export.
7. **Demand forecasting:** monthly demand per product with three methods (simple moving average, weighted moving average, linear regression trend). The method with the lowest back-tested error (MAE) is picked for each product, and a reorder quantity is suggested.

## How to run

1. Install **Python 3.10 or newer** and **MongoDB Community Server** (keep the default port 27017 and let it run as a service).
2. Open this folder and double-click **run.bat**. The first time it installs the libraries.
   Type `y` when asked to load sample data (one year of bills for 30 products).
3. Open <http://127.0.0.1:8000> and log in:
   - admin / admin123 (owner, full access)
   - staff / staff123 (counter staff, cannot delete records or manage users)

Manual steps instead of run.bat:

```
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
python seed_data.py
uvicorn app.main:app --reload
```

To use another MongoDB server (for example MongoDB Atlas) set the environment variable
`MONGO_URL` before starting, e.g. `set MONGO_URL=mongodb+srv://user:pass@cluster/...`.

## Folder structure

```
Project_Code/
├── app/
│   ├── main.py            FastAPI app, connects all modules
│   ├── database.py        MongoDB connection, auto-increment counters, indexes
│   ├── utils.py           password hashing, login checks, formatting helpers
│   ├── forecasting.py     demand forecasting (SMA, WMA, linear trend, MAE)
│   ├── routers/           one file per module
│   │   ├── auth.py  dashboard.py  products.py  customers.py
│   │   ├── sales.py  reports.py  forecast.py  users.py
│   ├── templates/         HTML pages (Jinja2)
│   └── static/style.css   all styling
├── seed_data.py           loads sample data
├── requirements.txt
└── run.bat
```

## MongoDB collections

| Collection | Main fields |
|------------|-------------|
| users      | _id, name, username, password (hashed), role, active |
| products   | _id, code, name, category, unit, cost_price, selling_price, stock, reorder_level |
| customers  | _id, name, phone, email, city, joined |
| sales      | _id, invoice_no, date, customer_id, customer_name, items[ ], subtotal, discount, total, profit, payment_mode, created_by |
| counters   | _id (collection name), seq, used to give numeric ids like SQL AUTO_INCREMENT |

Each bill stores its items as an embedded array, so one document holds the full bill,
a natural fit for MongoDB.

## Putting it online for free (Render + MongoDB Atlas)

The app runs on **Render** (free web service) and the data lives in **MongoDB Atlas** (free M0 cluster).
On the free plan Render puts the app to sleep after 15 minutes without visitors; the next visit
takes about a minute to wake it up.

### 1. Create the database (MongoDB Atlas)
1. Sign up at <https://www.mongodb.com/cloud/atlas/register> and create a free **M0** cluster.
2. **Database Access:** add a database user with a username and password.
3. **Network Access:** add the IP address `0.0.0.0/0` (allow from anywhere), because Render's address changes.
4. **Connect > Drivers:** copy the connection string. It looks like
   `mongodb+srv://USER:PASSWORD@cluster0.xxxxx.mongodb.net/` (put your password in place of `<password>`).

### 2. Load the sample data into Atlas (once, from this PC)
This step is optional: when the app starts with an empty database it loads the sample data by
itself (set the environment variable `AUTO_SEED=0` to turn this off). To load it by hand instead,
open PowerShell in the `Project_Code` folder (run `run.bat` once first so the `venv` folder exists), then:

```
$env:MONGO_URL = "paste-your-connection-string-here"
venv\Scripts\python seed_data.py
```

### 3. Put the code on GitHub
Open **GitHub Desktop** > File > Add local repository > choose this `Project_Code` folder > **Publish repository**.
You can keep it private.

### 4. Create the web service on Render
1. Sign up at <https://render.com> with your GitHub account.
2. **New > Blueprint**, pick your repository. Render reads `render.yaml` from the project.
3. When asked for `MONGO_URL`, paste the same Atlas connection string.
4. Click **Apply**. After the build finishes, Render shows your link, for example
   `https://hisaab-sales-analytics.onrender.com`. Log in with admin / admin123.

Change the admin password after the first login if you share the link.
