# GadgetCompare

GadgetCompare is a Django-based gadget discovery and comparison platform. It is designed around a database-driven catalogue, flexible technical specifications, transparent price data, anonymous and saved comparisons, favourites, reviews, budget discovery, buying guides and international currency display.

## Current implementation

The working foundation includes:

- Responsive dark interface with search, catalogue filters, details pages, comparison, Budget Finder and guides.
- Django ORM models for brands, categories, devices, flexible specifications, prices, currencies, countries, favourites, reviews, comparisons, preferences and guides.
- Anonymous session comparisons with a validated four-device maximum.
- Authenticated registration/login, favourites, reviews and dashboard.
- Decimal-based currency conversion service with clearly labelled reference estimates.
- Idempotent `seed_demo` command. Demo records are explicitly marked and must be verified before production use.
- Django admin for content and data management.
- Read-only JSON endpoint at `/api/devices/`.
- Explainable recommendations at `/recommendations/` with budget, category and use-case inputs.
- Persisted `ExchangeRate` records, cache-backed Decimal conversion and optional provider refresh service.
- Seller, listing, regional availability, price alert, notification and report models available through Django Admin and price-alert/report forms.
- Shareable comparison URLs and authenticated comparison history.
- ISO currency registry seeding with `seed_reference_data` and country-aware price selection.
- Selectable display currencies exclude fund, metal, accounting and test codes; supported metadata includes symbols and minor units. Countries have a primary currency plus a many-to-many association for multi-currency markets.
- State-changing actions use POST + CSRF: comparison changes, favourites, currency changes and logout.
- Seller application and listing submission/editing workflows with staff-controlled approval and verified-listing visibility.
- Seller moderation metadata includes rejection reasons, reviewers, timestamps and append-only audit events.
- Price-alert and suspicious-listing reporting forms, notification read state, optional email delivery and scheduled alert checking.
- REST Framework API with pagination, query/category/brand filters and public read-only device endpoints.
- Verified price summaries expose record counts, freshness and observed trend calculations without inventing history.
- Image extension and 5 MB upload validation.
- SQLite development configuration and PostgreSQL `DATABASE_URL` support.

## Setup

Python 3.11+ is recommended.

```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
python manage.py migrate
python manage.py seed_demo
python manage.py seed_reference_data
python manage.py createsuperuser
python manage.py runserver
```

Open `http://127.0.0.1:8000/`. Admin is at `/admin/`.

## Configuration

Use `.env` or environment variables for `DJANGO_SECRET_KEY`, `DJANGO_DEBUG`, `DJANGO_ALLOWED_HOSTS`, `DATABASE_URL` and email settings. PostgreSQL is selected when `DATABASE_URL` begins with `postgres`. No secret or API credential belongs in source control.

Currency conversion does not invent rates. Same-currency values work immediately; cross-currency conversion uses the newest persisted `ExchangeRate` and a short cache. Configure an authorised provider with `EXCHANGE_RATE_API_URL` and `EXCHANGE_RATE_API_KEY`, then call the service's `refresh_rates()` from a scheduled job or management command. Provider outages result in unavailable conversion rather than a fabricated value.

Example provider configuration:

```env
EXCHANGE_RATE_API_URL=https://your-authorised-provider.example/latest
EXCHANGE_RATE_API_KEY=your-key
EXCHANGE_RATE_FALLBACK_URL=https://your-authorised-fallback.example/latest
```

Refresh persisted rates with:

```powershell
python manage.py refresh_rates --base USD
python manage.py check_price_alerts --hours 48
```

In production, schedule both commands with Windows Task Scheduler, cron or a worker scheduler. For example, run rate refresh hourly and alert checking after new verified price data is imported. Email notifications are only attempted when `EMAIL_HOST_USER` and the SMTP settings are configured; otherwise in-app notifications still work.

## API

- `GET /api/` — endpoint overview.
- `GET /api/devices/?page=1&q=iphone&category=smartphones&brand=apple` — paginated, filterable catalogue.
- `GET /api/devices/<slug>/` — one device with flexible specifications.

Device reads are public. The API uses Django REST Framework pagination, serializers and session/basic authentication hooks; write endpoints should only be added with explicit ownership permissions.

## Testing and deployment

Run:

```powershell
python manage.py test
python manage.py check --deploy
python manage.py collectstatic --noinput
```

The project uses WhiteNoise for static files and includes WSGI configuration. Configure HTTPS, secure cookies, PostgreSQL, media storage and a real exchange-rate provider in production. The demo data is not verified market data and should be replaced through admin or an authorised import pipeline.

## Current limitations and next recommended steps

The core workflows are implemented, but production still requires deploying scheduled jobs for `refresh_rates`/`check_price_alerts`, configuring SMTP, adding authenticated write API endpoints if needed, and replacing demo products with verified production data. Price history is rendered from recorded `PriceRecord` rows only; no chart is shown when there is insufficient history. Seller approval and listing verification remain deliberate staff actions. The bundled reference registry contains 180 ISO-style codes with curated names for common currencies; production should periodically reconcile it with current official ISO 4217 maintenance data. No live exchange-rate provider was configured in this development environment, so cross-currency conversions correctly remain unavailable until one is configured.

## Authentication migration decision

The project intentionally continues to use Django's built-in `auth.User` because existing users and related rows already depend on it. Changing `AUTH_USER_MODEL` in place would risk broken foreign keys and stranded authentication data. A future custom-user migration must be a controlled, backed-up migration: create the new user table, copy users with a deterministic mapping, migrate every dependent foreign key, verify login and password-reset behavior, then switch settings during a planned deployment. No destructive user-model migration is performed here.

