from decimal import Decimal, InvalidOperation
import re
import secrets

from datetime import timedelta
from django.contrib.auth.hashers import make_password
from django.db import models, transaction, IntegrityError
from django.utils import timezone
from django.core.cache import cache
from django.contrib.auth.hashers import make_password,check_password
from .models import *
from django.contrib.auth import get_user_model
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from .serializers import *
from rest_framework.exceptions import AuthenticationFailed
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.exceptions import InvalidToken, TokenError
from rest_framework.permissions import AllowAny
from rest_framework.generics import ListAPIView, RetrieveAPIView
from rest_framework.pagination import LimitOffsetPagination


class OptionalJWTAuthentication(JWTAuthentication):
    def authenticate(self, request):
        try:
            return super().authenticate(request)
        except (InvalidToken, TokenError, AuthenticationFailed):
            return None

User = get_user_model()


def generate_auto_password():
    return secrets.token_urlsafe(32)

class SendOTPAPIView(APIView):
    permission_classes = [AllowAny]
    def post(self, request):
        # import ipdb; ipdb.set_trace()

        serializer = SendOTPSerializer(data=request.data)

        if not serializer.is_valid():
            return Response(
                serializer.errors,
                status=status.HTTP_400_BAD_REQUEST
            )

        mobile = serializer.validated_data["mobile"]

        try:
            with transaction.atomic():

                user, created = User.objects.get_or_create(
                    username=mobile,
                    defaults={
                        "password": generate_auto_password()
                    }
                )

                otp = str(secrets.randbelow(900000) + 100000)

                # Invalidate previous OTPs
                CustomerOTP.objects.filter(
                    mobile=user,
                    is_verified=False
                ).update(expires_on=timezone.now())

                CustomerOTP.objects.create(
                    mobile=user,
                    otp=make_password('123456'),
                    expires_on=timezone.now() + timedelta(minutes=5)
                )

                # Send SMS
                # send_sms(mobile, otp)

                return Response({
                    "success": True,
                    "message": "OTP sent successfully",
                    "mobile": mobile
                }, status=status.HTTP_200_OK)

        except IntegrityError:
            return Response({
                "success": False,
                "message": "Unable to create customer account."
            }, status=status.HTTP_400_BAD_REQUEST)





class VerifyOTPAPIView(APIView):
    permission_classes = [AllowAny]
    def post(self, request):

        serializer = VerifyOTPSerializer(data=request.data)

        if not serializer.is_valid():
            return Response(
                serializer.errors,
                status=status.HTTP_400_BAD_REQUEST
            )

        mobile = serializer.validated_data["mobile"]
        entered_otp = serializer.validated_data["otp"]

        try:
            with transaction.atomic():

                user = User.objects.filter(
                    username=mobile
                ).first()

                if user is None:
                    return Response({
                        "success": False,
                        "message": "Mobile number not registered."
                    }, status=status.HTTP_404_NOT_FOUND)

                customer_otp = CustomerOTP.objects.select_for_update().filter(
                    mobile=user,
                    is_verified=False
                ).order_by("-id").first()

                if customer_otp is None:
                    return Response({
                        "success": False,
                        "message": "OTP not found. Please request a new OTP."
                    }, status=status.HTTP_400_BAD_REQUEST)

                # if customer_otp.expires_on <= timezone.now():
                #     return Response({
                #         "success": False,
                #         "message": "OTP expired. Please request a new OTP."
                #     }, status=status.HTTP_400_BAD_REQUEST)

                if customer_otp.attempts >= 5:
                    return Response({
                        "success": False,
                        "message": "Maximum OTP attempts exceeded."
                    }, status=status.HTTP_400_BAD_REQUEST)

                if not check_password(entered_otp, customer_otp.otp):
                    # import ipdb; ipdb.set_trace()
                    customer_otp.attempts += 1
                    customer_otp.save(update_fields=["attempts"])

                    return Response({
                        "success": False,
                        "message": "Invalid OTP.",
                        "remaining_attempts": 5 - customer_otp.attempts
                    }, status=status.HTTP_400_BAD_REQUEST)

                # OTP successfully verified
                customer_otp.is_verified = True
                customer_otp.save(update_fields=["is_verified"])

                user.last_login = timezone.now()
                user.save(update_fields=["last_login"])

                # Merge guest wishlist & recently viewed items into user account if session_key provided
                guest_session = str(
                    request.data.get("session_key") or request.headers.get("X-Session-Key", "")
                ).strip()[:120]
                if guest_session:
                    for item in WishlistItem.objects.filter(session_key=guest_session, status=2):
                        WishlistItem.objects.update_or_create(
                            user=user,
                            session_key="",
                            product=item.product,
                            defaults={"size": item.size, "status": 2},
                        )
                        item.status = 1
                        item.save(update_fields=["status"])
                    for view in RecentlyViewedProduct.objects.filter(session_key=guest_session, status=2):
                        RecentlyViewedProduct.objects.update_or_create(
                            user=user,
                            session_key="",
                            product=view.product,
                            defaults={"status": 2},
                        )
                        view.status = 1
                        view.save(update_fields=["status"])

                # Generate JWT tokens
                refresh = RefreshToken.for_user(user)

                return Response({
                    "success": True,
                    "message": "Login successfully.",
                    "mobile": mobile,
                    "access": str(refresh.access_token),
                    "refresh": str(refresh)
                }, status=status.HTTP_200_OK)

        except Exception as e:
            return Response({
                "success": False,
                "message": "Something went wrong."
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class LogoutAPIView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        refresh_token = request.data.get("refresh") or request.data.get("refresh_token")
        if not refresh_token:
            return Response({
                "success": False,
                "message": "Refresh token is required."
            }, status=status.HTTP_400_BAD_REQUEST)

        try:
            RefreshToken(refresh_token).blacklist()
        except (TokenError, InvalidToken):
            return Response({
                "success": False,
                "message": "Invalid or expired refresh token."
            }, status=status.HTTP_400_BAD_REQUEST)

        return Response({
            "success": True,
            "message": "Logout successful."
        }, status=status.HTTP_200_OK)


PROFILE_OTP_TTL = 300


def _profile_otp_key(user, field, value):
    return f"profile-otp:{user.pk}:{field}:{value}"


class ProfileSendOTPAPIView(APIView):
    """Send an OTP to a new email/mobile before it can be saved on the profile."""

    def post(self, request):
        field = str(request.data.get("field", "")).strip().lower()
        value = str(request.data.get("value", "")).strip()
        if field not in ("email", "mobile") or not value:
            return Response({"success": False, "message": "Field and value are required."},
                            status=status.HTTP_400_BAD_REQUEST)
        serializer = UserProfileSerializer(request.user, data={field: value}, partial=True)
        serializer.is_valid(raise_exception=True)

        # Static OTP while no SMS/email gateway is wired up (matches login flow).
        otp = "123456"
        cache.set(_profile_otp_key(request.user, field, value),
                  {"otp": make_password(otp), "attempts": 0}, PROFILE_OTP_TTL)
        return Response({"success": True, "message": f"OTP sent to your {field}."})


class ProfileAPIView(APIView):
    def get(self, request):
        serializer = UserProfileSerializer(request.user)
        return Response({
            "success": True,
            "profile": serializer.data,
        }, status=status.HTTP_200_OK)

    def patch(self, request):
        data = request.data
        user = request.user
        current = {"email": user.email or "", "mobile": user.username}
        for field in ("email", "mobile"):
            new_value = str(data.get(field, current[field])).strip()
            if field in data and new_value != current[field]:
                key = _profile_otp_key(user, field, new_value)
                entry = cache.get(key)
                otp = str(data.get("otp", "")).strip()
                if not entry:
                    return Response({"success": False, "message": "OTP expired or not requested. Please request a new OTP."},
                                    status=status.HTTP_400_BAD_REQUEST)
                if entry["attempts"] >= 5:
                    return Response({"success": False, "message": "Maximum OTP attempts exceeded."},
                                    status=status.HTTP_400_BAD_REQUEST)
                if not check_password(otp, entry["otp"]):
                    entry["attempts"] += 1
                    cache.set(key, entry, PROFILE_OTP_TTL)
                    return Response({"success": False, "message": "Invalid OTP."},
                                    status=status.HTTP_400_BAD_REQUEST)
                cache.delete(key)

        serializer = UserProfileSerializer(user, data=data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()

        return Response({
            "success": True,
            "message": "Profile updated successfully.",
            "profile": serializer.data,
        }, status=status.HTTP_200_OK)


class ProfileDeactivateAPIView(APIView):
    def post(self, request):
        user = request.user
        user.is_active = False
        user.save(update_fields=["is_active"])
        refresh_token = request.data.get("refresh")
        if refresh_token:
            try:
                RefreshToken(refresh_token).blacklist()
            except (TokenError, InvalidToken):
                pass
        return Response({"success": True, "message": "Account deactivated."})


class MenusAPIView(ListAPIView):

    serializer_class = MenusSerializer
    permission_classes = [AllowAny]

    def get_serializer_context(self):
        context = super().get_serializer_context()
        # one query for every collection instead of one per menu entry
        context["categories_by_slug"] = {
            category.slug: category for category in Category.objects.filter(status=2)
        }
        # one query for the whole menu tree instead of one per menu entry
        children = {}
        for menu in Menus.objects.filter(parent__isnull=False, status=2).order_by("menu_order", "id"):
            children.setdefault(menu.parent_id, []).append(menu)
        context["menus_by_parent"] = children
        return context

    def get_queryset(self):
        return (
            Menus.objects
            .filter(parent__isnull=True, status=2)
            .prefetch_related("group")
            .order_by("menu_order")
        )


class CategoryListAPIView(ListAPIView):
    """Collections (categories) with image. ?parent=<slug> for children, ?parent=root for top level."""
    serializer_class = CollectionSerializer
    permission_classes = [AllowAny]

    def get_queryset(self):
        queryset = (
            Category.objects
            .filter(status=2)
            .select_related("parent")
            .annotate(
                product_count=models.Count(
                    "collection_products",
                    filter=models.Q(collection_products__status=2),
                    distinct=True,
                )
            )
            .order_by("name")
        )
        parent = str(self.request.query_params.get("parent", "")).strip()
        if parent == "root":
            queryset = queryset.filter(parent__isnull=True)
        elif parent:
            queryset = queryset.filter(parent__slug=parent)
        return queryset


class CategoryDetailAPIView(RetrieveAPIView):
    serializer_class = CollectionSerializer
    permission_classes = [AllowAny]
    lookup_field = "slug"

    def get_queryset(self):
        return (
            Category.objects
            .filter(status=2)
            .select_related("parent")
            .annotate(
                product_count=models.Count(
                    "collection_products",
                    filter=models.Q(collection_products__status=2),
                    distinct=True,
                )
            )
        )


class ProductPagination(LimitOffsetPagination):
    # No default_limit: the list stays a plain array (as before) unless ?limit= is sent.
    default_limit = None
    max_limit = 200


def _category_ids(value):
    """Ids of the category matching slug/name plus every sub-category under it."""
    roots = Category.objects.filter(
        models.Q(slug__iexact=value) | models.Q(name__iexact=value), status=2
    )
    ids = set(roots.values_list("id", flat=True))
    frontier = set(ids)
    while frontier:
        frontier = set(
            Category.objects.filter(parent_id__in=frontier, status=2).values_list("id", flat=True)
        ) - ids
        ids |= frontier
    return ids


class ProductListAPIView(ListAPIView):
    serializer_class = ProductSerializer
    permission_classes = [AllowAny]

    pagination_class = ProductPagination

    def get_queryset(self):
        queryset = (
            Product.objects
            .filter(status=2)
            .select_related("category", "brand", "gender", "size_chart", "size_chart_override")
            .prefetch_related(
                "images", "variants", "variants__color", "variants__size", "categories",
            )
            .order_by("-is_featured", "-id")
        )
        params = self.request.query_params

        # ?category=<slug or name> : the collection itself plus every sub-collection under it
        category = str(params.get("category", "")).strip()
        if category:
            ids = _category_ids(category)
            queryset = queryset.filter(
                models.Q(category_id__in=ids) | models.Q(categories__id__in=ids)
            ).distinct()

        if str(params.get("new_arrival", "")).lower() in ("1", "true", "yes"):
            queryset = queryset.filter(is_new_arrival=True)
        if str(params.get("featured", "")).lower() in ("1", "true", "yes"):
            queryset = queryset.filter(is_featured=True)
        if str(params.get("sale", "")).lower() in ("1", "true", "yes"):
            queryset = queryset.filter(
                variants__status=2, variants__mrp__gt=models.F("variants__price")
            ).distinct()
        search = str(params.get("q", "")).strip()
        if search:
            tokens = [t for t in re.split(r"\s+", search) if t][:6]
            for token in tokens:
                queryset = queryset.filter(
                    models.Q(name__icontains=token)
                    | models.Q(product_code__icontains=token)
                    | models.Q(description__icontains=token)
                    | models.Q(category__name__icontains=token)
                    | models.Q(brand__name__icontains=token)
                    | models.Q(gender__name__icontains=token)
                    | models.Q(material__icontains=token)
                    | models.Q(fit__icontains=token)
                    | models.Q(pattern__icontains=token)
                    | models.Q(occasion__icontains=token)
                    | models.Q(sleeves__icontains=token)
                    | models.Q(variants__color__name__icontains=token)
                    | models.Q(variants__size__name__iexact=token)
                    | models.Q(variants__sku__icontains=token)
                )
            queryset = queryset.distinct()

        min_price = str(params.get("min_price", "")).strip()
        max_price = str(params.get("max_price", "")).strip()
        price_q = models.Q()
        for raw, lookup in ((min_price, "variants__price__gte"), (max_price, "variants__price__lte")):
            if raw:
                try:
                    price_q &= models.Q(**{lookup: Decimal(raw)})
                except InvalidOperation:
                    pass
        if price_q:
            # one filter() call => the same variant must satisfy both bounds
            queryset = queryset.filter(models.Q(variants__status=2) & price_q).distinct()

        min_discount = str(params.get("min_discount", "")).strip()
        if min_discount:
            try:
                pct = Decimal(min_discount)
                if pct > 0:
                    factor = (Decimal("100") - pct) / Decimal("100")
                    queryset = queryset.filter(
                        variants__status=2,
                        variants__mrp__gt=0,
                        variants__price__lte=models.F("variants__mrp") * factor,
                    ).distinct()
            except InvalidOperation:
                pass

        if str(params.get("include_out_of_stock", "")).lower() not in ("1", "true", "yes"):
            pass  # All active products default to in-stock; param ready for stock gating.

        for param, lookup in (
            ("brand", "brand__name__icontains"),
            ("gender", "gender__name__icontains"),
            ("size", "variants__size__name__iexact"),
            ("fit", "fit__icontains"),
            ("pattern", "pattern__icontains"),
            ("material", "material__icontains"),
            ("occasion", "occasion__icontains"),
            ("sleeves", "sleeves__icontains"),
        ):
            raw = str(params.get(param, "")).strip()
            if raw:
                values = [v.strip() for v in raw.split(",") if v.strip()]
                if values:
                    q_obj = models.Q()
                    for val in values:
                        q_obj |= models.Q(**{lookup: val})
                    queryset = queryset.filter(q_obj).distinct()

        raw_color = str(params.get("color", "")).strip()
        if raw_color:
            color_values = [v.strip() for v in raw_color.split(",") if v.strip()]
            if color_values:
                color_q = models.Q()
                for val in color_values:
                    color_q |= models.Q(variants__color__name__icontains=val)
                    if val.lower() == "off white":
                        color_q |= models.Q(variants__color__name__icontains="off-white")
                    elif val.lower() == "off-white":
                        color_q |= models.Q(variants__color__name__icontains="off white")
                    elif val.lower() == "multicolor":
                        color_q |= models.Q(variants__color__name__icontains="multi-color")
                queryset = queryset.filter(color_q).exclude(
                    variants__color__name__icontains="lenses"
                ).distinct()

        ordering = str(params.get("ordering", "featured")).strip().lower()
        if ordering == "price_asc":
            queryset = queryset.annotate(sort_price=models.Min("variants__price")).order_by("sort_price", "-id")
        elif ordering == "price_desc":
            queryset = queryset.annotate(sort_price=models.Min("variants__price")).order_by("-sort_price", "-id")
        elif ordering == "newest":
            queryset = queryset.order_by("-is_new_arrival", "-server_created_on", "-id")
        else:
            queryset = queryset.order_by("-is_featured", "-id")

        return queryset


class ProductFacetsAPIView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        active_products = Product.objects.filter(status=2)
        active_variants = ProductVariant.objects.filter(status=2, product__status=2)
        # ?category=<slug> limits every option list to what that collection really contains
        category = str(request.query_params.get("category", "")).strip()
        if category:
            ids = _category_ids(category)
            active_products = active_products.filter(
                models.Q(category_id__in=ids) | models.Q(categories__id__in=ids)
            ).distinct()
            active_variants = active_variants.filter(product__in=active_products)

        def distinct_values(qs, field):
            return sorted(
                {str(v).strip() for v in qs.exclude(**{f"{field}__isnull": True}).values_list(field, flat=True) if str(v).strip()}
            )

        BASE_PRODUCT_COLORS = (
            "Beige", "Black", "Blue", "Brown", "Burgundy", "Charcoal", "Cream",
            "Ecru", "Green", "Grey", "Ivory", "Khaki", "Lilac", "Maroon",
            "Multicolor", "Mustard", "Navy", "Off White", "Olive", "Orange",
            "Peach", "Pink", "Purple", "Red", "Rust", "Sand", "Sky Blue",
            "Teal", "White", "Yellow",
        )
        raw_color_names = [
            str(v).strip()
            for v in active_variants.exclude(color__name__isnull=True)
            .exclude(color__name__startswith="*")
            .exclude(color__name__icontains="lenses")
            .exclude(color__name__icontains="frame:")
            .values_list("color__name", flat=True)
            .distinct()
            if str(v).strip()
        ]
        clean_colors = []
        for base in BASE_PRODUCT_COLORS:
            needle = base.lower()
            if any(
                needle in name.lower() or (base == "Off White" and "off-white" in name.lower())
                for name in raw_color_names
            ):
                clean_colors.append(base)

        return Response(
            {
                "brands": distinct_values(active_products, "brand__name"),
                "genders": distinct_values(active_products, "gender__name"),
                "colors": clean_colors,
                "sizes": [
                    name for name, _order in sorted(
                        {(n, o) for n, o in active_variants.values_list("size__name", "size__order") if n},
                        key=lambda pair: (pair[1], pair[0]),
                    )
                    if name
                ],
                "fits": distinct_values(active_products, "fit"),
                "patterns": distinct_values(active_products, "pattern"),
                "materials": distinct_values(active_products, "material"),
                "occasions": distinct_values(active_products, "occasion"),
                "sleeves": distinct_values(active_products, "sleeves"),
            },
            status=status.HTTP_200_OK,
        )


class ProductDetailAPIView(RetrieveAPIView):
    serializer_class = ProductSerializer
    permission_classes = [AllowAny]
    lookup_field = "slug"

    def get_queryset(self):
        return (
            Product.objects
            .filter(status=2)
            .select_related("category", "brand", "gender")
            .prefetch_related("images", "variants", "variants__color", "variants__size")
        )


class StorePolicyAPIView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        policy = StorePolicy.objects.filter(status=2).first()
        if policy is None:
            return Response(
                {"detail": "Store policies have not been configured."},
                status=status.HTTP_404_NOT_FOUND,
            )
        return Response(StorePolicySerializer(policy).data, status=status.HTTP_200_OK)


def _add_working_days(start_date, working_days):
    current = start_date
    added = 0
    while added < working_days:
        current += timedelta(days=1)
        if current.weekday() != 6:  # Skip Sundays
            added += 1
    return current


class CheckPincodeAPIView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        pincode = str(request.query_params.get("pincode", "")).strip()
        if not re.fullmatch(r"[1-9]\d{5}", pincode):
            return Response(
                {"detail": "Please enter a valid 6-digit PIN code."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        policy = StorePolicy.objects.filter(status=2).first()
        min_days = policy.estimated_delivery_min_days if policy else 3
        max_days = max(policy.estimated_delivery_max_days if policy else 5, min_days)
        cod_available = policy.cod_available if policy else True
        express_available = policy.express_available if policy else True

        today = timezone.localdate()
        estimated_from = _add_working_days(today, min_days)
        estimated_to = _add_working_days(today, max_days)

        from_label = estimated_from.strftime("%a, %d %b")
        to_label = estimated_to.strftime("%a, %d %b")
        date_range = from_label if min_days == max_days else f"{from_label} – {to_label}"

        return Response(
            {
                "pincode": pincode,
                "serviceable": True,
                "min_days": min_days,
                "max_days": max_days,
                "estimated_from": estimated_from.isoformat(),
                "estimated_to": estimated_to.isoformat(),
                "delivery_message": f"Estimated delivery by {date_range}",
                "cod_available": cod_available,
                "express_available": express_available,
            },
            status=status.HTTP_200_OK,
        )


class SizeChartListAPIView(ListAPIView):
    serializer_class = SizeChartSerializer
    permission_classes = [AllowAny]

    def get_queryset(self):
        queryset = (
            SizeChart.objects
            .filter(status=2)
            .select_related("category", "product")
            .prefetch_related("rows")
            .order_by("name", "id")
        )
        category_slug = str(self.request.query_params.get("category", "")).strip()
        if category_slug:
            queryset = queryset.filter(category__slug=category_slug)
        return queryset


class ProductSizeChartAPIView(APIView):
    permission_classes = [AllowAny]

    def get(self, request, slug):
        product = (
            Product.objects
            .filter(status=2, slug=slug)
            .select_related("category", "category__parent")
            .first()
        )
        if product is None:
            return Response(
                {"detail": "Product not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        chart = SizeChart.resolve_for_product(product)
        if chart is None:
            return Response(
                {"detail": "Size chart is not configured for this product."},
                status=status.HTTP_404_NOT_FOUND,
            )
        return Response(
            SizeChartSerializer(chart, context={"request": request}).data,
            status=status.HTTP_200_OK,
        )


def _to_decimal(value, default=Decimal("0")):
    try:
        return Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        return default


class OrderListCreateAPIView(APIView):
    authentication_classes = [OptionalJWTAuthentication]
    permission_classes = [AllowAny]

    def get(self, request):
        queryset = Order.objects.filter(status=2).prefetch_related("items").order_by("-server_created_on", "-id")
        if request.user and request.user.is_authenticated:
            queryset = queryset.filter(models.Q(user=request.user) | models.Q(mobile=getattr(request.user, "mobile", "")))
        mobile = str(request.query_params.get("mobile", "")).strip()
        if mobile:
            queryset = queryset.filter(mobile=mobile)
        status_filter = str(request.query_params.get("status", "")).strip().lower()
        if status_filter and status_filter != "all":
            queryset = queryset.filter(order_status=status_filter)
        search = str(request.query_params.get("search", "")).strip()
        if search:
            queryset = queryset.filter(
                models.Q(order_number__icontains=search)
                | models.Q(items__product_name__icontains=search)
                | models.Q(items__sku__icontains=search)
            ).distinct()
        return Response(OrderSerializer(queryset, many=True).data, status=status.HTTP_200_OK)

    @transaction.atomic
    def post(self, request):
        if not (request.user and request.user.is_authenticated):
            return Response(
                {"detail": "Please verify your mobile number with OTP to place your order."},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        data = request.data if isinstance(request.data, dict) else {}
        raw_items = data.get("items")
        if not isinstance(raw_items, list) or len(raw_items) == 0:
            return Response(
                {"detail": "At least one order item is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        full_name = str(data.get("full_name", "")).strip()
        mobile = str(data.get("mobile", "")).strip()
        pincode = str(data.get("pincode", "")).strip()
        address = str(data.get("address", "")).strip()
        city = str(data.get("city", "")).strip()
        if not full_name or not mobile or not pincode or not address or not city:
            return Response(
                {"detail": "Full name, mobile, PIN code, address, and city are required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        payment_method = str(data.get("payment_method", "upi")).strip().lower()
        if payment_method not in ("upi", "cod"):
            payment_method = "upi"

        cod_fee = Decimal("99.00") if payment_method == "cod" else Decimal("0.00")
        subtotal = Decimal("0.00")
        mrp_total = Decimal("0.00")
        item_objects = []

        for raw in raw_items:
            if not isinstance(raw, dict):
                continue
            slug = str(raw.get("slug") or raw.get("product_slug") or raw.get("id") or "").strip()
            product = Product.objects.filter(slug=slug, status=2).first() if slug else None
            qty = max(1, int(raw.get("qty") or 1))
            price = _to_decimal(raw.get("price"))
            mrp = max(_to_decimal(raw.get("mrp"), price), price)
            subtotal += price * qty
            mrp_total += mrp * qty

            color_name = str(raw.get("color", "")).strip()
            if not color_name and product is not None:
                first_variant = product.variants.select_related("color").first()
                if first_variant and first_variant.color:
                    color_name = first_variant.color.name

            item_objects.append(
                OrderItem(
                    product=product,
                    product_slug=slug or (product.slug if product else ""),
                    product_name=str(raw.get("name") or (product.name if product else "Product")).strip(),
                    sku=str(raw.get("sku") or (product.product_code if product else "")).strip(),
                    size=str(raw.get("size") or "").strip(),
                    color=color_name,
                    image_url=str(raw.get("image") or raw.get("image_url") or "").strip(),
                    price=price,
                    mrp=mrp,
                    qty=qty,
                )
            )

        if not item_objects:
            return Response(
                {"detail": "No valid order items provided."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        discount_total = max(Decimal("0.00"), mrp_total - subtotal)
        coupon_code_raw = str(data.get("coupon_code", "")).strip().upper()
        coupon_obj = None
        coupon_discount = Decimal("0.00")
        applied_coupon_code = ""
        if coupon_code_raw:
            coupon_obj = Coupon.objects.select_for_update().filter(code__iexact=coupon_code_raw, status=2).first()
            if coupon_obj is None:
                return Response({"detail": "Invalid coupon code."}, status=status.HTTP_400_BAD_REQUEST)
            coupon_discount, coupon_err = coupon_obj.calculate_discount(subtotal)
            if coupon_err:
                return Response({"detail": coupon_err}, status=status.HTTP_400_BAD_REQUEST)
            applied_coupon_code = coupon_obj.code

        payable_before_wallet = max(Decimal("0.00"), subtotal - coupon_discount) + cod_fee
        use_wallet = bool(data.get("use_wallet"))
        wallet_used = Decimal("0.00")
        order_user = request.user if request.user and request.user.is_authenticated else None
        if use_wallet and order_user is not None:
            wallet_txns = WalletTransaction.objects.filter(user=order_user, status=2)
            total_credits = sum(
                (t.amount for t in wallet_txns if t.transaction_type == "credit"),
                Decimal("0.00"),
            )
            total_debits = sum(
                (t.amount for t in wallet_txns if t.transaction_type == "debit"),
                Decimal("0.00"),
            )
            available_balance = max(Decimal("0.00"), total_credits - total_debits)
            wallet_used = min(available_balance, payable_before_wallet).quantize(Decimal("0.01"))

        grand_total = max(Decimal("0.00"), payable_before_wallet - wallet_used)
        order_number = f"FD-{secrets.randbelow(900000) + 100000}"
        while Order.objects.filter(order_number=order_number).exists():
            order_number = f"FD-{secrets.randbelow(900000) + 100000}"

        order = Order.objects.create(
            order_number=order_number,
            user=order_user,
            full_name=full_name,
            mobile=mobile,
            email=str(data.get("email", "")).strip(),
            address=address,
            city=city,
            state=str(data.get("state", "")).strip(),
            pincode=pincode,
            payment_method=payment_method,
            order_status="confirmed",
            subtotal=subtotal,
            mrp_total=mrp_total,
            discount_total=discount_total,
            coupon_code=applied_coupon_code,
            coupon_discount=coupon_discount,
            wallet_amount=wallet_used,
            cod_fee=cod_fee,
            grand_total=grand_total,
            status_note=f"Order confirmed. Delivering to {city} — {pincode}.",
        )
        if coupon_obj is not None:
            coupon_obj.used_count = models.F("used_count") + 1
            coupon_obj.save(update_fields=["used_count", "server_modified_on"])
        if wallet_used > 0 and order_user is not None:
            WalletTransaction.objects.create(
                user=order_user,
                transaction_type="debit",
                amount=wallet_used,
                source="order_payment",
                reference=order.order_number,
                description=f"Used store wallet balance for Order #{order.order_number}",
                status=2,
            )
        for obj in item_objects:
            obj.order = order
        OrderItem.objects.bulk_create(item_objects)

        # Save or update the user's address automatically in UserAddress
        addr_user = request.user if request.user and request.user.is_authenticated else None
        UserAddress.objects.update_or_create(
            user=addr_user,
            mobile=mobile,
            pincode=pincode,
            address=address,
            defaults={
                "full_name": full_name,
                "email": str(data.get("email", "")).strip(),
                "city": city,
                "state": str(data.get("state", "")).strip(),
                "status": 2,
            },
        )

        return Response(OrderSerializer(order).data, status=status.HTTP_201_CREATED)


class OrderDetailAPIView(APIView):
    authentication_classes = [OptionalJWTAuthentication]
    permission_classes = [AllowAny]

    def get(self, request, order_number):
        order = Order.objects.filter(order_number=order_number, status=2).prefetch_related("items").first()
        if order is None:
            return Response(
                {"detail": "Order not found."},
                status=status.HTTP_404_NOT_FOUND,
            )
        return Response(OrderSerializer(order).data, status=status.HTTP_200_OK)


class OrderCancelAPIView(APIView):
    authentication_classes = [OptionalJWTAuthentication]
    permission_classes = [AllowAny]

    def post(self, request, order_number):
        order = Order.objects.filter(order_number=order_number, status=2).prefetch_related("items").first()
        if order is None:
            return Response(
                {"detail": "Order not found."},
                status=status.HTTP_404_NOT_FOUND,
            )
        if order.order_status == "delivered":
            return Response(
                {"detail": "Delivered orders cannot be cancelled."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        data = request.data if isinstance(request.data, dict) else {}
        reason = str(data.get("reason", "")).strip()
        comments = str(data.get("comments", "")).strip()
        refund_mode = str(data.get("refund_mode", "")).strip().lower()

        reason_parts = []
        if reason:
            reason_parts.append(f"Reason: {reason}")
        if comments:
            reason_parts.append(f"Comments: {comments}")
        reason_suffix = f" ({' · '.join(reason_parts)})" if reason_parts else ""

        if refund_mode == "no_refund" or (order.payment_method == "cod" and refund_mode != "original"):
            order.order_status = "cancelled"
            order.status_note = (
                f"Order was cancelled as per your request. "
                f"No amount was charged for Cash on Delivery.{reason_suffix}"
            )
        else:
            order.order_status = "refund_completed"
            order.refund_id = order.refund_id or f"CR{secrets.randbelow(9000000000) + 1000000000}"
            order.status_note = (
                f"Refund was initiated to your original payment mode within 5-7 days. "
                f"Reference ID: {order.refund_id} (static payment preview).{reason_suffix}"
            )
        order.save(update_fields=["order_status", "status_note", "refund_id", "server_modified_on"])
        return Response(OrderSerializer(order).data, status=status.HTTP_200_OK)


class UserAddressListCreateAPIView(APIView):
    authentication_classes = [OptionalJWTAuthentication]
    permission_classes = [AllowAny]

    def get(self, request):
        queryset = UserAddress.objects.filter(status=2)
        if request.user and request.user.is_authenticated:
            user_mobile = getattr(request.user, "mobile", "")
            queryset = queryset.filter(models.Q(user=request.user) | models.Q(mobile=user_mobile))
        else:
            mobile = str(request.query_params.get("mobile", "")).strip()
            if not mobile:
                return Response([], status=status.HTTP_200_OK)
            queryset = queryset.filter(mobile=mobile)
        return Response(UserAddressSerializer(queryset, many=True).data, status=status.HTTP_200_OK)

    def post(self, request):
        data = request.data if isinstance(request.data, dict) else {}
        full_name = str(data.get("full_name", "")).strip()
        mobile = str(data.get("mobile", "")).strip()
        pincode = str(data.get("pincode", "")).strip()
        address = str(data.get("address", "")).strip()
        city = str(data.get("city", "")).strip()
        if not full_name or not mobile or not pincode or not address or not city:
            return Response(
                {"detail": "Full name, mobile, PIN code, address, and city are required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        user = request.user if request.user and request.user.is_authenticated else None
        is_default = bool(data.get("is_default"))
        if is_default and user:
            UserAddress.objects.filter(user=user).update(is_default=False)

        addr, created = UserAddress.objects.update_or_create(
            user=user,
            mobile=mobile,
            pincode=pincode,
            address=address,
            defaults={
                "full_name": full_name,
                "email": str(data.get("email", "")).strip(),
                "city": city,
                "state": str(data.get("state", "")).strip(),
                "is_default": is_default,
                "address_type": "work" if str(data.get("address_type", "")).lower() == "work" else "home",
                "status": 2,
            },
        )
        return Response(
            UserAddressSerializer(addr).data,
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )


class UserAddressDeleteAPIView(APIView):
    authentication_classes = [OptionalJWTAuthentication]
    permission_classes = [AllowAny]

    def patch(self, request, pk):
        queryset = UserAddress.objects.filter(pk=pk, status=2)
        if not (request.user and request.user.is_authenticated):
            return Response({"detail": "Authentication required."}, status=status.HTTP_401_UNAUTHORIZED)
        user_mobile = getattr(request.user, "mobile", "")
        addr = queryset.filter(models.Q(user=request.user) | models.Q(mobile=user_mobile)).first()
        if addr is None:
            return Response({"detail": "Address not found."}, status=status.HTTP_404_NOT_FOUND)
        data = request.data if isinstance(request.data, dict) else {}
        for field in ("full_name", "mobile", "email", "address", "city", "state", "pincode"):
            if field in data:
                setattr(addr, field, str(data[field]).strip())
        if "address_type" in data:
            addr.address_type = "work" if str(data["address_type"]).lower() == "work" else "home"
        if not (addr.full_name and addr.mobile and addr.pincode and addr.address and addr.city):
            return Response(
                {"detail": "Full name, mobile, PIN code, address, and city are required."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if data.get("is_default"):
            UserAddress.objects.filter(user=request.user).exclude(pk=addr.pk).update(is_default=False)
            addr.is_default = True
        addr.save()
        return Response(UserAddressSerializer(addr).data, status=status.HTTP_200_OK)

    def delete(self, request, pk):
        queryset = UserAddress.objects.filter(pk=pk, status=2)
        if request.user and request.user.is_authenticated:
            user_mobile = getattr(request.user, "mobile", "")
            queryset = queryset.filter(models.Q(user=request.user) | models.Q(mobile=user_mobile))
        addr = queryset.first()
        if addr is None:
            return Response({"detail": "Address not found."}, status=status.HTTP_404_NOT_FOUND)
        addr.status = 1
        addr.save(update_fields=["status", "server_modified_on"])
        return Response({"deleted": True, "id": pk}, status=status.HTTP_200_OK)


def _resolve_session_key(request):
    return str(
        request.query_params.get("session_key")
        or (request.data.get("session_key") if isinstance(request.data, dict) else "")
        or request.headers.get("X-Session-Key", "")
    ).strip()[:120]


class RecentlyViewedListCreateAPIView(APIView):
    authentication_classes = [OptionalJWTAuthentication]
    permission_classes = [AllowAny]

    def get(self, request):
        queryset = (
            RecentlyViewedProduct.objects
            .filter(status=2, product__status=2)
            .select_related("product", "product__category")
            .prefetch_related("product__images", "product__variants")
            .order_by("-viewed_at", "-id")
        )
        session_key = _resolve_session_key(request)
        if request.user and request.user.is_authenticated:
            queryset = queryset.filter(user=request.user)
        elif session_key:
            queryset = queryset.filter(session_key=session_key)
        else:
            return Response([], status=status.HTTP_200_OK)

        exclude_slug = str(request.query_params.get("exclude", "")).strip()
        if exclude_slug:
            queryset = queryset.exclude(product__slug=exclude_slug)

        items = queryset[:12]
        return Response(
            RecentlyViewedProductSerializer(items, many=True, context={"request": request}).data,
            status=status.HTTP_200_OK,
        )

    def post(self, request):
        data = request.data if isinstance(request.data, dict) else {}
        slug = str(data.get("product_slug") or data.get("slug") or "").strip()
        if not slug:
            return Response({"detail": "product_slug is required."}, status=status.HTTP_400_BAD_REQUEST)
        product = Product.objects.filter(slug=slug, status=2).first()
        if product is None:
            return Response({"detail": "Product not found."}, status=status.HTTP_404_NOT_FOUND)

        user = request.user if request.user and request.user.is_authenticated else None
        session_key = _resolve_session_key(request)
        if not user and not session_key:
            return Response({"detail": "Authentication or session_key is required."}, status=status.HTTP_400_BAD_REQUEST)

        obj, _ = RecentlyViewedProduct.objects.update_or_create(
            user=user,
            session_key="" if user else session_key,
            product=product,
            defaults={"status": 2},
        )
        return Response(
            RecentlyViewedProductSerializer(obj, context={"request": request}).data,
            status=status.HTTP_200_OK,
        )


class WishlistListCreateAPIView(APIView):
    authentication_classes = [OptionalJWTAuthentication]
    permission_classes = [AllowAny]

    def get(self, request):
        queryset = (
            WishlistItem.objects
            .filter(status=2, product__status=2)
            .select_related("product", "product__category")
            .prefetch_related("product__images", "product__variants")
            .order_by("-server_modified_on", "-id")
        )
        session_key = _resolve_session_key(request)
        if request.user and request.user.is_authenticated:
            queryset = queryset.filter(user=request.user)
        elif session_key:
            queryset = queryset.filter(session_key=session_key)
        else:
            return Response([], status=status.HTTP_200_OK)

        return Response(
            WishlistItemSerializer(queryset, many=True, context={"request": request}).data,
            status=status.HTTP_200_OK,
        )

    def post(self, request):
        data = request.data if isinstance(request.data, dict) else {}
        slug = str(data.get("product_slug") or data.get("slug") or "").strip()
        size = str(data.get("size") or "").strip()
        if not slug:
            return Response({"detail": "product_slug is required."}, status=status.HTTP_400_BAD_REQUEST)
        product = Product.objects.filter(slug=slug, status=2).first()
        if product is None:
            return Response({"detail": "Product not found."}, status=status.HTTP_404_NOT_FOUND)

        user = request.user if request.user and request.user.is_authenticated else None
        session_key = _resolve_session_key(request)
        if not user and not session_key:
            return Response({"detail": "Authentication or session_key is required."}, status=status.HTTP_400_BAD_REQUEST)

        obj, created = WishlistItem.objects.update_or_create(
            user=user,
            session_key="" if user else session_key,
            product=product,
            defaults={"size": size, "status": 2},
        )
        return Response(
            WishlistItemSerializer(obj, context={"request": request}).data,
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )


class WishlistDeleteAPIView(APIView):
    authentication_classes = [OptionalJWTAuthentication]
    permission_classes = [AllowAny]

    def delete(self, request, slug):
        queryset = WishlistItem.objects.filter(status=2, product__slug=slug)
        session_key = _resolve_session_key(request)
        if request.user and request.user.is_authenticated:
            queryset = queryset.filter(user=request.user)
        elif session_key:
            queryset = queryset.filter(session_key=session_key)
        else:
            return Response({"detail": "Authentication or session_key is required."}, status=status.HTTP_400_BAD_REQUEST)

        updated = queryset.update(status=1)
        if not updated:
            return Response({"detail": "Item not found in wishlist."}, status=status.HTTP_404_NOT_FOUND)
        return Response({"deleted": True, "product_slug": slug}, status=status.HTTP_200_OK)


class ProductReviewListCreateAPIView(APIView):
    authentication_classes = [OptionalJWTAuthentication]
    permission_classes = [AllowAny]

    def get(self, request, slug):
        product = Product.objects.filter(slug=slug, status=2).first()
        if product is None:
            return Response({"detail": "Product not found."}, status=status.HTTP_404_NOT_FOUND)
        reviews = ProductReview.objects.filter(product=product, status=2).order_by("-server_created_on", "-id")
        count = reviews.count()
        avg = reviews.aggregate(avg=models.Avg("rating"))["avg"]
        return Response(
            {
                "review_count": count,
                "average_rating": round(float(avg), 1) if avg is not None else 0,
                "reviews": ProductReviewSerializer(reviews, many=True).data,
            },
            status=status.HTTP_200_OK,
        )

    def post(self, request, slug):
        product = Product.objects.filter(slug=slug, status=2).first()
        if product is None:
            return Response({"detail": "Product not found."}, status=status.HTTP_404_NOT_FOUND)
        data = request.data if isinstance(request.data, dict) else {}
        reviewer_name = str(data.get("reviewer_name") or data.get("name") or "").strip()
        body = str(data.get("body") or data.get("comment") or "").strip()
        title = str(data.get("title") or "").strip()
        email = str(data.get("email") or "").strip()
        try:
            rating = max(1, min(5, int(data.get("rating") or 5)))
        except (TypeError, ValueError):
            rating = 5
        if not reviewer_name or not body:
            return Response(
                {"detail": "Your name and review are required."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        review = ProductReview.objects.create(
            product=product,
            user=request.user if request.user and request.user.is_authenticated else None,
            reviewer_name=reviewer_name,
            email=email,
            rating=rating,
            title=title,
            body=body,
            status=2,
        )
        return Response(ProductReviewSerializer(review).data, status=status.HTTP_201_CREATED)


class ProductQuestionListCreateAPIView(APIView):
    authentication_classes = [OptionalJWTAuthentication]
    permission_classes = [AllowAny]

    def get(self, request, slug):
        product = Product.objects.filter(slug=slug, status=2).first()
        if product is None:
            return Response({"detail": "Product not found."}, status=status.HTTP_404_NOT_FOUND)
        questions = ProductQuestion.objects.filter(product=product, status=2).order_by("-server_created_on", "-id")
        return Response(
            {
                "question_count": questions.count(),
                "questions": ProductQuestionSerializer(questions, many=True).data,
            },
            status=status.HTTP_200_OK,
        )

    def post(self, request, slug):
        product = Product.objects.filter(slug=slug, status=2).first()
        if product is None:
            return Response({"detail": "Product not found."}, status=status.HTTP_404_NOT_FOUND)
        data = request.data if isinstance(request.data, dict) else {}
        asker_name = str(data.get("asker_name") or data.get("name") or "").strip()
        question_text = str(data.get("question") or "").strip()
        email = str(data.get("email") or "").strip()
        if not asker_name or not question_text:
            return Response(
                {"detail": "Your name and question are required."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        q_obj = ProductQuestion.objects.create(
            product=product,
            user=request.user if request.user and request.user.is_authenticated else None,
            asker_name=asker_name,
            email=email,
            question=question_text,
            status=2,
        )
        return Response(ProductQuestionSerializer(q_obj).data, status=status.HTTP_201_CREATED)


class FeaturedReviewsAPIView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        reviews = (
            ProductReview.objects
            .filter(status=2, product__status=2)
            .select_related("product")
            .prefetch_related("product__images")
            .order_by("-rating", "-server_created_on", "-id")[:6]
        )
        data = []
        for rev in reviews:
            first_img = (
                rev.product.images.filter(status=2).order_by("order", "id").first()
                or rev.product.images.order_by("order", "id").first()
            )
            img_url = ""
            if first_img and first_img.image:
                img_url = request.build_absolute_uri(first_img.image.url)
            data.append({
                "id": rev.id,
                "reviewer_name": rev.reviewer_name,
                "rating": rev.rating,
                "title": rev.title,
                "body": rev.body,
                "product_slug": rev.product.slug,
                "product_name": rev.product.name,
                "image_url": img_url,
                "server_created_on": rev.server_created_on,
            })
        return Response(data, status=status.HTTP_200_OK)


class CouponListAPIView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        now = timezone.now()
        coupons = Coupon.objects.filter(status=2).filter(
            models.Q(valid_from__isnull=True) | models.Q(valid_from__lte=now),
            models.Q(valid_until__isnull=True) | models.Q(valid_until__gte=now),
        ).order_by("min_order_amount", "code")
        return Response(
            [
                {
                    "code": c.code,
                    "description": c.description,
                    "discount_type": c.discount_type,
                    "discount_value": str(c.discount_value),
                    "min_order_amount": str(c.min_order_amount),
                    "max_discount_amount": str(c.max_discount_amount) if c.max_discount_amount is not None else None,
                }
                for c in coupons
            ],
            status=status.HTTP_200_OK,
        )


class CouponApplyAPIView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        data = request.data if isinstance(request.data, dict) else {}
        code = str(data.get("code", "")).strip().upper()
        subtotal = _to_decimal(data.get("subtotal"))
        if not code:
            return Response({"detail": "Please enter a coupon code."}, status=status.HTTP_400_BAD_REQUEST)
        coupon = Coupon.objects.filter(code__iexact=code, status=2).first()
        if coupon is None:
            return Response({"detail": "Invalid coupon code."}, status=status.HTTP_404_NOT_FOUND)
        discount_amount, err = coupon.calculate_discount(subtotal)
        if err:
            return Response({"detail": err}, status=status.HTTP_400_BAD_REQUEST)
        return Response(
            {
                "code": coupon.code,
                "description": coupon.description,
                "discount_type": coupon.discount_type,
                "discount_value": str(coupon.discount_value),
                "discount_amount": str(discount_amount),
                "final_subtotal": str(max(Decimal("0.00"), subtotal - discount_amount)),
            },
            status=status.HTTP_200_OK,
        )


def _generate_return_number():
    for _ in range(12):
        candidate = f"RET-{secrets.randbelow(900000) + 100000}"
        if not ReturnExchangeRequest.objects.filter(request_number=candidate).exists():
            return candidate
    return f"RET-{int(timezone.now().timestamp())}"


class ReturnExchangeRequestListCreateAPIView(APIView):
    authentication_classes = [OptionalJWTAuthentication]
    permission_classes = [AllowAny]

    def get(self, request):
        user = request.user if request.user and request.user.is_authenticated else None
        order_number = (request.query_params.get("order_number") or "").strip().upper()

        qs = ReturnExchangeRequest.objects.select_related("order", "order_item").prefetch_related("order__items")
        if order_number:
            qs = qs.filter(order__order_number__iexact=order_number)
        elif user is not None:
            qs = qs.filter(models.Q(user=user) | models.Q(order__user=user))
        else:
            return Response([], status=status.HTTP_200_OK)

        serializer = ReturnExchangeRequestSerializer(qs, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)

    def post(self, request):
        user = request.user if request.user and request.user.is_authenticated else None
        data = request.data if isinstance(request.data, dict) else {}

        order_number = str(data.get("order_number", "")).strip().upper()
        if not order_number:
            return Response({"detail": "Please provide your Order ID."}, status=status.HTTP_400_BAD_REQUEST)

        order = Order.objects.prefetch_related("items").filter(order_number__iexact=order_number).first()
        if order is None:
            return Response({"detail": f"No order found for {order_number}."}, status=status.HTTP_404_NOT_FOUND)

        if order.order_status in ("cancelled", "refund_completed"):
            return Response(
                {"detail": "Cancelled orders are not eligible for return or exchange."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        request_type = str(data.get("request_type", "return")).strip().lower()
        if request_type not in ("return", "exchange"):
            return Response({"detail": "Invalid request type."}, status=status.HTTP_400_BAD_REQUEST)

        valid_reasons = {choice[0] for choice in ReturnExchangeRequest.REASON_CHOICES}
        reason = str(data.get("reason", "size_issue")).strip().lower()
        if reason not in valid_reasons:
            reason = "other"

        exchange_size = str(data.get("exchange_size", "")).strip().upper()
        if request_type == "exchange" and not exchange_size:
            return Response(
                {"detail": "Please select the new size you want for exchange."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        valid_refund_modes = {choice[0] for choice in ReturnExchangeRequest.REFUND_MODE_CHOICES}
        refund_mode = str(data.get("refund_mode", "original")).strip().lower()
        if refund_mode not in valid_refund_modes:
            refund_mode = "original"

        upi_id = str(data.get("upi_id", "")).strip()
        if request_type == "return" and refund_mode == "upi" and not upi_id:
            return Response(
                {"detail": "Please enter your UPI ID for refund."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        order_item = None
        raw_item_id = data.get("order_item_id")
        if raw_item_id not in (None, ""):
            order_item = order.items.filter(pk=raw_item_id).first()
        if order_item is None:
            order_item = order.items.first()

        comments = str(data.get("comments", "")).strip()[:1000]

        existing = ReturnExchangeRequest.objects.filter(
            order=order,
            order_item=order_item,
            request_status__in=("requested", "approved", "picked_up"),
        ).first()
        if existing is not None:
            return Response(
                {
                    "detail": f"An active {existing.get_request_type_display().lower()} request ({existing.request_number}) already exists for this item.",
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        req_obj = ReturnExchangeRequest.objects.create(
            request_number=_generate_return_number(),
            order=order,
            order_item=order_item,
            user=user or order.user,
            request_type=request_type,
            reason=reason,
            exchange_size=exchange_size if request_type == "exchange" else "",
            refund_mode=refund_mode if request_type == "return" else "original",
            upi_id=upi_id if request_type == "return" and refund_mode == "upi" else "",
            comments=comments,
            request_status="requested",
            status=2,
        )
        serializer = ReturnExchangeRequestSerializer(req_obj)
        return Response(serializer.data, status=status.HTTP_201_CREATED)


class WalletAPIView(APIView):
    authentication_classes = [OptionalJWTAuthentication]
    permission_classes = [AllowAny]

    def get(self, request):
        user = request.user if request.user and request.user.is_authenticated else None
        if user is None:
            return Response(
                {"detail": "Please sign in to view your store wallet."},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        txns = WalletTransaction.objects.filter(user=user, status=2).order_by("-server_created_on", "-id")
        total_credited = sum(
            (t.amount for t in txns if t.transaction_type == "credit"),
            Decimal("0.00"),
        )
        total_debited = sum(
            (t.amount for t in txns if t.transaction_type == "debit"),
            Decimal("0.00"),
        )
        balance = max(Decimal("0.00"), total_credited - total_debited)

        pending_wallet_returns = ReturnExchangeRequest.objects.filter(
            models.Q(user=user) | models.Q(order__user=user),
            request_type="return",
            refund_mode="wallet",
            request_status__in=("requested", "approved", "picked_up"),
        ).select_related("order", "order_item")

        pending_amount = Decimal("0.00")
        for r in pending_wallet_returns:
            if r.order_item is not None:
                pending_amount += r.order_item.price * r.order_item.qty
            else:
                pending_amount += r.order.grand_total

        serializer = WalletTransactionSerializer(txns, many=True)
        return Response(
            {
                "balance": str(balance.quantize(Decimal("0.01"))),
                "total_credited": str(total_credited.quantize(Decimal("0.01"))),
                "total_debited": str(total_debited.quantize(Decimal("0.01"))),
                "pending_refund_amount": str(pending_amount.quantize(Decimal("0.01"))),
                "pending_refund_count": pending_wallet_returns.count(),
                "transactions": serializer.data,
            },
            status=status.HTTP_200_OK,
        )


class StockNotificationListCreateAPIView(APIView):
    authentication_classes = [OptionalJWTAuthentication]
    permission_classes = [AllowAny]

    def get(self, request):
        user = request.user if request.user and request.user.is_authenticated else None
        if user is None:
            return Response([], status=status.HTTP_200_OK)
        qs = StockNotification.objects.filter(user=user, status=2).select_related("product")
        product_slug = (request.query_params.get("product_slug") or "").strip()
        if product_slug:
            qs = qs.filter(product__slug=product_slug)
        return Response(
            [
                {
                    "id": n.id,
                    "product_slug": n.product.slug,
                    "product_name": n.product.name,
                    "size": n.size,
                    "is_notified": n.is_notified,
                    "server_created_on": n.server_created_on.isoformat() if n.server_created_on else None,
                }
                for n in qs
            ],
            status=status.HTTP_200_OK,
        )

    def post(self, request):
        user = request.user if request.user and request.user.is_authenticated else None
        if user is None:
            return Response(
                {"detail": "Please sign in to get notified when this product is back in stock."},
                status=status.HTTP_401_UNAUTHORIZED,
            )
        data = request.data if isinstance(request.data, dict) else {}
        product_slug = str(data.get("product_slug") or "").strip()
        size = str(data.get("size") or "").strip().upper()
        if not product_slug:
            return Response({"detail": "Product is required."}, status=status.HTTP_400_BAD_REQUEST)
        product = Product.objects.filter(slug=product_slug, status=2).first()
        if product is None:
            return Response({"detail": "Product not found."}, status=status.HTTP_404_NOT_FOUND)

        notif, created = StockNotification.objects.update_or_create(
            user=user,
            product=product,
            size=size,
            defaults={
                "email": getattr(user, "email", "") or "",
                "mobile": getattr(user, "mobile", "") or "",
                "is_notified": False,
                "status": 2,
            },
        )
        return Response(
            {
                "id": notif.id,
                "product_slug": product.slug,
                "product_name": product.name,
                "size": notif.size,
                "created": created,
                "detail": f"We'll notify you when {product.name}" + (f" (Size {size})" if size else "") + " is back in stock.",
            },
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )




def _policy_lines(policy_source):
    policy = StorePolicy.objects.filter(status=2).first()
    if policy is None or not policy_source:
        return None
    def lines(text):
        return [line.strip() for line in (text or "").splitlines() if line.strip()]
    if policy_source == "shipping":
        extra = [
            f"Estimated delivery: {policy.estimated_delivery_min_days}-{policy.estimated_delivery_max_days} working days.",
            "Cash on Delivery is available on serviceable PIN codes." if policy.cod_available
            else "Cash on Delivery is currently unavailable.",
            "Express delivery is available on serviceable PIN codes." if policy.express_available
            else "Express delivery is currently unavailable.",
        ]
        return {"heading": "Shipping details", "items": lines(policy.shipping_policy) + extra}
    items = lines(policy.return_exchange_policy)
    if policy.return_disclaimer:
        items.append(policy.return_disclaimer.strip())
    return {"heading": "Return & exchange details", "items": items}


class SitePageAPIView(APIView):
    permission_classes = [AllowAny]

    def get(self, request, slug):
        page = SitePage.objects.filter(slug=slug, status=2).first()
        if page is None:
            return Response({"detail": "Page not found."}, status=status.HTTP_404_NOT_FOUND)
        return Response({
            "slug": page.slug,
            "title": page.title,
            "eyebrow": page.eyebrow,
            "intro": page.intro,
            "layout": page.layout,
            "sections": page.sections or [],
            "policy": _policy_lines(page.policy_source),
            "updated_on": page.server_modified_on,
        })


class BlogListAPIView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        posts = BlogPost.objects.filter(status=2)
        return Response([
            {
                "slug": post.slug,
                "title": post.title,
                "excerpt": post.excerpt,
                "image": request.build_absolute_uri(post.image.url) if post.image else None,
                "published_on": post.published_on,
            }
            for post in posts
        ])


class BlogDetailAPIView(APIView):
    permission_classes = [AllowAny]

    def get(self, request, slug):
        post = BlogPost.objects.filter(slug=slug, status=2).first()
        if post is None:
            return Response({"detail": "Post not found."}, status=status.HTTP_404_NOT_FOUND)
        return Response({
            "slug": post.slug,
            "title": post.title,
            "excerpt": post.excerpt,
            "body": post.body,
            "image": request.build_absolute_uri(post.image.url) if post.image else None,
            "published_on": post.published_on,
        })
