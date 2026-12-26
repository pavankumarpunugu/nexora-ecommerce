import uuid
from pathlib import Path
from django.core.exceptions import ValidationError

def product_path(instance, filename):
    return f"products/{uuid.uuid4().hex}{Path(filename).suffix.lower()}"

def check_image(file):
    if file.size > 2 * 1024 * 1024:
        raise ValidationError("Image must be 2 MB or smaller.")
    if Path(file.name).suffix.lower() not in (".jpg", ".jpeg", ".png", ".webp"):
        raise ValidationError("Only JPEG, PNG or WebP images are allowed.")
