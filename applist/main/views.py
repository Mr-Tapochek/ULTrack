import json
from datetime import timedelta
from math import isfinite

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


def map_page(request):
    """Отображает карту с реальными точками передатчиков."""
    return render(request, "map.html")


def _transmitter_key(request):
    """Определяет, к кому привязать точку: к пользователю или к гостевой сессии."""
    if request.user.is_authenticated:
        return {"user": request.user}
    if not request.session.session_key:
        request.session.create()
    return {"session_key": request.session.session_key}


def _profile(position):
    if not position.user_id:
        return None
    return getattr(position.user, "profile", None)


def _viewer_is_driver(request):
    """Роль смотрящего: только зарегистрированный водитель видит всех пользователей."""
    if not request.user.is_authenticated:
        return False
    profile = getattr(request.user, "profile", None)
    return bool(profile and profile.role == "driver")


def _position_label(position):
    profile = _profile(position)
    if position.user_id:
        if profile and profile.role == "driver":
            route = f" · № {profile.route_number}" if profile.route_number else ""
            return f"Водитель {position.user.username}{route}"
        return f"Пассажир {position.user.username}"
    return f"Гость {position.session_key[:4]}"


def _valid_coordinate(value, minimum, maximum):
    """Проверяет, что координата — число в допустимом диапазоне."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value) if minimum <= value <= maximum else None


def _valid_accuracy(value):
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        value = float(value)
    except OverflowError:
        return None
    return value if isfinite(value) and value >= 0 else None


@require_POST
def position_receive(request):
    """Принимает координату от браузера и сохраняет её как последнюю точку.

    Браузер присылает JSON: {"lat": 54.31, "lon": 48.40, "accuracy": 15}.
    Номер маршрута берётся из профиля водителя, а не из запроса: клиенту
    нельзя доверять данные, которые видят другие пользователи.
    """
    expected_sender = request.headers.get("X-ULTrack-Sender")
    if expected_sender is not None:
        current_sender = str(request.user.pk) if request.user.is_authenticated else "guest"
        if expected_sender != current_sender:
            return JsonResponse({"error": "Сессия изменилась. Обновите карту."}, status=409)

    try:
        payload = json.loads(request.body.decode("utf-8") or "{}")
    except (ValueError, RecursionError):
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

    profile = _profile(position)
    route_number = profile.route_number if profile and profile.role == "driver" else ""

    return JsonResponse(
        {
            "status": "ok",
            "created": created,
            "lat": position.lat,
            "lon": position.lon,
            "accuracy_m": position.accuracy,
            "route_number": route_number,
            "updated_at": position.updated_at.isoformat(),
            "ttl_seconds": POSITION_TTL_SECONDS,
        }
    )


@require_POST
def visibility_update(request):
    """Пассажир включает или выключает видимость своей точки для всех.

    Состояние хранится в профиле, поэтому сохраняется между сеансами и
    действует, когда пассажир включил трансляцию. Водитель виден всем без
    переключателя, а точка гостя по-прежнему видна только ему самому.
    """
    if not request.user.is_authenticated:
        return JsonResponse(
            {"error": "Войдите, чтобы изменить видимость своей точки."},
            status=403,
        )

    profile = getattr(request.user, "profile", None)
    if not profile or profile.role != "passenger":
        return JsonResponse(
            {"error": "Переключатель доступен только пассажирам."},
            status=403,
        )

    try:
        payload = json.loads(request.body.decode("utf-8") or "{}")
    except (json.JSONDecodeError, UnicodeDecodeError):
        return JsonResponse({"error": "Ожидался JSON-объект."}, status=400)

    if not isinstance(payload, dict) or not isinstance(payload.get("shared"), bool):
        return JsonResponse({"error": "Нужно булево значение shared."}, status=400)

    profile.share_position = payload["shared"]
    profile.save(update_fields=["share_position"])
    return JsonResponse({"shared": profile.share_position})


@require_GET
def position_list(request):
    """Отдаёт свежие точки по роли смотрящего.

    Водитель видит всех зарегистрированных пользователей (водителей и
    пассажиров). Остальные — только водителей и пассажиров, которые сами
    разрешили показывать свою точку. Своя точка видна автору, а анонимные
    гости по-прежнему скрыты от всех, кроме себя.
    """
    cutoff = timezone.now() - timedelta(seconds=POSITION_TTL_SECONDS)
    fresh = (
        VehiclePosition.objects.select_related("user", "user__profile")
        .filter(updated_at__gte=cutoff)
        .order_by("updated_at")
    )

    session_key = request.session.session_key
    viewer_is_driver = _viewer_is_driver(request)
    positions = []
    for position in fresh:
        if request.user.is_authenticated:
            is_own = position.user_id == request.user.id
        else:
            is_own = bool(session_key) and position.session_key == session_key

        profile = _profile(position)
        is_driver = bool(profile and profile.role == "driver")
        is_shared = bool(profile and not is_driver and profile.share_position)

        # Своя точка нужна автору, чтобы видеть результат своей трансляции.
        if is_own:
            pass
        # Водителю видны все пользователи с учётной записью.
        elif viewer_is_driver and position.user_id:
            pass
        # Водителей и пассажиров с включённым показом видят все.
        elif is_driver or is_shared:
            pass
        else:
            # Пассажиры без разрешения и анонимные гости — скрыты от других.
            continue

        positions.append(
            {
                "id": position.id,
                "label": _position_label(position),
                "lat": position.lat,
                "lon": position.lon,
                "accuracy_m": round(position.accuracy, 1) if position.accuracy is not None else None,
                "route_number": profile.route_number if is_driver else "",
                "updated_at": position.updated_at.isoformat(),
                "is_own": is_own,
                "is_driver": is_driver,
                "is_shared": is_shared,
            }
        )

    return JsonResponse(
        {
            "mode": "live",
            "ttl_seconds": POSITION_TTL_SECONDS,
            "positions": positions,
        }
    )
