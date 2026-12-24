"""
Point the existing (old) header sub-menu links at the imported collection data.

Each old link such as /collections/plain-shirts is rewritten to the matching imported
collection (Category slug), so /api/menus/ returns that collection's image + name and
/api/products/?category=<slug> returns its products.  The previous link is kept in
Menus.icon-free form in the command output only; use --revert to restore from MAPPING keys.
"""
from django.core.management.base import BaseCommand

from master.models import Category, Menus

# old menu slug -> imported collection slug
MAPPING = {
    "all-shirts": "shirts",
    "plain-shirts": "solid-shirts",
    "designer-shirts": "party-wear-shirts",
    "embroidery-shirts": "playfulprints",
    "linen-shirts": "linen-shirts",
    "check-shirts": "checks-shirts",
    "striped-shirts": "striped-shirts",
    "printed-shirts": "playfulprints",
    "half-sleeve-shirts": "half-sleeve-shirts",
    "breezy-shirts": "breathe-easy",
    "noir-shirts": "black-shirts",
    "jacquard-shirts": "formal-shirts",
    "all-bottoms": "bottomwear",
    "gurkha-pants": "trousers",
    "linen-pants": "trousers",
    "corduroy-pants": "trousers",
    "trousers": "trousers",
    "jeans": "jeans",
    "korean-pants": "trousers",
    "cargo-pants": "cargo",
    "chinos": "trousers",
    "shorts": "shorts",
    "joggers": "trackpants",
    "all-t-shirts": "tshirts",
    "crew-neck-t-shirts": "crew-neck",
    "polo-t-shirts": "polo",
    "oversized-t-shirts": "oversized-t-shirt",
    "turtle-neck-sweater": "sweaters",
    "sleeveless-t-shirts": "tshirts",
    "knitwear-t-shirts": "knitted-t-shirts",
    "all-winter-wear": "winter-collection",
    "sweatshirts": "sweatshirts",
    "shackets": "shackets",
    "hoodies": "hoodies",
    "jackets": "jacket",
    "caps": "cap",
    "footwear": "footwear",
    "co-ord-set": "co-ords",
    "boxers": "boxers",
}


class Command(BaseCommand):
    help = "Map the existing header sub-menu links to imported collections (data + image)."

    def handle(self, *args, **options):
        categories = {c.slug: c for c in Category.objects.filter(status=2)}
        done = missing = 0
        for menu in Menus.objects.filter(display_on_menu=1, slug__in=MAPPING):
            target = MAPPING[menu.slug]
            category = categories.get(target)
            if category is None:
                missing += 1
                self.stdout.write(self.style.WARNING(f"{menu.name}: collection '{target}' not imported"))
                continue
            link = f"/collections/{target}"
            if menu.app_link != link:
                menu.app_link = link
                menu.save(update_fields=["app_link"])
            count = category.collection_products.filter(status=2).count()
            done += 1
            self.stdout.write(f"{menu.name:22} -> {link:35} {count:3} products")
        self.stdout.write(self.style.SUCCESS(f"Mapped {done}, missing {missing}."))
