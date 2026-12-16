from django.conf import settings
from django.db import models


class VehiclePosition(models.Model):
    """Последняя известная точка одного передатчика.

    По схеме проекта историю пути не храним: одна строка на передатчика
    (авторизованный пользователь или гостевая сессия), которая обновляется
    каждой новой координатой. Точка считается актуальной недолго — сколько,
    задаёт представление через POSITION_TTL_SECONDS.
    """

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name='vehicle_position',
        verbose_name='Пользователь',
    )
    session_key = models.CharField(
        max_length=40,
        blank=True,
        default='',
        verbose_name='Ключ сессии гостя',
    )
    lat = models.FloatField('Широта')
    lon = models.FloatField('Долгота')
    accuracy = models.FloatField('Точность, м', null=True, blank=True)
    updated_at = models.DateTimeField('Время обновления', auto_now=True, db_index=True)

    class Meta:
        verbose_name = 'Точка передатчика'
        verbose_name_plural = 'Точки передатчиков'
        constraints = [
            models.UniqueConstraint(
                fields=['session_key'],
                condition=~models.Q(session_key=''),
                name='unique_guest_session_key',
            ),
        ]

    def __str__(self):
        who = self.user.username if self.user_id else f'гость {self.session_key[:4]}'
        return f'{who}: {self.lat}, {self.lon}'
