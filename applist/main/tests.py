import json
from datetime import timedelta

from django.contrib.auth.models import User
from django.test import TestCase
from django.utils import timezone

from auth.models import Profile

from .models import VehiclePosition


def post_json(client, url, payload):
    return client.post(url, data=json.dumps(payload), content_type="application/json")


def make_driver(username, route_number="12А"):
    user = User.objects.create_user(username=username, password="pass12345")
    Profile.objects.update_or_create(
        user=user,
        defaults={"role": "driver", "route_number": route_number},
    )
    return user


def make_passenger(username):
    user = User.objects.create_user(username=username, password="pass12345")
    Profile.objects.update_or_create(user=user, defaults={"role": "passenger"})
    return user


class MapPageTests(TestCase):
    def test_home_page_renders_map_without_demo_text(self):
        response = self.client.get("/")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'id="map"')
        self.assertContains(response, 'id="driver-count"')
        self.assertContains(response, 'id="support-button"')
        self.assertContains(response, 'id="support-dialog"')
        self.assertContains(response, "УЛТРЕК")
        self.assertNotContains(response, "Демо")
        self.assertNotContains(response, "демо")
        self.assertNotContains(response, "УЧЕБНЫЙ ПРОТОТИП")

    def test_home_page_has_broadcast_controls_and_csrf_token(self):
        response = self.client.get("/")

        self.assertContains(response, 'id="broadcast-toggle"')
        self.assertContains(response, 'id="broadcast-status"')
        self.assertContains(response, 'name="csrf-token"')
        self.assertContains(response, 'data-positions-url="/api/positions/"')
        self.assertContains(response, 'data-send-url="/api/positions/send/"')
        self.assertNotContains(response, "data-api-url")

    def test_home_page_has_collapsible_broadcast_panel(self):
        response = self.client.get('/')

        self.assertContains(response, 'id="broadcast-collapse"')
        self.assertContains(response, 'id="broadcast-content"')
        self.assertContains(response, '<details class="broadcast-panel"')
        self.assertContains(response, '<summary id="broadcast-collapse"')
        self.assertContains(response, 'Развернуть')
        self.assertContains(response, 'Свернуть')

    def test_home_page_has_account_dropdown_and_short_footer(self):
        user = make_passenger("mobile-user")
        self.client.force_login(user)
        response = self.client.get("/")

        self.assertContains(response, 'class="account-dropdown"')
        self.assertContains(response, "Пассажир")
        self.assertContains(response, '<a href="/auth/agreement/">Данные</a>', html=True)
        self.assertContains(response, '<a href="/auth/logout/">Выйти</a>', html=True)
        self.assertContains(response, "Сообщить об ошибке карты")
        self.assertNotContains(response, "Точность зависит от GPS")

    def test_demo_endpoint_is_removed(self):
        self.assertEqual(self.client.get("/api/demo/vehicles/").status_code, 404)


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
        user = make_driver("driver1", "12А")
        self.client.force_login(user)

        response = post_json(self.client, "/api/positions/send/", {"lat": 54.32, "lon": 48.41})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["route_number"], "12А")
        position = VehiclePosition.objects.get()
        self.assertEqual(position.user_id, user.id)

    def test_route_number_from_request_is_ignored(self):
        user = make_driver("driver1", "12А")
        self.client.force_login(user)

        response = post_json(
            self.client,
            "/api/positions/send/",
            {"lat": 54.32, "lon": 48.41, "route_number": "99"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["route_number"], "12А")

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

    def test_stale_map_cannot_send_a_guest_position_after_logout(self):
        user = make_passenger('stale-tab')
        self.client.force_login(user)
        self.assertContains(self.client.get('/'), f'data-broadcast-sender="{user.pk}"')
        self.client.logout()

        response = self.client.post(
            "/api/positions/send/",
            data=json.dumps({"lat": 54.31, "lon": 48.40}),
            content_type="application/json",
            headers={"X-ULTrack-Sender": str(user.pk)},
        )
        self.assertEqual(response.status_code, 409)
        self.assertEqual(VehiclePosition.objects.count(), 0)

    def test_nonfinite_or_out_of_range_numbers_are_rejected(self):
        for payload in (
            {"lat": 54.31, "lon": 48.40, "accuracy": float('inf')},
            {"lat": 54.31, "lon": 48.40, "accuracy": 10**400},
            {"lat": 10**400, "lon": 48.40},
        ):
            with self.subTest(payload=payload):
                self.assertEqual(post_json(self.client, '/api/positions/send/', payload).status_code, 400)
        self.assertFalse(VehiclePosition.objects.exists())


class PositionListTests(TestCase):
    def test_list_returns_only_fresh_driver_positions(self):
        fresh_user = make_driver("driver_fresh", "12")
        fresh = VehiclePosition.objects.create(
            user=fresh_user, lat=54.31, lon=48.40, accuracy=10
        )
        stale_user = make_driver("driver_stale", "13")
        stale = VehiclePosition.objects.create(
            user=stale_user, lat=54.20, lon=48.30, accuracy=50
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
        self.assertEqual(payload["positions"][0]["route_number"], "12")

    def test_own_guest_position_is_marked(self):
        post_json(self.client, "/api/positions/send/", {"lat": 54.31, "lon": 48.40})

        payload = self.client.get("/api/positions/").json()

        self.assertEqual(len(payload["positions"]), 1)
        self.assertTrue(payload["positions"][0]["is_own"])
        self.assertTrue(payload["positions"][0]["label"].startswith("Гость"))

    def test_other_guest_position_is_hidden(self):
        VehiclePosition.objects.create(
            session_key="someone-else", lat=54.31, lon=48.40, accuracy=15
        )

        response = self.client.get("/api/positions/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["positions"], [])

    def test_other_passenger_position_is_hidden(self):
        user = User.objects.create_user(username="passenger1", password="pass12345")
        Profile.objects.update_or_create(user=user, defaults={"role": "passenger"})
        VehiclePosition.objects.create(user=user, lat=54.31, lon=48.40, accuracy=15)

        payload = self.client.get("/api/positions/").json()

        self.assertEqual(payload["positions"], [])

    def test_other_driver_position_is_visible_with_route_number(self):
        driver = make_driver("driver1", "12А")
        VehiclePosition.objects.create(user=driver, lat=54.31, lon=48.40, accuracy=15)

        payload = self.client.get("/api/positions/").json()

        self.assertEqual(len(payload["positions"]), 1)
        item = payload["positions"][0]
        self.assertFalse(item["is_own"])
        self.assertTrue(item["is_driver"])
        self.assertEqual(item["route_number"], "12А")
        self.assertEqual(item["label"], "Водитель driver1 · № 12А")

    def test_authenticated_position_label_uses_role(self):
        user = User.objects.create_user(username="passenger1", password="pass12345")
        Profile.objects.update_or_create(user=user, defaults={"role": "passenger"})
        self.client.force_login(user)
        post_json(self.client, "/api/positions/send/", {"lat": 54.31, "lon": 48.40})

        payload = self.client.get("/api/positions/").json()

        self.assertEqual(payload["positions"][0]["label"], "Пассажир")
        self.assertTrue(payload["positions"][0]["is_own"])
        self.assertFalse(payload["positions"][0]["is_driver"])
        self.assertEqual(payload["positions"][0]["route_number"], "")

    def test_own_driver_label_contains_route_number(self):
        user = make_driver("driver1", "12А")
        self.client.force_login(user)
        post_json(self.client, "/api/positions/send/", {"lat": 54.31, "lon": 48.40})

        payload = self.client.get("/api/positions/").json()

        self.assertEqual(payload["positions"][0]["label"], "Водитель driver1 · № 12А")
        self.assertTrue(payload["positions"][0]["is_own"])

    def test_driver_sees_passenger_and_another_driver(self):
        viewer = make_driver("driver_viewer", "1")
        passenger = make_passenger("passenger1")
        other_driver = make_driver("driver_other", "12А")
        passenger_point = VehiclePosition.objects.create(
            user=passenger, lat=54.31, lon=48.40, accuracy=15
        )
        driver_point = VehiclePosition.objects.create(
            user=other_driver, lat=54.32, lon=48.41, accuracy=15
        )
        self.client.force_login(viewer)

        payload = self.client.get("/api/positions/").json()

        ids = [item["id"] for item in payload["positions"]]
        self.assertEqual(ids, [passenger_point.id, driver_point.id])
        passenger_item = next(item for item in payload["positions"] if item["id"] == passenger_point.id)
        self.assertEqual(passenger_item["label"], "Пассажир")
        self.assertNotIn(passenger.username, json.dumps(passenger_item))
        self.assertFalse(passenger_item["is_driver"])
        self.assertEqual(passenger_item["route_number"], "")
        driver_item = next(item for item in payload["positions"] if item["id"] == driver_point.id)
        self.assertEqual(driver_item["route_number"], "12А")
        self.assertTrue(driver_item["is_driver"])

    def test_driver_does_not_see_anonymous_guest(self):
        viewer = make_driver("driver_viewer", "1")
        VehiclePosition.objects.create(
            session_key="someone-else", lat=54.31, lon=48.40, accuracy=15
        )
        self.client.force_login(viewer)

        payload = self.client.get("/api/positions/").json()

        self.assertEqual(payload["positions"], [])

    def test_passenger_sees_driver_but_not_other_passenger(self):
        viewer = make_passenger("passenger_viewer")
        other_passenger = make_passenger("passenger_other")
        driver = make_driver("driver1", "12А")
        VehiclePosition.objects.create(
            user=other_passenger, lat=54.30, lon=48.39, accuracy=15
        )
        driver_point = VehiclePosition.objects.create(
            user=driver, lat=54.31, lon=48.40, accuracy=15
        )
        self.client.force_login(viewer)

        payload = self.client.get("/api/positions/").json()

        ids = [item["id"] for item in payload["positions"]]
        self.assertEqual(ids, [driver_point.id])
        self.assertEqual(payload["positions"][0]["route_number"], "12А")

    def test_list_rejects_post(self):
        response = self.client.post("/api/positions/", data={})

        self.assertEqual(response.status_code, 405)


class VisibilityUpdateTests(TestCase):
    def test_passenger_can_enable_and_disable_sharing(self):
        user = make_passenger("passenger1")
        self.client.force_login(user)

        enabled = post_json(self.client, "/api/visibility/", {"shared": True})
        self.assertEqual(enabled.status_code, 200)
        self.assertTrue(enabled.json()["shared"])
        self.assertTrue(Profile.objects.get(user=user).share_position)

        disabled = post_json(self.client, "/api/visibility/", {"shared": False})
        self.assertEqual(disabled.status_code, 200)
        self.assertFalse(disabled.json()["shared"])
        self.assertFalse(Profile.objects.get(user=user).share_position)

    def test_anonymous_cannot_change_visibility(self):
        response = post_json(self.client, "/api/visibility/", {"shared": True})

        self.assertEqual(response.status_code, 403)
        self.assertFalse(Profile.objects.exists())

    def test_driver_cannot_change_visibility(self):
        user = make_driver("driver1", "12А")
        self.client.force_login(user)

        response = post_json(self.client, "/api/visibility/", {"shared": True})

        self.assertEqual(response.status_code, 403)
        self.assertFalse(Profile.objects.get(user=user).share_position)

    def test_invalid_body_is_rejected(self):
        user = make_passenger("passenger1")
        self.client.force_login(user)

        cases = ["not json", {}, {"shared": "yes"}, {"shared": 1}]
        for payload in cases:
            with self.subTest(payload=payload):
                data = payload if isinstance(payload, str) else json.dumps(payload)
                response = self.client.post(
                    "/api/visibility/",
                    data=data,
                    content_type="application/json",
                )
                self.assertEqual(response.status_code, 400)

        self.assertFalse(Profile.objects.get(user=user).share_position)

    def test_visibility_rejects_get(self):
        response = self.client.get("/api/visibility/")

        self.assertEqual(response.status_code, 405)


class SharedPassengerVisibilityTests(TestCase):
    def make_shared_passenger(self, username="passenger_shared", shared=True):
        user = make_passenger(username)
        Profile.objects.filter(user=user).update(share_position=shared)
        return user

    def test_shared_passenger_visible_to_anonymous_guest(self):
        user = self.make_shared_passenger()
        point = VehiclePosition.objects.create(user=user, lat=54.31, lon=48.40, accuracy=15)

        payload = self.client.get("/api/positions/").json()

        ids = [item["id"] for item in payload["positions"]]
        self.assertEqual(ids, [point.id])
        item = payload["positions"][0]
        self.assertTrue(item["is_shared"])
        self.assertFalse(item["is_driver"])
        self.assertEqual(item["route_number"], "")
        self.assertEqual(item["label"], "Пассажир")
        self.assertNotIn(user.username, json.dumps(item))

    def test_shared_passenger_visible_to_driver_and_passenger(self):
        shared = self.make_shared_passenger()
        viewer_driver = make_driver("driver_viewer", "1")
        viewer_passenger = make_passenger("passenger_viewer")
        point = VehiclePosition.objects.create(user=shared, lat=54.31, lon=48.40, accuracy=15)

        self.client.force_login(viewer_driver)
        self.assertIn(point.id, [item["id"] for item in self.client.get("/api/positions/").json()["positions"]])

        self.client.force_login(viewer_passenger)
        self.assertIn(point.id, [item["id"] for item in self.client.get("/api/positions/").json()["positions"]])

    def test_unshared_passenger_stays_hidden_for_guest_and_passenger(self):
        user = self.make_shared_passenger(shared=False)
        VehiclePosition.objects.create(user=user, lat=54.31, lon=48.40, accuracy=15)

        self.assertEqual(self.client.get("/api/positions/").json()["positions"], [])

        self.client.force_login(make_passenger("passenger_viewer"))
        self.assertEqual(self.client.get("/api/positions/").json()["positions"], [])

    def test_share_flag_follows_profile_not_position_age(self):
        # Переключение профиля сразу меняет видимость свежей точки.
        user = self.make_shared_passenger()
        VehiclePosition.objects.create(user=user, lat=54.31, lon=48.40, accuracy=15)
        self.assertEqual(len(self.client.get("/api/positions/").json()["positions"]), 1)

        Profile.objects.filter(user=user).update(share_position=False)
        self.assertEqual(self.client.get("/api/positions/").json()["positions"], [])

    def test_map_page_shows_share_toggle_only_for_passenger(self):
        passenger = make_passenger("passenger1")
        self.client.force_login(passenger)
        self.assertContains(self.client.get("/"), 'id="share-toggle"')

        self.client.logout()
        self.assertNotContains(self.client.get("/"), 'id="share-toggle"')

        driver = make_driver("driver1", "12А")
        self.client.force_login(driver)
        self.assertNotContains(self.client.get("/"), 'id="share-toggle"')
