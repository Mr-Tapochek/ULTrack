"""Публичная ссылка ULTrack через бесплатный HTTPS-туннель Pinggy.

Поднимает локальный HTTP-сервер и туннель. Pinggy сам шифрует канал от
пользователя до сайта, поэтому для геолокации браузер видит настоящий HTTPS.
Адреса бесплатного туннеля печатаются в консоль и могут меняться.
"""

import os
import subprocess
import sys
import time
from pathlib import Path

try:
    import pinggy
except ImportError:
    raise SystemExit(
        "Не найден пакет pinggy. Установите зависимости: "
        "..\\venv\\Scripts\\python.exe -m pip install -r ..\\requirements.txt"
    )

BASE_DIR = Path(__file__).resolve().parent
PYTHON = BASE_DIR.parent / "venv" / "Scripts" / "python.exe"
PORT = int(os.environ.get("ULTRACK_TUNNEL_PORT", "8001"))

if not PYTHON.exists():
    raise SystemExit(f"Не найден Python: {PYTHON}")

env = os.environ.copy()
env.update(
    {
        "ULTRACK_PLAIN_HTTP": "1",
        "ULTRACK_HOST": "127.0.0.1",
        "ULTRACK_PORT": str(PORT),
        "DJANGO_ALLOWED_HOSTS": "*",
        # Домены бесплатных туннелей; без них Django отклонит POST из-за CSRF.
        "DJANGO_CSRF_TRUSTED_ORIGINS": ",".join(
            [
                "https://*.pinggy-free.link",
                "https://*.free.pinggy.net",
                "https://*.pinggy.link",
                "https://*.serveo.net",
                "https://*.serveousercontent.com",
                "https://*.localhost.run",
                "https://*.lhr.life",
            ]
        ),
    }
)

subprocess.run(
    [str(PYTHON), str(BASE_DIR / "manage.py"), "migrate", "--noinput"],
    cwd=BASE_DIR,
    env=env,
    check=True,
)

server = subprocess.Popen(
    [str(PYTHON), str(BASE_DIR / "https_server.py")],
    cwd=BASE_DIR,
    env=env,
)
print(f"Локальный сервер для туннеля: http://127.0.0.1:{PORT}/ (PID {server.pid})", flush=True)
print("Подключаюсь к Pinggy...", flush=True)

try:
    tunnel = pinggy.start_tunnel(forwardto=f"localhost:{PORT}", autoreconnect=True)
    last_urls = None
    while True:
        urls = tuple(tunnel.urls)
        if urls != last_urls:
            print("Публичные адреса:", flush=True)
            for url in urls:
                print(f"  {url}", flush=True)
            print(
                "Pinggy перед сайтом показывает страницу 'Enter site' — нажмите её один раз.",
                flush=True,
            )
            last_urls = urls
        time.sleep(5)
except KeyboardInterrupt:
    print("Остановка...", flush=True)
finally:
    if server.poll() is None:
        server.terminate()
        try:
            server.wait(timeout=5)
        except subprocess.TimeoutExpired:
            server.kill()
    sys.exit(0)
