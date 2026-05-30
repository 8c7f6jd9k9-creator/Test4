from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import secrets
import sqlite3
import string
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable

from cryptography.fernet import Fernet, InvalidToken

DB_PATH = Path(os.getenv("APP_DB_PATH", "rooms.sqlite3"))
DEFAULT_BASE_URL = os.getenv("APP_BASE_URL", "http://localhost:8501")
UTC = timezone.utc

ANSWER_OPTIONS = [
    ("interested", "Да, мне это интересно"),
    ("discuss", "Возможно, готов(а) обсудить"),
    ("fantasy", "Только как фантазия, без желания реализовывать"),
    ("conditional", "Только при определённых условиях"),
    ("not_now", "Готов(а) обсуждать, но не сейчас"),
    ("no", "Нет, это не для меня"),
    ("hard", "Это моя жёсткая граница"),
    ("unsure", "Пока не знаю"),
    ("skip", "Предпочитаю пропустить вопрос"),
]
ANSWER_LABELS = dict(ANSWER_OPTIONS)
BLOCKING = {"no", "hard", "unsure", "skip", "not_now"}
ACTIVE = {"interested", "discuss", "fantasy", "conditional"}

CONDITION_OPTIONS = [
    "Предварительный разговор",
    "Право остановиться без объяснений",
    "Приватная обстановка",
    "Без фото и видео",
    "Безопасное слово",
    "Жест остановки",
    "Спокойное обсуждение после",
    "Эмоциональная поддержка",
    "Заранее согласованный список допустимых действий",
    "Только в трезвом состоянии",
]
PROTECTION_OPTIONS = [
    "Внешние презервативы",
    "Внутренние презервативы",
    "Барьерные салфетки для подходящих практик",
    "Перчатки для подходящих сценариев",
    "Отдельные правила гигиены для игрушек",
    "Актуальная проверка здоровья",
]
CONTRACEPTION_OPTIONS = [
    "Презервативы",
    "Гормональная контрацепция",
    "Внутриматочная контрацепция",
    "Другой способ после консультации со специалистом",
    "Нужно обсудить отдельно",
]


def q(qid: str, section: str, text: str, *, short: bool = False, conditions: bool = False,
      protection: bool = False, contraception: bool = False, warning: str | None = None) -> dict[str, Any]:
    return {
        "id": qid,
        "section": section,
        "text": text,
        "short": short,
        "conditions": conditions,
        "protection": protection,
        "contraception": contraception,
        "warning": warning,
    }

RISK_WARNING = (
    "Эта тема требует отдельного изучения правил безопасности, ясного согласия, "
    "трезвого состояния участников и возможности немедленно остановиться."
)
THIRD_WARNING = (
    "Любое участие третьих лиц возможно только при отдельном добровольном согласии "
    "каждого совершеннолетнего участника и заранее согласованных границах."
)

QUESTIONS: list[dict[str, Any]] = [
    # A
    q("a01", "A. Общение и комфорт", "Комфортно ли спокойно обсуждать интимные желания словами?", short=True),
    q("a02", "A. Общение и комфорт", "Важно ли обсуждать новые идеи заранее?", short=True),
    q("a03", "A. Общение и комфорт", "Нужна ли возможность сказать «не сейчас» без дополнительных вопросов?", short=True),
    q("a04", "A. Общение и комфорт", "Насколько важна романтическая атмосфера?"),
    q("a05", "A. Общение и комфорт", "Насколько важен юмор и лёгкость в общении?"),
    q("a06", "A. Общение и комфорт", "Комфортно ли обсуждать впечатления после близости?", short=True),
    q("a07", "A. Общение и комфорт", "Нужен ли отдельный приватный список жёстких границ?"),
    q("a08", "A. Общение и комфорт", "Нужна ли возможность поставить обсуждение на паузу?"),
    q("a09", "A. Общение и комфорт", "Нужно ли заранее договориться о сигнале остановки?", conditions=True, short=True),
    q("a10", "A. Общение и комфорт", "Нужен ли отдельный разговор после нового опыта?", short=True),
    # B
    q("b01", "B. Общий стиль близости", "Нежный и чувственный формат близости", short=True),
    q("b02", "B. Общий стиль близости", "Романтический сценарий"),
    q("b03", "B. Общий стиль близости", "Больше спонтанности"),
    q("b04", "B. Общий стиль близости", "Заранее запланированный вечер", short=True),
    q("b05", "B. Общий стиль близости", "Медленный темп"),
    q("b06", "B. Общий стиль близости", "Активная инициатива одного партнёра"),
    q("b07", "B. Общий стиль близости", "Смена инициативы"),
    q("b08", "B. Общий стиль близости", "Игровые сценарии", conditions=True),
    q("b09", "B. Общий стиль близости", "Новые впечатления", short=True),
    q("b10", "B. Общий стиль близости", "Использование аксессуаров"),
    q("b11", "B. Общий стиль близости", "Обсуждение комфортной частоты близости"),
    q("b12", "B. Общий стиль близости", "Возможность пробовать новое постепенно", short=True),
    # C
    q("c01", "C. Позы и сценарии близости", "Комфортные классические варианты", short=True),
    q("c02", "C. Позы и сценарии близости", "Варианты, где инициативу чаще проявляет один партнёр"),
    q("c03", "C. Позы и сценарии близости", "Варианты со сменой инициативы"),
    q("c04", "C. Позы и сценарии близости", "Положения сидя"),
    q("c05", "C. Позы и сценарии близости", "Положения стоя"),
    q("c06", "C. Позы и сценарии близости", "Положения лёжа на боку"),
    q("c07", "C. Позы и сценарии близости", "Варианты, требующие большей гибкости или физической подготовки", conditions=True),
    q("c08", "C. Позы и сценарии близости", "Использование мебели"),
    q("c09", "C. Позы и сценарии близости", "Специальные аксессуары", conditions=True),
    q("c10", "C. Позы и сценарии близости", "Составить личный список понравившихся вариантов"),
    # D
    q("d01", "D. Фантазии и желания", "Ролевые сценарии", short=True),
    q("d02", "D. Фантазии и желания", "Определённая одежда или образы"),
    q("d03", "D. Фантазии и желания", "Романтические сюрпризы"),
    q("d04", "D. Фантазии и желания", "Заранее согласованный сценарий", conditions=True),
    q("d05", "D. Фантазии и желания", "Элемент неожиданности в согласованных пределах", conditions=True),
    q("d06", "D. Фантазии и желания", "Наблюдение в рамках приватной договорённости", conditions=True),
    q("d07", "D. Фантазии и желания", "Быть объектом внимания в рамках приватной договорённости", conditions=True),
    q("d08", "D. Фантазии и желания", "Фото или видео только для личного использования", conditions=True,
      warning="Создание, хранение и передача материалов допустимы только при отдельном явном согласии всех участников. По умолчанию этот пункт выключен."),
    q("d09", "D. Фантазии и желания", "Строгий запрет на фото и видео", short=True),
    q("d10", "D. Фантазии и желания", "Рассказывать о фантазиях без намерения их реализовывать", short=True),
    q("d11", "D. Фантазии и желания", "Совместно составить список желаний"),
    # E
    q("e01", "E. BDSM и динамика ролей", "Доминирующая роль", conditions=True, warning=RISK_WARNING),
    q("e02", "E. BDSM и динамика ролей", "Подчинённая роль", conditions=True, warning=RISK_WARNING),
    q("e03", "E. BDSM и динамика ролей", "Смена ролей", conditions=True, warning=RISK_WARNING),
    q("e04", "E. BDSM и динамика ролей", "Мягкая фиксация", conditions=True, short=True, warning=RISK_WARNING),
    q("e05", "E. BDSM и динамика ролей", "Повязка на глаза", conditions=True, warning=RISK_WARNING),
    q("e06", "E. BDSM и динамика ролей", "Сенсорные игры", conditions=True, warning=RISK_WARNING),
    q("e07", "E. BDSM и динамика ролей", "Словесная ролевая динамика", conditions=True),
    q("e08", "E. BDSM и динамика ролей", "Заранее согласованные правила", conditions=True, short=True),
    q("e09", "E. BDSM и динамика ролей", "Безопасное слово", conditions=True, short=True),
    q("e10", "E. BDSM и динамика ролей", "Жест остановки", conditions=True),
    q("e11", "E. BDSM и динамика ролей", "Обсуждение состояния после опыта", conditions=True),
    q("e12", "E. BDSM и динамика ролей", "Заранее согласовать интенсивность по шкале", conditions=True),
    # F
    q("f01", "F. Свинг: интерес и формат", "Обсудить тему без планирования", short=True, warning=THIRD_WARNING),
    q("f02", "F. Свинг: интерес и формат", "Только фантазия без реализации", warning=THIRD_WARNING),
    q("f03", "F. Свинг: интерес и формат", "Посетить тематическое мероприятие только как наблюдатели", conditions=True, warning=THIRD_WARNING),
    q("f04", "F. Свинг: интерес и формат", "Познакомиться и пообщаться с другой парой без обязательств", conditions=True, warning=THIRD_WARNING),
    q("f05", "F. Свинг: интерес и формат", "Мягкий свинг", conditions=True, protection=True, warning=THIRD_WARNING),
    q("f06", "F. Свинг: интерес и формат", "Формат с более широкими границами, согласованными заранее", conditions=True, protection=True, warning=THIRD_WARNING),
    q("f07", "F. Свинг: интерес и формат", "Взаимодействие двух пар в одном пространстве", conditions=True, protection=True, warning=THIRD_WARNING),
    q("f08", "F. Свинг: интерес и формат", "Взаимодействие двух пар в отдельных пространствах", conditions=True, protection=True, warning=THIRD_WARNING),
    q("f09", "F. Свинг: интерес и формат", "Только совместное присутствие партнёров", conditions=True, warning=THIRD_WARNING),
    q("f10", "F. Свинг: интерес и формат", "Закрытая частная встреча", conditions=True, protection=True, warning=THIRD_WARNING),
    q("f11", "F. Свинг: интерес и формат", "Клубное мероприятие", conditions=True, protection=True, warning=THIRD_WARNING),
    q("f12", "F. Свинг: интерес и формат", "Строгий запрет на фото, видео и раскрытие личности", conditions=True, warning=THIRD_WARNING),
    # G
    q("g01", "G. Групповые форматы", "Только фантазия без желания реализовать", short=True, warning=THIRD_WARNING),
    q("g02", "G. Групповые форматы", "Обсуждение темы", short=True, warning=THIRD_WARNING),
    q("g03", "G. Групповые форматы", "Трио", conditions=True, protection=True, warning=THIRD_WARNING),
    q("g04", "G. Групповые форматы", "Две пары", conditions=True, protection=True, warning=THIRD_WARNING),
    q("g05", "G. Групповые форматы", "Несколько пар", conditions=True, protection=True, warning=THIRD_WARNING),
    q("g06", "G. Групповые форматы", "Закрытая частная встреча", conditions=True, protection=True, warning=THIRD_WARNING),
    q("g07", "G. Групповые форматы", "Тематическое мероприятие", conditions=True, protection=True, warning=THIRD_WARNING),
    q("g08", "G. Групповые форматы", "Участие только вместе с партнёром", conditions=True, warning=THIRD_WARNING),
    q("g09", "G. Групповые форматы", "Присутствие без активного участия", conditions=True, warning=THIRD_WARNING),
    q("g10", "G. Групповые форматы", "Однократный эксперимент", conditions=True, protection=True, warning=THIRD_WARNING),
    q("g11", "G. Групповые форматы", "Знакомство с участниками заранее", conditions=True, warning=THIRD_WARNING),
    q("g12", "G. Групповые форматы", "Строгий запрет на фото, видео и раскрытие личности", conditions=True, warning=THIRD_WARNING),
    # H
    q("h01", "H. Условия участия третьих лиц", "Только совершеннолетние участники", short=True, warning=THIRD_WARNING),
    q("h02", "H. Условия участия третьих лиц", "Отдельное согласие каждого человека", short=True, warning=THIRD_WARNING),
    q("h03", "H. Условия участия третьих лиц", "Возможность отказаться в любой момент", short=True, warning=THIRD_WARNING),
    q("h04", "H. Условия участия третьих лиц", "Обсуждение границ до встречи", short=True, warning=THIRD_WARNING),
    q("h05", "H. Условия участия третьих лиц", "Использование средств защиты", protection=True, short=True, warning=THIRD_WARNING),
    q("h06", "H. Условия участия третьих лиц", "Актуальная проверка здоровья", protection=True, warning=THIRD_WARNING),
    q("h07", "H. Условия участия третьих лиц", "Трезвое состояние", conditions=True, warning=THIRD_WARNING),
    q("h08", "H. Условия участия третьих лиц", "Запрет на скрытую съёмку", conditions=True, warning=THIRD_WARNING),
    q("h09", "H. Условия участия третьих лиц", "Запрет на передачу личной информации без разрешения", conditions=True, warning=THIRD_WARNING),
    q("h10", "H. Условия участия третьих лиц", "Право уйти в любой момент", conditions=True, warning=THIRD_WARNING),
    q("h11", "H. Условия участия третьих лиц", "Заранее выбранный способ остановить сценарий", conditions=True, warning=THIRD_WARNING),
    q("h12", "H. Условия участия третьих лиц", "Запрет публикации информации без отдельного согласия", conditions=True, warning=THIRD_WARNING),
    # I
    q("i01", "I. Эмоциональные границы", "Комфортно ли видеть интерес партнёра к другим людям?", short=True),
    q("i02", "I. Эмоциональные границы", "Нужно ли заранее обсудить возможную ревность?", short=True),
    q("i03", "I. Эмоциональные границы", "Нужны ли ограничения на общение с третьими лицами после встречи?", conditions=True),
    q("i04", "I. Эмоциональные границы", "Допустима ли переписка без присутствия партнёра?", conditions=True),
    q("i05", "I. Эмоциональные границы", "Нужен ли полный обмен информацией о переписке?", conditions=True),
    q("i06", "I. Эмоциональные границы", "Есть ли темы, допустимые только как фантазия?"),
    q("i07", "I. Эмоциональные границы", "Нужна ли пауза перед любым новым шагом?", short=True),
    q("i08", "I. Эмоциональные границы", "Нужна ли возможность отменить планы без объяснения причин?", short=True),
    # J
    q("j01", "J. Дополнительные предпочтения", "Новые места только в рамках закона и приватности", conditions=True),
    q("j02", "J. Дополнительные предпочтения", "Аксессуары", conditions=True),
    q("j03", "J. Дополнительные предпочтения", "Музыка"),
    q("j04", "J. Дополнительные предпочтения", "Освещение"),
    q("j05", "J. Дополнительные предпочтения", "Особая атмосфера"),
    q("j06", "J. Дополнительные предпочтения", "Обсудить инициативу"),
    q("j07", "J. Дополнительные предпочтения", "Обсудить темп"),
    q("j08", "J. Дополнительные предпочтения", "Обсудить длительность"),
    q("j09", "J. Дополнительные предпочтения", "Планировать заранее"),
    q("j10", "J. Дополнительные предпочтения", "Совместно изучать новые темы", short=True),
    # Safety
    q("s01", "S. Безопасность и здоровье", "Нужно ли учитывать риск беременности?", contraception=True, short=True),
    q("s02", "S. Безопасность и здоровье", "Нужно ли заранее согласовать средства защиты от ИППП?", protection=True, short=True),
    q("s03", "S. Безопасность и здоровье", "Нужна ли актуальная проверка здоровья перед сценариями с третьими лицами?", protection=True, short=True),
    q("s04", "S. Безопасность и здоровье", "Нужен ли отдельный разговор о приватности устройств и материалов?", conditions=True),
]
QUESTION_BY_ID = {item["id"]: item for item in QUESTIONS}
SECTIONS = list(dict.fromkeys(item["section"] for item in QUESTIONS))

AGREEMENT_ITEMS = [
    "Мне исполнилось 18 лет.",
    "Я прохожу тест добровольно и могу прекратить его в любой момент.",
    "Я понимаю, что совпадение интересов не является согласием на конкретное действие.",
    "Я не возражаю против спокойного обсуждения возможной совместной реализации совпавших желаний.",
    "Любое действие возможно только после отдельного взаимного согласия непосредственно перед реализацией.",
    "Любой участник может изменить решение в любой момент без необходимости объяснять причину.",
    "Я согласен(на) уважать границы других участников и не использовать результаты для давления, упрёков или манипуляций.",
    "Я понимаю, что согласие нельзя считать действительным, если человек не может принять осознанное решение.",
    "Участие третьих лиц возможно только после их отдельного добровольного согласия.",
    "Приложение не заменяет личное обсуждение, правила безопасности и ответственное принятие решений.",
]


def now() -> datetime:
    return datetime.now(UTC)


def iso(dt: datetime | None = None) -> str:
    return (dt or now()).isoformat()


def parse_iso(value: str | None) -> datetime | None:
    return datetime.fromisoformat(value) if value else None


def token_hash(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def normalize_alias(value: str, fallback: str) -> str:
    cleaned = re.sub(r"[\x00-\x1f\x7f]", "", (value or "").strip())
    cleaned = re.sub(r"\s+", " ", cleaned)
    cleaned = re.sub(r"[^\w .\-А-Яа-яЁё]", "", cleaned, flags=re.UNICODE)
    if not cleaned:
        return fallback
    return cleaned[:32]


def pin_hash(pin: str | None) -> str | None:
    if not pin:
        return None
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(pin.encode(), salt=salt, n=2**14, r=8, p=1)
    return base64.urlsafe_b64encode(salt + digest).decode()


def verify_pin(pin: str | None, stored: str | None) -> bool:
    if not stored:
        return True
    if not pin:
        return False
    raw = base64.urlsafe_b64decode(stored.encode())
    salt, expected = raw[:16], raw[16:]
    actual = hashlib.scrypt(pin.encode(), salt=salt, n=2**14, r=8, p=1)
    return secrets.compare_digest(expected, actual)


def get_fernet() -> Fernet:
    supplied = os.getenv("APP_ENCRYPTION_KEY", "").strip()
    if supplied:
        return Fernet(supplied.encode())
    # Development fallback only. Production deployments must set APP_ENCRYPTION_KEY.
    digest = hashlib.sha256(os.getenv("APP_DEV_SECRET", "change-me-in-production").encode()).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def encrypt_json(data: Any) -> str:
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return get_fernet().encrypt(payload).decode()


def decrypt_json(payload: str) -> Any:
    try:
        decoded = get_fernet().decrypt(payload.encode())
    except InvalidToken as exc:
        raise ValueError("Не удалось расшифровать данные. Проверьте APP_ENCRYPTION_KEY.") from exc
    return json.loads(decoded.decode("utf-8"))


def conn() -> sqlite3.Connection:
    db = sqlite3.connect(DB_PATH)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    return db


def init_db() -> None:
    with conn() as db:
        db.executescript(
            """
            CREATE TABLE IF NOT EXISTS rooms (
              id TEXT PRIMARY KEY,
              code TEXT NOT NULL UNIQUE,
              mode TEXT NOT NULL,
              max_participants INTEGER NOT NULL,
              pin_hash TEXT,
              test_mode TEXT NOT NULL,
              selected_sections TEXT,
              group_policy TEXT NOT NULL,
              delete_after_viewing INTEGER NOT NULL DEFAULT 0,
              joining_closed INTEGER NOT NULL DEFAULT 0,
              diagnostic_enabled INTEGER NOT NULL DEFAULT 0,
              diagnostic_expires_at TEXT,
              diagnostic_used_at TEXT,
              created_at TEXT NOT NULL,
              expires_at TEXT NOT NULL,
              viewed_at TEXT,
              deleted_at TEXT
            );
            CREATE TABLE IF NOT EXISTS participants (
              id TEXT PRIMARY KEY,
              room_id TEXT NOT NULL REFERENCES rooms(id) ON DELETE CASCADE,
              slot_number INTEGER NOT NULL,
              alias TEXT NOT NULL,
              access_hash TEXT NOT NULL UNIQUE,
              is_creator INTEGER NOT NULL DEFAULT 0,
              agreement_accepted INTEGER NOT NULL DEFAULT 0,
              completed INTEGER NOT NULL DEFAULT 0,
              joined_at TEXT NOT NULL,
              completed_at TEXT,
              UNIQUE(room_id, slot_number),
              UNIQUE(room_id, alias COLLATE NOCASE)
            );
            CREATE TABLE IF NOT EXISTS invites (
              id TEXT PRIMARY KEY,
              room_id TEXT NOT NULL REFERENCES rooms(id) ON DELETE CASCADE,
              slot_number INTEGER NOT NULL,
              token_hash TEXT NOT NULL UNIQUE,
              created_at TEXT NOT NULL,
              expires_at TEXT NOT NULL,
              used_at TEXT,
              revoked_at TEXT
            );
            CREATE TABLE IF NOT EXISTS answers (
              participant_id TEXT PRIMARY KEY REFERENCES participants(id) ON DELETE CASCADE,
              room_id TEXT NOT NULL REFERENCES rooms(id) ON DELETE CASCADE,
              payload TEXT NOT NULL,
              updated_at TEXT NOT NULL,
              submitted INTEGER NOT NULL DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS matches (
              id TEXT PRIMARY KEY,
              room_id TEXT NOT NULL REFERENCES rooms(id) ON DELETE CASCADE,
              question_id TEXT NOT NULL,
              category TEXT NOT NULL,
              participant_ids TEXT NOT NULL,
              compatible_conditions TEXT NOT NULL,
              created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS reveal_consents (
              match_id TEXT NOT NULL REFERENCES matches(id) ON DELETE CASCADE,
              participant_id TEXT NOT NULL REFERENCES participants(id) ON DELETE CASCADE,
              reveal INTEGER NOT NULL,
              decided_at TEXT NOT NULL,
              PRIMARY KEY(match_id, participant_id)
            );
            CREATE TABLE IF NOT EXISTS events (
              id TEXT PRIMARY KEY,
              room_id TEXT NOT NULL,
              kind TEXT NOT NULL,
              safe_payload TEXT,
              created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS audit_log (
              id TEXT PRIMARY KEY,
              room_id TEXT,
              admin_label TEXT,
              event TEXT NOT NULL,
              reason TEXT,
              created_at TEXT NOT NULL
            );
            """
        )


def add_event(db: sqlite3.Connection, room_id: str, kind: str, safe_payload: dict[str, Any] | None = None) -> None:
    db.execute(
        "INSERT INTO events(id, room_id, kind, safe_payload, created_at) VALUES(?,?,?,?,?)",
        (str(uuid.uuid4()), room_id, kind, json.dumps(safe_payload or {}, ensure_ascii=False), iso()),
    )


def random_code(length: int = 6) -> str:
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    return "".join(secrets.choice(alphabet) for _ in range(length))


def random_token() -> str:
    return secrets.token_urlsafe(32)


def question_set(test_mode: str, selected_sections: Iterable[str] | None = None) -> list[dict[str, Any]]:
    if test_mode == "short":
        return [item for item in QUESTIONS if item["short"]]
    if test_mode == "custom":
        selected = set(selected_sections or [])
        return [item for item in QUESTIONS if item["section"] in selected]
    return QUESTIONS[:]


def create_room(*, alias: str, mode: str, pin: str | None, ttl_hours: int, test_mode: str,
                selected_sections: list[str] | None, group_policy: str, delete_after_viewing: bool) -> dict[str, Any]:
    init_db()
    room_id = str(uuid.uuid4())
    access = random_token()
    max_participants = 4 if mode == "group_of_four" else 2
    creator_id = str(uuid.uuid4())
    alias = normalize_alias(alias, "Участник 1")
    expires = now() + timedelta(hours=ttl_hours)
    with conn() as db:
        for _ in range(10):
            code = random_code()
            if not db.execute("SELECT 1 FROM rooms WHERE code=?", (code,)).fetchone():
                break
        else:
            raise RuntimeError("Не удалось создать код комнаты")
        db.execute(
            """INSERT INTO rooms(id, code, mode, max_participants, pin_hash, test_mode, selected_sections,
               group_policy, delete_after_viewing, created_at, expires_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
            (room_id, code, mode, max_participants, pin_hash(pin), test_mode,
             json.dumps(selected_sections or [], ensure_ascii=False), group_policy, int(delete_after_viewing), iso(), iso(expires)),
        )
        db.execute(
            """INSERT INTO participants(id, room_id, slot_number, alias, access_hash, is_creator, joined_at)
               VALUES(?,?,?,?,?,?,?)""",
            (creator_id, room_id, 1, alias, token_hash(access), 1, iso()),
        )
        add_event(db, room_id, "room_created", {"mode": mode, "max_participants": max_participants})
    return {"room_id": room_id, "code": code, "participant_id": creator_id, "access_token": access}


def get_room(room_id: str, *, include_deleted: bool = False) -> sqlite3.Row:
    init_db()
    with conn() as db:
        row = db.execute("SELECT * FROM rooms WHERE id=?", (room_id,)).fetchone()
    if not row:
        raise LookupError("Комната не найдена")
    if row["deleted_at"] and not include_deleted:
        raise LookupError("Комната удалена")
    if parse_iso(row["expires_at"]) <= now() and not include_deleted:
        raise LookupError("Срок жизни комнаты истёк")
    return row


def get_room_by_code(code: str) -> sqlite3.Row:
    init_db()
    with conn() as db:
        row = db.execute("SELECT * FROM rooms WHERE code=?", (code.strip().upper(),)).fetchone()
    if not row or row["deleted_at"] or parse_iso(row["expires_at"]) <= now():
        raise LookupError("Комната не найдена или срок её жизни истёк")
    return row


def verify_access(room_id: str, access_token: str) -> sqlite3.Row:
    get_room(room_id)
    with conn() as db:
        row = db.execute(
            "SELECT * FROM participants WHERE room_id=? AND access_hash=?",
            (room_id, token_hash(access_token)),
        ).fetchone()
    if not row:
        raise PermissionError("Ключ участника не подходит")
    return row


def available_slots(db: sqlite3.Connection, room: sqlite3.Row) -> list[int]:
    used = {row["slot_number"] for row in db.execute("SELECT slot_number FROM participants WHERE room_id=?", (room["id"],))}
    return [slot for slot in range(1, room["max_participants"] + 1) if slot not in used]


def create_invite(room_id: str, access_token: str) -> dict[str, str]:
    participant = verify_access(room_id, access_token)
    room = get_room(room_id)
    if room["joining_closed"]:
        raise ValueError("Присоединение к комнате закрыто")
    with conn() as db:
        slots = available_slots(db, room)
        if not slots:
            raise ValueError("Свободных мест нет")
        slot = slots[0]
        token = random_token()
        invite_id = str(uuid.uuid4())
        db.execute(
            "INSERT INTO invites(id, room_id, slot_number, token_hash, created_at, expires_at) VALUES(?,?,?,?,?,?)",
            (invite_id, room_id, slot, token_hash(token), iso(), room["expires_at"]),
        )
        add_event(db, room_id, "invite_created", {"slot": slot, "by": participant["slot_number"]})
    return {"id": invite_id, "token": token, "slot": str(slot)}


def list_invites(room_id: str, access_token: str) -> list[dict[str, Any]]:
    verify_access(room_id, access_token)
    with conn() as db:
        rows = db.execute(
            "SELECT id, slot_number, expires_at, used_at, revoked_at FROM invites WHERE room_id=? ORDER BY created_at DESC",
            (room_id,),
        ).fetchall()
    return [dict(row) for row in rows]


def join_by_invite(invite_token: str, alias: str, pin: str | None) -> dict[str, str]:
    init_db()
    with conn() as db:
        invite = db.execute("SELECT * FROM invites WHERE token_hash=?", (token_hash(invite_token),)).fetchone()
        if not invite or invite["used_at"] or invite["revoked_at"] or parse_iso(invite["expires_at"]) <= now():
            raise LookupError("Приглашение недействительно или уже использовано")
        room = db.execute("SELECT * FROM rooms WHERE id=?", (invite["room_id"],)).fetchone()
        if not room or room["deleted_at"] or room["joining_closed"] or parse_iso(room["expires_at"]) <= now():
            raise LookupError("Комната недоступна")
        if not verify_pin(pin, room["pin_hash"]):
            raise PermissionError("Неверный PIN-код")
        alias = normalize_alias(alias, f"Участник {invite['slot_number']}")
        access = random_token()
        participant_id = str(uuid.uuid4())
        try:
            db.execute(
                "INSERT INTO participants(id, room_id, slot_number, alias, access_hash, joined_at) VALUES(?,?,?,?,?,?)",
                (participant_id, room["id"], invite["slot_number"], alias, token_hash(access), iso()),
            )
        except sqlite3.IntegrityError as exc:
            raise ValueError("Псевдоним уже используется или место занято") from exc
        db.execute("UPDATE invites SET used_at=? WHERE id=?", (iso(), invite["id"]))
        if not available_slots(db, room):
            db.execute("UPDATE rooms SET joining_closed=1 WHERE id=?", (room["id"],))
        add_event(db, room["id"], "participant_joined", {"slot": invite["slot_number"]})
    return {"room_id": room["id"], "participant_id": participant_id, "access_token": access}


def join_by_code(code: str, alias: str, pin: str | None) -> dict[str, str]:
    room = get_room_by_code(code)
    if room["joining_closed"]:
        raise ValueError("Присоединение к комнате закрыто")
    with conn() as db:
        slots = available_slots(db, room)
        if not slots:
            raise ValueError("Свободных мест нет")
        if not verify_pin(pin, room["pin_hash"]):
            raise PermissionError("Неверный PIN-код")
        slot = slots[0]
        alias = normalize_alias(alias, f"Участник {slot}")
        access = random_token()
        participant_id = str(uuid.uuid4())
        try:
            db.execute(
                "INSERT INTO participants(id, room_id, slot_number, alias, access_hash, joined_at) VALUES(?,?,?,?,?,?)",
                (participant_id, room["id"], slot, alias, token_hash(access), iso()),
            )
        except sqlite3.IntegrityError as exc:
            raise ValueError("Псевдоним уже используется") from exc
        if len(slots) == 1:
            db.execute("UPDATE rooms SET joining_closed=1 WHERE id=?", (room["id"],))
        add_event(db, room["id"], "participant_joined", {"slot": slot})
    return {"room_id": room["id"], "participant_id": participant_id, "access_token": access}


def room_status(room_id: str, access_token: str) -> dict[str, Any]:
    participant = verify_access(room_id, access_token)
    room = get_room(room_id)
    with conn() as db:
        participants = [dict(row) for row in db.execute(
            "SELECT id, slot_number, alias, agreement_accepted, completed, joined_at, completed_at FROM participants WHERE room_id=? ORDER BY slot_number",
            (room_id,),
        ).fetchall()]
    return {
        "room": dict(room),
        "participant": dict(participant),
        "participants": participants,
        "free_slots": room["max_participants"] - len(participants),
        "completed": sum(item["completed"] for item in participants),
        "ready": len(participants) == room["max_participants"] and all(item["completed"] for item in participants),
    }


def accept_agreement(room_id: str, access_token: str) -> None:
    participant = verify_access(room_id, access_token)
    with conn() as db:
        db.execute("UPDATE participants SET agreement_accepted=1 WHERE id=?", (participant["id"],))
        add_event(db, room_id, "agreement_accepted", {"slot": participant["slot_number"]})


def load_answer_draft(room_id: str, access_token: str) -> dict[str, Any]:
    participant = verify_access(room_id, access_token)
    with conn() as db:
        row = db.execute("SELECT payload FROM answers WHERE participant_id=?", (participant["id"],)).fetchone()
    return decrypt_json(row["payload"]) if row else {}


def save_answers(room_id: str, access_token: str, answers: dict[str, Any], *, submit: bool) -> None:
    participant = verify_access(room_id, access_token)
    if not participant["agreement_accepted"]:
        raise PermissionError("Сначала подтвердите соглашение")
    if participant["completed"]:
        raise ValueError("Анкета уже завершена")
    room = get_room(room_id)
    payload = encrypt_json(answers)
    with conn() as db:
        db.execute(
            """INSERT INTO answers(participant_id, room_id, payload, updated_at, submitted) VALUES(?,?,?,?,?)
               ON CONFLICT(participant_id) DO UPDATE SET payload=excluded.payload, updated_at=excluded.updated_at, submitted=excluded.submitted""",
            (participant["id"], room_id, payload, iso(), int(submit)),
        )
        if submit:
            db.execute("UPDATE participants SET completed=1, completed_at=? WHERE id=?", (iso(), participant["id"]))
            add_event(db, room_id, "questionnaire_completed", {"slot": participant["slot_number"]})
        status = db.execute("SELECT COUNT(*) c, SUM(completed) done FROM participants WHERE room_id=?", (room_id,)).fetchone()
        if submit and status["c"] == room["max_participants"] and status["done"] == room["max_participants"]:
            calculate_matches(db, room_id)
            add_event(db, room_id, "results_ready", {"participants": room["max_participants"]})


def classify(levels: list[str]) -> str | None:
    if not levels or any(level in BLOCKING for level in levels):
        return None
    if all(level == "fantasy" for level in levels):
        return "shared_fantasy"
    if any(level == "fantasy" for level in levels):
        return "discussion"
    if all(level == "interested" for level in levels):
        return "mutual_interest"
    if any(level in {"discuss", "conditional"} for level in levels):
        return "discussion"
    return "discussion"


def compatible_conditions(items: list[dict[str, Any]]) -> list[str] | None:
    selected = [set(item.get("conditions") or []) for item in items if item.get("level") == "conditional"]
    if selected:
        common = set.intersection(*selected) if len(selected) > 1 else selected[0]
        if not common:
            return None
    else:
        common = set()
    # Protection and contraception are intersection-based if multiple participants select them.
    for key in ("protection", "contraception"):
        sets = [set(item.get(key) or []) for item in items if item.get(key)]
        if len(sets) > 1:
            intersection = set.intersection(*sets)
            if not intersection:
                return None
            common.update(intersection)
        elif sets:
            common.update(sets[0])
    return sorted(common)


def calculate_matches(db: sqlite3.Connection, room_id: str) -> None:
    room = db.execute("SELECT * FROM rooms WHERE id=?", (room_id,)).fetchone()
    participants = db.execute("SELECT * FROM participants WHERE room_id=? ORDER BY slot_number", (room_id,)).fetchall()
    rows = db.execute("SELECT participant_id, payload FROM answers WHERE room_id=? AND submitted=1", (room_id,)).fetchall()
    by_pid = {row["participant_id"]: decrypt_json(row["payload"]) for row in rows}
    if len(by_pid) != room["max_participants"]:
        return
    db.execute("DELETE FROM matches WHERE room_id=?", (room_id,))
    for question in question_set(room["test_mode"], json.loads(room["selected_sections"] or "[]")):
        provided = [(p["id"], (by_pid[p["id"]].get(question["id"]) or {"level": "skip"})) for p in participants]
        if room["mode"] == "group_of_four" and room["group_policy"] == "anonymous_subgroups":
            provided = [(pid, ans) for pid, ans in provided if ans.get("level") not in BLOCKING]
            if len(provided) < 2:
                continue
        levels = [ans.get("level", "skip") for _, ans in provided]
        category = classify(levels)
        if room["group_policy"] == "discussion_only" and category:
            category = "discussion"
        if not category:
            continue
        conditions = compatible_conditions([ans for _, ans in provided])
        if conditions is None:
            continue
        db.execute(
            "INSERT INTO matches(id, room_id, question_id, category, participant_ids, compatible_conditions, created_at) VALUES(?,?,?,?,?,?,?)",
            (str(uuid.uuid4()), room_id, question["id"], category,
             encrypt_json([pid for pid, _ in provided]), encrypt_json(conditions), iso()),
        )


def results(room_id: str, access_token: str) -> dict[str, Any]:
    participant = verify_access(room_id, access_token)
    status = room_status(room_id, access_token)
    if not status["ready"]:
        raise ValueError("Результаты появятся после завершения всех анкет")
    room = status["room"]
    with conn() as db:
        rows = db.execute("SELECT * FROM matches WHERE room_id=? ORDER BY category, question_id", (room_id,)).fetchall()
        participants = {row["id"]: dict(row) for row in db.execute("SELECT id, alias FROM participants WHERE room_id=?", (room_id,))}
        output: list[dict[str, Any]] = []
        for row in rows:
            pids = decrypt_json(row["participant_ids"])
            consents = {r["participant_id"]: bool(r["reveal"]) for r in db.execute("SELECT participant_id, reveal FROM reveal_consents WHERE match_id=?", (row["id"],))}
            reveal_ready = room["mode"] != "group_of_four" or all(consents.get(pid) for pid in pids)
            output.append({
                "id": row["id"],
                "question_id": row["question_id"],
                "text": QUESTION_BY_ID[row["question_id"]]["text"],
                "section": QUESTION_BY_ID[row["question_id"]]["section"],
                "category": row["category"],
                "conditions": decrypt_json(row["compatible_conditions"]),
                "participant_count": len(pids),
                "aliases": [participants[pid]["alias"] for pid in pids] if reveal_ready else [],
                "reveal_ready": reveal_ready,
                "current_participant_involved": participant["id"] in pids,
                "current_participant_consented": bool(consents.get(participant["id"])),
            })
        db.execute("UPDATE rooms SET viewed_at=COALESCE(viewed_at, ?) WHERE id=?", (iso(), room_id))
        add_event(db, room_id, "results_viewed", {"slot": participant["slot_number"]})
    return {"matches": output, "mode": room["mode"], "delete_after_viewing": bool(room["delete_after_viewing"])}


def set_reveal_consent(room_id: str, access_token: str, match_id: str, reveal: bool) -> None:
    participant = verify_access(room_id, access_token)
    with conn() as db:
        match = db.execute("SELECT * FROM matches WHERE id=? AND room_id=?", (match_id, room_id)).fetchone()
        if not match:
            raise LookupError("Совпадение не найдено")
        pids = decrypt_json(match["participant_ids"])
        if participant["id"] not in pids:
            raise PermissionError("Это совпадение не относится к участнику")
        db.execute(
            """INSERT INTO reveal_consents(match_id, participant_id, reveal, decided_at) VALUES(?,?,?,?)
               ON CONFLICT(match_id, participant_id) DO UPDATE SET reveal=excluded.reveal, decided_at=excluded.decided_at""",
            (match_id, participant["id"], int(reveal), iso()),
        )
        add_event(db, room_id, "reveal_consent_changed", {"slot": participant["slot_number"], "enabled": bool(reveal)})


def delete_own_answers(room_id: str, access_token: str) -> None:
    participant = verify_access(room_id, access_token)
    with conn() as db:
        db.execute("DELETE FROM answers WHERE participant_id=?", (participant["id"],))
        db.execute("UPDATE participants SET completed=0, completed_at=NULL WHERE id=?", (participant["id"],))
        db.execute("DELETE FROM matches WHERE room_id=?", (room_id,))
        add_event(db, room_id, "participant_answers_deleted", {"slot": participant["slot_number"]})


def delete_room(room_id: str, access_token: str) -> None:
    participant = verify_access(room_id, access_token)
    if not participant["is_creator"]:
        raise PermissionError("Удалить комнату может только её создатель")
    with conn() as db:
        # Cascades remove all sensitive child records. Keep tombstone room row for safe error handling.
        db.execute("DELETE FROM matches WHERE room_id=?", (room_id,))
        db.execute("DELETE FROM answers WHERE room_id=?", (room_id,))
        db.execute("DELETE FROM invites WHERE room_id=?", (room_id,))
        db.execute("DELETE FROM reveal_consents WHERE participant_id IN (SELECT id FROM participants WHERE room_id=?)", (room_id,))
        db.execute("DELETE FROM participants WHERE room_id=?", (room_id,))
        db.execute("UPDATE rooms SET deleted_at=?, joining_closed=1 WHERE id=?", (iso(), room_id))
        add_event(db, room_id, "room_deleted", {})


def set_diagnostic_consent(room_id: str, access_token: str, enabled: bool, ttl_hours: int = 24) -> None:
    participant = verify_access(room_id, access_token)
    with conn() as db:
        db.execute(
            "UPDATE rooms SET diagnostic_enabled=?, diagnostic_expires_at=? WHERE id=?",
            (int(enabled), iso(now() + timedelta(hours=ttl_hours)) if enabled else None, room_id),
        )
        add_event(db, room_id, "diagnostic_consent_changed", {"enabled": enabled, "by_slot": participant["slot_number"]})


def admin_diagnostic_read(room_code: str, reason: str, admin_label: str = "admin") -> list[dict[str, Any]]:
    if not reason.strip():
        raise ValueError("Укажите причину просмотра")
    room = get_room_by_code(room_code)
    if not room["diagnostic_enabled"] or not room["diagnostic_expires_at"] or parse_iso(room["diagnostic_expires_at"]) <= now():
        raise PermissionError("Временное диагностическое разрешение отсутствует или истекло")
    with conn() as db:
        participants = db.execute("SELECT id, slot_number, alias FROM participants WHERE room_id=? ORDER BY slot_number", (room["id"],)).fetchall()
        result = []
        for p in participants:
            row = db.execute("SELECT payload FROM answers WHERE participant_id=?", (p["id"],)).fetchone()
            result.append({"slot": p["slot_number"], "alias": p["alias"], "answers": decrypt_json(row["payload"]) if row else {}})
        db.execute("UPDATE rooms SET diagnostic_used_at=? WHERE id=?", (iso(), room["id"]))
        db.execute("INSERT INTO audit_log(id, room_id, admin_label, event, reason, created_at) VALUES(?,?,?,?,?,?)",
                   (str(uuid.uuid4()), room["id"], admin_label, "diagnostic_answers_viewed", reason.strip()[:300], iso()))
    return result


def room_questions(room_id: str) -> list[dict[str, Any]]:
    room = get_room(room_id)
    return question_set(room["test_mode"], json.loads(room["selected_sections"] or "[]"))
