"""Small, explainable ML features. Each one says when data is too thin."""
from datetime import timedelta
import numpy as np
from django.db.models import Sum, Count, Max
from django.db.models.functions import TruncDate
from django.utils import timezone
from sklearn.cluster import KMeans
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from .models import Order, Review

def features(dates, start):
    return [[(d - start).days] + [int(d.weekday() == w) for w in range(7)] for d in dates]

def forecast(days=7):
    today = timezone.localdate()
    rows = dict(Order.sales().annotate(d=TruncDate("created_at"))
                .filter(d__lt=today).values_list("d").annotate(t=Sum("total")).order_by("d"))
    if not rows: return None
    start = min(rows)
    dates = [start + timedelta(i) for i in range((today - start).days)]
    if len(dates) < 21: return None
    X, y = features(dates, start), [float(rows.get(d, 0)) for d in dates]
    test = Ridge().fit(X[:-7], y[:-7])
    error = float(np.mean(np.abs(test.predict(X[-7:]) - y[-7:])))
    future = [today + timedelta(i) for i in range(days)]
    pred = Ridge().fit(X, y).predict(features(future, start))
    return {"error": round(error), "days": [{"day": d, "value": round(max(float(v), 0))} for d, v in zip(future, pred)]}

def segments():
    rows = list(Order.sales().values("user__username")
                .annotate(orders=Count("id"), spend=Sum("total"), last=Max("created_at")).order_by("user__username"))
    if len(rows) < 6: return None
    now = timezone.now()
    for r in rows: r["idle"] = (now - r["last"]).days
    X = StandardScaler().fit_transform([[r["orders"], float(r["spend"]), r["idle"]] for r in rows])
    labels = KMeans(n_clusters=3, n_init=10, random_state=42).fit_predict(X)
    groups = []
    for k in range(3):
        g = [r for r, l in zip(rows, labels) if l == k]
        if g: groups.append({"customers": len(g), "orders": round(sum(r["orders"] for r in g) / len(g), 1),
                             "spend": round(sum(r["spend"] for r in g) / len(g)), "idle": round(sum(r["idle"] for r in g) / len(g))})
    return sorted(groups, key=lambda g: -g["spend"])

SAMPLES = {
    "Positive": ["great quality", "love it", "excellent product", "very good fit", "amazing and comfortable", "worth the price", "happy with this", "nice material"],
    "Negative": ["poor quality", "hate it", "terrible product", "bad fit", "broke quickly", "waste of money", "not good", "very disappointed"],
    "Neutral": ["it is okay", "average product", "as described", "nothing special", "fine for now", "decent but plain", "received the item", "medium quality"],
}

def sentiment():
    texts = [t for v in SAMPLES.values() for t in v]
    labels = [k for k, v in SAMPLES.items() for _ in v]
    model = make_pipeline(TfidfVectorizer(ngram_range=(1, 2)), LogisticRegression(C=10)).fit(texts, labels)
    comments = list(Review.objects.exclude(comment="").values_list("comment", flat=True))
    counts = dict.fromkeys(SAMPLES, 0)
    if comments:
        for label in model.predict(comments): counts[str(label)] += 1
    return counts
