import re

from rest_framework import serializers
from django.contrib.auth import get_user_model

from .models import (
    Brand,
    Category,
    Menus,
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
    ReturnExchangeRequest,
    WalletTransaction,
)

User = get_user_model()

class SendOTPSerializer(serializers.Serializer):
    mobile = serializers.CharField(max_length=15)


class VerifyOTPSerializer(serializers.Serializer):
    mobile = serializers.CharField(max_length=15)
    otp = serializers.CharField(max_length=6, min_length=6)


class UserProfileSerializer(serializers.Serializer):
    first_name = serializers.CharField(max_length=150, required=False, allow_blank=True)
    last_name = serializers.CharField(max_length=150, required=False, allow_blank=True)
    gender = serializers.ChoiceField(
        choices=User.GENDER_CHOICES,
        required=False,
        allow_blank=True,
    )
    email = serializers.EmailField(required=False, allow_blank=True)
    mobile = serializers.CharField(max_length=15, required=False)

    def to_internal_value(self, data):
        if hasattr(data, "copy") and "gender" in data:
            data = data.copy()
            g = str(data["gender"]).strip().lower()
            data["gender"] = {"m": "male", "f": "female"}.get(g, g)
        return super().to_internal_value(data)

    def validate_mobile(self, value):
        user = self.instance
        if User.objects.filter(username=value).exclude(pk=user.pk).exists():
            raise serializers.ValidationError("This mobile number is already in use.")
        return value

    def update(self, instance, validated_data):
        user_fields = []
        for field in ("first_name", "last_name", "email"):
            if field in validated_data:
                setattr(instance, field, validated_data[field])
                user_fields.append(field)

        if "mobile" in validated_data:
            instance.username = validated_data["mobile"]
            user_fields.append("username")

        if "gender" in validated_data:
            instance.gender = validated_data["gender"]
            user_fields.append("gender")

        if user_fields:
            instance.save(update_fields=user_fields)

        return instance

    def to_representation(self, instance):
        return {
            "first_name": instance.first_name,
            "last_name": instance.last_name,
            "gender": instance.gender,
            "email": instance.email,
            "mobile": instance.username,
        }



class MenusSerializer(serializers.ModelSerializer):

    sub_menus = serializers.SerializerMethodField()

    class Meta:
        model = Menus
        fields = [
            "id",
            "name",
            "slug",
            "app_link",
            "icon",
            "menu_order",
            "parent",
            "display_on_menu",
            "image",
            "collection",
            "sub_menus",
        ]

    image = serializers.SerializerMethodField()
    collection = serializers.SerializerMethodField()

    def _category(self, obj):
        """Category (collection) that this menu entry links to, e.g. /collections/<slug>."""
        match = re.match(r"^/collections/([^/?#]+)", obj.app_link or "")
        if not match:
            return None
        lookup = self.context.get("categories_by_slug")
        if lookup is None:
            return Category.objects.filter(slug=match.group(1), status=2).first()
        return lookup.get(match.group(1))

    def get_image(self, obj):
        category = self._category(obj)
        if category is None or not category.image:
            return None
        request = self.context.get("request")
        return request.build_absolute_uri(category.image.url) if request else category.image.url

    def get_collection(self, obj):
        category = self._category(obj)
        if category is None:
            return None
        return {
            "id": category.id,
            "name": category.name,
            "slug": category.slug,
            "description": category.description,
        }

    def get_sub_menus(self, obj):
        children = self.context.get("menus_by_parent")
        menus = obj.get_sub_menus() if children is None else children.get(obj.id, [])
        return MenusSerializer(
            menus,
            many=True,
            context=self.context
        ).data


class BrandSerializer(serializers.ModelSerializer):
    class Meta:
        model = Brand
        fields = ["id", "name", "slug", "logo"]


class CategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = ["id", "name", "slug"]


class CollectionSerializer(serializers.ModelSerializer):
    """Category / collection with its image and place in the tree (for collection + sub-menu pages)."""
    parent = serializers.SlugRelatedField(slug_field="slug", read_only=True)
    image = serializers.SerializerMethodField()
    product_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = Category
        fields = ["id", "name", "slug", "description", "image", "parent", "product_count"]

    def get_image(self, obj):
        if not obj.image:
            return None
        request = self.context.get("request")
        return request.build_absolute_uri(obj.image.url) if request else obj.image.url


class ProductImageSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProductImage
        fields = ["id", "image", "alt_text", "is_primary", "order"]


class ProductVariantSerializer(serializers.ModelSerializer):
    color = serializers.CharField(source="color.name", read_only=True)
    size = serializers.CharField(source="size.name", read_only=True)
    available = serializers.SerializerMethodField()
    discount_percentage = serializers.SerializerMethodField()

    class Meta:
        model = ProductVariant
        fields = [
            "id",
            "sku",
            "color",
            "size",
            "price",
            "mrp",
            "barcode",
            "stock",
            "available",
            "discount_percentage",
        ]

    def get_available(self, obj):
        return obj.stock > 0 and obj.status == 2

    def get_discount_percentage(self, obj):
        if obj.mrp and obj.mrp > 0:
            return round(((obj.mrp - obj.price) / obj.mrp) * 100, 2)
        return 0


class SizeChartRowSerializer(serializers.ModelSerializer):
    measurements_cm = serializers.SerializerMethodField()
    measurements_in = serializers.SerializerMethodField()

    class Meta:
        model = SizeChartRow
        fields = [
            "id",
            "size_label",
            "order",
            "measurements_cm",
            "measurements_in",
        ]

    def _columns(self, obj):
        return obj.size_chart.columns if isinstance(obj.size_chart.columns, list) else []

    def _convert(self, value, factor):
        try:
            return round(float(value) * factor, 1)
        except (TypeError, ValueError):
            return value

    def get_measurements_cm(self, obj):
        cm_map = obj.measurements_cm if isinstance(obj.measurements_cm, dict) else {}
        in_map = obj.measurements_in if isinstance(obj.measurements_in, dict) else {}
        result = {}
        for col in self._columns(obj):
            if col in cm_map and cm_map[col] not in (None, ""):
                result[col] = cm_map[col]
            elif col in in_map and in_map[col] not in (None, ""):
                result[col] = self._convert(in_map[col], 2.54)
        return result

    def get_measurements_in(self, obj):
        cm_map = obj.measurements_cm if isinstance(obj.measurements_cm, dict) else {}
        in_map = obj.measurements_in if isinstance(obj.measurements_in, dict) else {}
        result = {}
        for col in self._columns(obj):
            if col in in_map and in_map[col] not in (None, ""):
                result[col] = in_map[col]
            elif col in cm_map and cm_map[col] not in (None, ""):
                result[col] = self._convert(cm_map[col], 1 / 2.54)
        return result


class SizeChartSerializer(serializers.ModelSerializer):
    category = CategorySerializer(read_only=True)
    diagram_image = serializers.SerializerMethodField()
    how_to_measure = serializers.SerializerMethodField()
    mapped_products = serializers.SerializerMethodField()
    rows = serializers.SerializerMethodField()

    class Meta:
        model = SizeChart
        fields = [
            "id",
            "name",
            "slug",
            "category",
            "garment_type",
            "tolerance_note",
            "diagram_image",
            "default_unit",
            "columns",
            "notes_heading",
            "how_to_measure",
            "mapped_products",
            "rows",
        ]

    def get_mapped_products(self, obj):
        return list(
            obj.assigned_products
            .filter(status=2)
            .order_by("product_code")
            .values_list("product_code", flat=True)
        )

    def get_diagram_image(self, obj):
        if not obj.diagram_image:
            return None
        request = self.context.get("request")
        if request:
            return request.build_absolute_uri(obj.diagram_image.url)
        return obj.diagram_image.url

    def get_how_to_measure(self, obj):
        notes = []
        for raw_line in (obj.how_to_measure or "").splitlines():
            line = raw_line.strip()
            if not line:
                continue
            if ":" in line:
                label, description = line.split(":", 1)
                notes.append({
                    "label": label.strip(),
                    "description": description.strip(),
                })
            else:
                notes.append({"label": "", "description": line})
        return notes

    def get_rows(self, obj):
        active_rows = obj.rows.filter(status=2).order_by("order", "id")
        return SizeChartRowSerializer(active_rows, many=True).data


class ProductSerializer(serializers.ModelSerializer):
    brand = BrandSerializer(read_only=True)
    category = CategorySerializer(read_only=True)
    collections = CategorySerializer(source="categories", many=True, read_only=True)
    gender = serializers.CharField(source="gender.name", read_only=True)
    images = ProductImageSerializer(many=True, read_only=True)
    variants = ProductVariantSerializer(many=True, read_only=True)
    size_chart = serializers.SerializerMethodField()
    related_colors = serializers.SerializerMethodField()

    class Meta:
        model = Product
        fields = [
            "id",
            "name",
            "slug",
            "product_code",
            "category",
            "collections",
            "brand",
            "description",
            "material",
            "gender",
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
            "is_featured",
            "is_new_arrival",
            "images",
            "variants",
            "size_chart",
            "related_colors",
        ]

    # The list endpoint serializes the whole catalogue, so everything below is computed
    # once per response and shared through the serializer context (no per-product queries).

    def _cache(self, key, build):
        store = self.context.setdefault("_product_cache", {})
        if key not in store:
            store[key] = build()
        return store[key]

    def _category_chart(self, category):
        charts = self._cache("category_charts", dict)
        if category.id not in charts:
            chart = (
                SizeChart.objects
                .filter(status=2, category_id=category.id, product__isnull=True)
                .first()
            )
            if chart is None and category.parent_id:
                chart = self._category_chart(category.parent)
            charts[category.id] = chart
        return charts[category.id]

    def _resolve_size_chart(self, obj):
        """Same precedence as SizeChart.resolve_for_product, with category lookups cached."""
        if obj.size_chart and obj.size_chart.status == 2:
            return obj.size_chart
        override = getattr(obj, "size_chart_override", None)
        if override and override.status == 2:
            return override
        return self._category_chart(obj.category) if obj.category else None

    def get_size_chart(self, obj):
        chart = self._resolve_size_chart(obj)
        if chart is None:
            return None
        return self._cache(
            ("chart", chart.id),
            lambda: SizeChartSerializer(chart, context=self.context).data,
        )

    @staticmethod
    def _color_base(code):
        """Product code without its colour suffix, or None when it has no colour siblings."""
        code = (code or "").strip()
        if "-" not in code:
            return None
        base = code.rsplit("-", 1)[0].strip()
        if len(base) < 3 or base.upper().startswith("OV-"):
            return None
        return base.upper()

    def _catalogue(self):
        return self._cache("catalogue", lambda: [
            (row, (row["product_code"] or "").upper())
            for row in Product.objects.filter(status=2)
            .order_by("product_code", "id")
            .values("id", "slug", "product_code", "name")
        ])

    def _siblings(self, base):
        return self._cache(("siblings", base), lambda: [
            row for row, code in self._catalogue() if code.startswith(f"{base}-")
        ][:12])

    def _sibling_media(self):
        """First image and price of every colour sibling needed by this response."""
        def build():
            many = isinstance(self.parent, serializers.ListSerializer)
            products = self.parent.instance if many else [self.instance]
            bases = {self._color_base(p.product_code) for p in products} - {None}
            ids = {row["id"] for base in bases for row in self._siblings(base)}
            images, prices = {}, {}
            # Active rows win over inactive ones, then the usual display order.
            for image in sorted(
                ProductImage.objects.filter(product_id__in=ids),
                key=lambda i: (i.status != 2, i.order, i.id),
            ):
                images.setdefault(image.product_id, image)
            for variant in sorted(
                ProductVariant.objects.filter(product_id__in=ids),
                key=lambda v: (v.status != 2, v.id),
            ):
                prices.setdefault(variant.product_id, str(variant.price))
            return images, prices
        return self._cache("sibling_media", build)

    def get_related_colors(self, obj):
        base = self._color_base(obj.product_code)
        if base is None:
            return []
        siblings = self._siblings(base)
        if len(siblings) < 2:
            return []
        images, prices = self._sibling_media()
        request = self.context.get("request")
        results = []
        for sib in siblings:
            image = images.get(sib["id"])
            image_url = ""
            if image and image.image:
                image_url = request.build_absolute_uri(image.image.url) if request else image.image.url
            results.append({
                "slug": sib["slug"],
                "product_code": sib["product_code"] or "",
                "name": sib["name"],
                "price": prices.get(sib["id"], "0"),
                "image_url": image_url,
                "is_current": sib["id"] == obj.id,
            })
        return results


class StorePolicySerializer(serializers.ModelSerializer):
    class Meta:
        model = StorePolicy
        fields = [
            "id",
            "name",
            "shipping_policy",
            "return_exchange_policy",
            "delivery_highlights",
            "return_disclaimer",
            "estimated_delivery_min_days",
            "estimated_delivery_max_days",
            "cod_available",
            "express_available",
        ]


class OrderItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = OrderItem
        fields = [
            "id",
            "product_slug",
            "product_name",
            "sku",
            "size",
            "color",
            "image_url",
            "price",
            "mrp",
            "qty",
        ]


class OrderSerializer(serializers.ModelSerializer):
    items = OrderItemSerializer(many=True, read_only=True)
    payment_label = serializers.CharField(source="get_payment_method_display", read_only=True)
    status_label = serializers.CharField(source="get_order_status_display", read_only=True)

    class Meta:
        model = Order
        fields = [
            "id",
            "order_number",
            "full_name",
            "mobile",
            "email",
            "address",
            "city",
            "state",
            "pincode",
            "payment_method",
            "payment_label",
            "order_status",
            "status_label",
            "status_note",
            "refund_id",
            "subtotal",
            "mrp_total",
            "discount_total",
            "coupon_code",
            "coupon_discount",
            "wallet_amount",
            "cod_fee",
            "grand_total",
            "server_created_on",
            "server_modified_on",
            "items",
        ]


class UserAddressSerializer(serializers.ModelSerializer):
    class Meta:
        model = UserAddress
        fields = [
            "id",
            "full_name",
            "mobile",
            "email",
            "address",
            "city",
            "state",
            "pincode",
            "is_default",
            "address_type",
            "server_modified_on",
        ]


def _serialize_product_summary(product, request=None):
    first_image = product.images.filter(status=2).order_by("order", "id").first() or product.images.order_by("order", "id").first()
    image_url = ""
    if first_image and first_image.image:
        image_url = request.build_absolute_uri(first_image.image.url) if request else first_image.image.url
    first_variant = product.variants.filter(status=2).order_by("id").first() or product.variants.order_by("id").first()
    price = first_variant.price if first_variant else 0
    mrp = first_variant.mrp if first_variant and first_variant.mrp else price
    discount = round(((float(mrp) - float(price)) / float(mrp)) * 100) if float(mrp) > float(price) else 0
    return {
        "product_slug": product.slug,
        "product_name": product.name,
        "product_code": product.product_code or "",
        "category_name": product.category.name if product.category else "",
        "price": str(price),
        "mrp": str(mrp),
        "discount_percentage": discount,
        "image_url": image_url,
    }


class RecentlyViewedProductSerializer(serializers.ModelSerializer):
    product_slug = serializers.SerializerMethodField()
    product_name = serializers.SerializerMethodField()
    product_code = serializers.SerializerMethodField()
    category_name = serializers.SerializerMethodField()
    price = serializers.SerializerMethodField()
    mrp = serializers.SerializerMethodField()
    discount_percentage = serializers.SerializerMethodField()
    image_url = serializers.SerializerMethodField()

    class Meta:
        model = RecentlyViewedProduct
        fields = [
            "id",
            "product_slug",
            "product_name",
            "product_code",
            "category_name",
            "price",
            "mrp",
            "discount_percentage",
            "image_url",
            "viewed_at",
        ]

    def _summary(self, obj):
        return _serialize_product_summary(obj.product, self.context.get("request"))

    def get_product_slug(self, obj):
        return obj.product.slug

    def get_product_name(self, obj):
        return obj.product.name

    def get_product_code(self, obj):
        return obj.product.product_code or ""

    def get_category_name(self, obj):
        return obj.product.category.name if obj.product.category else ""

    def get_price(self, obj):
        return self._summary(obj)["price"]

    def get_mrp(self, obj):
        return self._summary(obj)["mrp"]

    def get_discount_percentage(self, obj):
        return self._summary(obj)["discount_percentage"]

    def get_image_url(self, obj):
        return self._summary(obj)["image_url"]


class WishlistItemSerializer(serializers.ModelSerializer):
    product_slug = serializers.SerializerMethodField()
    product_name = serializers.SerializerMethodField()
    product_code = serializers.SerializerMethodField()
    category_name = serializers.SerializerMethodField()
    price = serializers.SerializerMethodField()
    mrp = serializers.SerializerMethodField()
    discount_percentage = serializers.SerializerMethodField()
    image_url = serializers.SerializerMethodField()

    class Meta:
        model = WishlistItem
        fields = [
            "id",
            "product_slug",
            "product_name",
            "product_code",
            "category_name",
            "size",
            "price",
            "mrp",
            "discount_percentage",
            "image_url",
            "server_modified_on",
        ]

    def _summary(self, obj):
        return _serialize_product_summary(obj.product, self.context.get("request"))

    def get_product_slug(self, obj):
        return obj.product.slug

    def get_product_name(self, obj):
        return obj.product.name

    def get_product_code(self, obj):
        return obj.product.product_code or ""

    def get_category_name(self, obj):
        return obj.product.category.name if obj.product.category else ""

    def get_price(self, obj):
        return self._summary(obj)["price"]

    def get_mrp(self, obj):
        return self._summary(obj)["mrp"]

    def get_discount_percentage(self, obj):
        return self._summary(obj)["discount_percentage"]

    def get_image_url(self, obj):
        return self._summary(obj)["image_url"]


class ProductReviewSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProductReview
        fields = [
            "id",
            "reviewer_name",
            "rating",
            "title",
            "body",
            "server_created_on",
        ]


class ProductQuestionSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProductQuestion
        fields = [
            "id",
            "asker_name",
            "question",
            "answer",
            "server_created_on",
        ]


class ReturnExchangeRequestSerializer(serializers.ModelSerializer):
    order_number = serializers.CharField(source="order.order_number", read_only=True)
    product_name = serializers.SerializerMethodField()
    product_slug = serializers.SerializerMethodField()
    image_url = serializers.SerializerMethodField()
    current_size = serializers.SerializerMethodField()
    request_type_label = serializers.CharField(source="get_request_type_display", read_only=True)
    reason_label = serializers.CharField(source="get_reason_display", read_only=True)
    refund_mode_label = serializers.CharField(source="get_refund_mode_display", read_only=True)
    status_label = serializers.CharField(source="get_request_status_display", read_only=True)

    class Meta:
        model = ReturnExchangeRequest
        fields = [
            "id",
            "request_number",
            "order_number",
            "order_item",
            "product_name",
            "product_slug",
            "image_url",
            "current_size",
            "request_type",
            "request_type_label",
            "reason",
            "reason_label",
            "exchange_size",
            "refund_mode",
            "refund_mode_label",
            "upi_id",
            "comments",
            "request_status",
            "status_label",
            "admin_note",
            "server_created_on",
            "server_modified_on",
        ]

    def _item(self, obj):
        if obj.order_item:
            return obj.order_item
        return obj.order.items.first()

    def get_product_name(self, obj):
        item = self._item(obj)
        return item.product_name if item else ""

    def get_product_slug(self, obj):
        item = self._item(obj)
        return item.product_slug if item else ""

    def get_image_url(self, obj):
        item = self._item(obj)
        return item.image_url if item else ""

    def get_current_size(self, obj):
        item = self._item(obj)
        return item.size if item else ""


class WalletTransactionSerializer(serializers.ModelSerializer):
    transaction_type_label = serializers.CharField(source="get_transaction_type_display", read_only=True)
    source_label = serializers.CharField(source="get_source_display", read_only=True)

    class Meta:
        model = WalletTransaction
        fields = [
            "id",
            "transaction_type",
            "transaction_type_label",
            "amount",
            "source",
            "source_label",
            "reference",
            "description",
            "server_created_on",
        ]


