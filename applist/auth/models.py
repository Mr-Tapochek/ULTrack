from django.db import models
from django.contrib.auth.models import User

ROLE_CHOICES = [
    ('passenger', 'Пассажир'),
    ('driver', 'Водитель'),
]

class Profile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE)
    role = models.CharField(max_length=10, choices=ROLE_CHOICES, default='passenger', verbose_name='Роль')
    gps_allow = models.BooleanField(default=False, verbose_name='Разрешение')
    session_key = models.CharField(max_length=40, null=True, blank=True)
    route_number = models.CharField(
        max_length=20,
        blank=True,
        default='',
        verbose_name='Номер маршрута',
        help_text='Указывается при регистрации водителя и виден пассажирам на карте.',
    )
    share_position = models.BooleanField(
        default=False,
        verbose_name='Разрешить другим пользователям видеть Вас',
        help_text='Пассажир включает показ своей точки всем пользователям карты.',
    )

    def __str__(self):
        return f'{self.user.username} - {self.user.profile.role}'
