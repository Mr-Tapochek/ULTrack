from django.contrib.auth.models import User
from django.test import TestCase

from .forms import UserRegisterForm
from .models import Profile


class UserRegisterFormTests(TestCase):
    def test_driver_registration_saves_route_number(self):
        form = UserRegisterForm(
            data={
                "username": "driver1",
                "email": "driver1@example.com",
                "password1": "complex-pass-123",
                "password2": "complex-pass-123",
                "role": "driver",
                "gps_allow": True,
                "route_number": "12А",
            }
        )

        self.assertTrue(form.is_valid(), form.errors)
        user = form.save()
        profile = Profile.objects.get(user=user)
        self.assertEqual(profile.role, "driver")
        self.assertEqual(profile.route_number, "12А")

    def test_driver_registration_requires_route_number(self):
        form = UserRegisterForm(
            data={
                "username": "driver2",
                "email": "driver2@example.com",
                "password1": "complex-pass-123",
                "password2": "complex-pass-123",
                "role": "driver",
                "gps_allow": True,
                "route_number": "   ",
            }
        )

        self.assertFalse(form.is_valid())
        self.assertIn("route_number", form.errors)
        self.assertEqual(User.objects.count(), 0)

    def test_passenger_route_number_is_ignored(self):
        form = UserRegisterForm(
            data={
                "username": "passenger1",
                "email": "passenger1@example.com",
                "password1": "complex-pass-123",
                "password2": "complex-pass-123",
                "role": "passenger",
                "gps_allow": True,
                "route_number": "12А",
            }
        )

        self.assertTrue(form.is_valid(), form.errors)
        user = form.save()
        profile = Profile.objects.get(user=user)
        self.assertEqual(profile.role, "passenger")
        self.assertEqual(profile.route_number, "")

    def test_route_number_is_stripped(self):
        form = UserRegisterForm(
            data={
                "username": "driver3",
                "email": "driver3@example.com",
                "password1": "complex-pass-123",
                "password2": "complex-pass-123",
                "role": "driver",
                "gps_allow": True,
                "route_number": "  27Б  ",
            }
        )

        self.assertTrue(form.is_valid(), form.errors)
        user = form.save()
        self.assertEqual(user.profile.route_number, "27Б")


class RegisterPageTests(TestCase):
    def test_registration_displays_expandable_consent(self):
        response = self.client.get('/auth/register/')
        self.assertContains(response, '<details class="consent-details">')
        self.assertContains(response, 'Прочитать согласие на обработку персональных данных')
        self.assertContains(response, 'Пароль хранится в виде хеша')
        self.assertContains(response, 'Начать трансляцию')
        self.assertContains(response, 'id="id_gps_allow"')

    def test_registration_requires_consent(self):
        form = UserRegisterForm(data={
            'username': 'passenger2', 'email': 'passenger2@example.com',
            'password1': 'complex-pass-123', 'password2': 'complex-pass-123',
            'role': 'passenger',
        })
        self.assertFalse(form.is_valid())
        self.assertIn('gps_allow', form.errors)

    def test_register_page_contains_route_number_field(self):
        response = self.client.get("/auth/register/")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'id="id_route_number"')
