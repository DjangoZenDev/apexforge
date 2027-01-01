"""
Role-access regression tests.

Self-registration always creates a Fan / Investor account, so a Fan must never
reach club data. Reported by kta1kri (players list/export/edit open to Fans).
"""
from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from players.models import Player

User = get_user_model()


def make_user(email, role):
    return User.objects.create_user(email=email, password="test-only-pass-123", role=role)


class FanAccessTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.player = Player.objects.create(full_name="Marco Silva", bio="original")
        cls.fan = make_user("fan@example.invalid", User.Role.FAN_INVESTOR)

    def setUp(self):
        self.client.force_login(self.fan)

    def assert_blocked(self, response):
        self.assertEqual(response.status_code, 302)
        self.assertNotIn("/players/", response["Location"])

    def test_fan_cannot_list_players(self):
        self.assert_blocked(self.client.get(reverse("players:list")))

    def test_fan_cannot_export_players(self):
        r = self.client.get(reverse("players:export"))
        self.assert_blocked(r)
        self.assertNotIn("spreadsheet", r.get("Content-Type", ""))

    def test_fan_cannot_view_player(self):
        self.assert_blocked(self.client.get(reverse("players:detail", args=[self.player.pk])))

    def test_fan_cannot_edit_player(self):
        url = reverse("players:edit", args=[self.player.pk])
        self.assert_blocked(self.client.get(url))
        r = self.client.post(url, {"full_name": "Marco Silva", "bio": "MODIFIED_BY_FAN", "status": "active"})
        self.assert_blocked(r)
        self.player.refresh_from_db()
        self.assertEqual(self.player.bio, "original")

    def test_fan_cannot_create_player(self):
        r = self.client.post(reverse("players:create"), {"full_name": "Injected", "status": "active"})
        self.assert_blocked(r)
        self.assertFalse(Player.objects.filter(full_name="Injected").exists())

    def test_fan_cannot_reach_club_pages(self):
        for name in ("core:dashboard", "core:search", "core:activity_log", "teams:list"):
            with self.subTest(name=name):
                self.assert_blocked(self.client.get(reverse(name)))

    def test_fan_can_use_own_and_public_pages(self):
        for name in ("accounts:profile", "core:help", "core:privacy", "core:terms"):
            with self.subTest(name=name):
                self.assertEqual(self.client.get(reverse(name)).status_code, 200)


class StaffRoleTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.player = Player.objects.create(full_name="Marco Silva", bio="original")

    def test_manager_can_list_and_edit(self):
        self.client.force_login(make_user("mgr@example.invalid", User.Role.MANAGER))
        self.assertEqual(self.client.get(reverse("players:list")).status_code, 200)
        self.assertEqual(self.client.get(reverse("players:edit", args=[self.player.pk])).status_code, 200)

    def test_coach_can_edit(self):
        self.client.force_login(make_user("coach@example.invalid", User.Role.COACH))
        self.assertEqual(self.client.get(reverse("players:edit", args=[self.player.pk])).status_code, 200)

    def test_athlete_can_view_but_not_edit(self):
        self.client.force_login(make_user("athlete@example.invalid", User.Role.ATHLETE))
        self.assertEqual(self.client.get(reverse("players:detail", args=[self.player.pk])).status_code, 200)
        r = self.client.post(reverse("players:edit", args=[self.player.pk]), {"full_name": "X", "bio": "MODIFIED"})
        self.assertEqual(r.status_code, 302)
        self.player.refresh_from_db()
        self.assertEqual(self.player.bio, "original")


class FreeEditionLockTests(TestCase):
    """Only meaningful in the Free edition (Pro has no locked namespaces)."""

    def test_locked_module_redirects_to_upgrade(self):
        locked = getattr(settings, "FREE_EDITION_LOCKED_NAMESPACES", None)
        if not locked or "events" not in locked:
            self.skipTest("Pro edition: no locked modules")
        self.client.force_login(make_user("mgr2@example.invalid", User.Role.MANAGER))
        r = self.client.get(reverse("events:list"))
        self.assertEqual(r.status_code, 302)
        self.assertEqual(r["Location"], reverse("core:upgrade"))


class LogoutRedirectTests(TestCase):
    def test_logout_ignores_external_next(self):
        self.client.force_login(make_user("out@example.invalid", User.Role.MANAGER))
        r = self.client.post(reverse("accounts:logout"), {"next": "//evil.example/"})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(r["Location"], reverse("core:landing"))

    def test_logout_keeps_internal_next(self):
        self.client.force_login(make_user("out2@example.invalid", User.Role.MANAGER))
        r = self.client.post(reverse("accounts:logout"), {"next": "/help/"})
        self.assertEqual(r["Location"], "/help/")
