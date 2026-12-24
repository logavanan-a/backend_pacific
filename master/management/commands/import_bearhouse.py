"""
Import catalogue data from thebearhouse.com (a Shopify store) into Pacific.

What it brings in
-----------------
* Header menu tree  (Top level -> sub menu -> collection leaves) from the site nav,
  each entry linked to a Category (collection) that carries the collection image.
* Category tree     (one Category per collection handle; slug == Shopify handle).
* Products          (name, attributes, colour, size variants, price / MRP, stock)
  with at most --max-images (default 3) gallery images each.
* Collection membership (Product.categories) so every sub-menu page has products.
* Size charts       (shirt fits are mapped onto the existing SizeChart records,
  diagram images are stored in media/size_charts/).

Only public JSON endpoints, the home page and the image CDN are used.  Requests
are throttled and back off on HTTP 429 (Retry-After is honoured).

Usage
-----
    python manage.py import_bearhouse                      # 24 products / collection
    python manage.py import_bearhouse --limit 0            # every product of every nav collection
    python manage.py import_bearhouse --skip-products      # menus + categories only
    python manage.py import_bearhouse --nav-file home.html # use a saved copy of the home page
"""
import html
import json
import re
import threading
import time
from collections import OrderedDict
from decimal import Decimal, InvalidOperation
from pathlib import PurePosixPath
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen

from concurrent.futures import ThreadPoolExecutor

from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from master.management.commands.seed_shirts import SHOPIFY_HANDLES
from master.models import (
    Brand,
    Category,
    Color,
    MasterLookup,
    Menus,
    Product,
    ProductImage,
    ProductVariant,
    Size,
    SizeChart,
)

BASE = "https://thebearhouse.com"
USER_AGENT = "Mozilla/5.0 (compatible; Pacific catalogue importer)"

# ---- navigation ---------------------------------------------------------------------------
# "Popular searches" groups in the site footer list the deeper collections.  Map each group
# onto the menu entry it belongs under (handles are Shopify collection handles).
GROUP_PARENT = {
    "Shirts": "shirts",
    "Polos": "polo",
    "T-Shirts": "tshirts",
    "Bottoms": "bottomwear",
    "Layering": "topwear",
    "Footwear": "footwear",
    "Accessories": "accessories",
    "Innerwear": "innerwear",
}
# Leaves of the "Bottoms" group that belong under Jeans rather than directly under Bottomwear.
JEANS_HINTS = ("jeans", "denim")
STYLE_GROUP = "Shop by Style"

# Shopify product_type -> collection handle used as the product's primary Category.
PRODUCT_TYPE_CATEGORY = {
    "shirts": "shirts", "t-shirt": "tshirts", "polo": "polo", "jeans": "jeans",
    "hoodie": "hoodies", "jacket": "jacket", "sweater": "sweaters",
    "sweatshirt": "sweatshirts", "shackets": "shackets", "trousers": "trousers",
    "cargo": "cargo", "shorts": "shorts", "trackpants": "trackpants",
    "chain": "bracelet-chain", "belts": "belt", "cap": "cap", "bag": "bags",
    "shoes and loafers": "footwear", "trunks": "trunks", "boxers": "boxers",
    "socks": "socks", "sunglasses": "sunglasses", "perfume": "perfume",
}

# ---- size charts (existing records created by import_size_charts) ---------------------------
CHART_SLIM = "shirts-size-chart"
CHART_REGULAR = "regular-fit-shirts-size-chart"
CHART_RELAXED = "relaxed-fit-full-sleeve-shirts-size-chart"
CHART_HALF = "relax-fit-half-sleeve-shirts-size-chart"
CHART_FLANNEL = "flannel-regular-fit-shirts-size-chart"

COLOR_HEX = {
    "black": "#171717", "white": "#FFFFFF", "off white": "#F5F3EE", "cream": "#F3EDE0",
    "beige": "#D9C7AF", "khaki": "#B8A57A", "brown": "#6B4A32", "tan": "#B58B5A",
    "grey": "#808388", "gray": "#808388", "charcoal": "#414149", "navy": "#17233B",
    "navy blue": "#17233B", "blue": "#2F5D9B", "light blue": "#A8CBE0", "sky blue": "#91B9D2",
    "teal": "#2B7A78", "green": "#4F6B55", "olive": "#687052", "dark green": "#264638",
    "red": "#B3262E", "maroon": "#6D1F2B", "wine": "#6D1F2B", "burgundy": "#6D1F2B",
    "pink": "#E7A3B5", "peach": "#E6B8A2", "orange": "#E07B39", "rust": "#A4513D",
    "yellow": "#E8C547", "mustard": "#C9A227", "purple": "#6F4E8F", "lavender": "#B6A5D1",
    "silver": "#C0C0C0", "gold": "#C9A24A", "multicolor": "#9A9A9A",
}
COLOR_WORDS = sorted(COLOR_HEX, key=len, reverse=True)

SIZE_ALIASES = {"XXL": "2XL", "XXXL": "3XL", "XXXXL": "4XL", "XXS": "2XS"}
SIZE_ORDER = {"2XS": 0, "XS": 1, "S": 2, "M": 3, "L": 4, "XL": 5, "2XL": 6, "3XL": 7, "4XL": 8}
FREE_SIZES = {"title", "default title", "free size", "free", "one size", "onesize", "os", "standard"}


def clean_text(value):
    value = html.unescape(re.sub(r"<[^>]+>", " ", value or ""))
    return re.sub(r"\s+", " ", value).strip()


def https(url):
    if url.startswith("//"):
        return "https:" + url
    if url.startswith("/"):
        return BASE + url
    return url


def with_width(url, width):
    return f"{url}{'&' if '?' in url else '?'}width={width}"


class Throttled:
    """Tiny polite HTTP client: serialised pacing, retries, honours Retry-After."""

    def __init__(self, delay, log):
        self.delay = delay
        self.log = log
        self._lock = threading.Lock()
        self._last = 0.0

    def _pace(self):
        with self._lock:
            wait = self._last + self.delay - time.monotonic()
            if wait > 0:
                time.sleep(wait)
            self._last = time.monotonic()

    def get(self, url, paced=True, retries=6, timeout=45):
        for attempt in range(retries):
            if paced:
                self._pace()
            request = Request(url, headers={"User-Agent": USER_AGENT, "Accept": "*/*"})
            try:
                with urlopen(request, timeout=timeout) as response:
                    return response.read(), response.headers.get_content_type()
            except HTTPError as exc:
                if exc.code == 404:
                    raise
                if exc.code in (429, 503) or exc.code >= 500:
                    retry_after = exc.headers.get("Retry-After", "")
                    pause = int(retry_after) if retry_after.isdigit() else 15 * (attempt + 1)
                    self.log(f"  HTTP {exc.code} for {url[:90]} - waiting {pause}s")
                    time.sleep(min(pause, 120))
                    continue
                raise
            except (URLError, TimeoutError):
                time.sleep(5 * (attempt + 1))
        raise CommandError(f"Giving up on {url}")

    def json(self, url):
        body, _ = self.get(url)
        return json.loads(body)


class Command(BaseCommand):
    help = "Import The Bear House menus, collections, products, images and size charts."

    def add_arguments(self, parser):
        parser.add_argument("--limit", type=int, default=24,
                            help="Max products fetched per collection (0 = all). Default 24.")
        parser.add_argument("--max-images", type=int, default=3,
                            help="Gallery images stored per product. Default 3.")
        parser.add_argument("--image-width", type=int, default=900,
                            help="Width requested from the image CDN. Default 900.")
        parser.add_argument("--delay", type=float, default=1.2,
                            help="Seconds between API requests. Default 1.2.")
        parser.add_argument("--nav-file", help="Read the nav from a saved copy of the home page.")
        parser.add_argument("--skip-products", action="store_true",
                            help="Only import menus + categories (+ their images).")
        parser.add_argument("--extra", default="",
                            help="Extra collections not in the nav, as handle:parent_handle,handle:parent_handle.")
        parser.add_argument("--build-menus", action="store_true",
                            help="Also create the Bear House header menu (tbh-*) and deactivate the old header. "
                                 "Off by default: the existing header menu is left untouched.")

    # ------------------------------------------------------------------------------------
    def log(self, message):
        self.stdout.write(message)

    def handle(self, *args, **opts):
        self.opts = opts
        self.http = Throttled(opts["delay"], self.log)

        nav = self.parse_nav(self.load_nav_html(opts.get("nav_file")))
        self.extra = {}
        for pair in filter(None, (opts.get("extra") or "").split(",")):
            handle, _, parent = pair.partition(":")
            self.extra[handle.strip()] = parent.strip() or None
            if handle.strip() not in nav["handles"]:
                nav["handles"].append(handle.strip())
        handles = nav["handles"]
        self.log(f"Nav: {len(nav['tops'])} top items, {len(handles)} collections.")

        self.collection_meta = self.fetch_collection_meta(handles)
        self.brand = Brand.objects.get_or_create(slug="pacific", defaults={"name": "Pacific"})[0]
        gender_group = MasterLookup.objects.get_or_create(name="Gender", parent=None)[0]
        self.gender = MasterLookup.objects.get_or_create(name="Men", parent=gender_group)[0]
        self.size_group = MasterLookup.objects.get_or_create(name="Size Type", parent=None)[0]

        self.categories = self.build_categories(nav)

        products = OrderedDict()
        if not opts["skip_products"]:
            membership = self.fetch_products(nav, products)
            self.save_products(products, membership)
            self.download_images(products)
            self.assign_size_charts(products)

        self.fill_category_images(nav)
        if opts["build_menus"]:
            self.build_menus(nav)
        self.report()

    # ---- nav ----------------------------------------------------------------------------
    def load_nav_html(self, path):
        if path:
            with open(path, encoding="utf8") as handle:
                return handle.read()
        body, _ = self.http.get(BASE + "/")
        return body.decode("utf8", "replace")

    def parse_nav(self, page):
        text = re.sub(r"\s+", " ", page)

        tops, handles_order = [], []

        def add_handle(handle):
            if handle and handle not in handles_order:
                handles_order.append(handle)

        start = text.find('<ul class="mobile-nav-inner">')
        if start < 0:
            raise CommandError("Could not find the mobile nav in the home page.")
        end = text.find("</ul> </div> <div class=\"drawer_menu_main\">", start)
        block = text[start:end if end > 0 else start + 60000]
        for chunk in block.split('<li class="mobile-nav__item">')[1:]:
            link = re.search(r'<a href="/collections/([^"?#]+)"', chunk)
            if not link:
                continue
            title = re.search(r"<span>(.*?)</span>", chunk)
            image = re.search(r'<img[^>]+src="([^"]+)"', chunk)
            subs = []
            sub_list = re.search(r'<ul class="submenu-list">(.*?)</ul>', chunk)
            if sub_list:
                for sub_handle, sub_title in re.findall(
                    r'<li> <a href="/collections/([^"?#]+)"> (.*?) </a>', sub_list.group(1)
                ):
                    subs.append({"handle": sub_handle, "title": clean_text(sub_title)})
            tops.append({
                "handle": link.group(1),
                "title": clean_text(title.group(1)) if title else link.group(1),
                "image": https(image.group(1)) if image else "",
                "subs": subs,
            })

        # promo tiles (Limited drops / New arrivals / Trending) with their own images
        promos = []
        drawer = text[text.find('<div class="drawer_menu_main">'):]
        for href, img, label in re.findall(
            r'<a href="/collections/([^"?#]+)">\s*<img src="([^"]+)"[^>]*> </a> <div class="drop_text\d[^"]*">([^<]*)</div>',
            drawer[:6000],
        ):
            promos.append({"handle": href, "title": clean_text(label), "image": https(img)})

        # popular-search groups -> deeper collections
        groups = []
        grid = text.find("popular-searches-grid")
        if grid > 0:
            section = text[grid:text.find("</section>", grid)]
            for heading, body in re.findall(r"<h4[^>]*>(.*?)</h4>(.*?)(?=<h4|$)", section):
                links = [
                    {"handle": h, "title": clean_text(t)}
                    for h, t in re.findall(r'href="/collections/([^"?#]+)"[^>]*>(.*?)</a>', body)
                ]
                groups.append({"heading": clean_text(heading), "links": links})

        for top in tops:
            add_handle(top["handle"])
            for sub in top["subs"]:
                add_handle(sub["handle"])
        for promo in promos:
            add_handle(promo["handle"])
        for group in groups:
            for entry in group["links"]:
                add_handle(entry["handle"])

        return {"tops": tops, "promos": promos, "groups": groups, "handles": handles_order}

    # ---- collections / categories -----------------------------------------------------
    def fetch_collection_meta(self, handles):
        meta = {}
        page = 1
        while True:
            data = self.http.json(f"{BASE}/collections.json?limit=250&page={page}").get("collections", [])
            if not data:
                break
            for entry in data:
                meta[entry["handle"]] = entry
            page += 1
            if page > 10:
                break
        for handle in handles:
            if handle in meta:
                continue
            try:
                meta[handle] = self.http.json(f"{BASE}/collections/{handle}.json").get("collection", {})
            except HTTPError:
                meta[handle] = {}
        return meta

    def collection_image_url(self, handle):
        image = (self.collection_meta.get(handle) or {}).get("image") or {}
        return image.get("src", "")

    def build_menu_plan(self, nav):
        """Return ordered rows: (handle, title, parent_handle|None, image_url) - one per handle."""
        plan = OrderedDict()

        def put(handle, title, parent, image=""):
            if handle not in plan:
                plan[handle] = {"title": title, "parent": parent, "image": image}
            elif image and not plan[handle]["image"]:
                plan[handle]["image"] = image

        for top in nav["tops"]:
            nice = self.nice_title(top["title"])
            put(top["handle"], nice, None, top["image"])
            for sub in top["subs"]:
                put(sub["handle"], self.collection_title(sub["handle"], sub["title"]), top["handle"])
        for promo in nav["promos"]:
            put(promo["handle"], self.nice_title(promo["title"]), None, promo["image"])

        for group in nav["groups"]:
            heading = group["heading"]
            if heading == STYLE_GROUP:
                put("shop-by-style", "Shop by Style", None)
                for entry in group["links"]:
                    put(entry["handle"], self.collection_title(entry["handle"], entry["title"]), "shop-by-style")
                continue
            anchor = GROUP_PARENT.get(heading)
            if not anchor:
                continue
            for entry in group["links"]:
                handle = entry["handle"]
                parent = anchor
                if heading == "Bottoms" and any(hint in handle for hint in JEANS_HINTS) and handle != "jeans":
                    parent = "jeans"
                put(handle, self.collection_title(handle, entry["title"]), parent)
        for handle, parent in self.extra.items():
            put(handle, self.collection_title(handle, handle.replace("-", " ").title()), parent)
        return plan

    def nice_title(self, title):
        return title.title() if title.isupper() else title

    def collection_title(self, handle, fallback):
        title = clean_text((self.collection_meta.get(handle) or {}).get("title", ""))
        return self.nice_title(title or fallback)

    def build_categories(self, nav):
        self.plan = self.build_menu_plan(nav)
        categories = {}

        with transaction.atomic():
            for handle, row in self.plan.items():
                meta = self.collection_meta.get(handle) or {}
                description = clean_text(meta.get("body_html", ""))[:2000]
                category = Category.objects.filter(slug=handle).first()
                if category is None:
                    category = Category.objects.create(
                        slug=handle, name=row["title"][:150], description=description, status=2,
                    )
                elif not category.description and description:
                    category.description = description
                    category.save(update_fields=["description"])
                categories[handle] = category
            for handle, row in self.plan.items():
                parent = categories.get(row["parent"]) if row["parent"] else None
                category = categories[handle]
                if parent and category.parent_id != parent.id and category.id != parent.id:
                    category.parent = parent
                    category.save(update_fields=["parent"])

        # collection / nav images
        for handle, row in self.plan.items():
            category = categories[handle]
            if category.image:
                continue
            url = self.collection_image_url(handle) or row["image"]
            if url:
                self.attach_category_image(category, url)
        return categories

    def attach_category_image(self, category, url):
        try:
            body, ctype = self.http.get(with_width(https(url), 800), paced=False)
        except (HTTPError, CommandError) as exc:
            self.log(f"  no image for {category.slug}: {exc}")
            return False
        if not ctype.startswith("image/") or not body:
            return False
        suffix = PurePosixPath(urlparse(url).path).suffix or ".webp"
        category.image.save(f"{category.slug}{suffix}", ContentFile(body), save=True)
        return True

    # ---- products -------------------------------------------------------------------------
    def fetch_products(self, nav, products):
        limit = self.opts["limit"]
        membership = {}
        for index, handle in enumerate(self.plan, start=1):
            if handle == "shop-by-style":
                continue
            fetched = 0
            page = 1
            while True:
                per_page = 250 if not limit else min(250, limit - fetched)
                if per_page <= 0:
                    break
                try:
                    batch = self.http.json(
                        f"{BASE}/collections/{handle}/products.json?limit={per_page}&page={page}"
                    ).get("products", [])
                except HTTPError:
                    batch = []
                if not batch:
                    break
                for product in batch:
                    products.setdefault(product["handle"], product)
                    membership.setdefault(product["handle"], []).append(handle)
                fetched += len(batch)
                if len(batch) < per_page:
                    break
                page += 1
            self.log(f"[{index}/{len(self.plan)}] {handle}: {fetched} products")
        self.log(f"Unique products fetched: {len(products)}")
        return membership

    @staticmethod
    def spec_pairs(body_html):
        pairs = {}
        for item in re.findall(r"<li[^>]*>(.*?)</li>", body_html or "", flags=re.S):
            text = clean_text(item)
            if ":" not in text:
                continue
            key, value = text.split(":", 1)
            key = key.strip().lower().rstrip(":")
            value = value.strip(" :")
            if key and value and key not in pairs:
                pairs[key] = value
        return pairs

    @staticmethod
    def pick(pairs, *keys):
        for key in keys:
            if pairs.get(key):
                return pairs[key]
        return ""

    def parse_color(self, product, pairs):
        raw = self.pick(pairs, "color", "colour")
        if raw:
            return raw.strip().title()[:100]
        tag_text = " ".join(product.get("tags", [])).lower()
        title_text = (product.get("vendor", "") + " " + product.get("title", "")).lower()
        for word in COLOR_WORDS:
            if re.search(rf"\b{re.escape(word)}\b", tag_text) or re.search(rf"\b{re.escape(word)}\b", title_text):
                return word.title()
        return "Multicolor"

    def color_object(self, name):
        color = Color.objects.filter(name__iexact=name).first()
        if color:
            return color
        lowered = name.lower()
        code = COLOR_HEX.get(lowered)
        if not code:
            for word in COLOR_WORDS:
                if word in lowered:
                    code = COLOR_HEX[word]
                    break
        return Color.objects.create(name=name, color_code=code or "#9A9A9A")

    def size_object(self, raw):
        label = (raw or "").strip()
        if label.lower() in FREE_SIZES:
            label, type_name, order = "Free Size", "Free Size", 0
        else:
            label = SIZE_ALIASES.get(label.upper(), label.upper() if not label.isdigit() else label)
            if label.isdigit():
                type_name, order = "Waist", int(label)
            else:
                type_name, order = "Clothing", SIZE_ORDER.get(label, 50)
        size_type = MasterLookup.objects.get_or_create(name=type_name, parent=self.size_group)[0]
        size = Size.objects.filter(name=label, size_type=size_type).first()
        if size is None:
            size = Size.objects.create(name=label, size_type=size_type, order=order)
        return size

    @staticmethod
    def money(value, default="0"):
        try:
            return Decimal(str(value))
        except (InvalidOperation, TypeError):
            return Decimal(default)

    def primary_category(self, product, handles):
        wanted = PRODUCT_TYPE_CATEGORY.get((product.get("product_type") or "").strip().lower())
        if wanted and wanted in self.categories:
            return self.categories[wanted]
        # fall back to the most specific (deepest) collection the product was found in
        def depth(handle):
            level, category = 0, self.categories[handle]
            while category.parent_id:
                level += 1
                category = category.parent
            return level
        return self.categories[max(handles, key=depth)]

    def save_products(self, products, membership):
        existing_seed_handles = set(SHOPIFY_HANDLES.values())
        new_count = updated = skipped = 0
        for handle, product in products.items():
            category_handles = [h for h in membership[handle] if h in self.categories]
            variants = product.get("variants") or []
            if handle in existing_seed_handles:
                # already represented by a seeded OV-SH-xxx product: only attach collections
                code = next(c for c, h in SHOPIFY_HANDLES.items() if h == handle)
                seeded = Product.objects.filter(product_code=code).first()
                if seeded:
                    seeded.categories.add(*[self.categories[h] for h in category_handles])
                    skipped += 1
                    continue
            if not product.get("images") or not any(v.get("available") for v in variants):
                skipped += 1
                continue
            try:
                with transaction.atomic():
                    created = self.save_product(handle, product, category_handles)
                new_count += int(created)
                updated += int(not created)
            except Exception as exc:  # keep going; one bad record must not stop the import
                skipped += 1
                self.log(self.style.WARNING(f"  skipped {handle}: {exc}"))
        self.log(self.style.SUCCESS(
            f"Products: {new_count} created, {updated} updated, {skipped} skipped/attached."
        ))

    def save_product(self, handle, product, category_handles):
        pairs = self.spec_pairs(product.get("body_html"))
        tags = product.get("tags", [])
        tag_lower = [t.lower() for t in tags]

        title = (product.get("title") or handle).strip()
        descriptive = (product.get("vendor") or "").strip()
        name = descriptive if len(descriptive.split()) >= 3 else title
        code = title.upper()[:50]
        existing = Product.objects.filter(slug=handle).first()
        if existing is not None:
            code = existing.product_code
        elif Product.objects.filter(product_code=code).exists():
            code = handle.upper()[:50]

        def tag_with(suffix):
            return next((t for t in tags if t.lower().endswith(suffix)), "")

        fit = self.pick(pairs, "fit", "fit & style", "fit and style") or tag_with(" fit")
        collar = self.pick(pairs, "collar", "neck") or tag_with(" collar")
        sleeves = self.pick(pairs, "sleeves", "sleeve") or next(
            (t for t in tags if t.lower() in ("full sleeve", "half sleeve", "sleeveless")), "")
        material = self.pick(pairs, "material", "fabric")
        occasion = self.pick(pairs, "occasion") or next(
            (t for t in tags if t.lower() in ("casual", "formal", "party", "festive")), "")
        lines = [f"{key.title()}: {value}" for key, value in pairs.items()]
        description = "\n".join(lines) or clean_text(product.get("body_html"))

        values = {
            "name": name[:250],
            "product_code": code,
            "category": self.primary_category(product, category_handles),
            "brand": self.brand,
            "description": description or name,
            "material": material[:150],
            "gender": self.gender,
            "fit": fit[:100],
            "pattern": self.pick(pairs, "pattern")[:100],
            "pocket": self.pick(pairs, "pockets", "pocket")[:150],
            "collar": collar[:100],
            "sleeves": sleeves[:100],
            "closure": self.pick(pairs, "closure", "waist style")[:100],
            "hem": self.pick(pairs, "hem", "hem & cuffs")[:100],
            "design": self.pick(pairs, "design", "style", "effect", "print")[:200],
            "wash_care": self.pick(pairs, "wash care", "care", "care instructions")[:250],
            "occasion": occasion[:150],
            "is_new_arrival": "newarrival" in category_handles or "new-arrivals-top-wear" in category_handles,
            "is_featured": "best-seller" in category_handles,
            "status": 2,
        }
        obj, created = Product.objects.update_or_create(slug=handle, defaults=values)
        obj.categories.add(*[self.categories[h] for h in category_handles])

        color = self.color_object(self.parse_color(product, pairs))
        for variant in product.get("variants", []):
            size = self.size_object(variant.get("option1") or variant.get("title"))
            price = self.money(variant.get("price"))
            mrp = max(self.money(variant.get("compare_at_price"), "0"), price)
            sku = (variant.get("sku") or f"{code}-{size.name}")[:100]
            clash = ProductVariant.objects.filter(sku=sku).exclude(product=obj, size=size).exists()
            if clash:
                sku = f"{handle}-{size.name}"[:100]
            ProductVariant.objects.update_or_create(
                product=obj, color=color, size=size,
                defaults={
                    "sku": sku, "price": price, "mrp": mrp,
                    "barcode": (variant.get("barcode") or "")[:100],
                    "stock": 10 if variant.get("available") else 0,
                    "status": 2,
                },
            )
        return created

    # ---- images -----------------------------------------------------------------------------
    def download_images(self, products):
        max_images = self.opts["max_images"]
        width = self.opts["image_width"]
        jobs = []
        for handle, source in products.items():
            obj = Product.objects.filter(slug=handle).first()
            if obj is None or obj.images.exists() or obj.product_code in SHOPIFY_HANDLES:
                continue
            gallery = sorted(source.get("images", []), key=lambda i: i.get("position", 0))[:max_images]
            for order, image in enumerate(gallery):
                jobs.append((obj, order, image["src"]))
        self.log(f"Downloading {len(jobs)} images ...")

        def fetch(job):
            obj, order, url = job
            try:
                body, ctype = self.http.get(with_width(url, width), paced=False)
            except Exception as exc:
                return job, None, str(exc)
            return job, (body if ctype.startswith("image/") else None), ctype

        done = failed = 0
        with ThreadPoolExecutor(max_workers=6) as pool:
            for job, body, note in pool.map(fetch, jobs):
                obj, order, url = job
                if not body:
                    failed += 1
                    self.log(self.style.WARNING(f"  image failed {obj.slug}#{order + 1}: {note}"))
                    continue
                suffix = PurePosixPath(urlparse(url).path).suffix or ".webp"
                ProductImage.objects.create(
                    product=obj,
                    image=ContentFile(body, name=f"{obj.slug}-{order + 1}{suffix}"),
                    alt_text=f"{obj.name} - view {order + 1}",
                    is_primary=order == 0,
                    order=order,
                    status=2,
                )
                done += 1
        self.log(self.style.SUCCESS(f"Images saved: {done} (failed: {failed})."))

    # ---- size charts ------------------------------------------------------------------------
    def assign_size_charts(self, products):
        charts = {c.slug: c for c in SizeChart.objects.filter(status=2)}
        if not charts:
            self.log("No SizeChart records yet - run import_size_charts first for shirt charts.")
            return
        assigned = 0
        for handle, source in products.items():
            obj = Product.objects.filter(slug=handle, size_chart__isnull=True).first()
            if obj is None or (source.get("product_type") or "").lower() != "shirts":
                continue
            text = " ".join(source.get("tags", []) + [source.get("vendor", ""), obj.fit, obj.sleeves]).lower()
            if "flannel" in text:
                slug = CHART_FLANNEL
            elif "half sleeve" in text:
                slug = CHART_HALF
            elif "oversize" in text or "relaxed" in text or "relax" in text:
                slug = CHART_RELAXED
            elif "slim" in text:
                slug = CHART_SLIM
            elif "regular" in text:
                slug = CHART_REGULAR
            else:
                continue  # category-level fallback chart covers it
            chart = charts.get(slug)
            if chart:
                obj.size_chart = chart
                obj.save(update_fields=["size_chart"])
                assigned += 1
        self.log(self.style.SUCCESS(f"Size charts mapped on {assigned} new shirts."))

    # ---- category images from products --------------------------------------------------------
    def fill_category_images(self, nav):
        filled = 0
        for handle, category in self.categories.items():
            if category.image:
                continue
            image = (
                ProductImage.objects
                .filter(product__categories=category, is_primary=True)
                .order_by("product__id").first()
                or ProductImage.objects.filter(product__category=category).order_by("id").first()
            )
            if image:
                category.image.name = image.image.name
                category.save(update_fields=["image"])
                filled += 1
        # parents without products borrow from their first child that has an image
        for category in self.categories.values():
            if category.image:
                continue
            child = Category.objects.filter(parent=category).exclude(image="").exclude(image__isnull=True).first()
            if child:
                category.image.name = child.image.name
                category.save(update_fields=["image"])
                filled += 1
        self.log(f"Category images borrowed from products: {filled}")

    # ---- menus -----------------------------------------------------------------------------
    def build_menus(self, nav):
        plan = self.plan
        seen_slugs = set()
        menus = {}
        counters = {}

        def slug_for(handle, parent_handle):
            base = f"tbh-{handle}" if parent_handle is None else f"tbh-{parent_handle}-{handle}"
            slug = base[:60]
            return slug

        with transaction.atomic():
            if True:
                old = Menus.objects.filter(display_on_menu=1, status=2).exclude(slug__startswith="tbh-")
                count = old.update(status=1)
                self.log(f"Deactivated {count} old header menu entries (status=1, not deleted).")

            for handle, row in plan.items():
                parent_handle = row["parent"]
                parent = menus.get(parent_handle) if parent_handle else None
                counters[parent_handle] = counters.get(parent_handle, 0) + 1
                slug = slug_for(handle, parent_handle)
                is_group = handle == "shop-by-style"
                menu, _ = Menus.objects.update_or_create(
                    slug=slug,
                    defaults={
                        "name": row["title"][:100],
                        "parent": parent,
                        "app_link": "" if is_group else f"/collections/{handle}",
                        "menu_order": counters[parent_handle],
                        "display_on_menu": 1,
                        "status": 2,
                    },
                )
                menus[handle] = menu
                seen_slugs.add(slug)

            # "All <Parent>" leaf for parents whose popular-search group starts with the parent itself
            for group in nav["groups"]:
                anchor = GROUP_PARENT.get(group["heading"])
                if not anchor or not group["links"] or group["links"][0]["handle"] != anchor:
                    continue
                parent_menu = menus.get(anchor)
                if parent_menu is None or anchor not in self.categories:
                    continue
                slug = f"tbh-{anchor}-all"[:60]
                Menus.objects.update_or_create(
                    slug=slug,
                    defaults={
                        "name": f"All {parent_menu.name}"[:100],
                        "parent": parent_menu,
                        "app_link": f"/collections/{anchor}",
                        "menu_order": 0,
                        "display_on_menu": 1,
                        "status": 2,
                    },
                )
        self.log(self.style.SUCCESS(f"Menus upserted: {len(menus)}"))

    def report(self):
        self.log(self.style.SUCCESS(
            "Totals - categories: {c}, products: {p}, images: {i}, variants: {v}, menus: {m}".format(
                c=Category.objects.count(), p=Product.objects.count(),
                i=ProductImage.objects.count(), v=ProductVariant.objects.count(),
                m=Menus.objects.filter(status=2).count(),
            )
        ))
