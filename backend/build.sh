set -o errexit
pip install -r requirements.txt
python manage.py collectstatic --no-input
python manage.py migrate
python manage.py seed
python manage.py import_photos
python manage.py localize_images
python scripts/fetch_product_images.py
python manage.py collectstatic --no-input
