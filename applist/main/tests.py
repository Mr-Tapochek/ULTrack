import json
from datetime import timedelta

from django.contrib.auth.models import User
from django.test import TestCase
from django.utils import timezone

from auth.models import Profile

from .models import VehiclePosition


def post_json(client, url, payload):
    return client.post(url, data=json.dumps(payload), content_type="application/json")


class MapPageTests(TestCase):
    def test_home_page_renders_map_and_demo_warning(self):
        response = self.client.get("/")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'id="map"')
        self.assertContains(response, 'id="support-button"')
        self.assertContains(response, 'id="support-dialog"')
        self.assertContains(response, "Демо, не слежение за транспортом.")

    def test_home_page_has_broadcast_controls_and_csrf_token(self):
        response = self.client.get("/")

        self.assertContains(response, 'id="broadcast-toggle"')
        self.assertContains(response, 'id="broadcast-status"')
        self.assertContains(response, 'name="csrf-token"')
        self.assertContains(response, 'data-positions-url="/api/positions/"')
        self.assertContains(response, 'data-send-url="/api/positions/send/"')

    def test_demo_vehicle_endpoint_returns_json(self):
        response = self.client.get("/api/demo/vehicles/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/json")
        self.assertEqual(response.json()["mode"], "demo")
        self.assertEqual(len(response.json()["vehicles"]), 4)
        self.assertTrue(all(vehicle["is_demo"] for vehicle in response.json()["vehicles"]))

    def test_demo_vehicle_endpoint_rejects_post(self):
        response = self.client.post("/api/demo/vehicles/", data={})

        self.assertEqual(response.status_code, 405)


class PositionReceiveTests(TestCase):
    def test_guest_position_is_saved(self):
        response = post_json(
            self.client,
            "/api/positions/send/",
            {"lat": 54.3142, "lon": 48.4031, "accuracy": 12.5},
        )

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["status"], "ok")
        self.assertTrue(payload["created"])
        self.assertAlmostEqual(payload["lat"], 54.3142)
        self.assertAlmostEqual(payload["lon"], 48.4031)
        self.assertEqual(payload["accuracy_m"], 12.5)

        position = VehiclePosition.objects.get()
        self.assertEqual(position.user_id, None)
        self.assertTrue(position.session_key)
        self.assertAlmostEqual(position.lat, 54.3142)
        self.assertAlmostEqual(position.lon, 48.4031)

    def test_authenticated_driver_position_is_linked_to_user(self):
        user = User.objects.create_user(username="driver1", password="pass12345")
        Profile.objects.update_or_create(user=user, defaults={"role": "driver"})
        self.client.force_login(user)

        response = post_json(self.client, "/api/positions/send/", {"lat": 54.32, "lon": 48.41})

        self.assertEqual(response.status_code, 200)
        position = VehiclePosition.objects.get()
        self.assertEqual(position.user_id, user.id)

    def test_repeated_send_updates_single_row(self):
        post_json(self.client, "/api/positions/send/", {"lat": 54.30, "lon": 48.40})
        # Проходит защита от слишком частых обновлений: сдвигаем время в прошлое.
        VehiclePosition.objects.update(updated_at=timezone.now() - timedelta(seconds=5))

        response = post_json(self.client, "/api/positions/send/", {"lat": 54.31, "lon": 48.42})

        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()["created"])
        self.assertEqual(VehiclePosition.objects.count(), 1)
        self.assertAlmostEqual(VehiclePosition.objects.get().lat, 54.31)

    def test_invalid_coordinates_are_rejected(self):
        cases = [
            {"lat": 91, "lon": 48.40},
            {"lat": -91, "lon": 48.40},
            {"lat": 54.31, "lon": 181},
            {"lat": "54.31", "lon": 48.40},
            {"lat": True, "lon": 48.40},
            {"lon": 48.40},
        ]

        for payload in cases:
            with self.subTest(payload=payload):
                response = post_json(self.client, "/api/positions/send/", payload)
                self.assertEqual(response.status_code, 400)

        self.assertEqual(VehiclePosition.objects.count(), 0)

    def test_invalid_json_body_is_rejected(self):
        response = self.client.post(
            "/api/positions/send/",
            data="not json",
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 400)

    def test_negative_accuracy_is_rejected(self):
        response = post_json(
            self.client,
            "/api/positions/send/",
            {"lat": 54.31, "lon": 48.40, "accuracy": -5},
        )

        self.assertEqual(response.status_code, 400)

    def test_too_frequent_updates_return_429(self):
        first = post_json(self.client, "/api/positions/send/", {"lat": 54.31, "lon": 48.40})
        second = post_json(self.client, "/api/positions/send/", {"lat": 54.32, "lon": 48.41})

        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 429)
        self.assertEqual(VehiclePosition.objects.count(), 1)

    def test_send_rejects_get(self):
        response = self.client.get("/api/positions/send/")

        self.assertEqual(response.status_code, 405)


class PositionListTests(TestCase):
    def test_list_returns_only_fresh_positions(self):
        fresh = VehiclePosition.objects.create(
            session_key="fresh-session", lat=54.31, lon=48.40, accuracy=10
        )
        stale = VehiclePosition.objects.create(
            session_key="stale-session", lat=54.20, lon=48.30, accuracy=50
        )
        VehiclePosition.objects.filter(pk=stale.pk).update(
            updated_at=timezone.now() - timedelta(seconds=120)
        )

        response = self.client.get("/api/positions/")

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["mode"], "live")
        self.assertEqual(payload["ttl_seconds"], 30)
        ids = [item["id"] for item in payload["positions"]]
        self.assertEqual(ids, [fresh.id])

    def test_own_guest_position_is_marked(self):
        post_json(self.client, "/api/positions/send/", {"lat": 54.31, "lon": 48.40})

        payload = self.client.get("/api/positions/").json()

        self.assertEqual(len(payload["positions"]), 1)
        self.assertTrue(payload["positions"][0]["is_own"])
        self.assertTrue(payload["positions"][0]["label"].startswith("Гость"))

    def test_other_guest_position_is_not_marked_as_own(self):
        VehiclePosition.objects.create(
            session_key="someone-else", lat=54.31, lon=48.40, accuracy=15
        )

        response = self.client.get("/api/positions/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json()["positions"]), 1)
        self.assertFalse(response.json()["positions"][0]["is_own"])

    def test_authenticated_position_label_uses_role(self):
        user = User.objects.create_user(username="passenger1", password="pass12345")
        Profile.objects.update_or_create(user=user, defaults={"role": "passenger"})
        self.client.force_login(user)
        post_json(self.client, "/api/positions/send/", {"lat": 54.31, "lon": 48.40})

        payload = self.client.get("/api/positions/").json()

        self.assertEqual(payload["positions"][0]["label"], "Пассажир passenger1")
        self.assertTrue(payload["positions"][0]["is_own"])

    def test_list_rejects_post(self):
        response = self.client.post("/api/positions/", data={})

        self.assertEqual(response.status_code, 405)
