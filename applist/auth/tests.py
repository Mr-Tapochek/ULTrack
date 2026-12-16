from django.contrib.auth.models import User
from django.contrib.sessions.models import Session
from django.test import Client, TestCase

from main.models import VehiclePosition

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
        self.assertContains(response, 'Прочитать пользовательское соглашение')
        self.assertContains(response, 'Прочитать согласие на обработку персональных данных')
        self.assertContains(response, 'пароль хранится в виде хеша')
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


class AgreementAndWithdrawalTests(TestCase):
    def test_agreement_page_explains_data_and_withdrawal(self):
        response = self.client.get('/auth/agreement/')

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Пользовательское соглашение')
        self.assertContains(response, 'Отозвать согласие и удалить аккаунт')
        self.assertContains(response, 'Начать трансляцию')

    def test_registration_contains_full_agreement(self):
        response = self.client.get('/auth/register/')

        self.assertContains(response, 'Прочитать пользовательское соглашение')
        self.assertContains(response, 'Правила использования')
        self.assertContains(response, 'Данные учётной записи хранятся до её удаления')

    def test_withdrawal_requires_login_and_password(self):
        self.assertEqual(self.client.get('/auth/withdraw-consent/').status_code, 302)

        user = User.objects.create_user(username='withdraw-user', password='pass12345')
        Profile.objects.create(user=user, role='passenger', gps_allow=True)
        VehiclePosition.objects.create(user=user, lat=54.31, lon=48.40)
        self.client.force_login(user)
        session_key = self.client.session.session_key

        wrong = self.client.post('/auth/withdraw-consent/', {'password': 'wrong'})
        self.assertEqual(wrong.status_code, 200)
        self.assertTrue(User.objects.filter(pk=user.pk).exists())

        deleted = self.client.post('/auth/withdraw-consent/', {'password': 'pass12345'}, follow=True)
        self.assertRedirects(deleted, '/auth/agreement/')
        self.assertContains(deleted, 'Согласие отозвано.')
        self.assertFalse(deleted.wsgi_request.user.is_authenticated)
        self.assertFalse(User.objects.filter(pk=user.pk).exists())
        self.assertFalse(Profile.objects.filter(user_id=user.pk).exists())
        self.assertFalse(VehiclePosition.objects.filter(user_id=user.pk).exists())
        self.assertFalse(Session.objects.filter(session_key=session_key).exists())

    def test_login_returns_to_agreement(self):
        User.objects.create_user(username='data-user', password='pass12345')
        response = self.client.get('/auth/login/', {'next': '/auth/agreement/'})
        self.assertContains(response, 'name="next" value="/auth/agreement/"')
        response = self.client.post('/auth/login/', {
            'username': 'data-user', 'password': 'pass12345', 'next': '/auth/agreement/',
        })
        self.assertRedirects(response, '/auth/agreement/')

    def test_login_ignores_external_redirect(self):
        User.objects.create_user(username='data-user', password='pass12345')
        response = self.client.post('/auth/login/', {
            'username': 'data-user', 'password': 'pass12345', 'next': 'https://example.com/',
        })
        self.assertRedirects(response, '/')

    def test_withdrawal_rejects_get_as_deletion(self):
        user = User.objects.create_user(username='withdraw-user', password='pass12345')
        Profile.objects.create(user=user, role='passenger', gps_allow=True)
        self.client.force_login(user)

        response = self.client.get('/auth/withdraw-consent/')

        self.assertEqual(response.status_code, 200)
        self.assertTrue(User.objects.filter(pk=user.pk).exists())

    def test_withdrawal_requires_csrf_token(self):
        user = User.objects.create_user(username='csrf-user', password='pass12345')
        Profile.objects.create(user=user, role='passenger', gps_allow=True)
        csrf_client = Client(enforce_csrf_checks=True)
        csrf_client.force_login(user)

        response = csrf_client.post('/auth/withdraw-consent/', {'password': 'pass12345'})

        self.assertEqual(response.status_code, 403)
        self.assertTrue(User.objects.filter(pk=user.pk).exists())
