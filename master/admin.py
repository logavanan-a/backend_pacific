
from django.contrib import admin
from django.utils.html import format_html

from import_export import resources
from import_export.admin import ImportExportModelAdmin

from .models import (
    CustomerOTP,
    MasterLookup,
    Menus,
    Category,
    Brand,
    Color,
    Size,
    Product,
    ProductImage,
    ProductVariant,
    StorePolicy,
    SizeChart,
    SizeChartRow,
    Order,
    OrderItem,
    UserAddress,
    RecentlyViewedProduct,
    WishlistItem,
    ProductReview,
    ProductQuestion,
    Coupon,
    ReturnExchangeRequest,
    WalletTransaction,
    StockNotification,
    SitePage,
    BlogPost,
)


# =====================================================
# IMPORT / EXPORT RESOURCES
# =====================================================

class MasterLookupResource(resources.ModelResource):
    class Meta:
        model = MasterLookup


class MenusResource(resources.ModelResource):
    class Meta:
        model = Menus


class CategoryResource(resources.ModelResource):
    class Meta:
        model = Category


class BrandResource(resources.ModelResource):
    class Meta:
        model = Brand


class ColorResource(resources.ModelResource):
    class Meta:
        model = Color


class SizeResource(resources.ModelResource):
    class Meta:
        model = Size


class ProductResource(resources.ModelResource):
    class Meta:
        model = Product


class ProductImageResource(resources.ModelResource):
    class Meta:
        model = ProductImage


class ProductVariantResource(resources.ModelResource):
    class Meta:
        model = ProductVariant


# =====================================================
# CUSTOMER OTP ADMIN
# =====================================================

class TimestampAdminMixin:
    readonly_fields = ("server_created_on", "server_modified_on")


@admin.register(CustomerOTP)
class CustomerOTPAdmin(TimestampAdminMixin, admin.ModelAdmin):

    # OTP records are intentionally not importable/exportable.
    # Keep OTP information protected.

    list_display = (
        "id",
        "mobile",
        "masked_otp",
        "is_verified",
        "attempts",
        "expires_on",
        "server_created_on",
        "server_modified_on",
    )

    list_filter = (
        "is_verified",
        ("expires_on", admin.DateFieldListFilter),
    )

    search_fields = (
        "mobile__username",
        "mobile__first_name",
        "mobile__last_name",
    )

    readonly_fields = ("otp", "server_created_on", "server_modified_on")

    ordering = ("-id",)
    list_per_page = 25

    @admin.display(description="OTP")
    def masked_otp(self, obj):
        return "******"


# =====================================================
# MASTER LOOKUP ADMIN
# =====================================================

@admin.register(MasterLookup)
class MasterLookupAdmin(TimestampAdminMixin, ImportExportModelAdmin):

    resource_class = MasterLookupResource

    list_display = (
        "id",
        "name",
        "parent",
        "order",
        "server_created_on",
        "server_modified_on",
    )

    list_filter = (
        "parent",
    )

    search_fields = (
        "name",
        "parent__name",
    )

    ordering = (
        "parent__name",
        "order",
        "name",
    )

    list_per_page = 25

    autocomplete_fields = ("parent",)


# =====================================================
# MENUS ADMIN
# =====================================================

@admin.register(Menus)
class MenusAdmin(TimestampAdminMixin, ImportExportModelAdmin):

    resource_class = MenusResource

    list_display = (
        "id",
        "name",
        "parent",
        "slug",
        "app_link",
        "icon",
        "menu_order",
        "display_on_menu",
        "server_created_on",
        "server_modified_on",
    )

    list_display_links = ("id", "name")

    list_filter = (
        "group",
        "parent",
        "display_on_menu",
    )

    search_fields = (
        "name",
        "slug",
        "app_link",
    )

    list_editable = ("menu_order",)

    ordering = ("menu_order",)

    prepopulated_fields = {
        "slug": ("name",)
    }

    filter_horizontal = ("group",)

    autocomplete_fields = ("parent",)

    list_per_page = 25


# =====================================================
# CATEGORY ADMIN
# =====================================================

@admin.register(Category)
class CategoryAdmin(TimestampAdminMixin, ImportExportModelAdmin):

    resource_class = CategoryResource

    list_display = (
        "id",
        "name",
        "slug",
        "parent",
        "category_image",
        "server_created_on",
        "server_modified_on",
    )

    list_filter = (
        "parent",
    )

    search_fields = (
        "name",
        "slug",
        "description",
    )

    prepopulated_fields = {
        "slug": ("name",)
    }

    autocomplete_fields = ("parent",)

    ordering = ("name",)

    list_per_page = 25

    @admin.display(description="Image")
    def category_image(self, obj):
        if obj.image:
            return format_html(
                '<img src="{}" width="45" height="45" '
                'style="object-fit:cover;border-radius:5px;" />',
                obj.image.url
            )
        return "-"


# =====================================================
# BRAND ADMIN
# =====================================================

@admin.register(Brand)
class BrandAdmin(TimestampAdminMixin, ImportExportModelAdmin):

    resource_class = BrandResource

    list_display = (
        "id",
        "name",
        "slug",
        "brand_logo",
        "status",
        "server_created_on",
        "server_modified_on",
    )

    list_filter = ("status",)

    search_fields = (
        "name",
        "slug",
    )

    prepopulated_fields = {
        "slug": ("name",)
    }

    ordering = ("name",)

    list_per_page = 25

    @admin.display(description="Logo")
    def brand_logo(self, obj):
        if obj.logo:
            return format_html(
                '<img src="{}" width="45" height="45" '
                'style="object-fit:contain;" />',
                obj.logo.url
            )
        return "-"


# =====================================================
# COLOR ADMIN
# =====================================================

@admin.register(Color)
class ColorAdmin(TimestampAdminMixin, ImportExportModelAdmin):

    resource_class = ColorResource

    list_display = (
        "id",
        "name",
        "color_preview",
        "color_code",
        "server_created_on",
        "server_modified_on",
    )

    search_fields = (
        "name",
        "color_code",
    )

    ordering = ("name",)

    list_per_page = 25

    @admin.display(description="Preview")
    def color_preview(self, obj):
        if obj.color_code:
            return format_html(
                '<span style="display:inline-block;width:25px;'
                'height:25px;background:{};border:1px solid #ccc;'
                'border-radius:50%;"></span>',
                obj.color_code
            )
        return "-"


# =====================================================
# SIZE ADMIN
# =====================================================

@admin.register(Size)
class SizeAdmin(TimestampAdminMixin, ImportExportModelAdmin):

    resource_class = SizeResource

    list_display = (
        "id",
        "name",
        "size_type",
        "order",
        "server_created_on",
        "server_modified_on",
    )

    list_filter = (
        "size_type",
    )

    search_fields = (
        "name",
        "size_type__name",
    )

    autocomplete_fields = ("size_type",)

    ordering = (
        "size_type__name",
        "order",
    )

    list_per_page = 25


# =====================================================
# PRODUCT IMAGE INLINE
# =====================================================

class ProductImageInline(TimestampAdminMixin, admin.TabularInline):

    model = ProductImage

    extra = 1

    fields = (
        "image",
        "image_preview",
        "alt_text",
        "is_primary",
        "order",
        "server_created_on",
        "server_modified_on",
    )

    readonly_fields = (
        "image_preview",
        "server_created_on",
        "server_modified_on",
    )

    @admin.display(description="Preview")
    def image_preview(self, obj):
        if obj.pk and obj.image:
            return format_html(
                '<img src="{}" width="60" height="60" '
                'style="object-fit:cover;border-radius:5px;" />',
                obj.image.url
            )
        return "-"


# =====================================================
# PRODUCT VARIANT INLINE
# =====================================================

class ProductVariantInline(TimestampAdminMixin, admin.TabularInline):

    model = ProductVariant

    extra = 1

    fields = (
        "color",
        "size",
        "sku",
        "price",
        "mrp",
        "barcode",
        "stock",
        "server_created_on",
        "server_modified_on",
    )

    readonly_fields = ("server_created_on", "server_modified_on")

    autocomplete_fields = (
        "color",
        "size",
    )


# =====================================================
# PRODUCT ADMIN
# =====================================================

@admin.register(Product)
class ProductAdmin(TimestampAdminMixin, ImportExportModelAdmin):

    resource_class = ProductResource

    list_display = (
        "id",
        "name",
        "product_code",
        "category",
        "brand",
        "gender",
        "size_chart",
        "material",
        "is_featured",
        "is_new_arrival",
        "server_created_on",
        "server_modified_on",
    )

    list_filter = (
        "category",
        "brand",
        "gender",
        "size_chart",
        "is_featured",
        "is_new_arrival",
    )

    search_fields = (
        "name",
        "slug",
        "product_code",
        "description",
        "material",
        "fit",
        "pattern",
        "pocket",
        "collar",
        "sleeves",
        "closure",
        "hem",
        "design",
        "occasion",
        "wash_care",
        "brand__name",
        "category__name",
    )

    prepopulated_fields = {
        "slug": ("name",)
    }

    autocomplete_fields = (
        "category",
        "brand",
        "gender",
        "size_chart",
    )

    inlines = [
        ProductImageInline,
        ProductVariantInline,
    ]

    ordering = ("-id",)

    list_per_page = 25

    list_select_related = (
        "category",
        "brand",
        "gender",
        "size_chart",
    )

    fieldsets = (
        ("Product Information", {
            "fields": (
                "name",
                "slug",
                "product_code",
                "size_chart",
                "description",
            )
        }),

        ("Product Classification", {
            "fields": (
                "category",
                "brand",
                "gender",
                "material",
            )
        }),
        ("Product Details", {
            "fields": (
                "fit",
                "pattern",
                "collar",
                "sleeves",
                "closure",
                "hem",
                "occasion",
                "wash_care",
            )
        }),

        ("Product Settings", {
            "fields": (
                "status",
                "is_featured",
                "is_new_arrival",
            )
        }),
        ("Timestamps", {
            "fields": (
                "server_created_on",
                "server_modified_on",
            )
        }),
    )


@admin.register(StorePolicy)
class StorePolicyAdmin(TimestampAdminMixin, admin.ModelAdmin):
    list_display = ("name", "status", "server_modified_on")
    list_filter = ("status",)
    search_fields = ("name", "shipping_policy", "return_exchange_policy")
    readonly_fields = ("server_created_on", "server_modified_on")

    fieldsets = (
        ("Policy", {
            "fields": ("name", "status"),
        }),
        ("Shipping information", {
            "fields": ("shipping_policy",),
        }),
        ("Returns and exchanges", {
            "fields": ("return_exchange_policy",),
        }),
        ("Delivery check & highlights", {
            "fields": (
                "delivery_highlights",
                "return_disclaimer",
                "estimated_delivery_min_days",
                "estimated_delivery_max_days",
                "cod_available",
                "express_available",
            ),
        }),
        ("Timestamps", {
            "fields": ("server_created_on", "server_modified_on"),
        }),
    )


class SizeChartResource(resources.ModelResource):
    class Meta:
        model = SizeChart


class SizeChartRowInline(admin.TabularInline):
    model = SizeChartRow
    extra = 1
    fields = ("size", "size_label", "order", "measurements_cm", "measurements_in", "status")
    ordering = ("order", "id")


@admin.register(SizeChart)
class SizeChartAdmin(TimestampAdminMixin, ImportExportModelAdmin):
    resource_class = SizeChartResource
    list_display = (
        "diagram_thumbnail",
        "name",
        "product",
        "category",
        "default_unit",
        "status",
        "server_modified_on",
    )
    list_display_links = ("diagram_thumbnail", "name")
    list_filter = ("status", "garment_type", "default_unit", "category")
    search_fields = ("name", "slug", "category__name", "product__product_code", "product__name")
    prepopulated_fields = {"slug": ("name",)}
    readonly_fields = ("diagram_preview", "mapped_products", "server_created_on", "server_modified_on")
    inlines = (SizeChartRowInline,)

    def diagram_thumbnail(self, obj):
        if not obj.diagram_image:
            return "-"
        return format_html(
            '<img src="{}" alt="{}" style="width:68px;height:52px;object-fit:contain;border:1px solid #e5e5e5;border-radius:4px;background:#fff;" />',
            obj.diagram_image.url,
            obj.name,
        )
    diagram_thumbnail.short_description = "Image"

    def diagram_preview(self, obj):
        if not obj.diagram_image:
            return "No image uploaded"
        return format_html(
            '<a href="{0}" target="_blank"><img src="{0}" alt="{1}" style="max-width:340px;height:auto;border:1px solid #e5e5e5;border-radius:6px;background:#fff;padding:4px;" /></a>',
            obj.diagram_image.url,
            obj.name,
        )
    diagram_preview.short_description = "Diagram preview"

    def assigned_products_count(self, obj):
        return obj.assigned_products.count()
    assigned_products_count.short_description = "Count"

    def mapped_products(self, obj):
        codes = list(obj.assigned_products.order_by("product_code").values_list("product_code", flat=True))
        return ", ".join(codes) if codes else "-"
    mapped_products.short_description = "Mapped products"

    fieldsets = (
        ("Chart details", {
            "fields": ("name", "slug", "category", "product", "mapped_products", "garment_type", "default_unit", "status"),
        }),
        ("Diagram & columns", {
            "fields": ("diagram_image", "diagram_preview", "columns", "tolerance_note"),
        }),
        ("How to measure", {
            "fields": ("notes_heading", "how_to_measure"),
        }),
        ("Timestamps", {
            "fields": ("server_created_on", "server_modified_on"),
        }),
    )


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0
    fields = ("product_name", "size", "color", "sku", "price", "mrp", "qty", "image_url")
    readonly_fields = ("product_name", "size", "color", "sku", "price", "mrp", "qty", "image_url")


@admin.register(Order)
class OrderAdmin(TimestampAdminMixin, admin.ModelAdmin):
    list_display = (
        "order_number",
        "full_name",
        "mobile",
        "city",
        "payment_method",
        "grand_total",
        "order_status",
        "server_created_on",
    )
    list_filter = ("order_status", "payment_method", "server_created_on")
    search_fields = ("order_number", "full_name", "mobile", "email", "pincode", "items__product_name", "items__sku")
    readonly_fields = ("server_created_on", "server_modified_on")
    inlines = (OrderItemInline,)

    fieldsets = (
        ("Order Details", {
            "fields": ("order_number", "user", "order_status", "payment_method", "status_note", "refund_id"),
        }),
        ("Customer & Delivery", {
            "fields": ("full_name", "mobile", "email", "address", "city", "state", "pincode"),
        }),
        ("Totals", {
            "fields": ("mrp_total", "subtotal", "discount_total", "cod_fee", "grand_total"),
        }),
        ("Timestamps", {
            "fields": ("server_created_on", "server_modified_on"),
        }),
    )


@admin.register(UserAddress)
class UserAddressAdmin(TimestampAdminMixin, admin.ModelAdmin):
    list_display = ("full_name", "mobile", "city", "state", "pincode", "user", "is_default", "server_modified_on")
    list_filter = ("is_default", "state", "city")
    search_fields = ("full_name", "mobile", "email", "address", "city", "pincode")
    readonly_fields = ("server_created_on", "server_modified_on")


@admin.register(RecentlyViewedProduct)
class RecentlyViewedProductAdmin(TimestampAdminMixin, admin.ModelAdmin):
    list_display = ("product", "user", "session_key", "viewed_at", "status")
    list_filter = ("status", "viewed_at")
    search_fields = ("product__name", "product__product_code", "session_key")
    readonly_fields = ("viewed_at", "server_created_on", "server_modified_on")


@admin.register(WishlistItem)
class WishlistItemAdmin(TimestampAdminMixin, admin.ModelAdmin):
    list_display = ("product", "size", "user", "session_key", "status", "server_modified_on")
    list_filter = ("status", "server_modified_on")
    search_fields = ("product__name", "product__product_code", "session_key", "size")
    readonly_fields = ("server_created_on", "server_modified_on")


@admin.register(ProductReview)
class ProductReviewAdmin(TimestampAdminMixin, admin.ModelAdmin):
    list_display = ("product", "reviewer_name", "rating", "title", "status", "server_created_on")
    list_filter = ("rating", "status", "server_created_on")
    search_fields = ("product__name", "product__product_code", "reviewer_name", "title", "body")
    readonly_fields = ("server_created_on", "server_modified_on")


@admin.register(ProductQuestion)
class ProductQuestionAdmin(TimestampAdminMixin, admin.ModelAdmin):
    list_display = ("product", "asker_name", "question", "status", "server_created_on")
    list_filter = ("status", "server_created_on")
    search_fields = ("product__name", "product__product_code", "asker_name", "question", "answer")
    readonly_fields = ("server_created_on", "server_modified_on")


@admin.register(Coupon)
class CouponAdmin(TimestampAdminMixin, admin.ModelAdmin):
    list_display = (
        "code",
        "discount_type",
        "discount_value",
        "min_order_amount",
        "max_discount_amount",
        "used_count",
        "usage_limit",
        "status",
    )
    list_filter = ("discount_type", "status")
    search_fields = ("code", "description")
    readonly_fields = ("used_count", "server_created_on", "server_modified_on")


# =====================================================
# PRODUCT IMAGE ADMIN
# =====================================================

@admin.register(ProductImage)
class ProductImageAdmin(TimestampAdminMixin, ImportExportModelAdmin):

    resource_class = ProductImageResource

    list_display = (
        "id",
        "product",
        "image_preview",
        "alt_text",
        "is_primary",
        "order",
        "server_created_on",
        "server_modified_on",
    )

    list_filter = (
        "is_primary",
        "product__category",
    )

    search_fields = (
        "product__name",
        "product__product_code",
        "alt_text",
    )

    autocomplete_fields = ("product",)

    ordering = ("product__name", "order")

    list_per_page = 25

    @admin.display(description="Image")
    def image_preview(self, obj):
        if obj.image:
            return format_html(
                '<img src="{}" width="50" height="50" '
                'style="object-fit:cover;border-radius:5px;" />',
                obj.image.url
            )
        return "-"


# =====================================================
# PRODUCT VARIANT ADMIN
# =====================================================

@admin.register(ProductVariant)
class ProductVariantAdmin(TimestampAdminMixin, ImportExportModelAdmin):

    resource_class = ProductVariantResource

    list_display = (
        "id",
        "product",
        "sku",
        "color",
        "size",
        "price",
        "mrp",
        "stock",
        "discount_percentage",
        "server_created_on",
        "server_modified_on",
    )

    list_filter = (
        "product__category",
        "product__brand",
        "color",
        "size__size_type",
        "size",
        "status",
    )

    search_fields = (
        "product__name",
        "product__product_code",
        "sku",
        "barcode",
        "color__name",
        "size__name",
    )

    autocomplete_fields = (
        "product",
        "color",
        "size",
    )

    ordering = ("-id",)

    list_per_page = 25

    list_select_related = (
        "product",
        "color",
        "size",
    )

    @admin.display(description="Discount %")
    def discount_percentage(self, obj):
        if obj.mrp and obj.mrp > 0:
            discount = (
                (obj.mrp - obj.price) / obj.mrp
            ) * 100

            return f"{discount:.2f}%"

        return "0%"


@admin.register(ReturnExchangeRequest)
class ReturnExchangeRequestAdmin(TimestampAdminMixin, admin.ModelAdmin):
    list_display = (
        "request_number",
        "order",
        "request_type",
        "reason",
        "exchange_size",
        "refund_mode",
        "request_status",
        "server_created_on",
    )
    list_filter = ("request_type", "request_status", "reason", "refund_mode", "status")
    search_fields = ("request_number", "order__order_number", "order__mobile", "order__full_name", "upi_id")
    readonly_fields = ("request_number", "server_created_on", "server_modified_on")
    ordering = ("-server_created_on", "-id")


@admin.register(WalletTransaction)
class WalletTransactionAdmin(TimestampAdminMixin, admin.ModelAdmin):
    list_display = (
        "user",
        "transaction_type",
        "amount",
        "source",
        "reference",
        "status",
        "server_created_on",
    )
    list_filter = ("transaction_type", "source", "status")
    search_fields = ("user__mobile", "user__email", "reference", "description")
    readonly_fields = ("server_created_on", "server_modified_on")
    ordering = ("-server_created_on", "-id")


@admin.register(StockNotification)
class StockNotificationAdmin(TimestampAdminMixin, admin.ModelAdmin):
    list_display = ("user", "product", "size", "email", "mobile", "is_notified", "server_created_on")
    list_filter = ("is_notified", "size", "status")
    search_fields = ("user__mobile", "user__email", "product__name", "product__product_code", "email", "mobile")
    readonly_fields = ("server_created_on", "server_modified_on")
    ordering = ("-server_created_on", "-id")





@admin.register(SitePage)
class SitePageAdmin(admin.ModelAdmin):
    list_display = ("title", "slug", "layout", "policy_source", "status")
    list_filter = ("layout", "status")
    search_fields = ("title", "slug")
    prepopulated_fields = {"slug": ("title",)}


@admin.register(BlogPost)
class BlogPostAdmin(admin.ModelAdmin):
    list_display = ("title", "published_on", "status")
    list_filter = ("status",)
    search_fields = ("title",)
    prepopulated_fields = {"slug": ("title",)}
