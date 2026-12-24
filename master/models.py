from django.db import models
from django.conf import settings
from django.contrib.auth.models import Group
from datetime import datetime, timedelta
from django.utils import timezone

# Create your models here.

class BaseContent(models.Model):
    ACTIVE_CHOICES = ((1, 'Inactive'), (2, 'Active'), (3, 'Pending'),(4,'Approved'),
        (5,'Rec'))
    status = models.PositiveIntegerField(
        choices=ACTIVE_CHOICES, default=2, db_index=True)
    server_created_on = models.DateTimeField(auto_now_add=True)
    server_modified_on = models.DateTimeField(auto_now=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.DO_NOTHING, related_name='created%(app_label)s_%(class)s_related', null=True, blank=True,)
    modified_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.DO_NOTHING, related_name='modified%(app_label)s_%(class)s_related', null=True, blank=True,)


    class Meta:
        abstract = True

class CustomerOTP(BaseContent):
    mobile = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.DO_NOTHING,
        blank=True,
        null=True
    )
    otp = models.CharField(max_length=128)
    expires_on = models.DateTimeField()
    is_verified = models.BooleanField(default=False)
    attempts = models.PositiveIntegerField(default=0)

    def __str__(self):
        return f"{self.mobile} - OTP"


class MasterLookup(BaseContent):
    name = models.CharField(max_length=150, blank=False,null=False)
    parent = models.ForeignKey("self", on_delete=models.DO_NOTHING, blank=True, null=True)
    order = models.PositiveIntegerField(default=0)

    def __str__(self):
        return self.name

class Menus(BaseContent):
    #-------------------#
    # Menus module
    # parent is a foriegn key
    # slug field is used
    #--------------------#
    DISPLAY_CHOICES = ((1, 'Header'), (2, 'Footer'), (3, 'Profile'))

    name = models.CharField(max_length=100)
    group = models.ManyToManyField(Group, blank=True)
    slug = models.SlugField(
        "SEO friendly url, use only aplhabets and hyphen", max_length=60,unique=True)
    parent = models.ForeignKey('self',on_delete=models.DO_NOTHING, blank=True, null=True)
    app_link = models.CharField(max_length=512, blank=True)
    icon = models.CharField(max_length=512, blank=True, null=True)
    menu_order = models.IntegerField(null=True, blank=True)
    display_on_menu = models.PositiveIntegerField(choices=DISPLAY_CHOICES, default=1, db_index=True)

    class Meta:
        ordering = ('menu_order',)
        verbose_name_plural = 'Menus'

    def __str__(self):
        # string method to return name
        hairarchy_name = self.name
        if self.parent:
            hairarchy_name = hairarchy_name +'--'+ self.parent.name
            if self.parent.parent:
                hairarchy_name = hairarchy_name +'--'+ self.parent.parent.name
        return hairarchy_name
    
    def get_sub_menus(self):
        # model method to filter menus based parent id
        return Menus.objects.filter(parent=self, status=2).order_by('menu_order')


class Category(BaseContent):
    name = models.CharField(max_length=150)
    slug = models.SlugField(unique=True)
    parent = models.ForeignKey("self",on_delete=models.SET_NULL,null=True,blank=True,related_name="subcategories")
    description = models.TextField(blank=True)
    image = models.ImageField(upload_to="categories/", null=True, blank=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class Brand(BaseContent):
    name = models.CharField(max_length=150)
    slug = models.SlugField(unique=True)
    logo = models.ImageField(upload_to="brands/", null=True, blank=True)

    def __str__(self):
        return self.name


class Color(BaseContent):
    name = models.CharField(max_length=100)
    color_code = models.CharField(max_length=20, blank=True)

    def __str__(self):
        return self.name


class Size(BaseContent):
    name = models.CharField(max_length=50)
    size_type = models.ForeignKey(MasterLookup,on_delete=models.PROTECT,related_name="sizes",limit_choices_to={"parent__name": "Size Type"},)
    order = models.PositiveIntegerField(default=0)

    def __str__(self):
        return self.name


class Product(BaseContent):
    name = models.CharField(max_length=250)
    slug = models.SlugField(unique=True)
    product_code = models.CharField(max_length=50, unique=True)
    category = models.ForeignKey(Category,on_delete=models.PROTECT,related_name="products")
    categories = models.ManyToManyField(
        Category,
        blank=True,
        related_name="collection_products",
        help_text="Every collection / sub-menu page this product is listed in (primary category stays in 'category').",
    )
    brand = models.ForeignKey(Brand,on_delete=models.SET_NULL,null=True,blank=True,related_name="products")
    description = models.TextField()
    material = models.CharField(max_length=150, blank=True)
    gender = models.ForeignKey(MasterLookup,on_delete=models.PROTECT,related_name="products",limit_choices_to={"parent__name": "Gender"},)
    fit = models.CharField(max_length=100, blank=True)
    pattern = models.CharField(max_length=100, blank=True)
    pocket = models.CharField(max_length=150, blank=True)
    collar = models.CharField(max_length=100, blank=True)
    sleeves = models.CharField(max_length=100, blank=True)
    closure = models.CharField(max_length=100, blank=True)
    hem = models.CharField(max_length=100, blank=True)
    design = models.CharField(max_length=200, blank=True)
    occasion = models.CharField(max_length=150, blank=True)
    wash_care = models.CharField(max_length=250, blank=True)
    is_featured = models.BooleanField(default=False)
    is_new_arrival = models.BooleanField(default=False)
    size_chart = models.ForeignKey(
        "SizeChart",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="assigned_products",
        help_text="Assign the exact fit size chart for this product (falls back to category chart if empty).",
    )

    def __str__(self):
        return self.name


def product_image_upload_path(instance, filename):
    now = timezone.now()
    return f"products/{now:%Y/%m/%d}/{filename}"


class ProductImage(BaseContent):
    product = models.ForeignKey(Product,on_delete=models.CASCADE,related_name="images")
    image = models.ImageField(upload_to=product_image_upload_path)
    alt_text = models.CharField(max_length=250, blank=True)
    is_primary = models.BooleanField(default=False)
    order = models.PositiveIntegerField(default=0)

    def __str__(self):
        return f"{self.product.name} Image"


class ProductVariant(BaseContent):
    product = models.ForeignKey(Product,on_delete=models.CASCADE,related_name="variants")
    color = models.ForeignKey(Color,on_delete=models.PROTECT)
    size = models.ForeignKey(Size, on_delete=models.PROTECT)
    sku = models.CharField(max_length=100, unique=True)
    price = models.DecimalField(max_digits=10, decimal_places=2)
    mrp = models.DecimalField(max_digits=10, decimal_places=2)
    barcode = models.CharField(max_length=100, blank=True)
    stock = models.PositiveIntegerField(default=0)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["product", "color", "size"],
                name="unique_product_color_size"
            )
        ]

    def __str__(self):
        return f"{self.product.name} - {self.color} - {self.size}"


class StorePolicy(BaseContent):
    name = models.CharField(max_length=100, default="Store policy")
    shipping_policy = models.TextField(
        blank=True,
        default="",
        help_text="Enter one shipping policy item per line.",
    )
    return_exchange_policy = models.TextField(
        blank=True,
        default="",
        help_text="Enter one return or exchange policy item per line.",
    )
    delivery_highlights = models.TextField(
        blank=True,
        default=(
            "7-Days Easy Return & Exchange\n"
            "Free Shipping on Prepaid Orders\n"
            "Get it Fast with Express Delivery"
        ),
        help_text="Enter one delivery highlight per line (shown above the product description).",
    )
    return_disclaimer = models.TextField(
        blank=True,
        default=(
            "Accessories, perfumes, sunglasses, socks, and innerwear are "
            "non-returnable and non-exchangeable due to hygiene reasons"
        ),
        help_text="Short italic disclaimer displayed beneath the delivery highlights.",
    )
    estimated_delivery_min_days = models.PositiveSmallIntegerField(
        default=3,
        help_text="Minimum working days used for PIN code delivery estimates.",
    )
    estimated_delivery_max_days = models.PositiveSmallIntegerField(
        default=5,
        help_text="Maximum working days used for PIN code delivery estimates.",
    )
    cod_available = models.BooleanField(
        default=True,
        help_text="Whether Cash on Delivery is available for serviceable PIN codes.",
    )
    express_available = models.BooleanField(
        default=True,
        help_text="Whether Express Delivery is available for serviceable PIN codes.",
    )

    class Meta:
        ordering = ("-server_modified_on", "-id")
        verbose_name = "Store policy"
        verbose_name_plural = "Store policies"

    def __str__(self):
        return self.name


class SizeChart(BaseContent):
    GARMENT_TYPE_CHOICES = (
        ("shirt", "Shirt / Overshirt"),
        ("tshirt", "T-Shirt / Polo"),
        ("trouser", "Trouser / Bottom"),
        ("generic", "Generic"),
    )
    UNIT_CHOICES = (
        ("cm", "CM"),
        ("in", "INCHES"),
    )

    name = models.CharField(max_length=150)
    slug = models.SlugField(unique=True)
    category = models.ForeignKey(
        Category,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="size_charts",
        help_text="Assign this size chart to a dress category (e.g. Shirts).",
    )
    product = models.OneToOneField(
        Product,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="size_chart_override",
        help_text="Optional override for a single product.",
    )
    garment_type = models.CharField(
        max_length=32,
        choices=GARMENT_TYPE_CHOICES,
        default="shirt",
        help_text="Selects the default front/back measurement diagram.",
    )
    tolerance_note = models.CharField(
        max_length=255,
        blank=True,
        default='NOTE: "A tolerance of plus or minus 0.5 inches is considered acceptable"',
    )
    diagram_image = models.ImageField(
        upload_to="size_charts/",
        null=True,
        blank=True,
        help_text="Optional custom measurement diagram image.",
    )
    default_unit = models.CharField(
        max_length=10,
        choices=UNIT_CHOICES,
        default="cm",
    )
    columns = models.JSONField(
        default=list,
        help_text='Ordered measurement columns, e.g. ["Across Shoulder", "Chest", "Front Length", "Sleeve Length"]',
    )
    notes_heading = models.CharField(max_length=100, default="NOTE:")
    how_to_measure = models.TextField(
        blank=True,
        default="",
        help_text="Enter one note per line as 'Label: Description'.",
    )

    class Meta:
        ordering = ("name", "id")
        verbose_name = "Size chart"
        verbose_name_plural = "Size charts"

    def __str__(self):
        return self.name

    @classmethod
    def resolve_for_product(cls, product):
        direct_chart = getattr(product, "size_chart", None)
        if direct_chart and direct_chart.status == 2:
            return direct_chart

        try:
            override = product.size_chart_override
        except cls.DoesNotExist:
            override = None
        if override and override.status == 2:
            return override

        category = product.category
        while category is not None:
            chart = (
                cls.objects
                .filter(status=2, category=category, product__isnull=True)
                .prefetch_related("rows")
                .first()
            )
            if chart is not None:
                return chart
            category = category.parent
        return None


class SizeChartRow(BaseContent):
    size_chart = models.ForeignKey(
        SizeChart,
        on_delete=models.CASCADE,
        related_name="rows",
    )
    size = models.ForeignKey(
        Size,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="size_chart_rows",
    )
    size_label = models.CharField(max_length=32)
    order = models.PositiveIntegerField(default=0)
    measurements_cm = models.JSONField(
        default=dict,
        help_text='Column -> CM value, e.g. {"Across Shoulder": 42.7, "Chest": 102}',
    )
    measurements_in = models.JSONField(
        default=dict,
        blank=True,
        help_text="Optional column -> INCHES value (auto-converted from CM if omitted).",
    )

    class Meta:
        ordering = ("order", "id")
        constraints = [
            models.UniqueConstraint(
                fields=["size_chart", "size_label"],
                name="unique_size_chart_row_label",
            )
        ]
        verbose_name = "Size chart row"
        verbose_name_plural = "Size chart rows"

    def __str__(self):
        return f"{self.size_chart.name} - {self.size_label}"


class Order(BaseContent):
    PAYMENT_CHOICES = (
        ("upi", "UPI"),
        ("cod", "Cash on Delivery"),
    )
    ORDER_STATUS_CHOICES = (
        ("confirmed", "Confirmed"),
        ("shipped", "Shipped"),
        ("delivered", "Delivered"),
        ("cancelled", "Cancelled"),
        ("refund_completed", "Refund completed"),
    )

    order_number = models.CharField(max_length=32, unique=True, db_index=True)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="orders",
    )
    full_name = models.CharField(max_length=150)
    mobile = models.CharField(max_length=20, db_index=True)
    email = models.EmailField(blank=True, default="")
    address = models.TextField()
    city = models.CharField(max_length=100)
    state = models.CharField(max_length=100, blank=True, default="")
    pincode = models.CharField(max_length=12)
    payment_method = models.CharField(max_length=20, choices=PAYMENT_CHOICES, default="upi")
    order_status = models.CharField(
        max_length=30,
        choices=ORDER_STATUS_CHOICES,
        default="confirmed",
        db_index=True,
    )
    subtotal = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    mrp_total = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    discount_total = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    cod_fee = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    coupon_code = models.CharField(max_length=40, blank=True, default="")
    coupon_discount = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    wallet_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    grand_total = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    status_note = models.TextField(blank=True, default="")
    refund_id = models.CharField(max_length=64, blank=True, default="")

    class Meta:
        ordering = ("-server_created_on", "-id")
        verbose_name = "Order"
        verbose_name_plural = "Orders"

    def __str__(self):
        return f"{self.order_number} - {self.full_name}"


class OrderItem(BaseContent):
    order = models.ForeignKey(
        Order,
        on_delete=models.CASCADE,
        related_name="items",
    )
    product = models.ForeignKey(
        Product,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="order_items",
    )
    product_slug = models.CharField(max_length=255, blank=True, default="")
    product_name = models.CharField(max_length=255)
    sku = models.CharField(max_length=120, blank=True, default="")
    size = models.CharField(max_length=32, blank=True, default="")
    color = models.CharField(max_length=64, blank=True, default="")
    image_url = models.URLField(max_length=500, blank=True, default="")
    price = models.DecimalField(max_digits=10, decimal_places=2)
    mrp = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    qty = models.PositiveIntegerField(default=1)

    class Meta:
        ordering = ("id",)
        verbose_name = "Order item"
        verbose_name_plural = "Order items"

    def __str__(self):
        return f"{self.order.order_number} - {self.product_name} ({self.size} x{self.qty})"


class UserAddress(BaseContent):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="saved_addresses",
    )
    full_name = models.CharField(max_length=150)
    mobile = models.CharField(max_length=20, db_index=True)
    email = models.EmailField(blank=True, default="")
    address = models.TextField()
    city = models.CharField(max_length=100)
    state = models.CharField(max_length=100, blank=True, default="")
    pincode = models.CharField(max_length=12)
    is_default = models.BooleanField(default=False)
    address_type = models.CharField(
        max_length=10,
        choices=(("home", "Home"), ("work", "Work")),
        default="home",
    )

    class Meta:
        ordering = ("-is_default", "-server_modified_on", "-id")
        verbose_name = "User address"
        verbose_name_plural = "User addresses"

    def __str__(self):
        return f"{self.full_name} ({self.city} - {self.pincode})"


class RecentlyViewedProduct(BaseContent):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="recently_viewed_products",
    )
    session_key = models.CharField(max_length=120, blank=True, default="", db_index=True)
    product = models.ForeignKey(
        Product,
        on_delete=models.CASCADE,
        related_name="recent_views",
    )
    viewed_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-viewed_at", "-id"]

    def __str__(self):
        owner = self.user or self.session_key or "guest"
        return f"{owner} viewed {self.product.name}"


class WishlistItem(BaseContent):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="wishlist_items",
    )
    session_key = models.CharField(max_length=120, blank=True, default="", db_index=True)
    product = models.ForeignKey(
        Product,
        on_delete=models.CASCADE,
        related_name="wishlisted_by",
    )
    size = models.CharField(max_length=32, blank=True, default="")

    class Meta:
        ordering = ["-server_modified_on", "-id"]

    def __str__(self):
        owner = self.user or self.session_key or "guest"
        return f"{owner} liked {self.product.name}"


class ProductReview(BaseContent):
    product = models.ForeignKey(
        Product,
        on_delete=models.CASCADE,
        related_name="reviews",
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="product_reviews",
    )
    reviewer_name = models.CharField(max_length=120)
    email = models.EmailField(blank=True, default="")
    rating = models.PositiveSmallIntegerField(default=5)
    title = models.CharField(max_length=160, blank=True, default="")
    body = models.TextField()

    class Meta:
        ordering = ["-server_created_on", "-id"]

    def __str__(self):
        return f"{self.reviewer_name} ({self.rating}★) - {self.product.name}"


class ProductQuestion(BaseContent):
    product = models.ForeignKey(
        Product,
        on_delete=models.CASCADE,
        related_name="questions",
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="product_questions",
    )
    asker_name = models.CharField(max_length=120)
    email = models.EmailField(blank=True, default="")
    question = models.TextField()
    answer = models.TextField(blank=True, default="")

    class Meta:
        ordering = ["-server_created_on", "-id"]

    def __str__(self):
        return f"Q by {self.asker_name} on {self.product.name}"


class Coupon(BaseContent):
    DISCOUNT_TYPE_CHOICES = [
        ("percent", "Percentage (%)"),
        ("flat", "Flat Amount (₹)"),
    ]

    code = models.CharField(max_length=40, unique=True)
    description = models.CharField(max_length=160, blank=True, default="")
    discount_type = models.CharField(max_length=10, choices=DISCOUNT_TYPE_CHOICES, default="percent")
    discount_value = models.DecimalField(max_digits=10, decimal_places=2)
    min_order_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    max_discount_amount = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    usage_limit = models.PositiveIntegerField(null=True, blank=True)
    used_count = models.PositiveIntegerField(default=0)
    valid_from = models.DateTimeField(null=True, blank=True)
    valid_until = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-server_created_on", "code"]

    def __str__(self):
        return self.code

    def calculate_discount(self, subtotal):
        from decimal import Decimal
        from django.utils import timezone

        now = timezone.now()
        if self.status != 2:
            return Decimal("0.00"), "This coupon is no longer active."
        if self.valid_from and now < self.valid_from:
            return Decimal("0.00"), "This coupon is not active yet."
        if self.valid_until and now > self.valid_until:
            return Decimal("0.00"), "This coupon has expired."
        if self.usage_limit is not None and self.used_count >= self.usage_limit:
            return Decimal("0.00"), "This coupon usage limit has been reached."
        if subtotal < self.min_order_amount:
            return Decimal("0.00"), f"Minimum order amount is ₹{int(self.min_order_amount)}."

        if self.discount_type == "percent":
            discount = (subtotal * self.discount_value) / Decimal("100")
            if self.max_discount_amount is not None:
                discount = min(discount, self.max_discount_amount)
        else:
            discount = self.discount_value

        discount = min(discount, subtotal).quantize(Decimal("0.01"))
        return discount, ""


class ReturnExchangeRequest(BaseContent):
    REQUEST_TYPE_CHOICES = [
        ("return", "Return"),
        ("exchange", "Exchange"),
    ]
    REASON_CHOICES = [
        ("size_issue", "Size / Fit Issue"),
        ("damaged", "Damaged or Defective"),
        ("wrong_item", "Received Wrong Item"),
        ("color_mismatch", "Color Mismatch"),
        ("quality_issue", "Quality Not as Expected"),
        ("changed_mind", "Changed Mind"),
        ("other", "Other"),
    ]
    REFUND_MODE_CHOICES = [
        ("original", "Original Payment Method"),
        ("upi", "UPI Refund"),
        ("wallet", "Store Wallet Credit"),
    ]
    STATUS_CHOICES = [
        ("requested", "Requested"),
        ("approved", "Approved"),
        ("picked_up", "Picked Up"),
        ("completed", "Completed"),
        ("rejected", "Rejected"),
    ]

    request_number = models.CharField(max_length=24, unique=True, db_index=True)
    order = models.ForeignKey(
        Order,
        on_delete=models.CASCADE,
        related_name="return_requests",
    )
    order_item = models.ForeignKey(
        OrderItem,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="return_requests",
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="return_exchange_requests",
    )
    request_type = models.CharField(max_length=12, choices=REQUEST_TYPE_CHOICES, default="return")
    reason = models.CharField(max_length=32, choices=REASON_CHOICES, default="size_issue")
    exchange_size = models.CharField(max_length=24, blank=True, default="")
    refund_mode = models.CharField(max_length=20, choices=REFUND_MODE_CHOICES, default="original")
    upi_id = models.CharField(max_length=120, blank=True, default="")
    comments = models.TextField(blank=True, default="")
    request_status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="requested")
    admin_note = models.TextField(blank=True, default="")

    class Meta:
        ordering = ("-server_created_on", "-id")
        verbose_name = "Return / Exchange Request"
        verbose_name_plural = "Return / Exchange Requests"

    def __str__(self):
        return f"{self.request_number} ({self.get_request_type_display()} - {self.order.order_number})"

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        if (
            self.request_type == "return"
            and self.refund_mode == "wallet"
            and self.request_status == "completed"
            and self.user_id is not None
        ):
            from decimal import Decimal

            already = WalletTransaction.objects.filter(return_request=self).exists()
            if not already:
                if self.order_item is not None:
                    amount = (self.order_item.price * self.order_item.qty).quantize(Decimal("0.01"))
                else:
                    amount = self.order.grand_total.quantize(Decimal("0.01"))
                if amount > 0:
                    WalletTransaction.objects.create(
                        user=self.user,
                        transaction_type="credit",
                        amount=amount,
                        source="return_refund",
                        reference=self.request_number,
                        description=f"Refund credited for return {self.request_number} (Order #{self.order.order_number})",
                        return_request=self,
                        status=2,
                    )


class WalletTransaction(BaseContent):
    TRANSACTION_TYPE_CHOICES = [
        ("credit", "Credit (+)"),
        ("debit", "Debit (−)"),
    ]
    SOURCE_CHOICES = [
        ("return_refund", "Return Refund"),
        ("order_payment", "Order Payment"),
        ("bonus", "Store Bonus"),
        ("admin_adjustment", "Admin Adjustment"),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="wallet_transactions",
    )
    transaction_type = models.CharField(max_length=10, choices=TRANSACTION_TYPE_CHOICES, default="credit")
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    source = models.CharField(max_length=32, choices=SOURCE_CHOICES, default="return_refund")
    reference = models.CharField(max_length=40, blank=True, default="", db_index=True)
    description = models.CharField(max_length=240, blank=True, default="")
    return_request = models.ForeignKey(
        ReturnExchangeRequest,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="wallet_transactions",
    )

    class Meta:
        ordering = ("-server_created_on", "-id")
        verbose_name = "Wallet Transaction"
        verbose_name_plural = "Wallet Transactions"

    def __str__(self):
        sign = "+" if self.transaction_type == "credit" else "-"
        return f"{self.user} {sign}₹{self.amount} ({self.source})"


class StockNotification(BaseContent):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="stock_notifications",
    )
    product = models.ForeignKey(
        Product,
        on_delete=models.CASCADE,
        related_name="stock_notifications",
    )
    size = models.CharField(max_length=32, blank=True, default="")
    email = models.EmailField(blank=True, default="")
    mobile = models.CharField(max_length=20, blank=True, default="")
    is_notified = models.BooleanField(default=False)
    notified_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ("-server_created_on", "-id")
        verbose_name = "Stock Notification"
        verbose_name_plural = "Stock Notifications"
        unique_together = (("user", "product", "size"),)

    def __str__(self):
        return f"{self.user} -> {self.product.name} ({self.size or 'Any'})"





class SitePage(BaseContent):
    """Editable content page (About, FAQ, Privacy ...) served at /pages/<slug>."""
    LAYOUT_CHOICES = (("text", "Text sections"), ("faq", "FAQ accordion"))
    POLICY_CHOICES = (
        ("", "None"),
        ("shipping", "Append live shipping policy"),
        ("return", "Append live return & exchange policy"),
    )

    slug = models.SlugField(unique=True)
    title = models.CharField(max_length=160)
    eyebrow = models.CharField(max_length=80, blank=True, default="")
    intro = models.TextField(blank=True, default="")
    layout = models.CharField(max_length=10, choices=LAYOUT_CHOICES, default="text")
    sections = models.JSONField(
        default=list,
        blank=True,
        help_text='List of {"heading": "...", "body": "..."}. In body, blank line = new paragraph, '
                  'lines starting with "- " = bullet list. For FAQ layout heading = question, body = answer.',
    )
    policy_source = models.CharField(
        max_length=10, choices=POLICY_CHOICES, blank=True, default="",
        help_text="Pull the matching lines from Store policy so numbers are never duplicated.",
    )

    class Meta:
        ordering = ("title",)

    def __str__(self):
        return self.title


class BlogPost(BaseContent):
    title = models.CharField(max_length=200)
    slug = models.SlugField(unique=True)
    excerpt = models.CharField(max_length=300, blank=True, default="")
    body = models.TextField(help_text="Blank line = new paragraph; lines starting with '- ' = bullets.")
    image = models.ImageField(upload_to="blog/", null=True, blank=True)
    published_on = models.DateField(default=timezone.localdate)

    class Meta:
        ordering = ("-published_on", "-id")

    def __str__(self):
        return self.title
