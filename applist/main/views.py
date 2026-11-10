import json
from datetime import timedelta

from django.http import JsonResponse
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from .models import VehiclePosition


# Сколько секунд точка считается актуальной. Браузер передаёт координаты
# каждые 5 секунд, поэтому 30 секунд — запас на один-два пропущенных запроса.
# По схеме проекта устаревшую точку нельзя показывать как текущую.
POSITION_TTL_SECONDS = 30

# Защита от слишком частых обновлений с одного браузера.
MIN_SEND_INTERVAL_SECONDS = 1


# Только демонстрационные точки вокруг центра Ульяновска.
# Это НЕ координаты настоящих маршруток и не источник GPS.
DEMO_VEHICLES = [
    {"id": "demo-1", "route_number": "1", "lat": 54.3142, "lon": 48.4031},
    {"id": "demo-2", "route_number": "2", "lat": 54.3087, "lon": 48.3975},
    {"id": "demo-3", "route_number": "3", "lat": 54.3210, "lon": 48.4142},
    {"id": "demo-4", "route_number": "4", "lat": 54.3050, "lon": 48.4250},
]


def map_page(request):
    """Отображает карту с демонстрационными и реальными точками передатчиков."""
    return render(request, "map.html")


@require_GET
def demo_vehicle_locations(request):
    """Возвращает пример JSON-ответа для JavaScript карты."""
    now = timezone.now().isoformat()
    vehicles = [
        {
            **vehicle,
            "accuracy_m": 25,
            "updated_at": now,
            "is_demo": True,
        }
        for vehicle in DEMO_VEHICLES
    ]
    return JsonResponse({"mode": "demo", "vehicles": vehicles})


def _transmitter_key(request):
    """Определяет, к кому привязать точку: к пользователю или к гостевой сессии."""
    if request.user.is_authenticated:
        return {"user": request.user}
    if not request.session.session_key:
        request.session.create()
    return {"session_key": request.session.session_key}


def _position_label(position):
    if position.user_id:
        profile = getattr(position.user, "profile", None)
        role = "Водитель" if profile and profile.role == "driver" else "Пассажир"
        return f"{role} {position.user.username}"
    return f"Гость {position.session_key[:4]}"


def _valid_coordinate(value, minimum, maximum):
    """Проверяет, что координата — число в допустимом диапазоне."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    value = float(value)
    return value if minimum <= value <= maximum else None


def _valid_accuracy(value):
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    value = float(value)
    return value if value >= 0 else None


@require_POST
def position_receive(request):
    """Принимает координату от браузера и сохраняет её как последнюю точку.

    Браузер присылает JSON: {"lat": 54.31, "lon": 48.40, "accuracy": 15}.
    Номер маршрута и другие данные от браузера не принимаются: по схеме
    проекта сервер не доверяет клиенту в этом.
    """
    try:
        payload = json.loads(request.body.decode("utf-8") or "{}")
    except (json.JSONDecodeError, UnicodeDecodeError):
        return JsonResponse({"error": "Ожидался JSON-объект."}, status=400)

    if not isinstance(payload, dict):
        return JsonResponse({"error": "Ожидался JSON-объект."}, status=400)

    lat = _valid_coordinate(payload.get("lat"), -90, 90)
    lon = _valid_coordinate(payload.get("lon"), -180, 180)
    if lat is None or lon is None:
        return JsonResponse(
            {"error": "Нужны числовые lat от -90 до 90 и lon от -180 до 180."},
            status=400,
        )

    accuracy = _valid_accuracy(payload.get("accuracy"))
    if payload.get("accuracy") is not None and accuracy is None:
        return JsonResponse({"error": "accuracy должна быть неотрицательным числом."}, status=400)

    transmitter = _transmitter_key(request)
    existing = VehiclePosition.objects.filter(**transmitter).first()
    if existing and timezone.now() - existing.updated_at < timedelta(seconds=MIN_SEND_INTERVAL_SECONDS):
        return JsonResponse({"error": "Слишком частые обновления координаты."}, status=429)

    position, created = VehiclePosition.objects.update_or_create(
        **transmitter,
        defaults={"lat": lat, "lon": lon, "accuracy": accuracy},
    )

    return JsonResponse(
        {
            "status": "ok",
            "created": created,
            "lat": position.lat,
            "lon": position.lon,
            "accuracy_m": position.accuracy,
            "updated_at": position.updated_at.isoformat(),
            "ttl_seconds": POSITION_TTL_SECONDS,
        }
    )


@require_GET
def position_list(request):
    """Отдаёт только свежие точки передатчиков и помечает собственную точку."""
    cutoff = timezone.now() - timedelta(seconds=POSITION_TTL_SECONDS)
    fresh = VehiclePosition.objects.filter(updated_at__gte=cutoff).order_by("updated_at")

    session_key = request.session.session_key
    positions = []
    for position in fresh:
        if request.user.is_authenticated:
            is_own = position.user_id == request.user.id
        else:
            is_own = bool(session_key) and position.session_key == session_key

        positions.append(
            {
                "id": position.id,
                "label": _position_label(position),
                "lat": position.lat,
                "lon": position.lon,
                "accuracy_m": round(position.accuracy, 1) if position.accuracy is not None else None,
                "updated_at": position.updated_at.isoformat(),
                "is_own": is_own,
            }
        )

    return JsonResponse(
        {
            "mode": "live",
            "ttl_seconds": POSITION_TTL_SECONDS,
            "positions": positions,
        }
    )
