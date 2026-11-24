from django.urls import path

from .views import (
    demo_vehicle_locations,
    map_page,
    position_list,
    position_receive,
)

urlpatterns = [
    path('', map_page, name='map'),
    path('api/demo/vehicles/', demo_vehicle_locations, name='demo_vehicle_locations'),
    path('api/positions/', position_list, name='position_list'),
    path('api/positions/send/', position_receive, name='position_receive'),
]
