from django.core import mail
from django.test import TestCase, TransactionTestCase
from django.urls import reverse

from accounts.models import Customer, MachineryOwner, User
from rab_machinery_system.test_helpers import (
    TEST_PASSWORD,
    make_customer,
    make_owner,
    make_rab,
    make_user,
)


def registration_payload(**overrides):
    data = {
        "username": "newfarmer",
        "email": "newfarmer@example.test",
        "password1": TEST_PASSWORD,
        "password2": TEST_PASSWORD,
        "role": User.Role.CUSTOMER,
        "full_name": "New Farmer",
        "phone": "+250700000555",
        "province": "Southern",
        "district": "Huye",
        "sector": "Test Sector",
        "cell": "Test Cell",
        "address": "Test address",
        "organization_name": "",
    }
    data.update(overrides)
    return data


class RegistrationTests(TestCase):
    def test_customer_registration_creates_account_and_profile(self):
        resp = self.client.post(reverse("accounts:register"), registration_payload())
        self.assertRedirects(resp, reverse("dashboard:customer"))
        user = User.objects.get(username="newfarmer")
        self.assertEqual(user.role, User.Role.CUSTOMER)
        self.assertEqual(user.profile.full_name, "New Farmer")
        self.assertEqual(user.profile.district, "Huye")
        self.assertTrue(Customer.objects.filter(user=user).exists())
        self.assertTrue(user.check_password(TEST_PASSWORD))
        # User is logged in after registration.
        self.assertEqual(int(self.client.session["_auth_user_id"]), user.pk)

    def test_owner_registration_creates_owner_profile(self):
        resp = self.client.post(
            reverse("accounts:register"),
            registration_payload(
                username="newowner",
                email="newowner@example.test",
                role=User.Role.OWNER,
                organization_name="Test Cooperative",
            ),
        )
        self.assertRedirects(resp, reverse("dashboard:owner"))
        user = User.objects.get(username="newowner")
        self.assertEqual(user.role, User.Role.OWNER)
        self.assertTrue(MachineryOwner.objects.filter(user=user).exists())
        self.assertEqual(user.owner_profile.organization_name, "Test Cooperative")

    def test_public_cannot_register_as_rab_admin(self):
        resp = self.client.post(
            reverse("accounts:register"),
            registration_payload(role=User.Role.RAB_ADMIN),
        )
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(User.objects.filter(username="newfarmer").exists())
        self.assertIn("role", resp.context["form"].errors)

    def test_duplicate_email_rejected(self):
        make_user("existing", User.Role.CUSTOMER)
        resp = self.client.post(
            reverse("accounts:register"),
            registration_payload(email="existing@example.test"),
        )
        self.assertEqual(resp.status_code, 200)
        self.assertIn("email", resp.context["form"].errors)

    def test_password_is_hashed(self):
        self.client.post(reverse("accounts:register"), registration_payload())
        user = User.objects.get(username="newfarmer")
        self.assertNotEqual(user.password, TEST_PASSWORD)
        self.assertTrue(user.check_password(TEST_PASSWORD))


class LoginAndRoleTests(TransactionTestCase):
    def setUp(self):
        self.customer = make_customer("farmer1")
        self.owner = make_owner("owner1")
        self.rab = make_rab("rab1")

    def test_login_redirects_each_role_to_its_dashboard(self):
        cases = [
            (self.customer, "dashboard:customer"),
            (self.owner, "dashboard:owner"),
            (self.rab, "dashboard:rab"),
        ]
        for user, url_name in cases:
            resp = self.client.post(
                reverse("accounts:login"),
                {"username": user.username, "password": TEST_PASSWORD},
            )
            self.assertEqual(resp.status_code, 302)
            self.assertEqual(resp.url, reverse(url_name))
            self.client.logout()

    def test_wrong_password_rejected(self):
        resp = self.client.post(
            reverse("accounts:login"), {"username": "farmer1", "password": "wrong-password"}
        )
        self.assertEqual(resp.status_code, 200)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_logout_requires_post_and_logs_out(self):
        self.client.force_login(self.customer)
        resp = self.client.post(reverse("accounts:logout"))
        self.assertEqual(resp.status_code, 302)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_role_dashboards_are_protected(self):
        # Anonymous users are sent to the login page.
        resp = self.client.get(reverse("dashboard:customer"))
        self.assertEqual(resp.status_code, 302)
        self.assertIn(reverse("accounts:login"), resp.url)

        # Customer cannot open owner or RAB dashboards.
        self.client.force_login(self.customer)
        self.assertEqual(self.client.get(reverse("dashboard:owner")).status_code, 403)
        self.assertEqual(self.client.get(reverse("dashboard:rab")).status_code, 403)
        self.assertEqual(self.client.get(reverse("dashboard:customer")).status_code, 200)

        # Owner cannot open customer or RAB dashboards.
        self.client.force_login(self.owner)
        self.assertEqual(self.client.get(reverse("dashboard:customer")).status_code, 403)
        self.assertEqual(self.client.get(reverse("dashboard:rab")).status_code, 403)
        self.assertEqual(self.client.get(reverse("dashboard:owner")).status_code, 200)

        # RAB admin passes every role check.
        self.client.force_login(self.rab)
        self.assertEqual(self.client.get(reverse("dashboard:rab")).status_code, 200)
        self.assertEqual(self.client.get(reverse("dashboard:customer")).status_code, 200)
        self.assertEqual(self.client.get(reverse("dashboard:owner")).status_code, 200)

    def test_profile_requires_login_and_updates(self):
        resp = self.client.get(reverse("accounts:profile"))
        self.assertEqual(resp.status_code, 302)
        self.client.force_login(self.customer)
        resp = self.client.post(
            reverse("accounts:profile"),
            {
                "full_name": "Updated Farmer",
                "email": "farmer1@example.test",
                "phone": "+250700000999",
                "province": "Southern",
                "district": "Nyanza",
                "sector": "Test Sector",
                "cell": "Test Cell",
                "address": "New address",
            },
        )
        self.assertRedirects(resp, reverse("accounts:profile"))
        self.customer.refresh_from_db()
        self.customer.profile.refresh_from_db()
        self.assertEqual(self.customer.profile.full_name, "Updated Farmer")
        self.assertEqual(self.customer.profile.district, "Nyanza")
        self.assertEqual(self.customer.phone, "+250700000999")

    def test_password_reset_sends_email(self):
        resp = self.client.post(
            reverse("accounts:password_reset"), {"email": "farmer1@example.test"}
        )
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("password", mail.outbox[0].subject.lower())

    def test_password_reset_unknown_email_sends_nothing(self):
        self.client.post(reverse("accounts:password_reset"), {"email": "nobody@example.test"})
        self.assertEqual(len(mail.outbox), 0)
