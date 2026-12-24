import os
from urllib.request import Request, urlopen

from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import transaction

from master.models import Category, Product, Size, SizeChart, SizeChartRow

DIAGRAMS = {
    "standard": (
        "https://cdn.kiwisizing.com/thebearhouseindia-1729249996109.png",
        "thebearhouse-shirts-size-chart.png",
    ),
    "flannel": (
        "https://cdn.kiwisizing.com/thebearhouseindia-1729245419535.png",
        "thebearhouse-flannel-size-chart.png",
    ),
    "half_cuban": (
        "https://cdn.kiwisizing.com/thebearhouseindia-1730116341590.png",
        "thebearhouse-half-sleeve-size-chart.png",
    ),
    "relaxed": (
        "https://cdn.kiwisizing.com/thebearhouseindia-1729251701221.png",
        "thebearhouse-relaxed-shirt-size-chart.png",
    ),
}

STD_HOW_TO = (
    "Sleeve Length: Measure from the shoulder seam at the armhole to the edge of the cuff.\n"
    "Across Shoulder: Measure the distance from one shoulder seam to the other in a straight line.\n"
    "Chest: Measure straight across the chest from one underarm point to the other, then double the measurement.\n"
    "Front Length: Measure from the highest point of the shoulder at the neckline down to the bottom edge of the garment."
)

BAKU_HOW_TO = (
    "Across Shoulder: Measure this length from one shoulder to another.\n"
    "Chest: Measure from the center back of collar to the end of shoulder.\n"
    "Sleeve Length: Measure from the shoulder to the wrist.\n"
    "Front Length: Measure from the highest point of the shoulder to the desired hemline."
)

SIZE_MAP = {"S": "S", "M": "M", "L": "L", "XL": "XL", "XXL": "2XL", "3XL": "3XL"}

CHARTS = [
    {
        "slug": "shirts-size-chart",
        "name": "Slim Fit Shirts Size Chart",
        "diagram": "standard",
        "columns": ["Across Shoulder", "Chest", "Front Length", "Sleeve Length"],
        "how_to": STD_HOW_TO,
        "codes": ["RADEC-PC", "OV-SH-003", "OV-SH-012", "OV-SH-014"],
        "rows": [
            ("S", {"Across Shoulder": 42.7, "Chest": 102, "Front Length": 74.4, "Sleeve Length": 62.7},
                  {"Across Shoulder": 16.8, "Chest": 40.2, "Front Length": 29.3, "Sleeve Length": 24.7}),
            ("M", {"Across Shoulder": 44.5, "Chest": 108, "Front Length": 75.7, "Sleeve Length": 64},
                  {"Across Shoulder": 17.5, "Chest": 42.5, "Front Length": 29.8, "Sleeve Length": 25.2}),
            ("L", {"Across Shoulder": 45.7, "Chest": 112, "Front Length": 77, "Sleeve Length": 64.8},
                  {"Across Shoulder": 18, "Chest": 44, "Front Length": 30.3, "Sleeve Length": 25.5}),
            ("XL", {"Across Shoulder": 47, "Chest": 118, "Front Length": 78.2, "Sleeve Length": 66},
                   {"Across Shoulder": 18.5, "Chest": 46.5, "Front Length": 30.8, "Sleeve Length": 26}),
            ("XXL", {"Across Shoulder": 49, "Chest": 124, "Front Length": 78.7, "Sleeve Length": 66.8},
                    {"Across Shoulder": 19.3, "Chest": 48.8, "Front Length": 31, "Sleeve Length": 26.3}),
            ("3XL", {"Across Shoulder": 50.8, "Chest": 130, "Front Length": 79.5, "Sleeve Length": 66.8},
                    {"Across Shoulder": 20, "Chest": 51, "Front Length": 31.3, "Sleeve Length": 26.3}),
        ],
    },
    {
        "slug": "tailored-fit-formal-shirts-size-chart",
        "name": "Tailored Fit Formal Shirts Size Chart",
        "diagram": "standard",
        "columns": ["Across Shoulder", "Chest", "Front Length", "Sleeve Length"],
        "how_to": STD_HOW_TO,
        "codes": ["OV-SH-001"],
        "rows": [
            ("S", {"Across Shoulder": 42.5, "Chest": 102.2, "Front Length": 74.3, "Sleeve Length": 62.7},
                  {"Across Shoulder": 16.8, "Chest": 40.3, "Front Length": 29.3, "Sleeve Length": 24.7}),
            ("M", {"Across Shoulder": 44.5, "Chest": 108, "Front Length": 75.6, "Sleeve Length": 64},
                  {"Across Shoulder": 17.5, "Chest": 42.5, "Front Length": 29.8, "Sleeve Length": 25.2}),
            ("L", {"Across Shoulder": 45.7, "Chest": 112, "Front Length": 76.8, "Sleeve Length": 64.8},
                  {"Across Shoulder": 18, "Chest": 44, "Front Length": 30.3, "Sleeve Length": 25.5}),
            ("XL", {"Across Shoulder": 47, "Chest": 118, "Front Length": 78.1, "Sleeve Length": 66},
                   {"Across Shoulder": 18.5, "Chest": 46.5, "Front Length": 30.8, "Sleeve Length": 26}),
            ("XXL", {"Across Shoulder": 48.9, "Chest": 123.8, "Front Length": 78.7, "Sleeve Length": 66.8},
                    {"Across Shoulder": 19.3, "Chest": 48.8, "Front Length": 31, "Sleeve Length": 26.3}),
            ("3XL", {"Across Shoulder": 50.8, "Chest": 130, "Front Length": 79.4, "Sleeve Length": 66.8},
                    {"Across Shoulder": 20, "Chest": 51, "Front Length": 31.3, "Sleeve Length": 26.3}),
        ],
    },
    {
        "slug": "flannel-regular-fit-shirts-size-chart",
        "name": "Flannel Regular Fit Shirts Size Chart",
        "diagram": "flannel",
        "columns": ["Across Shoulder", "Chest", "Front Length"],
        "how_to": STD_HOW_TO,
        "codes": ["OV-SH-002"],
        "rows": [
            ("S", {"Across Shoulder": 45.1, "Chest": 102, "Front Length": 71.1},
                  {"Across Shoulder": 17.8, "Chest": 40, "Front Length": 28}),
            ("M", {"Across Shoulder": 47, "Chest": 108, "Front Length": 73},
                  {"Across Shoulder": 18.5, "Chest": 42.5, "Front Length": 28.8}),
            ("L", {"Across Shoulder": 48.9, "Chest": 114, "Front Length": 74.9},
                  {"Across Shoulder": 19.3, "Chest": 45, "Front Length": 29.5}),
            ("XL", {"Across Shoulder": 50.8, "Chest": 121, "Front Length": 76.8},
                   {"Across Shoulder": 20, "Chest": 47.5, "Front Length": 30.3}),
            ("XXL", {"Across Shoulder": 52.7, "Chest": 126, "Front Length": 78.7},
                    {"Across Shoulder": 20.8, "Chest": 49.5, "Front Length": 31}),
            ("3XL", {"Across Shoulder": 54.6, "Chest": 132, "Front Length": 78.7},
                    {"Across Shoulder": 21.5, "Chest": 52, "Front Length": 31}),
        ],
    },
    {
        "slug": "regular-fit-shirts-size-chart",
        "name": "Regular Fit Shirts Size Chart",
        "diagram": "standard",
        "columns": ["Standard Size", "Across Shoulder", "Chest", "Front Length", "Sleeve Length"],
        "how_to": STD_HOW_TO,
        "codes": ["OV-SH-004", "OV-SH-005", "OV-SH-008", "OV-SH-009", "OV-SH-010", "OV-SH-011", "OV-SH-013"],
        "rows": [
            ("S", {"Standard Size": 96.5, "Across Shoulder": 43.5, "Chest": 105, "Front Length": 73, "Sleeve Length": 64},
                  {"Standard Size": 38, "Across Shoulder": 17.1, "Chest": 41.3, "Front Length": 28.7, "Sleeve Length": 25.2}),
            ("M", {"Standard Size": 102, "Across Shoulder": 45, "Chest": 111, "Front Length": 74, "Sleeve Length": 64.8},
                  {"Standard Size": 40, "Across Shoulder": 17.7, "Chest": 43.7, "Front Length": 29.1, "Sleeve Length": 25.5}),
            ("L", {"Standard Size": 107, "Across Shoulder": 46.5, "Chest": 117, "Front Length": 75, "Sleeve Length": 65.8},
                  {"Standard Size": 42, "Across Shoulder": 18.3, "Chest": 46.1, "Front Length": 29.5, "Sleeve Length": 25.9}),
            ("XL", {"Standard Size": 112, "Across Shoulder": 48, "Chest": 123, "Front Length": 76, "Sleeve Length": 66.8},
                   {"Standard Size": 44, "Across Shoulder": 18.9, "Chest": 48.4, "Front Length": 29.9, "Sleeve Length": 26.3}),
            ("XXL", {"Standard Size": 117, "Across Shoulder": 49.8, "Chest": 130, "Front Length": 77, "Sleeve Length": 67.8},
                    {"Standard Size": 46, "Across Shoulder": 19.6, "Chest": 51.2, "Front Length": 30.3, "Sleeve Length": 26.7}),
            ("3XL", {"Standard Size": 122, "Across Shoulder": 52, "Chest": 137, "Front Length": 78, "Sleeve Length": 68.8},
                    {"Standard Size": 48, "Across Shoulder": 20.5, "Chest": 53.9, "Front Length": 30.7, "Sleeve Length": 27.1}),
        ],
    },
    {
        "slug": "relax-fit-half-sleeve-shirts-size-chart",
        "name": "Relax Fit Half-Sleeve Shirts Size Chart",
        "diagram": "standard",
        "columns": ["Standard Size", "Across Shoulder", "Chest", "Front Length", "Sleeve Length"],
        "how_to": STD_HOW_TO,
        "codes": ["OV-SH-006"],
        "rows": [
            ("S", {"Standard Size": 96.5, "Across Shoulder": 48.3, "Chest": 108, "Front Length": 72.4, "Sleeve Length": 26.7},
                  {"Standard Size": 38, "Across Shoulder": 19, "Chest": 42.5, "Front Length": 28.5, "Sleeve Length": 10.5}),
            ("M", {"Standard Size": 102, "Across Shoulder": 50.2, "Chest": 114, "Front Length": 73.7, "Sleeve Length": 27.3},
                  {"Standard Size": 40, "Across Shoulder": 19.8, "Chest": 45, "Front Length": 29, "Sleeve Length": 10.8}),
            ("L", {"Standard Size": 107, "Across Shoulder": 51.4, "Chest": 118, "Front Length": 74.9, "Sleeve Length": 27.9},
                  {"Standard Size": 42, "Across Shoulder": 20.3, "Chest": 46.5, "Front Length": 29.5, "Sleeve Length": 11}),
            ("XL", {"Standard Size": 112, "Across Shoulder": 53.3, "Chest": 124, "Front Length": 75.6, "Sleeve Length": 28.6},
                   {"Standard Size": 44, "Across Shoulder": 21, "Chest": 49, "Front Length": 29.8, "Sleeve Length": 11.3}),
            ("XXL", {"Standard Size": 117, "Across Shoulder": 55.2, "Chest": 130, "Front Length": 76.2, "Sleeve Length": 29.2},
                    {"Standard Size": 46, "Across Shoulder": 21.8, "Chest": 51, "Front Length": 30, "Sleeve Length": 11.5}),
            ("3XL", {"Standard Size": 122, "Across Shoulder": 54.6, "Chest": 136, "Front Length": 77.5, "Sleeve Length": 29.8},
                    {"Standard Size": 48, "Across Shoulder": 21.5, "Chest": 53.5, "Front Length": 30.5, "Sleeve Length": 11.8}),
        ],
    },
    {
        "slug": "relax-fit-baku-half-sleeve-size-chart",
        "name": "Relax Fit Striped Half-Sleeve Shirts Size Chart",
        "diagram": "half_cuban",
        "columns": ["Across Shoulder", "Chest", "Front Length", "Sleeve Length"],
        "how_to": BAKU_HOW_TO,
        "codes": ["OV-SH-007"],
        "rows": [
            ("S", {"Across Shoulder": 48.3, "Chest": 108, "Front Length": 73, "Sleeve Length": 26.7},
                  {"Across Shoulder": 19, "Chest": 42.5, "Front Length": 28.8, "Sleeve Length": 10.5}),
            ("M", {"Across Shoulder": 50.2, "Chest": 114, "Front Length": 74.3, "Sleeve Length": 27.3},
                  {"Across Shoulder": 19.8, "Chest": 45, "Front Length": 29.3, "Sleeve Length": 10.8}),
            ("L", {"Across Shoulder": 51.4, "Chest": 118, "Front Length": 75.6, "Sleeve Length": 27.9},
                  {"Across Shoulder": 20.3, "Chest": 46.5, "Front Length": 29.8, "Sleeve Length": 11}),
            ("XL", {"Across Shoulder": 53.3, "Chest": 124, "Front Length": 76.8, "Sleeve Length": 28.6},
                   {"Across Shoulder": 21, "Chest": 49, "Front Length": 30.3, "Sleeve Length": 11.3}),
            ("XXL", {"Across Shoulder": 54.6, "Chest": 130, "Front Length": 78.1, "Sleeve Length": 29.2},
                    {"Across Shoulder": 21.5, "Chest": 51, "Front Length": 30.8, "Sleeve Length": 11.5}),
            ("3XL", {"Across Shoulder": 55.2, "Chest": 136, "Front Length": 79.4, "Sleeve Length": 29.8},
                    {"Across Shoulder": 21.8, "Chest": 53.5, "Front Length": 31.3, "Sleeve Length": 11.8}),
        ],
    },
    {
        "slug": "relaxed-fit-full-sleeve-shirts-size-chart",
        "name": "Relaxed Fit Full-Sleeve Shirts Size Chart",
        "diagram": "relaxed",
        "columns": ["Across Shoulder", "Chest", "Front Length", "Sleeve Length"],
        "how_to": STD_HOW_TO,
        "codes": ["OV-SH-015"],
        "rows": [
            ("S", {"Across Shoulder": 54.6, "Chest": 107, "Front Length": 72.4, "Sleeve Length": 58.4},
                  {"Across Shoulder": 21.5, "Chest": 42, "Front Length": 28.5, "Sleeve Length": 23}),
            ("M", {"Across Shoulder": 55.9, "Chest": 112, "Front Length": 73.7, "Sleeve Length": 59.2},
                  {"Across Shoulder": 22, "Chest": 44, "Front Length": 29, "Sleeve Length": 23.3}),
            ("L", {"Across Shoulder": 57.4, "Chest": 117, "Front Length": 74.9, "Sleeve Length": 60.2},
                  {"Across Shoulder": 22.6, "Chest": 46, "Front Length": 29.5, "Sleeve Length": 23.7}),
            ("XL", {"Across Shoulder": 58.9, "Chest": 122, "Front Length": 75.6, "Sleeve Length": 61.5},
                   {"Across Shoulder": 23.2, "Chest": 48, "Front Length": 29.8, "Sleeve Length": 24.2}),
            ("XXL", {"Across Shoulder": 61, "Chest": 128, "Front Length": 76.2, "Sleeve Length": 62.2},
                    {"Across Shoulder": 24, "Chest": 50.4, "Front Length": 30, "Sleeve Length": 24.5}),
            ("3XL", {"Across Shoulder": 63, "Chest": 134, "Front Length": 77.5, "Sleeve Length": 62.2},
                    {"Across Shoulder": 24.8, "Chest": 52.8, "Front Length": 30.5, "Sleeve Length": 24.5}),
        ],
    },
]


class Command(BaseCommand):
    help = "Import Bear House shirt size charts, download diagram PNGs, and map every product via SizeChart.product."

    def ensure_diagram(self, url, filename):
        rel_path = f"size_charts/{filename}"
        abs_path = os.path.join(settings.MEDIA_ROOT, "size_charts", filename)
        if not os.path.exists(abs_path):
            os.makedirs(os.path.dirname(abs_path), exist_ok=True)
            req = Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urlopen(req, timeout=25) as resp:
                with open(abs_path, "wb") as handle:
                    handle.write(resp.read())
        return rel_path

    def sync_rows(self, chart, rows, sizes):
        SizeChartRow.objects.filter(size_chart=chart).delete()
        for order, (raw_size, cm_vals, in_vals) in enumerate(rows, start=1):
            label = SIZE_MAP[raw_size]
            SizeChartRow.objects.create(
                size_chart=chart,
                size=sizes.get(label),
                size_label=label,
                order=order,
                measurements_cm=cm_vals,
                measurements_in=in_vals,
                status=2,
            )

    @transaction.atomic
    def handle(self, *args, **options):
        shirts_cat, _ = Category.objects.get_or_create(
            slug="shirts",
            defaults={"name": "Shirts", "status": 2},
        )
        sizes = {s.name: s for s in Size.objects.all()}
        diagram_paths = {
            key: self.ensure_diagram(url, filename)
            for key, (url, filename) in DIAGRAMS.items()
        }

        total_charts = 0
        for cfg in CHARTS:
            # First product keeps the canonical fit slug; remaining products in the same fit
            # get their own dedicated SizeChart row so SizeChart.product (OneToOneField) is populated for every product.
            for idx, code in enumerate(cfg["codes"]):
                product = Product.objects.get(product_code=code)
                chart_slug = cfg["slug"] if idx == 0 else f"size-chart-{code.lower()}"
                chart_name = f"{cfg['name']} — {code}" if len(cfg["codes"]) > 1 else cfg["name"]

                # Release any stale OneToOne link before assigning
                SizeChart.objects.filter(product=product).exclude(slug=chart_slug).update(product=None)

                chart, _ = SizeChart.objects.update_or_create(
                    slug=chart_slug,
                    defaults={
                        "name": chart_name,
                        "category": shirts_cat,
                        "product": product,
                        "garment_type": "shirt",
                        "tolerance_note": 'NOTE: "A tolerance of plus or minus 0.5 inches is considered acceptable"',
                        "diagram_image": diagram_paths[cfg["diagram"]],
                        "default_unit": "cm",
                        "columns": cfg["columns"],
                        "notes_heading": "NOTE:",
                        "how_to_measure": cfg["how_to"],
                        "status": 2,
                    },
                )
                self.sync_rows(chart, cfg["rows"], sizes)
                if product.size_chart_id != chart.id:
                    product.size_chart = chart
                    product.save(update_fields=["size_chart"])
                total_charts += 1
                self.stdout.write(
                    self.style.SUCCESS(f"{code} -> {chart.name} ({diagram_paths[cfg['diagram']]})")
                )

        # Keep a category-level fallback chart for products without a specific chart (e.g. BCT72069)
        bct = Product.objects.filter(product_code="BCT72069").first()
        if bct:
            fallback_cfg = CHARTS[3]  # Regular Fit Shirts Size Chart
            fallback_chart, _ = SizeChart.objects.update_or_create(
                slug="shirts-category-default-size-chart",
                defaults={
                    "name": "Default Shirts Size Chart",
                    "category": shirts_cat,
                    "product": None,
                    "garment_type": "shirt",
                    "tolerance_note": 'NOTE: "A tolerance of plus or minus 0.5 inches is considered acceptable"',
                    "diagram_image": diagram_paths[fallback_cfg["diagram"]],
                    "default_unit": "cm",
                    "columns": fallback_cfg["columns"],
                    "notes_heading": "NOTE:",
                    "how_to_measure": fallback_cfg["how_to"],
                    "status": 2,
                },
            )
            self.sync_rows(fallback_chart, fallback_cfg["rows"], sizes)

        self.stdout.write(
            self.style.SUCCESS(f"Mapped {total_charts} products directly via SizeChart.product + Product.size_chart.")
        )
