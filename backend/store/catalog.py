import csv
from pathlib import Path

DIR = Path(__file__).parent / "static" / "store" / "products"
MANIFEST = DIR / "manifest.csv"
FIELDS = ["sku", "product", "file", "source", "author", "license"]

# category | brand | product name | demo price in INR
ITEMS = """Electronics|Apple|iPhone 15|64999
Electronics|Apple|iPhone 14|54999
Electronics|Samsung|Samsung Galaxy S23|49999
Electronics|Samsung|Samsung Galaxy Z Flip 5|74999
Electronics|Google|Google Pixel 8|52999
Electronics|Apple|MacBook Air M2|89999
Electronics|Apple|AirPods Pro|22999
Electronics|Sony|Sony WH-1000XM5|26999
Electronics|Sony|Sony WH-1000XM4|19999
Electronics|Apple|Apple Watch Ultra|79999
Electronics|Canon|Canon EOS R50|64999
Electronics|Nikon|Nikon Z fc|84999
Electronics|JBL|JBL Flip 6|9999
Electronics|Nintendo|Nintendo Switch OLED|31999
Electronics|Amazon|Kindle Paperwhite|13999
Electronics|Logitech|Logitech MX Master 3|8999
Footwear|Nike|Nike Air Force 1|7999
Footwear|Nike|Nike Air Max 90|11999
Footwear|Adidas|Adidas Superstar|7499
Footwear|Adidas|Adidas Stan Smith|7999
Footwear|Converse|Converse Chuck Taylor|4499
Footwear|Vans|Vans Old Skool|5499
Accessories|Casio|Casio F-91W|1299
Accessories|Ray-Ban|Ray-Ban Wayfarer|8999
Home|IKEA|IKEA Poang chair|9999
Home|Instant|Instant Pot|8499
Home|Dyson|Dyson V8|29999
Beauty|Chanel|Chanel No 5|11999
Beauty|Nivea|Nivea Creme|299
Sports|Wilson|Wilson basketball|2499
Sports|Yonex|Yonex badminton racket|3999"""

def items():
    return [line.split("|") for line in ITEMS.splitlines()]

def manifest():
    if not MANIFEST.exists(): return []
    with MANIFEST.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))
