# FarmersMarketplace

A Flask marketplace connecting local farmers and buyers. Farmers publish
produce listings and manage stock; buyers browse, search, add items to a cart,
and place orders. Orders are coordinated directly between buyers and farmers;
online payment processing is not included.

## Quick start

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
$env:FLASK_SECRET_KEY = "replace-this-with-a-long-random-secret"
python -m web.app
```

Visit <http://127.0.0.1:5000>. To run the tests:

```powershell
python -m pytest -q
```

See [SETUP_AND_RUN_GUIDE.md](SETUP_AND_RUN_GUIDE.md) for setup details and the
current MVP scope.
