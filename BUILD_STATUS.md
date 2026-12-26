# Nexora build status (not feature-complete)

## Done, covered by automated tests (SQLite)
Catalogue, filters, cart, coupons, checkout, demo payment, orders, returns, refunds, stock history, wishlist, reviews,
profiles, addresses, discounts, express delivery, support, newsletter, alerts, rate limits, REST API, dashboard,
forecast, customer segments. Product photo downloader (tested with mocks only).

## Not done
- Product variants, cart drawer, live search thumbnails, quick view, multi-step checkout, full tracking timeline
- Guest cart merge and database cart, information/policy pages
- Banners and lifestyle imagery; product photos are demo links from DummyJSON, loaded at deploy
- Custom admin CRUD pages (Django admin is used), inventory/customer CSV, audit log, settings page
- AI shopping assistant, Cloudinary, custom user, separate apps, pytest, Bootstrap, AOS, icons, skeletons

## Not verified
Browser and mobile layout of most pages, PostgreSQL run by the build author, real Stripe, real email.

## Run
cd backend && pip install -r requirements.txt && python manage.py migrate && python manage.py seed && python manage.py runserver
Deploy: see backend/README.md and render.yaml. Never commit .env.
