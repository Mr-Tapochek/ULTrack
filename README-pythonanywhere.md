# Постоянная бесплатная ссылка на PythonAnywhere

PythonAnywhere — бесплатный хостинг для Django. Он даёт постоянный HTTPS-адрес вида
`https://<имя-пользователя>.pythonanywhere.com`, и сайт работает 24/7 без вашего
компьютера. Это самый простой способ получить ссылку, которая не меняется после
каждого запуска.

## Что подготовлено в проекте

- `DEBUG = False` и разрешён домен `*.pythonanywhere.com`.
- `STATIC_ROOT = applist/staticfiles` для команды `collectstatic`.
- `applist/app/wsgi.py` сам добавляет каталог проекта в `sys.path`.
- HTTPS и домен предоставляет сам хостинг, поэтому геолокация работает.

## 1. Залейте свежую версию на GitHub

На своём компьютере:

```bash
git push origin feature-Maksim
```

Если работа идёт в отдельной ветке хостинга (например, `ultrack-hosting`, с которой
склонирован PythonAnywhere), отправляйте её так:

```bash
git push origin feature-Maksim:ultrack-hosting
```

На хостинге удобно клонировать именно ту ветку, которую вы запушили.

## 2. Создайте аккаунт

1. Откройте `https://www.pythonanywhere.com/registration/register/beginner/`.
2. Создайте бесплатный аккаунт. Запомните имя пользователя — оно станет частью
   адреса сайта, например `https://ultrack.pythonanywhere.com`.

## 3. Загрузите проект на хостинг

На PythonAnywhere откройте вкладку **Consoles → Bash** и выполните:

```bash
git clone https://github.com/Mr-Tapochek/ULTrack.git
cd ULTrack
mkvirtualenv ultrack-env --python=/usr/bin/python3.11
pip install -r requirements.txt
```

Если уже есть клон, вместо `git clone` используйте `git pull`.

Затем подготовьте базу и статику:

```bash
cd ~/ULTrack/applist
python manage.py migrate --noinput
python manage.py collectstatic --noinput
python manage.py createsuperuser
```

`createsuperuser` нужен только для доступа к `/admin/`, на работу карты он не влияет.

## 4. Настройте веб-приложение

Откройте вкладку **Web → Add a new web app → Manual configuration** и выберите
Python 3.11. После создания приложения в настройках укажите:

| Поле                | Значение                                        |
|---------------------|-------------------------------------------------|
| Source code         | `/home/<пользователь>/ULTrack/applist`          |
| Working directory   | `/home/<пользователь>/ULTrack/applist`          |
| Virtualenv          | `/home/<пользователь>/.virtualenvs/ultrack-env` |
| Static files URL    | `/static/`                                      |
| Static files directory | `/home/<пользователь>/ULTrack/applist/staticfiles` |

PythonAnywhere использует собственный WSGI-файл — ссылка на него есть на вкладке
Web (**WSGI configuration file**, обычно `/var/www/<имя-пользователя>_pythonanywhere_com_wsgi.py`).
Замените его содержимое целиком на такой код:

```python
import os
import sys

path = "/home/<пользователь>/ULTrack/applist"
if path not in sys.path:
    sys.path.insert(0, path)

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "app.settings")

from django.core.wsgi import get_wsgi_application
application = get_wsgi_application()
```

Виртуальную среду в этом файле указывать не нужно: PythonAnywhere подключает
путь из поля **Virtualenv** сам. Файл `applist/app/wsgi.py` из репозитория
веб-приложение не использует, он нужен для локальных запусков.

Перед публикацией соглашения добавьте в WSGI-файл перед вызовом
`get_wsgi_application()` две переменные окружения: `ULTRACK_DATA_OPERATOR`
(имя или наименование оператора данных) и `ULTRACK_DATA_CONTACT` (контакт
для обращений по персональным данным). Проверьте, что текст соответствует
фактическим правилам хранения, резервирования и удаления данных.

## 5. Обновляйте сайт

Когда вы пушите новые изменения, на PythonAnywhere достаточно:

```bash
cd ~/ULTrack
git pull
source ~/.virtualenvs/ultrack-env/bin/activate
pip install -r requirements.txt
cd applist
python manage.py migrate --noinput
python manage.py collectstatic --noinput
```

После этого нажмите **Reload** на вкладке **Web**. Адрес останется прежним:
`https://<пользователь>.pythonanywhere.com/`.

## Что важно помнить

- Бесплатный аккаунт PythonAnywhere даёт один сайт и ограниченные ресурсы CPU.
- База данных на хостинге создаётся заново: локальный `db.sqlite3` в git не входит.
- Если аккаунт не заходить очень долго, платформа может приостановить сайт.
