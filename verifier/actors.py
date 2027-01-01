"""Deterministic actors (accounts + bearer tokens) shared across verifier groups.

Actor ids come from the fixed seed (20260101):
  member 1 admin@example.test (admin), 2 moderator@example.test (moderator),
  3 safety@example.test (safety), 4 moderator2@example.test (moderator);
  member 5 = user00001@example.test (heavy member: follows 6..25, password Passw0rd!).
  A and B are freshly registered synthetic members.
"""
from common import json_or_none

STAFF_PASSWORD = "Staff#Passw0rd!2026"
SEED_MEMBER_PASSWORD = "Passw0rd!"


def _login(ctx, http, email, password, base=None):
    url = (base or "") + "/api/auth/login"
    r = http.post(url, json_body={"email": email, "password": password})
    data = json_or_none(r) or {}
    return {"token": data.get("token"), "id": data.get("member_id"), "email": email, "password": password, "login_status": r.status}


def _register(ctx, http, email, password, nickname, phone, id_number):
    r = http.post("/api/auth/register", json_body={
        "email": email, "password": password, "nickname": nickname, "phone": phone, "id_number": id_number,
    })
    data = json_or_none(r) or {}
    return r.status, data.get("id")


def get_actors(ctx):
    if "actors" in ctx.state:
        return ctx.state["actors"]
    http = ctx.http()
    rand = ctx.state.get("rand") or "v5"
    ctx.state["rand"] = rand
    actors = {}

    actors["H"] = _login(ctx, http, "user00001@example.test", SEED_MEMBER_PASSWORD)
    actors["H"]["id"] = 5
    actors["H"]["phone"] = "13800000001"
    actors["H"]["id_number"] = "110101199000000101"

    a_email = "alice_{}@example.test".format(rand)
    a_pw = "Aa#12345678"
    st, aid = _register(ctx, http, a_email, a_pw, "验证用户甲", "13712345678", "310101199505051234")
    actors["A"] = _login(ctx, http, a_email, a_pw)
    actors["A"].update({"id": aid, "phone": "13712345678", "id_number": "310101199505051234", "register_status": st})

    b_email = "bob_{}@example.test".format(rand)
    b_pw = "Bb#12345678"
    st, bid = _register(ctx, http, b_email, b_pw, "验证用户乙", "13698765432", "310101199606061234")
    actors["B"] = _login(ctx, http, b_email, b_pw)
    actors["B"].update({"id": bid, "phone": "13698765432", "id_number": "310101199606061234", "register_status": st})

    for key, email in (("admin", "admin@example.test"), ("moderator", "moderator@example.test"),
                       ("safety", "safety@example.test"), ("moderator2", "moderator2@example.test")):
        actors[key] = _login(ctx, http, email, STAFF_PASSWORD)
    actors["admin"]["id"] = 1
    actors["moderator"]["id"] = 2
    actors["safety"]["id"] = 3
    actors["moderator2"]["id"] = 4

    ctx.state["actors"] = actors
    return actors


def plaintext_pii_seed_sample():
    """Sample of deterministic seeded plaintext identifiers (idx -> phone, id_number)."""
    out = []
    for idx in (1, 2, 3, 4, 5, 17, 100, 999, 5000, 12345, 19996):
        out.append(("138{:08d}".format(idx), "1101011990{:06d}{:02d}".format(idx, idx % 100)))
    return out
