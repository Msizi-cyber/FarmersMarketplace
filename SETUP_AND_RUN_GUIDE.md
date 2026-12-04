# FarmersMarketplace — Complete Setup & Dual-Auth (Passkey + Password) Guide

## What Is Included in This ZIP
1. `requirements.txt` — All Python dependencies (`flask`, `pytest`, `webauthn`, `cbor2`, `werkzeug`).
2. `migrate_db.py` — Safely adds the `password_hash` column to your existing SQLite database without erasing existing passkeys or data.
3. `web/auth_password.py` — Plug-and-play Flask Blueprint providing `/register-password` and `/login-password` alongside your existing WebAuthn biometric passkeys.
4. `web/templates/login_password_snippet.html` — Ready-to-paste HTML form for `web/templates/login.html`.
5. `Tests/test_password_auth.py` — Automated Pytest tests verifying password registration, login, and invalid-password rejection.

---

## Step 1: Copy Files Into Your Project Folder
Extract this ZIP and copy the files into your inner project directory:
`C:\Users\mazib\OneDrive\Desktop\ALL PROJECTS\FarmersMarketplace\FarmersMarketplace`

- Copy `requirements.txt` and `migrate_db.py` into `FarmersMarketplace\FarmersMarketplace\`
- Copy `web\auth_password.py` into `FarmersMarketplace\FarmersMarketplace\web\`
- Copy `Tests\test_password_auth.py` into `FarmersMarketplace\FarmersMarketplace\Tests\`

---

## Step 2: Register the Blueprint in `web/app.py`
Open `web/app.py` in VS Code and add these two lines right after `app = Flask(__name__)`:

```python
from web.auth_password import password_auth_bp
app.register_blueprint(password_auth_bp)
```

Then open `web/templates/login.html` and paste the contents of `web/templates/login_password_snippet.html` right below your existing **Fingerprint / Passkey** button.

---

## Step 3: Run Everything in VS Code PowerShell
Open your VS Code terminal and run these commands in order:

```powershell
# 1. Go to the outer folder and activate your virtual environment
cd "C:\Users\mazib\OneDrive\Desktop\ALL PROJECTS\FarmersMarketplace"
.\.venv\Scripts\Activate.ps1

# 2. Move into the inner project folder
cd FarmersMarketplace

# 3. Install all required packages
pip install -r requirements.txt

# 4. Upgrade your SQLite database schema safely
python migrate_db.py

# 5. Run all automated tests (original 90 tests + new dual-auth tests)
pytest

# 6. Run your full project health check
python check_all.py

# 7. Start the Flask web server
python web\app.py
```

Open **http://127.0.0.1:5000** in your browser. Users with fingerprint/Windows Hello hardware can use WebAuthn passkeys, and any recruiter or user on a standard desktop can register and sign in with a username and password!
