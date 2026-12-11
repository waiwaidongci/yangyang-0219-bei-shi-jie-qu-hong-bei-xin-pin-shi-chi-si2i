"""Validation and SQLite lookups shared by the domain commands."""
import json
import re
from math import isfinite

from runtime.errors import BusinessError


def invalid(message, code="invalid_input"):
    return BusinessError(message, 400, code=code)


def text(body, field, *, limit=200):
    value = body.get(field)
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise invalid(field + " requires non-empty text")
    return value.strip()


def token(body, field):
    value = text(body, field, limit=60)
    if not re.fullmatch(r"[A-Za-z0-9_.-]+", value):
        raise invalid(field + " requires letters, digits, dots or hyphens")
    return value


def number(body, field, *, minimum=0, maximum=10**9):
    value = body.get(field)
    if type(value) is not int or not minimum <= value <= maximum:
        raise invalid(f"{field} requires an integer from {minimum} to {maximum}")
    return value


def real(body, field, *, minimum=-10**6, maximum=10**6):
    value = body.get(field)
    if type(value) not in (float, int) or not minimum <= value <= maximum or not isfinite(value):
        raise invalid(field + " is outside its numeric range")
    return value


def flag(body, field):
    value = body.get(field)
    if type(value) is not bool:
        raise invalid(field + " requires true or false")
    return value


def one(conn, query, parameters, description):
    value = conn.execute(query, parameters).fetchone()
    if value is None:
        raise BusinessError(description, 404, code="not_found")
    return value


def rows(conn, query, *parameters):
    return [dict(row) for row in conn.execute(query, parameters)]


def pack(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
