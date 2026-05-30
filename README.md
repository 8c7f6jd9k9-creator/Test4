# Совпадение — Streamlit

Mobile-first опросник для совершеннолетних участников. Приложение показывает только совместимые совпадения и не раскрывает отрицательные ответы, жёсткие границы или ответы одного участника другому.

## Main file для Streamlit Community Cloud

```text
app.py
```

## Быстрый запуск

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
```

## Загрузка в GitHub и Streamlit

Загрузите все файлы из этой папки в корень GitHub-репозитория. В Streamlit Community Cloud укажите `app.py` в поле **Main file path**.

## Переменные окружения / Secrets

Для production обязательно задайте секреты через Streamlit Secrets или переменные окружения:

```toml
APP_BASE_URL = "https://your-app.streamlit.app"
APP_ENCRYPTION_KEY = "replace_with_fernet_key"
APP_DB_PATH = "rooms.sqlite3"
ENABLE_DIAGNOSTICS = "false"
ADMIN_PASSWORD_HASH = "replace_with_argon2_hash"
ADMIN_TOTP_SECRET = "replace_with_totp_secret"
ADMIN_SESSION_TTL_MINUTES = "15"
```

Ключ Fernet можно создать командой:

```bash
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

## Ограничение Streamlit Community Cloud

SQLite-файл хранится на файловой системе конкретного экземпляра приложения. Заполнение с разных устройств работает, пока устройства обращаются к одному работающему экземпляру. Для надёжного production-хранения, горизонтального масштабирования и сохранения данных после перезапуска используйте внешнее хранилище или развёртывание на VPS с постоянным диском.

## Реализовано

- комнаты на 2 или 4 участника;
- псевдонимы внутри комнаты;
- вход по коду или одноразовой ссылке;
- QR-коды приглашений;
- необязательный PIN;
- зашифрованное хранение анкет;
- серверный расчёт совпадений;
- раскрытие псевдонимов для групповых совпадений только после согласия соответствующих участников;
- автоматический срок жизни комнаты;
- удаление комнаты;
- кнопки маскировки интерфейса и быстрого выхода;
- необязательный прозрачный диагностический доступ, выключенный по умолчанию.

## Тесты

```bash
pytest -q test_core.py
python -m py_compile app.py core.py
```

## Важно

Совпадение — повод для спокойного разговора, а не автоматическое согласие. Приложение не заменяет личное обсуждение, правила безопасности и ответственное принятие решений.
