from django.urls import path

from .views import (
    map_page,
    position_list,
    position_receive,
    visibility_update,
)

urlpatterns = [
    path('', map_page, name='map'),
    path('api/positions/', position_list, name='position_list'),
    path('api/positions/send/', position_receive, name='position_receive'),
    path('api/visibility/', visibility_update, name='visibility_update'),
]
