# NeedMatch BD — Complete Django Monolith (Stage 3)

NeedMatch BD is a Django monolithic donation and resource-rescue platform based on the supplied project presentation. It connects donors, recipients, volunteers and community organizations so contributions can be matched with verified needs.

## Main workflow

1. A recipient or organization creates an assistance request. It stays **Pending** and is not publicly visible.
2. An administrator reviews the request and verifies or rejects it.
3. When a request is verified, the admin action automatically opens a volunteer delivery assignment and attaches any existing item pledges.
4. Donors can make money donations through SSLCOMMERZ hosted checkout or pledge physical items.
5. The payment is recorded as paid only after server-side SSLCOMMERZ validation.
6. A verified volunteer accepts an open assignment, confirms pickup, and uploads delivery proof.
7. Only item donations attached to that assignment are marked delivered. Donors and recipients receive notifications.

## Included features

- Responsive Django template-based frontend; no React or separate frontend server required
- Four account roles: donor, recipient, volunteer and organization
- Role-aware dashboards and server-side permission checks
- Profile preferences and transparent donor-to-need matching
- Verified needs directory with keyword, category, district and urgency filters plus pagination
- Beneficiary group descriptions for orphan children, elderly people, persons with disabilities, homeless people, poor students and vulnerable families
- Emergency Rescue page prioritizing verified emergency requests
- Money donations and physical-item pledges
- SSLCOMMERZ hosted checkout, validation API and IPN endpoint
- Duplicate-payment protection, transaction/amount/currency checks and risk-review handling
- Donation receipt pages and email receipts after verified payments
- In-app notifications
- Volunteer verification, assignment acceptance, pickup and delivery-proof workflow
- Assignment-to-donation links so only the relevant item pledges are marked delivered
- Role-aware impact analytics and CSV export
- Password reset flow
- Django admin actions for verifying/rejecting requests, opening volunteer assignments and marking requests fulfilled
- Privacy and terms information pages (sample text requiring legal review)
- Initial database migration for a fresh install
- Linux Mint/Ubuntu setup and run scripts
- SQLite local development and PostgreSQL deployment support

## Requirements

- Linux Mint / Ubuntu (commands below)
- Python 3.11 or newer
- Internet connection for installing Python packages and loading frontend CDN assets

## Fresh installation on Linux Mint — recommended

### 1. Install system packages

```bash
sudo apt update
sudo apt install -y python3 python3-venv python3-pip unzip build-essential libpq-dev
```

### 2. Extract the ZIP into a new project folder

If the ZIP is in your Downloads folder:

```bash
mkdir -p ~/Projects
unzip ~/Downloads/NeedMatch_BD_Stage3.zip -d ~/Projects
cd ~/Projects/NeedMatch_BD_Stage3
```

If your browser saved it somewhere else, change only the ZIP path in the `unzip` command.

### 3. Run the automatic setup script

```bash
chmod +x setup_linux.sh run_linux.sh
./setup_linux.sh
```

The script creates `.venv`, installs requirements, creates `.env`, runs the initial database migrations and checks the project.

### 4. Create your administrator account

```bash
source .venv/bin/activate
python manage.py createsuperuser
```

Enter the username, email and password requested by Django.

### 5. Start the website

```bash
./run_linux.sh
```

Open these addresses in your browser:

- Website: http://127.0.0.1:8000/
- Admin panel: http://127.0.0.1:8000/admin/

Stop the server with `Ctrl+C` in the terminal.

## Manual installation (copy/paste alternative)

Run these commands from inside the extracted `NeedMatch_BD_Stage3` directory:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
cp .env.example .env
python manage.py migrate
python manage.py check
python manage.py createsuperuser
python manage.py runserver
```

## First admin setup and operating workflow

1. Sign in at `/admin/` using the superuser you created.
2. Open **Profiles**. Verify legitimate volunteer profiles by checking `is_verified`. Verify organizations/recipients according to your own review policy.
3. Open **Need requests**. Select pending requests and choose **Verify selected requests and open volunteer assignments**. This makes the request public and creates an open assignment. Existing item pledges are attached automatically.
4. Use **Reject selected requests** for requests that do not pass review.
5. Use **Mark selected requests as fulfilled** only after confirming that the request has actually been fulfilled.
6. Volunteers with verified profiles can open `/volunteers/`, accept an assignment, confirm pickup, and submit delivery proof.
7. Review Donations, Volunteer Assignments and Delivery Proof records in admin as needed.

## Test the application

```bash
source .venv/bin/activate
python manage.py check
python manage.py test
```

Create test accounts using the signup page. Use separate accounts for donor, recipient, volunteer and organization workflows. A volunteer account must be marked verified in Django admin before it can accept assignments.

## Configure SSLCOMMERZ sandbox payments

1. Obtain your own SSLCOMMERZ sandbox merchant credentials.
2. Open `.env` and set:

```env
SSLCOMMERZ_STORE_ID=your_sandbox_store_id
SSLCOMMERZ_STORE_PASSWORD=your_sandbox_store_password
SSLCOMMERZ_IS_SANDBOX=True
```

3. Restart the development server.
4. Test using the sandbox-provided payment instruments and merchant instructions.
5. For IPN testing, the server must be reachable from SSLCOMMERZ over a public HTTPS URL. `127.0.0.1` cannot receive external IPN callbacks.

The payment channels available (bKash, Nagad, cards, internet banking, etc.) depend on the channels enabled for your merchant account. Website code alone cannot activate a payment channel. The platform never asks users to enter card numbers, CVVs, OTPs or mobile-wallet PINs into NeedMatch BD.

**Do not use live merchant credentials for development.** Live payment activation requires merchant onboarding, HTTPS, IPN setup, and a separate security and operational review.

## Email setup

The default local email backend prints password reset links and donation receipt emails in the terminal. To send real email, configure an SMTP provider in `.env`:

```env
EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend
EMAIL_HOST=smtp.your-provider.example
EMAIL_PORT=587
EMAIL_HOST_USER=your-smtp-username
EMAIL_HOST_PASSWORD=your-smtp-password
EMAIL_USE_TLS=True
DEFAULT_FROM_EMAIL=NeedMatch BD <receipts@your-domain.example>
```

Restart the server after changing `.env`. Never commit SMTP credentials.

## PostgreSQL deployment configuration

The project uses SQLite by default. To use PostgreSQL, set a PostgreSQL connection URL in `.env`:

```env
DATABASE_URL=postgresql://DB_USER:DB_PASSWORD@DB_HOST:5432/DB_NAME
```

Install the `psycopg[binary]` requirement (already included), then run:

```bash
python manage.py migrate
python manage.py collectstatic --noinput
```

For production, also set `DEBUG=False`, a strong random `SECRET_KEY`, correct `ALLOWED_HOSTS`, and `CSRF_TRUSTED_ORIGINS` containing your HTTPS domain. Configure persistent private media storage, HTTPS, backups, monitoring and a production WSGI server such as Gunicorn. Ensure your reverse proxy sets the forwarded HTTPS header correctly.

## Important security and operational limitations

- This is a complete educational project implementation, **not a certified or production-audited charity/payment platform**.
- The sample privacy policy and terms are placeholders. Have them reviewed and adapted to the actual operating organization and applicable Bangladesh law before public launch.
- Uploaded request evidence and delivery images require private media storage and access-control review before production. Do not upload sensitive identity, financial or medical records in a public deployment until that is implemented.
- Add moderation procedures, fraud reporting, recipient consent, retention/deletion rules and an incident-response contact before onboarding real beneficiaries.
- Payment settlement, refunds, chargebacks and merchant compliance remain subject to SSLCOMMERZ and the operating organization's policies.
- Use sandbox mode until the entire flow has been tested on a public HTTPS staging environment.

## Project structure

```text
NeedMatch_BD_Stage3/
├── config/                 # Django settings, URLs and WSGI
├── core/                   # Models, views, forms, matching, payment and admin
│   └── migrations/         # Initial fresh-install schema
├── templates/              # Responsive Django templates
├── static/                 # Local static assets
├── setup_linux.sh          # Fresh environment/database setup
├── run_linux.sh            # Development server launcher
├── manage.py
├── requirements.txt
└── .env.example
```
