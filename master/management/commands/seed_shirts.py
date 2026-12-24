import json
from pathlib import PurePosixPath
from urllib.parse import urlencode, urlparse
from urllib.request import Request, urlopen

from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand
from django.db import transaction

from master.models import (
    Brand,
    Category,
    Color,
    MasterLookup,
    Product,
    ProductImage,
    ProductVariant,
    Size,
)

SHOPIFY_COLLECTION_API = "https://thebearhouse.com/collections/shirts/products.json"
SHOPIFY_HANDLES = {
    "OV-SH-001": "trap-cr",
    "OV-SH-002": "frytem-ny",
    "OV-SH-003": "horpa",
    "OV-SH-004": "astron-gy",
    "OV-SH-005": "barid-ol",
    "OV-SH-006": "cord-rt",
    "OV-SH-007": "perun-wh",
    "OV-SH-008": "gelatop-bg",
    "OV-SH-009": "astrale-ny",
    "OV-SH-010": "astron-dkgr",
    "OV-SH-011": "barid-dspk",
    "OV-SH-012": "iddo-gy",
    "OV-SH-013": "astron-ltbl",
    "OV-SH-014": "tbh-auron-bk",
    "OV-SH-015": "samno-ow",
}


SHIRTS = [
    {
        "name": "Ivory Oxford Everyday Shirt",
        "slug": "ivory-oxford-everyday-shirt",
        "code": "OV-SH-001",
        "description": "A crisp cotton Oxford shirt with a soft hand feel for everyday wear.",
        "material": "100% Cotton",
        "fit": "Regular",
        "pattern": "Solid",
        "collar": "Button-down",
        "color": ("Ivory", "#F5F0E6"),
        "price": "1299.00",
        "mrp": "1799.00",
    },
    {
        "name": "Midnight Micro-Check Shirt",
        "slug": "midnight-micro-check-shirt",
        "code": "OV-SH-002",
        "description": "A lightweight woven shirt with a fine check pattern and a clean, versatile shape.",
        "material": "Cotton Blend",
        "fit": "Regular",
        "pattern": "Micro check",
        "collar": "Spread",
        "color": ("Navy", "#17233B"),
        "price": "1499.00",
        "mrp": "1999.00",
    },
    {
        "name": "Soft Blue Linen-Blend Shirt",
        "slug": "soft-blue-linen-blend-shirt",
        "code": "OV-SH-003",
        "description": "A breathable linen-blend shirt in a relaxed blue tone for warm days.",
        "material": "55% Linen, 45% Cotton",
        "fit": "Relaxed",
        "pattern": "Solid",
        "collar": "Spread",
        "color": ("Sky Blue", "#91B9D2"),
        "price": "1699.00",
        "mrp": "2299.00",
    },
    {
        "name": "Graphite Brushed Twill Shirt",
        "slug": "graphite-brushed-twill-shirt",
        "code": "OV-SH-004",
        "description": "A softly brushed twill shirt with a sturdy feel and understated finish.",
        "material": "Cotton Twill",
        "fit": "Regular",
        "pattern": "Solid",
        "collar": "Spread",
        "color": ("Graphite", "#45484D"),
        "price": "1599.00",
        "mrp": "2199.00",
    },
    {
        "name": "Olive Utility Pocket Shirt",
        "slug": "olive-utility-pocket-shirt",
        "code": "OV-SH-005",
        "description": "A practical cotton shirt with a chest pocket and an easy casual fit.",
        "material": "100% Cotton",
        "fit": "Relaxed",
        "pattern": "Solid",
        "collar": "Point",
        "color": ("Olive", "#687052"),
        "price": "1499.00",
        "mrp": "1999.00",
    },
    {
        "name": "Rust Weekend Overshirt",
        "slug": "rust-weekend-overshirt",
        "code": "OV-SH-006",
        "description": "A midweight overshirt in a warm rust shade, designed for simple layering.",
        "material": "Cotton Blend",
        "fit": "Relaxed",
        "pattern": "Solid",
        "collar": "Spread",
        "color": ("Rust", "#A4513D"),
        "price": "1899.00",
        "mrp": "2499.00",
    },
    {
        "name": "White Textured Poplin Shirt",
        "slug": "white-textured-poplin-shirt",
        "code": "OV-SH-007",
        "description": "A neat poplin shirt with a subtle woven texture for work or weekend plans.",
        "material": "Cotton Poplin",
        "fit": "Slim",
        "pattern": "Textured",
        "collar": "Spread",
        "color": ("White", "#FFFFFF"),
        "price": "1399.00",
        "mrp": "1899.00",
    },
    {
        "name": "Sandstone Camp-Collar Shirt",
        "slug": "sandstone-camp-collar-shirt",
        "code": "OV-SH-008",
        "description": "A light, easy-wearing shirt with a relaxed camp collar and clean solid color.",
        "material": "Viscose Blend",
        "fit": "Relaxed",
        "pattern": "Solid",
        "collar": "Camp",
        "color": ("Sand", "#C9B89A"),
        "price": "1499.00",
        "mrp": "1999.00",
    },
    {
        "name": "Navy Fine-Stripe Shirt",
        "slug": "navy-fine-stripe-shirt",
        "code": "OV-SH-009",
        "description": "A fine-stripe shirt that pairs easily with denim, chinos, or tailored trousers.",
        "material": "100% Cotton",
        "fit": "Regular",
        "pattern": "Fine stripe",
        "collar": "Point",
        "color": ("Deep Navy", "#202B46"),
        "price": "1599.00",
        "mrp": "2199.00",
    },
    {
        "name": "Forest Green Chambray Shirt",
        "slug": "forest-green-chambray-shirt",
        "code": "OV-SH-010",
        "description": "A soft chambray shirt with a subtle surface variation and a casual profile.",
        "material": "Cotton Chambray",
        "fit": "Regular",
        "pattern": "Solid",
        "collar": "Button-down",
        "color": ("Forest Green", "#355447"),
        "price": "1699.00",
        "mrp": "2299.00",
    },
    {
        "name": "Dusty Rose Casual Shirt",
        "slug": "dusty-rose-casual-shirt",
        "code": "OV-SH-011",
        "description": "A soft-toned cotton shirt with a smooth finish and an easy all-day fit.",
        "material": "Cotton Blend",
        "fit": "Regular",
        "pattern": "Solid",
        "collar": "Spread",
        "color": ("Dusty Rose", "#C88F8D"),
        "price": "1399.00",
        "mrp": "1899.00",
    },
    {
        "name": "Charcoal Windowpane Check Shirt",
        "slug": "charcoal-windowpane-check-shirt",
        "code": "OV-SH-012",
        "description": "A charcoal shirt with a restrained windowpane pattern and versatile styling.",
        "material": "Cotton Blend",
        "fit": "Slim",
        "pattern": "Windowpane check",
        "collar": "Spread",
        "color": ("Charcoal", "#414149"),
        "price": "1599.00",
        "mrp": "2199.00",
    },
    {
        "name": "Sky Blue Easy-Iron Shirt",
        "slug": "sky-blue-easy-iron-shirt",
        "code": "OV-SH-013",
        "description": "A smooth-finish shirt designed for a tidy look with straightforward care.",
        "material": "Easy-care Cotton Blend",
        "fit": "Regular",
        "pattern": "Solid",
        "collar": "Spread",
        "color": ("Pale Blue", "#B6D1E2"),
        "price": "1499.00",
        "mrp": "1999.00",
    },
    {
        "name": "Black Minimal Band-Collar Shirt",
        "slug": "black-minimal-band-collar-shirt",
        "code": "OV-SH-014",
        "description": "A minimal black shirt with a band collar and a clean button-front design.",
        "material": "100% Cotton",
        "fit": "Slim",
        "pattern": "Solid",
        "collar": "Band",
        "color": ("Black", "#171717"),
        "price": "1699.00",
        "mrp": "2299.00",
    },
    {
        "name": "Ecru Relaxed-Fit Shirt",
        "slug": "ecru-relaxed-fit-shirt",
        "code": "OV-SH-015",
        "description": "A relaxed cotton shirt in a warm neutral shade for versatile casual outfits.",
        "material": "100% Cotton",
        "fit": "Relaxed",
        "pattern": "Solid",
        "collar": "Spread",
        "color": ("Ecru", "#E6DDC8"),
        "price": "1499.00",
        "mrp": "1999.00",
    },
]


class Command(BaseCommand):
    help = "Create 15 Pacific shirt products and their size variants."

    def fetch_collection_products(self, handles):
        products_by_handle = {}
        page = 1

        while handles - products_by_handle.keys():
            query = urlencode({"limit": 250, "page": page})
            request = Request(
                f"{SHOPIFY_COLLECTION_API}?{query}",
                headers={"User-Agent": "Pacific catalog image importer"},
            )
            with urlopen(request, timeout=30) as response:
                page_products = json.loads(response.read()).get("products", [])

            if not page_products:
                break

            products_by_handle.update(
                (product["handle"], product)
                for product in page_products
                if product.get("handle") in handles
            )
            page += 1

        missing_handles = handles - products_by_handle.keys()
        if missing_handles:
            raise RuntimeError(
                "Shopify collection did not return products for handles: "
                + ", ".join(sorted(missing_handles))
            )

        return products_by_handle

    def add_missing_images(self, products):
        missing_products = [
            product
            for product in products
            if not product.images.exists()
        ]
        if not missing_products:
            return 0

        handles = {
            SHOPIFY_HANDLES[product.product_code]
            for product in missing_products
        }
        source_products = self.fetch_collection_products(handles)
        uploaded_count = 0

        for product in missing_products:
            source = source_products[SHOPIFY_HANDLES[product.product_code]]
            images = sorted(
                source.get("images", []),
                key=lambda image: image.get("position", 0),
            )
            if not images:
                raise RuntimeError(
                    f"No Shopify images found for {product.product_code}."
                )

            for order, source_image in enumerate(images):
                image_url = source_image.get("src")
                if not image_url:
                    continue

                request = Request(
                    image_url,
                    headers={"User-Agent": "Pacific catalog image importer"},
                )
                with urlopen(request, timeout=60) as response:
                    if not response.headers.get_content_type().startswith("image/"):
                        raise RuntimeError(
                            f"Shopify returned a non-image response for {image_url}."
                        )
                    image_content = response.read()

                if not image_content:
                    raise RuntimeError(f"Shopify returned an empty image: {image_url}.")

                source_filename = PurePosixPath(urlparse(image_url).path).name
                filename = f"{product.product_code.lower()}-{order + 1}-{source_filename}"
                ProductImage.objects.create(
                    product=product,
                    image=ContentFile(image_content, name=filename),
                    alt_text=f"{product.name} product image {order + 1}",
                    is_primary=order == 0,
                    order=order,
                )
                uploaded_count += 1

        return uploaded_count

    @transaction.atomic
    def handle(self, *args, **options):
        category, _ = Category.objects.get_or_create(
            slug="shirts",
            defaults={"name": "Shirts", "description": "Men's shirts"},
        )
        brand, _ = Brand.objects.get_or_create(
            slug="pacific",
            defaults={"name": "Pacific"},
        )
        gender_group, _ = MasterLookup.objects.get_or_create(name="Gender", parent=None)
        gender, _ = MasterLookup.objects.get_or_create(
            name="Men",
            parent=gender_group,
        )
        size_group, _ = MasterLookup.objects.get_or_create(name="Size Type", parent=None)
        clothing_size_type, _ = MasterLookup.objects.get_or_create(
            name="Clothing",
            parent=size_group,
        )

        sizes = [
            Size.objects.get_or_create(
                name=name,
                size_type=clothing_size_type,
                defaults={"order": order},
            )[0]
            for order, name in enumerate(("XS", "S", "M", "L", "XL", "2XL", "3XL"), start=1)
        ]

        created_products = 0
        products = []
        for shirt in SHIRTS:
            color_name, color_code = shirt["color"]
            color, _ = Color.objects.get_or_create(
                name=color_name,
                defaults={"color_code": color_code},
            )
            product, created = Product.objects.update_or_create(
                slug=shirt["slug"],
                defaults={
                    "name": shirt["name"],
                    "product_code": shirt["code"],
                    "category": category,
                    "brand": brand,
                    "description": shirt["description"],
                    "material": shirt["material"],
                    "gender": gender,
                    "fit": shirt["fit"],
                    "pattern": shirt["pattern"],
                    "collar": shirt["collar"],
                    "sleeves": "Long sleeve",
                    "closure": "Button",
                    "hem": "Curved",
                    "occasion": "Casual",
                    "wash_care": "Machine wash cold with similar colors.",
                    "is_new_arrival": True,
                },
            )
            created_products += int(created)
            products.append(product)

            for size in sizes:
                ProductVariant.objects.update_or_create(
                    sku=f"{shirt['code']}-{size.name}",
                    defaults={
                        "product": product,
                        "color": color,
                        "size": size,
                        "price": shirt["price"],
                        "mrp": shirt["mrp"],
                        "stock": 12,
                    },
                )

        uploaded_images = self.add_missing_images(products)
        self.stdout.write(
            self.style.SUCCESS(
                f"Seeded {len(SHIRTS)} shirts ({created_products} newly created) "
                f"with {len(SHIRTS) * len(sizes)} size variants and "
                f"{uploaded_images} newly uploaded images."
            )
        )
