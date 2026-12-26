# Nexora: Django e-commerce with admin analytics
**Features:** catalog, search, filter, sort, cart, coupons, checkout (cash on delivery), stock control, orders, wishlist, verified-buyer reviews, TF-IDF product recommendations, analytics dashboard, CSV export, REST API with JWT, tests.

**Stack:** Python, Django, DRF, PostgreSQL (SQLite in development), scikit-learn, Chart.js.

## Run
    pip install -r requirements.txt
    python manage.py migrate
    ADMIN_PASSWORD=<yours> python manage.py seed
    python manage.py runserver
Test: `python manage.py test store`

## Deploy on Render
1. Create a PostgreSQL database and copy its internal URL.
2. New Web Service from this repo. Root directory `backend`.
3. Build `bash build.sh`, start `gunicorn config.wsgi`.
4. Set the variables in `.env.example` (long random `SECRET_KEY`) and `PYTHON_VERSION=3.12.7`.

## API
`/api/register/`, `/api/login/`, `/api/products/`, `/api/categories/`, `/api/orders/`, `/api/analytics/` (admin)

## AI features
TF-IDF recommendations, K-Means customer segments, Ridge revenue forecast (7-day holdout error) and review sentiment (small training sample; rough guide).

## Note on uploads
Uploaded images are stored on local disk and served only when DEBUG=1. For Render, use image links or add cloud storage.

## Payments (Stripe test mode)
Set `STRIPE_SECRET_KEY`. Add a webhook to `/stripe/webhook/` for `checkout.session.completed` and `checkout.session.expired`, and set `STRIPE_WEBHOOK_SECRET`.

## Extras
Support tickets, newsletter sign-ups, order alerts, rate limiting, Swagger docs at `/api/docs/`, and a `render.yaml` blueprint.

Without a Stripe key, card orders use a clearly labelled demo payment page.

## Demo product photos
`python manage.py import_photos` loads demo products and photo links from dummyjson.com (runs during the Render build).

## Pexels photos
Set `PEXELS_API_KEY`, then run `python scripts/fetch_product_images.py`. Review `docs/IMAGE_MANIFEST.csv`: results are search matches, not guaranteed exact models.
