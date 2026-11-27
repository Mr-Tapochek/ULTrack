"""Локальный HTTPS-сервер для Django.

Обычный manage.py runserver отдаёт только HTTP. Geolocation API браузера
требует HTTPS (кроме localhost), поэтому этот файл поднимает тот же Django
через wsgiref + TLS. Сертификат создаёт start_https.ps1.

Переменная ULTRACK_PLAIN_HTTP=1 включает режим без шифрования — он нужен
только как «начинка» для HTTPS-туннеля (start_tunnel.cmd): туннель сам
шифрует канал между пользователем и сайтом.
"""

import os
import ssl
from pathlib import Path
from socketserver import ThreadingMixIn
from wsgiref.simple_server import WSGIRequestHandler, WSGIServer

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "app.settings")

import django  # noqa: E402

django.setup()

from django.conf import settings  # noqa: E402
from django.contrib.staticfiles.handlers import StaticFilesHandler  # noqa: E402
from django.core.wsgi import get_wsgi_application  # noqa: E402


BASE_DIR = Path(__file__).resolve().parent
CERT_DIR = BASE_DIR / ".https"
CERT_FILE = CERT_DIR / "cert.pem"
KEY_FILE = CERT_DIR / "key.pem"


class SecureWSGIRequestHandler(WSGIRequestHandler):
    """Сообщает Django, что запрос пришёл по HTTPS.

    Без этого Django считает схему http и отклоняет POST с Origin
    https://... как несовпадающий с разрешённым источником CSRF.
    """

    def get_environ(self):
        environ = super().get_environ()
        # wsgiref создаёт отдельный ServerHandler и сам вычисляет wsgi.url_scheme
        # через guess_scheme(), который смотрит на переменную HTTPS. Без этого
        # Django считает запрос http и отклоняет POST из-за несовпадения Origin.
        environ["HTTPS"] = "on"
        return environ


class SecureWSGIServer(ThreadingMixIn, WSGIServer):
    allow_reuse_address = True
    daemon_threads = True

    def __init__(self, *args, ssl_context=None, **kwargs):
        self.ssl_context = ssl_context
        super().__init__(*args, **kwargs)

    def get_request(self):
        request, client_address = self.socket.accept()
        if self.ssl_context is None:
            return request, client_address
        try:
            wrapped = self.ssl_context.wrap_socket(request, server_side=True)
        except Exception:
            request.close()
            raise
        return wrapped, client_address


def main():
    # Обычный HTTP-режим нужен только за HTTPS-туннелем (serveo): туннель сам
    # шифрует канал между пользователем и сайтом, а Django должен считать
    # схему https, чтобы не отклонять POST из-за CSRF.
    plain_http = os.environ.get("ULTRACK_PLAIN_HTTP") == "1"

    context = None
    if not plain_http:
        if not CERT_FILE.exists() or not KEY_FILE.exists():
            raise SystemExit("Нет сертификата. Запустите start_https.cmd — он создаст его.")
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(certfile=str(CERT_FILE), keyfile=str(KEY_FILE))

    host = os.environ.get("ULTRACK_HOST", "0.0.0.0")
    port = int(os.environ.get("ULTRACK_PORT", "8000"))

    application = get_wsgi_application()
    # Раздаём статику и при DEBUG=False: на встроенном сервере он всё равно
    # единственный, а без обработчика CSS/JS не загрузятся и карта не появится.
    if "django.contrib.staticfiles" in settings.INSTALLED_APPS:
        application = StaticFilesHandler(application)

    server = SecureWSGIServer((host, port), SecureWSGIRequestHandler, ssl_context=context)
    server.set_app(application)
    if plain_http:
        print(f"ULTrack HTTP (для туннеля): http://{host}:{port}/")
    else:
        print(f"ULTrack HTTPS: https://localhost:{port}/")
        print("Для других устройств: https://<IP-компьютера>:port/ — примите предупреждение сертификата.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
