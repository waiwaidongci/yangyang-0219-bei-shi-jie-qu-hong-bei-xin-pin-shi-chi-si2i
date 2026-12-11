"""Install the office example once and replay ordinary commands in order."""
import json
from pathlib import Path

from domain.commands import OPERATIONS
from runtime.errors import BusinessError

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
SEED_NAME = "office-example-v1"


def read_fixture(name):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def run(conn, name, body, role):
    handler, allowed = OPERATIONS[name]
    if role not in allowed:
        raise BusinessError("Command is restricted to a different role", 403)
    return handler(conn, body, role)


def seed(conn):
    found = conn.execute("SELECT 1 FROM service_metadata WHERE name=?", (SEED_NAME,)).fetchone()
    if found:
        return {"profile": SEED_NAME}
    for command, payload in read_fixture("office.json"):
        run(conn, command, payload, "admin")
    conn.execute("INSERT INTO service_metadata VALUES(?, 'applied')", (SEED_NAME,))
    return {"profile": SEED_NAME}


def demo(conn):
    history = []
    for step in read_fixture("replay.json"):
        command = step["command"]
        try:
            result = run(conn, command, step["body"], step.get("role", "viewer"))
        except BusinessError as error:
            if error.status != step.get("status"):
                raise
            result = error.payload()
        history.append({"command": command, "result": result})
    return {"profile": SEED_NAME, "steps": history}
