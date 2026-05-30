from __future__ import annotations

import io
import os
import time
from datetime import datetime, timedelta, timezone
from typing import Any

import pyotp
import qrcode
import streamlit as st
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError

import core

st.set_page_config(
    page_title="Совпадение",
    page_icon="♡",
    layout="centered",
    initial_sidebar_state="expanded",
)
core.init_db()

CATEGORY_LABELS = {
    "mutual_interest": "Взаимно интересно",
    "discussion": "Можно обсудить",
    "shared_fantasy": "Общие фантазии",
}
RESULT_NOTICE = (
    "Совпадение — это приглашение к спокойному разговору, а не автоматическое согласие. "
    "Перед любым действием обсудите границы, условия, средства защиты, безопасное слово "
    "при необходимости и возможность остановиться в любой момент."
)


def inject_css() -> None:
    st.markdown(
        """
        <style>
        :root { --wine:#682b45; --plum:#452237; --rose:#b76d83; --cream:#fff8f5; --gold:#c99d66; }
        .stApp { background: radial-gradient(circle at top right, rgba(183,109,131,.17), transparent 26rem),
                              linear-gradient(145deg, #fff9f7 0%, #f7edf0 55%, #efe4eb 100%); }
        h1,h2,h3 { color: var(--plum); letter-spacing:-.02em; }
        [data-testid="stSidebar"] { background: linear-gradient(180deg,#402033,#2c1b29); color:#fff; }
        [data-testid="stSidebar"] * { color:#fff; }
        .hero { padding:1.4rem 1.35rem; border-radius:26px; background:linear-gradient(135deg,rgba(104,43,69,.96),rgba(69,34,55,.96));
                color:white; box-shadow:0 18px 48px rgba(69,34,55,.20); margin-bottom:1rem; }
        .hero h1 { color:white; margin:0 0 .25rem; font-size:2.2rem; }
        .hero p { margin:.2rem 0; opacity:.9; }
        .privacy { padding:.9rem 1rem; border:1px solid rgba(104,43,69,.14); border-radius:18px; background:rgba(255,255,255,.72); margin:.65rem 0; }
        .status-card { padding:.8rem .95rem; border-radius:16px; background:rgba(255,255,255,.78); border:1px solid rgba(104,43,69,.12); margin:.35rem 0; }
        .match-card { padding:1rem; border-radius:18px; background:rgba(255,255,255,.82); border:1px solid rgba(104,43,69,.14); margin:.55rem 0; box-shadow:0 8px 22px rgba(69,34,55,.06); }
        .alias { display:inline-block; padding:.16rem .48rem; margin:.1rem .15rem .1rem 0; border-radius:999px; background:#f0dde5; color:#55243b; font-size:.88rem; }
        .small-muted { opacity:.72; font-size:.9rem; }
        div.stButton > button { border-radius:999px; min-height:2.7rem; border:1px solid rgba(104,43,69,.22); }
        div.stButton > button[kind="primary"] { background:linear-gradient(135deg,#7a3653,#56253e); border:0; color:#fff; }
        div[data-testid="stMetric"] { background:rgba(255,255,255,.66); border-radius:16px; padding:.55rem .75rem; }
        </style>
        """,
        unsafe_allow_html=True,
    )


def rerun() -> None:
    st.rerun() if hasattr(st, "rerun") else st.experimental_rerun()


def qp_get(name: str) -> str:
    value = st.query_params.get(name, "")
    if isinstance(value, list):
        return value[0] if value else ""
    return str(value or "")


def base_url() -> str:
    try:
        return st.secrets.get("APP_BASE_URL", os.getenv("APP_BASE_URL", core.DEFAULT_BASE_URL)).rstrip("/")
    except Exception:
        return os.getenv("APP_BASE_URL", core.DEFAULT_BASE_URL).rstrip("/")


def remember_auth(room_id: str, access_token: str) -> None:
    st.session_state.room_id = room_id
    st.session_state.access_token = access_token
    st.session_state.pop("draft", None)
    st.session_state.pop("survey_section", None)


def clear_auth() -> None:
    for key in ["room_id", "access_token", "draft", "survey_section", "latest_invite", "results_local_hidden"]:
        st.session_state.pop(key, None)


def qr_png(text: str) -> bytes:
    img = qrcode.make(text)
    buff = io.BytesIO()
    img.save(buff, format="PNG")
    return buff.getvalue()


def sidebar_controls() -> None:
    with st.sidebar:
        st.markdown("## ♡ Совпадение")
        st.caption("Приватный опросник для совершеннолетних участников")
        if st.button("Скрыть интерфейс", use_container_width=True):
            st.session_state.disguised = True
            rerun()
        st.link_button("Быстрый выход", "https://www.wikipedia.org/", use_container_width=True)
        if st.session_state.get("room_id"):
            if st.button("Выйти из комнаты на этом устройстве", use_container_width=True):
                clear_auth()
                rerun()
        st.markdown("---")
        if not os.getenv("APP_ENCRYPTION_KEY"):
            st.caption("⚠️ Для production задайте APP_ENCRYPTION_KEY в Secrets.")
        st.caption("Приложение не запрашивает имя, email, телефон или геолокацию.")


def render_disguised() -> None:
    st.title("Личные заметки")
    st.write("Интерфейс скрыт. Здесь нет открытых записей.")
    if st.button("Вернуться"):
        st.session_state.disguised = False
        rerun()


def render_hero() -> None:
    st.markdown(
        """
        <div class="hero">
          <h1>♡ Совпадение</h1>
          <p>Спокойный способ найти общие темы для разговора.</p>
          <p class="small-muted">Исходные ответы остаются скрытыми. Видны только совместимые совпадения.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_home() -> None:
    render_hero()
    st.markdown(
        """
        <div class="privacy"><b>Только для совершеннолетних.</b><br>
        Совпадение не является согласием на конкретное действие. Любое решение требует отдельного разговора непосредственно перед реализацией.</div>
        """,
        unsafe_allow_html=True,
    )
    tabs = st.tabs(["Создать комнату", "Войти по коду", "Продолжить по ключу"])
    with tabs[0]:
        render_create_room()
    with tabs[1]:
        render_join_code()
    with tabs[2]:
        render_resume()


def render_create_room() -> None:
    st.subheader("Новая приватная комната")
    with st.form("create-room"):
        mode_label = st.radio("Формат", ["Для пары — 2 участника", "Для четырёх участников"], horizontal=True)
        alias = st.text_input("Ваш псевдоним внутри комнаты", placeholder="Например: Луна")
        pin = st.text_input("Необязательный PIN комнаты", type="password", max_chars=12)
        ttl_label = st.selectbox("Автоматически удалить комнату", ["Через 24 часа", "Через 7 дней", "Через 30 дней"])
        delete_after = st.checkbox("Не сохранять результаты после просмотра")
        test_mode_label = st.radio("Объём теста", ["Короткий тест", "Подробный тест", "Выбрать разделы вручную"])
        selected_sections: list[str] = []
        if test_mode_label == "Выбрать разделы вручную":
            selected_sections = st.multiselect("Разделы", core.SECTIONS, default=core.SECTIONS[:3])
        group_policy_label = "Только полное совпадение всех четырёх"
        if mode_label == "Для четырёх участников":
            group_policy_label = st.selectbox(
                "Как показывать совпадения",
                ["Только полное совпадение всех четырёх", "Анонимные совпадения подгрупп", "Только темы для общего обсуждения"],
            )
        submitted = st.form_submit_button("Создать комнату", type="primary", use_container_width=True)
    if not submitted:
        return
    if test_mode_label == "Выбрать разделы вручную" and not selected_sections:
        st.error("Выберите хотя бы один раздел.")
        return
    ttl = {"Через 24 часа": 24, "Через 7 дней": 168, "Через 30 дней": 720}[ttl_label]
    test_mode = {"Короткий тест": "short", "Подробный тест": "detailed", "Выбрать разделы вручную": "custom"}[test_mode_label]
    group_policy = {
        "Только полное совпадение всех четырёх": "all_four_only",
        "Анонимные совпадения подгрупп": "anonymous_subgroups",
        "Только темы для общего обсуждения": "discussion_only",
    }[group_policy_label]
    try:
        created = core.create_room(
            alias=alias,
            mode="group_of_four" if mode_label == "Для четырёх участников" else "couple",
            pin=pin or None,
            ttl_hours=ttl,
            test_mode=test_mode,
            selected_sections=selected_sections,
            group_policy=group_policy,
            delete_after_viewing=delete_after,
        )
    except Exception as exc:
        st.error(str(exc))
        return
    remember_auth(created["room_id"], created["access_token"])
    st.session_state.created_room_code = created["code"]
    st.session_state.created_access_token = created["access_token"]
    rerun()


def render_join_code() -> None:
    st.subheader("Войти с другого устройства")
    with st.form("join-code"):
        code = st.text_input("Код комнаты", max_chars=6, placeholder="ABC234")
        alias = st.text_input("Ваш псевдоним", placeholder="Например: Север")
        pin = st.text_input("PIN, если он установлен", type="password", max_chars=12)
        submitted = st.form_submit_button("Присоединиться", type="primary", use_container_width=True)
    if submitted:
        try:
            joined = core.join_by_code(code, alias, pin or None)
            remember_auth(joined["room_id"], joined["access_token"])
            st.session_state.created_access_token = joined["access_token"]
            rerun()
        except Exception as exc:
            st.error(str(exc))


def render_resume() -> None:
    st.subheader("Вернуться к своей анкете")
    st.caption("Используйте ключ участника, который был показан после входа. Не передавайте его другим людям.")
    with st.form("resume"):
        room_id = st.text_input("UUID комнаты")
        access = st.text_input("Ключ участника", type="password")
        submitted = st.form_submit_button("Продолжить", type="primary", use_container_width=True)
    if submitted:
        try:
            core.verify_access(room_id.strip(), access.strip())
            remember_auth(room_id.strip(), access.strip())
            rerun()
        except Exception as exc:
            st.error(str(exc))


def render_invite_join(token: str) -> None:
    render_hero()
    st.subheader("Присоединиться по одноразовой ссылке")
    st.write("Введите псевдоним. Он будет виден только участникам этой комнаты.")
    with st.form("invite-join"):
        alias = st.text_input("Псевдоним", placeholder="Например: Искра")
        pin = st.text_input("PIN комнаты, если он установлен", type="password", max_chars=12)
        submitted = st.form_submit_button("Присоединиться", type="primary", use_container_width=True)
    if submitted:
        try:
            joined = core.join_by_invite(token, alias, pin or None)
            remember_auth(joined["room_id"], joined["access_token"])
            st.session_state.created_access_token = joined["access_token"]
            st.query_params.clear()
            rerun()
        except Exception as exc:
            st.error(str(exc))


def render_session_key(status: dict[str, Any]) -> None:
    access = st.session_state.get("created_access_token")
    if not access:
        return
    with st.expander("Сохранить ключ для продолжения на этом устройстве", expanded=True):
        st.warning("Сохраните ключ в безопасном месте. Он даёт доступ только к вашей анкете и не показывает ответы других участников.")
        st.code(f"UUID комнаты: {status['room']['id']}\nКлюч участника: {access}")
        if st.button("Я сохранил(а) ключ"):
            st.session_state.pop("created_access_token", None)
            rerun()


def render_room_header(status: dict[str, Any]) -> None:
    room = status["room"]
    mode = "Для пары" if room["mode"] == "couple" else "Для четырёх участников"
    st.markdown(f"<div class='hero'><h1>Комната {room['code']}</h1><p>{mode}</p><p class='small-muted'>Заполнено анкет: {status['completed']} из {room['max_participants']}</p></div>", unsafe_allow_html=True)
    cols = st.columns(3)
    cols[0].metric("Участники", f"{len(status['participants'])}/{room['max_participants']}")
    cols[1].metric("Завершено", f"{status['completed']}/{room['max_participants']}")
    cols[2].metric("Свободно мест", status["free_slots"])
    for member in status["participants"]:
        label = "анкета завершена" if member["completed"] else "заполняет или ожидает"
        st.markdown(f"<div class='status-card'><b>{member['alias']}</b><br><span class='small-muted'>{label}</span></div>", unsafe_allow_html=True)


def render_invites(status: dict[str, Any]) -> None:
    if status["free_slots"] <= 0:
        return
    with st.expander("Пригласить участника с другого устройства", expanded=True):
        st.write("Приглашение одноразовое. После входа ссылка перестаёт работать.")
        if st.button("Создать одноразовую ссылку", type="primary"):
            try:
                invitation = core.create_invite(status["room"]["id"], st.session_state.access_token)
                invitation["url"] = f"{base_url()}/?invite={invitation['token']}"
                st.session_state.latest_invite = invitation
            except Exception as exc:
                st.error(str(exc))
        latest = st.session_state.get("latest_invite")
        if latest:
            st.code(latest["url"])
            st.image(qr_png(latest["url"]), caption="QR-код приглашения", width=220)
            st.caption("Скопируйте ссылку или покажите QR-код нужному участнику. В тексте приглашения нет чувствительных подробностей.")


def render_agreement(status: dict[str, Any]) -> None:
    st.subheader("Соглашение перед началом")
    st.write("Подтвердите каждый пункт отдельно.")
    accepted = []
    for idx, item in enumerate(core.AGREEMENT_ITEMS):
        accepted.append(st.checkbox(item, key=f"agreement_{idx}"))
    if st.button("Подтвердить и перейти к анкете", type="primary", disabled=not all(accepted)):
        core.accept_agreement(status["room"]["id"], st.session_state.access_token)
        rerun()


def widget_answer(q: dict[str, Any], draft: dict[str, Any]) -> dict[str, Any]:
    qid = q["id"]
    existing = draft.get(qid, {})
    options = [value for value, _ in core.ANSWER_OPTIONS]
    initial = existing.get("level", "skip")
    if f"level_{qid}" not in st.session_state:
        st.session_state[f"level_{qid}"] = initial if initial in options else "skip"
    level = st.radio(
        q["text"],
        options,
        format_func=lambda value: core.ANSWER_LABELS[value],
        key=f"level_{qid}",
    )
    answer: dict[str, Any] = {"level": level}
    if q.get("warning") and level not in core.BLOCKING:
        st.caption("⚠️ " + q["warning"])
    if q.get("conditions") and level == "conditional":
        answer["conditions"] = st.multiselect(
            "Какие условия обязательны?",
            core.CONDITION_OPTIONS,
            default=existing.get("conditions", []),
            key=f"conditions_{qid}",
        )
    if q.get("protection") and level in {"interested", "discuss", "conditional"}:
        answer["protection"] = st.multiselect(
            "Какие средства защиты или правила подходят?",
            core.PROTECTION_OPTIONS,
            default=existing.get("protection", []),
            key=f"protection_{qid}",
        )
    if q.get("contraception") and level in {"interested", "discuss", "conditional"}:
        answer["contraception"] = st.multiselect(
            "Выберите подходящие варианты для отдельного обсуждения",
            core.CONTRACEPTION_OPTIONS,
            default=existing.get("contraception", []),
            key=f"contraception_{qid}",
        )
    return answer


def render_questionnaire(status: dict[str, Any]) -> None:
    room_id = status["room"]["id"]
    participant = status["participant"]
    if participant["completed"]:
        render_wait_or_results(status)
        return
    questions = core.room_questions(room_id)
    sections = list(dict.fromkeys(q["section"] for q in questions))
    if "draft" not in st.session_state:
        try:
            st.session_state.draft = core.load_answer_draft(room_id, st.session_state.access_token)
        except Exception:
            st.session_state.draft = {}
    if "survey_section" not in st.session_state:
        st.session_state.survey_section = 0
    index = min(max(int(st.session_state.survey_section), 0), len(sections) - 1)
    st.session_state.survey_section = index
    section = sections[index]
    section_questions = [q for q in questions if q["section"] == section]
    st.progress((index + 1) / len(sections), text=f"Раздел {index + 1} из {len(sections)}")
    st.subheader(section)
    draft = dict(st.session_state.draft)
    for q in section_questions:
        st.markdown("---")
        draft[q["id"]] = widget_answer(q, draft)
    st.session_state.draft = draft
    st.markdown("---")
    left, middle, right = st.columns(3)
    with left:
        if st.button("← Назад", disabled=index == 0, use_container_width=True):
            core.save_answers(room_id, st.session_state.access_token, draft, submit=False)
            st.session_state.survey_section = index - 1
            rerun()
    with middle:
        if st.button("Сохранить", use_container_width=True):
            core.save_answers(room_id, st.session_state.access_token, draft, submit=False)
            st.success("Черновик сохранён в зашифрованном виде.")
    with right:
        if index < len(sections) - 1:
            if st.button("Далее →", type="primary", use_container_width=True):
                core.save_answers(room_id, st.session_state.access_token, draft, submit=False)
                st.session_state.survey_section = index + 1
                rerun()
        else:
            if st.button("Завершить анкету", type="primary", use_container_width=True):
                core.save_answers(room_id, st.session_state.access_token, draft, submit=True)
                st.session_state.pop("draft", None)
                rerun()
    st.caption("Любой вопрос можно пропустить. До завершения анкеты можно вернуться к предыдущим разделам.")


def render_wait_or_results(status: dict[str, Any]) -> None:
    if not status["ready"]:
        st.subheader("Анкета скрыта и заблокирована")
        st.info("Результаты появятся только после завершения всех обязательных анкет. Ответы других участников недоступны.")
        if st.button("Обновить статус", type="primary"):
            rerun()
        return
    render_results(status)


def match_card(match: dict[str, Any], mode: str) -> None:
    hidden = st.session_state.setdefault("results_local_hidden", set())
    if match["id"] in hidden:
        return
    st.markdown("<div class='match-card'>", unsafe_allow_html=True)
    st.markdown(f"**{match['text']}**")
    st.caption(match["section"])
    if match["conditions"]:
        st.write("Совместимые условия: " + "; ".join(match["conditions"]))
    if mode == "group_of_four":
        if match["aliases"]:
            chips = " ".join(f"<span class='alias'>{alias}</span>" for alias in match["aliases"])
            st.markdown("Совпало у: " + chips, unsafe_allow_html=True)
        else:
            st.caption(f"Совпало у {match['participant_count']} из 4 участников. Псевдонимы пока скрыты.")
        if match["current_participant_involved"]:
            label = "Отозвать разрешение показывать мой псевдоним" if match["current_participant_consented"] else "Разрешить показать мой псевдоним при взаимном подтверждении"
            if st.button(label, key=f"reveal_{match['id']}"):
                core.set_reveal_consent(st.session_state.room_id, st.session_state.access_token, match["id"], not match["current_participant_consented"])
                rerun()
    col1, col2 = st.columns(2)
    if col1.button("Скрыть этот пункт", key=f"hide_{match['id']}"):
        hidden.add(match["id"])
        rerun()
    if col2.button("Обсудить позже", key=f"later_{match['id']}"):
        st.success("Отмечено локально на этом устройстве.")
    with st.expander("Мини-чеклист для разговора"):
        st.markdown(
            "1. Хотим ли мы только обсудить тему или рассмотреть реализацию?\n"
            "2. Есть ли у каждого право сказать «нет» или «не сейчас»?\n"
            "3. Какие условия обязательны?\n"
            "4. Что точно недопустимо?\n"
            "5. Как остановить сценарий при дискомфорте?\n"
            "6. Нужен ли разговор после?\n"
            "7. Нужно ли отдельно согласовать детали непосредственно перед реализацией?"
        )
    st.markdown("</div>", unsafe_allow_html=True)


def render_results(status: dict[str, Any]) -> None:
    st.subheader("Ваши общие совпадения")
    st.warning(RESULT_NOTICE)
    try:
        result = core.results(status["room"]["id"], st.session_state.access_token)
    except Exception as exc:
        st.error(str(exc))
        return
    matches = result["matches"]
    st.metric("Найдено совпадений", len(matches))
    tabs = st.tabs(["Взаимно интересно", "Можно обсудить", "Общие фантазии", "Важные условия"])
    category_order = ["mutual_interest", "discussion", "shared_fantasy"]
    for tab, category in zip(tabs[:3], category_order):
        with tab:
            subset = [item for item in matches if item["category"] == category]
            if not subset:
                st.caption("В этом разделе пока нет пунктов.")
            for item in subset:
                match_card(item, result["mode"])
    with tabs[3]:
        conditions = sorted({condition for item in matches for condition in item["conditions"]})
        if not conditions:
            st.caption("Совместимые дополнительные условия появятся здесь после выбора участниками.")
        for condition in conditions:
            st.markdown(f"- {condition}")
    if result["delete_after_viewing"]:
        st.info("Для комнаты включён режим удаления после просмотра. Создатель может удалить комнату в настройках ниже.")


def render_room_settings(status: dict[str, Any]) -> None:
    room = status["room"]
    with st.expander("Настройки приватности и удаление"):
        st.write("Приложение не запрашивает идентифицирующие данные и минимизирует сбор информации. Ограниченный административный доступ возможен только для диагностики, после отдельного разрешения пользователя и на ограниченный срок.")
        enabled = bool(room["diagnostic_enabled"])
        diag = st.checkbox("Разрешить временный диагностический просмотр ответов комнаты", value=enabled)
        ttl = st.selectbox("Срок диагностического разрешения", [1, 6, 24, 72], index=2, format_func=lambda n: f"{n} ч.")
        if st.button("Сохранить диагностическое разрешение"):
            try:
                core.set_diagnostic_consent(room["id"], st.session_state.access_token, diag, ttl)
                st.success("Настройка сохранена.")
                rerun()
            except Exception as exc:
                st.error(str(exc))
        if not status["participant"]["completed"]:
            if st.button("Удалить мои ответы и черновик"):
                core.delete_own_answers(room["id"], st.session_state.access_token)
                st.session_state.pop("draft", None)
                st.success("Ваши ответы удалены.")
                rerun()
        if status["participant"]["is_creator"]:
            confirm = st.checkbox("Я понимаю, что удаление комнаты необратимо")
            if st.button("Необратимо удалить комнату", disabled=not confirm):
                core.delete_room(room["id"], st.session_state.access_token)
                clear_auth()
                st.success("Комната удалена.")
                rerun()


def render_dashboard() -> None:
    room_id = st.session_state.get("room_id")
    access = st.session_state.get("access_token")
    try:
        status = core.room_status(room_id, access)
    except Exception as exc:
        st.error(str(exc))
        clear_auth()
        return
    render_room_header(status)
    render_session_key(status)
    render_invites(status)
    if not status["participant"]["agreement_accepted"]:
        render_agreement(status)
    else:
        render_questionnaire(status)
    render_room_settings(status)


def verify_admin(password: str, otp: str) -> bool:
    pwd_hash = os.getenv("ADMIN_PASSWORD_HASH", "")
    totp_secret = os.getenv("ADMIN_TOTP_SECRET", "")
    if not pwd_hash or not totp_secret:
        return False
    try:
        PasswordHasher().verify(pwd_hash, password)
    except VerifyMismatchError:
        return False
    return pyotp.TOTP(totp_secret).verify(otp, valid_window=1)


def render_admin() -> None:
    st.title("Диагностический доступ")
    st.warning("Вы открываете чувствительные данные. Используйте доступ только для заявленной цели. Просмотр, копирование и распространение данных без необходимости запрещены.")
    if os.getenv("ENABLE_DIAGNOSTICS", "false").lower() != "true":
        st.error("Диагностический режим выключен переменной ENABLE_DIAGNOSTICS.")
        return
    expiry = st.session_state.get("admin_until", 0)
    if expiry <= time.time():
        with st.form("admin-login"):
            password = st.text_input("Пароль администратора", type="password")
            otp = st.text_input("Код двухфакторной аутентификации", type="password")
            submitted = st.form_submit_button("Войти")
        if submitted:
            if verify_admin(password, otp):
                st.session_state.admin_until = time.time() + int(os.getenv("ADMIN_SESSION_TTL_MINUTES", "15")) * 60
                rerun()
            st.error("Проверка не пройдена.")
        return
    st.success("Короткая административная сессия активна.")
    with st.form("admin-read"):
        code = st.text_input("Код комнаты")
        reason = st.text_area("Причина диагностического просмотра")
        password = st.text_input("Повторно введите пароль", type="password")
        otp = st.text_input("Повторно введите код 2FA", type="password")
        submitted = st.form_submit_button("Открыть ответы на ограниченное время")
    if submitted:
        if not verify_admin(password, otp):
            st.error("Повторная аутентификация не пройдена.")
            return
        try:
            data = core.admin_diagnostic_read(code, reason)
        except Exception as exc:
            st.error(str(exc))
            return
        st.warning("Не используйте эти данные за пределами заявленной диагностической цели.")
        for member in data:
            with st.expander(f"{member['alias']} · слот {member['slot']}"):
                st.json(member["answers"], expanded=False)


def main() -> None:
    inject_css()
    sidebar_controls()
    if st.session_state.get("disguised"):
        render_disguised()
        return
    if qp_get("admin") == "1":
        render_admin()
        return
    invite = qp_get("invite")
    if invite and not st.session_state.get("room_id"):
        render_invite_join(invite)
        return
    if st.session_state.get("room_id") and st.session_state.get("access_token"):
        render_dashboard()
    else:
        render_home()


if __name__ == "__main__":
    main()
