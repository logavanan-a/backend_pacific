"""Create (or refresh with --force) the footer content pages and starter blog posts.

Everything is stored in SitePage / BlogPost so it can be edited from the Django admin.
Shipping and return pages append live numbers from the StorePolicy record.
Privacy / terms text is a plain-language starting draft: have it reviewed before launch.
"""
from django.core.management.base import BaseCommand

from master.models import BlogPost, SitePage

WHATSAPP = "+91 93640 98298"
HELPLINE = "+91 63638 02383"
HOURS = "10:30 AM to 6:00 PM, Monday to Saturday"

PAGES = [
    {
        "slug": "about-us", "title": "About us", "eyebrow": "OUR STORY",
        "intro": "Heavyweight clothes for days off - made for wherever the day takes you.",
        "sections": [
            {"heading": "What we make", "body": "Shirts, tees, polos, denim and layers cut for real life: fabrics with weight, fits that hold their shape and details that still look good after the hundredth wash."},
            {"heading": "How we think", "body": "- Fewer, better pieces instead of endless drops\n- Honest pricing with the MRP always shown\n- Fit guidance on every product, so you order the right size the first time"},
            {"heading": "Our promise", "body": "If something is not right, tell us. Our care team is reachable on WhatsApp and phone, and our return and exchange policy is written in plain words."},
        ],
    },
    {
        "slug": "career-page", "title": "Careers", "eyebrow": "WORK WITH US",
        "intro": "We are a small team that cares about clothes, craft and customers.",
        "sections": [
            {"heading": "Open roles", "body": "There are no listed openings right now, but we always like meeting good people in design, merchandising, operations, customer care and engineering."},
            {"heading": "How to reach us", "body": f"Send a short note about yourself and what you would like to work on to our team on WhatsApp ({WHATSAPP}) or through the contact page, and we will get back to you when a matching role opens up."},
        ],
    },
    {
        "slug": "faqs", "title": "Frequently asked questions", "eyebrow": "HELP CENTRE", "layout": "faq",
        "intro": "Quick answers to the things people ask us most.",
        "sections": [
            {"heading": "How do I find my size?", "body": "Open any product and tap Size chart. It shows the garment measurements for that exact fit and how to measure yourself. If you are between sizes, go one size up for a relaxed fall."},
            {"heading": "How can I track my order?", "body": "Use the Order tracking page in the footer, or open My orders after signing in. Tracking details are also shared by WhatsApp and email once your order ships."},
            {"heading": "Which payment methods are available?", "body": "UPI and Cash on Delivery (on serviceable PIN codes). Any COD fee is shown at checkout before you pay."},
            {"heading": "Can I return or exchange an item?", "body": "Yes, within the return window described on the Return & exchange policy page. Items must be unused with tags intact."},
            {"heading": "How long will delivery take?", "body": "Enter your PIN code on the product page to see the estimated delivery for your location."},
            {"heading": "Can I cancel my order?", "body": "You can cancel from My orders while the order is still being processed. If it has already shipped, please place a return request after delivery."},
            {"heading": "How do I contact customer care?", "body": f"WhatsApp {WHATSAPP} or call {HELPLINE}, {HOURS}."},
        ],
    },
    {
        "slug": "shipping-delivery", "title": "Shipping & delivery", "eyebrow": "POLICIES",
        "intro": "What to expect once you place an order.", "policy_source": "shipping",
        "sections": [
            {"heading": "Order updates", "body": "You will get a confirmation as soon as your order is placed, and tracking details when it is handed to the courier."},
            {"heading": "Delivery estimate", "body": "Enter your PIN code on any product page for an estimate specific to your location. Remote locations can take longer."},
            {"heading": "Need help with a delivery?", "body": f"Message us on WhatsApp ({WHATSAPP}) with your order number and we will chase it up."},
        ],
    },
    {
        "slug": "return-exchange-policy", "title": "Return & exchange policy", "eyebrow": "POLICIES",
        "intro": "Simple rules, written plainly.", "policy_source": "return",
        "sections": [
            {"heading": "How to start a return or exchange", "body": "- Open My orders and pick the order\n- Choose the item and reason\n- Our team confirms and arranges pickup or guides you on the next step"},
            {"heading": "Condition of items", "body": "Please keep the product unused and unwashed, with tags and packaging intact. Items that show wear or damage cannot be accepted."},
        ],
    },
    {
        "slug": "privacy-policy", "title": "Privacy policy", "eyebrow": "LEGAL",
        "intro": "How we handle your information. This is a plain-language summary.",
        "sections": [
            {"heading": "What we collect", "body": "- Contact details you give us: name, mobile number, email and delivery address\n- Order history and wishlist\n- Basic device and usage data that helps the site work"},
            {"heading": "How we use it", "body": "To process and deliver orders, send order updates, provide support, prevent fraud and improve the store. We do not sell your personal information."},
            {"heading": "Sharing", "body": "We share only what is needed with delivery partners and payment providers to complete your order, or when required by law."},
            {"heading": "Your choices", "body": "You can view and update your details from your profile, remove saved addresses, or ask us to deactivate your account."},
            {"heading": "Contact", "body": f"Questions about your data? Reach us on WhatsApp ({WHATSAPP}) or through the contact page."},
        ],
    },
    {
        "slug": "terms-conditions", "title": "Terms & conditions", "eyebrow": "LEGAL",
        "intro": "The ground rules for using this store.",
        "sections": [
            {"heading": "Using the store", "body": "By browsing or placing an order you agree to these terms. Please use the store lawfully and provide accurate information."},
            {"heading": "Products and pricing", "body": "We try to show colours and details accurately, but screens vary. Prices are in INR and can change; the price at checkout is the price you pay."},
            {"heading": "Orders", "body": "An order is confirmed once you receive a confirmation. We may cancel orders affected by stock or pricing errors and will refund any payment."},
            {"heading": "Returns and refunds", "body": "Governed by the Return & exchange policy and Shipping & delivery pages."},
            {"heading": "Changes", "body": "We may update these terms from time to time; the version on this page applies."},
        ],
    },
    {
        "slug": "help", "title": "Help", "eyebrow": "HERE FOR YOU",
        "intro": "Pick a topic or talk to us directly.",
        "sections": [
            {"heading": "Orders", "body": "- Track an order: use Order tracking in the footer\n- Cancel an order: My orders > select the order\n- Change address: contact us before the order ships"},
            {"heading": "Returns & exchanges", "body": "See the Return & exchange policy, or start a request from My orders."},
            {"heading": "Sizing", "body": "Every product page has a size chart with garment measurements and how to measure."},
            {"heading": "Talk to a person", "body": f"WhatsApp {WHATSAPP}\nPhone {HELPLINE}\n{HOURS}"},
        ],
    },
    {
        "slug": "contact-us", "title": "Contact us", "eyebrow": "SAY HELLO",
        "intro": "We usually reply within one working day.",
        "sections": [
            {"heading": "WhatsApp", "body": f"{WHATSAPP}"},
            {"heading": "Phone", "body": f"{HELPLINE}"},
            {"heading": "Working hours", "body": HOURS},
            {"heading": "Before you write", "body": "Please include your order number and the mobile number used at checkout so we can help faster."},
        ],
    },
    {
        "slug": "retail-location", "title": "Our stores", "eyebrow": "VISIT US",
        "intro": "Come try things on and say hello.",
        "sections": [
            {"heading": "Store details", "body": "Our store list is being updated. For the nearest store and opening hours, message us on WhatsApp and we will point you the right way."},
            {"heading": "Contact", "body": f"{WHATSAPP}\n{HOURS}"},
        ],
    },
    {
        "slug": "happy-customers", "title": "Happy customers", "eyebrow": "IN THEIR WORDS",
        "intro": "Real reviews from people who bought from us appear on the home page and on each product.",
        "sections": [
            {"heading": "Bought something?", "body": "Open the product from your orders and leave a review. Honest feedback, good or bad, helps the next shopper and helps us improve."},
        ],
    },
    {
        "slug": "creator-community", "title": "Creator community", "eyebrow": "JOIN IN",
        "intro": "For people who make content and love good clothes.",
        "sections": [
            {"heading": "What it is", "body": "A group of creators who style our pieces their own way and share them with their audience."},
            {"heading": "How to join", "body": f"Message us on WhatsApp ({WHATSAPP}) with a link to your profile and a line about your style. Our team will reply with next steps."},
        ],
    },
]

POSTS = [
    {
        "slug": "how-to-choose-your-shirt-size", "title": "How to choose your shirt size",
        "excerpt": "Three measurements and two minutes: the no-guesswork way to order the right fit.",
        "body": "Most size mistakes come from guessing. Measure once and use the size chart on the product page.\n\n- Chest: measure across the fullest part and compare with the chart's chest figure\n- Shoulder: seam to seam across the back\n- Length: from the base of the collar to where you want the hem\n\nIf you are between sizes, think about the fit: go smaller for a sharper look, larger for a relaxed one.",
    },
    {
        "slug": "caring-for-heavyweight-cotton", "title": "Caring for heavyweight cotton",
        "excerpt": "Wash less, dry flat, and your favourite tee will outlast the trend.",
        "body": "Heavyweight fabric rewards a little care.\n\n- Wash cold with similar colours and mild detergent\n- Turn graphics and embroidery inside out\n- Skip the tumble dryer; dry in shade\n- Iron on a medium setting\n\nAlways follow the care label on your garment.",
    },
    {
        "slug": "five-ways-to-wear-an-overshirt", "title": "Five ways to wear an overshirt",
        "excerpt": "One layer, five outfits: from a tee-and-denim weekend to a smart evening.",
        "body": "An overshirt is the most useful layer you can own.\n\n- Open over a plain tee with straight jeans\n- Buttoned up with chinos for a smart-casual office day\n- Tied at the waist when the afternoon heats up\n- Over a polo for a clean evening look\n- As a light jacket on a cool night",
    },
]


class Command(BaseCommand):
    help = "Seed footer content pages and starter blog posts (editable in Django admin)."

    def add_arguments(self, parser):
        parser.add_argument("--force", action="store_true", help="Overwrite existing page content.")

    def handle(self, *args, **opts):
        created = updated = 0
        for page in PAGES:
            defaults = {k: v for k, v in page.items() if k != "slug"}
            defaults.setdefault("layout", "text")
            defaults["status"] = 2
            if opts["force"]:
                _, was_created = SitePage.objects.update_or_create(slug=page["slug"], defaults=defaults)
            else:
                _, was_created = SitePage.objects.get_or_create(slug=page["slug"], defaults=defaults)
            created += was_created
            updated += (not was_created and opts["force"])
        posts = 0
        for post in POSTS:
            _, was_created = BlogPost.objects.get_or_create(
                slug=post["slug"], defaults={**{k: v for k, v in post.items() if k != "slug"}, "status": 2})
            posts += was_created
        self.stdout.write(self.style.SUCCESS(f"Pages created {created}, updated {updated}; blog posts created {posts}."))
