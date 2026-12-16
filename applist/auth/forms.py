from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User
from .models import Profile


class WithdrawConsentForm(forms.Form):
    password = forms.CharField(
        label='Текущий пароль',
        strip=False,
        widget=forms.PasswordInput(attrs={'autocomplete': 'current-password'}),
    )

    def __init__(self, user, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user

    def clean_password(self):
        password = self.cleaned_data['password']
        if not self.user.check_password(password):
            raise forms.ValidationError('Неверный пароль. Данные не удалены.')
        return password


class UserRegisterForm(UserCreationForm):
    role = forms.ChoiceField(
        choices=Profile._meta.get_field('role').choices,
        widget=forms.RadioSelect,
        label='Кто вы?',
    )
    route_number = forms.CharField(
        required=False,
        max_length=20,
        label='Номер маршрута',
        widget=forms.TextInput(attrs={
            'placeholder': 'Например, 12А',
            'autocomplete': 'off',
        }),
    )
    gps_allow = forms.BooleanField(
        label='Я согласен с условиями обработки персональных данных',
        required=True,
        error_messages={'required': 'Пожалуйста, подтвердите согласие.'}
    )
    class Meta:
        model = User
        fields = ['username', 'email', 'password1', 'password2', 'role']

    def clean(self):
        cleaned_data = super().clean()
        role = cleaned_data.get('role')
        route_number = (cleaned_data.get('route_number') or '').strip()

        if role == 'driver' and not route_number:
            self.add_error('route_number', 'Укажите номер маршрута.')
        if role != 'driver':
            # Пассажиру номер маршрута не нужен, даже если он его ввёл.
            route_number = ''

        cleaned_data['route_number'] = route_number
        return cleaned_data

    def save(self, commit=True):
        user = super().save(commit=commit)
        if commit:
            Profile.objects.create(
                user=user,
                role=self.cleaned_data['role'],
                route_number=self.cleaned_data.get('route_number', ''),
                gps_allow=self.cleaned_data['gps_allow'],
            )
        return user
