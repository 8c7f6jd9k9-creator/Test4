import os
from pathlib import Path
import sqlite3
import tempfile

os.environ["APP_DEV_SECRET"] = "unit-test-secret"

import core


def fresh_db():
    tmp = tempfile.NamedTemporaryFile(suffix=".sqlite3", delete=False)
    tmp.close()
    core.DB_PATH = Path(tmp.name)
    core.init_db()
    return Path(tmp.name)


def test_pair_match_and_hidden_negative():
    fresh_db()
    created = core.create_room(alias="А", mode="couple", pin=None, ttl_hours=24, test_mode="detailed", selected_sections=None, group_policy="all_four_only", delete_after_viewing=False)
    invite = core.create_invite(created["room_id"], created["access_token"])
    joined = core.join_by_invite(invite["token"], "Б", None)
    core.accept_agreement(created["room_id"], created["access_token"])
    core.accept_agreement(created["room_id"], joined["access_token"])
    core.save_answers(created["room_id"], created["access_token"], {"b01": {"level": "interested"}, "d01": {"level": "hard"}}, submit=True)
    core.save_answers(created["room_id"], joined["access_token"], {"b01": {"level": "interested"}, "d01": {"level": "interested"}}, submit=True)
    result = core.results(created["room_id"], joined["access_token"])
    ids = {item["question_id"] for item in result["matches"]}
    assert "b01" in ids
    assert "d01" not in ids


def test_four_anonymous_subgroup_reveal_consent():
    fresh_db()
    creator = core.create_room(alias="Один", mode="group_of_four", pin=None, ttl_hours=24, test_mode="detailed", selected_sections=None, group_policy="anonymous_subgroups", delete_after_viewing=False)
    members = [creator]
    for alias in ["Два", "Три", "Четыре"]:
        inv = core.create_invite(creator["room_id"], creator["access_token"])
        members.append(core.join_by_invite(inv["token"], alias, None))
    for member in members:
        core.accept_agreement(creator["room_id"], member["access_token"])
    levels = ["interested", "interested", "no", "skip"]
    for member, level in zip(members, levels):
        core.save_answers(creator["room_id"], member["access_token"], {"b01": {"level": level}}, submit=True)
    result = core.results(creator["room_id"], creator["access_token"])
    match = next(item for item in result["matches"] if item["question_id"] == "b01")
    assert match["participant_count"] == 2
    assert match["aliases"] == []
    core.set_reveal_consent(creator["room_id"], members[0]["access_token"], match["id"], True)
    core.set_reveal_consent(creator["room_id"], members[1]["access_token"], match["id"], True)
    result2 = core.results(creator["room_id"], creator["access_token"])
    match2 = next(item for item in result2["matches"] if item["question_id"] == "b01")
    assert match2["aliases"] == ["Один", "Два"]


def test_pin_required():
    fresh_db()
    creator = core.create_room(alias="А", mode="couple", pin="1234", ttl_hours=24, test_mode="short", selected_sections=None, group_policy="all_four_only", delete_after_viewing=False)
    invite = core.create_invite(creator["room_id"], creator["access_token"])
    try:
        core.join_by_invite(invite["token"], "Б", "wrong")
    except PermissionError:
        return
    assert False, "PIN check must reject a wrong PIN"
