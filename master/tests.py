from unittest.mock import patch

from django.test import SimpleTestCase, TestCase
from rest_framework.test import APIClient
from rest_framework_simplejwt.exceptions import TokenError

from master.models import StorePolicy


class LogoutAPITest(SimpleTestCase):
    def setUp(self):
        self.client = APIClient()

    @patch("master.views.RefreshToken")
    def test_logout_blacklists_refresh_token(self, refresh_token_class):
        refresh_token = refresh_token_class.return_value
        response = self.client.post(
            "/api/logout/",
            {"refresh": "valid-refresh-token"},
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data["success"])
        refresh_token_class.assert_called_once_with("valid-refresh-token")
        refresh_token.blacklist.assert_called_once_with()

    def test_logout_requires_a_valid_refresh_token(self):
        response = self.client.post("/api/logout/", {}, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertFalse(response.data["success"])

    @patch("master.views.RefreshToken", side_effect=TokenError("invalid"))
    def test_logout_rejects_an_invalid_refresh_token(self, refresh_token_class):
        response = self.client.post(
            "/api/logout/",
            {"refresh": "not-a-refresh-token"},
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertFalse(response.data["success"])
        refresh_token_class.assert_called_once_with("not-a-refresh-token")

    @patch("master.views.RefreshToken")
    def test_logout_accepts_refresh_token_key(self, refresh_token_class):
        refresh_token = refresh_token_class.return_value
        response = self.client.post(
            "/api/logout/",
            {"refresh_token": "valid-refresh-token"},
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        refresh_token_class.assert_called_once_with("valid-refresh-token")
        refresh_token.blacklist.assert_called_once_with()


class StorePolicyAPITest(TestCase):
    def setUp(self):
        self.client = APIClient()

    def test_returns_active_shipping_and_exchange_policies(self):
        StorePolicy.objects.create(
            name="Store policy",
            shipping_policy="Dispatch within one working day.",
            return_exchange_policy="Returns accepted within seven days.",
        )

        response = self.client.get("/api/store-policy/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["shipping_policy"], "Dispatch within one working day.")
        self.assertEqual(response.data["return_exchange_policy"], "Returns accepted within seven days.")

    def test_returns_not_found_when_no_active_policy_is_configured(self):
        StorePolicy.objects.update(status=1)
        StorePolicy.objects.create(
            name="Inactive policy",
            status=1,
            shipping_policy="Inactive shipping policy.",
        )

        response = self.client.get("/api/store-policy/")

        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.data["detail"], "Store policies have not been configured.")

    def test_check_pincode_returns_delivery_estimate_from_active_policy(self):
        StorePolicy.objects.update(status=1)
        StorePolicy.objects.create(
            name="Delivery policy",
            estimated_delivery_min_days=2,
            estimated_delivery_max_days=4,
            cod_available=True,
            express_available=True,
        )

        response = self.client.get("/api/check-pincode/?pincode=600001")

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data["serviceable"])
        self.assertEqual(response.data["pincode"], "600001")
        self.assertEqual(response.data["min_days"], 2)
        self.assertEqual(response.data["max_days"], 4)
        self.assertIn("Estimated delivery by", response.data["delivery_message"])

    def test_check_pincode_rejects_invalid_pincode(self):
        response = self.client.get("/api/check-pincode/?pincode=0012")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["detail"], "Please enter a valid 6-digit PIN code.")
