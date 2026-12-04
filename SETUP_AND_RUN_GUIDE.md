# FarmersMarketplace setup

FarmersMarketplace is a small Flask marketplace for local produce. Buyers can
search listings, add items to a cart, and place orders. Farmers can publish
products, manage stock, and update order statuses. Payment and delivery are
arranged directly between the buyer and farmer; this application does not
process payments.

## Requirements

- Python 3.10 or later
- Windows PowerShell, macOS Terminal, or Linux shell

## Install and run on Windows

From the project directory:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
$env:FLASK_SECRET_KEY = "replace-this-with-a-long-random-secret"
$env:FLASK_SESSION_COOKIE_SECURE = "true" # Set to true when served over HTTPS
python -m web.app
```

Open [http://127.0.0.1:5000](http://127.0.0.1:5000).

On macOS/Linux, create and activate the environment with:

```sh
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
export FLASK_SECRET_KEY="replace-this-with-a-long-random-secret"
export FLASK_SESSION_COOKIE_SECURE="true" # Set to true when served over HTTPS
python -m web.app
```

The app creates its SQLite database at `instance/marketplace.db` on first
startup. Keep that file private and backed up; it is intentionally excluded
from Git. Set `FLASK_SECRET_KEY` to a persistent random secret before
deployment so sessions remain valid across restarts. Use HTTPS and a production
WSGI server for any public deployment, and set `FLASK_SESSION_COOKIE_SECURE=true`
when HTTPS is enabled.

## Run tests

```powershell
python -m pytest -q
```

## Using the marketplace

1. Select **Sign in** and create either a buyer or farmer account.
2. Farmers can add and manage listings under **My products**, including price,
   category, description, and available stock.
3. Buyers can search/filter the public catalog, add available stock to their
   cart, and place orders.
4. Farmers confirm, complete, or cancel orders from **Orders**. Buyers can
   cancel orders while they are pending.

Prices are shown in South African rand (ZAR). Inventory is reduced when an
order is placed and returned if the order is cancelled.

## Current scope

This is a working MVP: it does not include online payments, delivery booking,
email notifications, password reset, or administrative moderation. Do not
store payment details in this application.
