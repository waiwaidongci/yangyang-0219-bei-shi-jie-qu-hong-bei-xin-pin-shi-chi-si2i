"""Check isolation and error handling at the local CLI and HTTP boundaries."""
from concurrent.futures import ThreadPoolExecutor
import io
from contextlib import redirect_stdout, redirect_stderr
import json
from pathlib import Path
import tempfile
from unittest.mock import patch

from app import main, seed
from domain.seed import read_fixture
from runtime import auth, dispatch, storage
from runtime.errors import BusinessError
from tests.office import Office


class RuntimeTests(Office):
    def cookie(self, role="viewer"):
        return auth.sign_in({"role":role,"password":role+"-demo"})["token"]

    def command_result(self, *args):
        with redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err:
            status = main(["--database", str(self.path), *args])
        stream = out if status == 0 else err
        return status, json.loads(stream.getvalue())

    def pick(self):
        for command, payload in read_fixture("office.json"):
            if command not in dispatch.list_for("viewer"):
                return command,payload
        self.fail("The seed has no privileged operation")

    def test_forbidden_command_cannot_write_audit(self):
        command, payload = self.pick()
        before = self.durable("service_events")
        self.assertEqual(self.reject(403,command,payload,"viewer"),"forbidden")
        self.assertEqual(self.durable("service_events"),before)

    def test_unknown_command_cannot_write_audit(self):
        with self.assertRaises(BusinessError) as rejected:
            self.call("unregistered-command",{})
        self.assertEqual(rejected.exception.status,404)
        self.assertEqual(self.durable("service_events"),[])

    def test_wrong_cli_payload_is_structured(self):
        result, body = self.command_result("call", "unregistered-command", "--body", "[]")
        self.assertEqual(result, 2)
        self.assertIn("error", body)
        self.assertIn("detail", body)

    def test_malformed_cli_json_is_structured(self):
        result, body = self.command_result("call", "unregistered-command", "--body", "{")
        self.assertEqual(result, 2)
        self.assertEqual(body["error"], "invalid_input")
        self.assertNotEqual(body["detail"],"")

    def test_cli_command_listing_tracks_access(self):
        status, viewer = self.command_result("commands", "--role", "viewer")
        self.assertEqual(status,0)
        status, admin = self.command_result("commands", "--role", "admin")
        self.assertEqual(status,0)
        self.assertLess(set(viewer["commands"]),set(admin["commands"]))

    def test_seed_marker_and_business_data_survive_opening_again(self):
        with storage.transaction(self.path,write=False) as conn:
            before = "\n".join(conn.iterdump())
        self.assertEqual(seed(self.path), seed(self.path))
        with storage.transaction(self.path,write=False) as conn:
            self.assertEqual(before,"\n".join(conn.iterdump()))
            self.assertEqual(conn.execute("PRAGMA journal_mode").fetchone()[0],"wal")

    def test_failing_transaction_leaves_no_write(self):
        with self.assertRaises(ValueError):
            with storage.transaction(self.path) as conn:
                conn.execute("INSERT INTO service_metadata VALUES('rollback-check','temp')")
                raise ValueError("abort")
        marker = [row for row in self.durable("service_metadata") if row["name"]=="rollback-check"]
        self.assertEqual(marker,[])

    def test_all_foreign_keys_are_valid_after_seed(self):
        with storage.transaction(self.path,write=False) as conn:
            self.assertEqual(conn.execute("PRAGMA foreign_keys").fetchone()[0],1)
            violations = conn.execute("PRAGMA foreign_key_check").fetchall()
            self.assertEqual(violations,[])

    def test_another_database_does_not_inherit_transactions(self):
        self.assertTrue(self.path.exists())
        copy_path = self.path.with_name("other.sqlite3")
        with storage.transaction(copy_path) as conn:
            before = conn.execute("SELECT count(*) FROM service_events").fetchone()[0]
            self.assertEqual(before,0)
            conn.execute("INSERT INTO service_metadata VALUES('isolated','yes')")
        self.assertNotIn("isolated",{entry["name"] for entry in self.durable("service_metadata")})
        self.assertTrue(copy_path.exists())

    def test_readers_can_reopen_the_same_wal_database(self):
        def read(_):
            with storage.transaction(self.path,write=False) as conn:
                return conn.execute("SELECT count(*) FROM service_metadata").fetchone()[0]
        with ThreadPoolExecutor(max_workers=4) as pool:
            values = list(pool.map(read,range(8)))
        self.assertGreater(values[0],0)
        self.assertEqual(values,[values[0]]*8)

    def test_second_initialization_starts_with_own_marker(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "empty.sqlite3"
            first = seed(path)
            second = seed(path)
            self.assertEqual(first,second)
            with storage.transaction(path,write=False) as conn:
                self.assertEqual(conn.execute("PRAGMA integrity_check").fetchone()[0],"ok")

    def test_role_cannot_be_switched_with_modified_token(self):
        token = self.cookie()
        self.assertEqual(auth.identify("Bearer "+token),"viewer")
        header, payload, signature = token.split(".")
        broken = header+"."+payload+"."+("B" if signature[0]=="A" else "A")+signature[1:]
        with self.assertRaises(BusinessError) as rejected:
            auth.identify("Bearer "+broken)
        self.assertEqual(rejected.exception.status,401)

    def test_missing_bearer_token_is_unauthorized(self):
        for header in (None, "Digest token", "Bearer not.a.valid.token"):
            with self.subTest(header=header), self.assertRaises(BusinessError) as rejected:
                auth.identify(header)
                self.fail("Invalid token was accepted")
            self.assertEqual(rejected.exception.status,401)

    def test_reconfigured_signing_secret_invalidates_old_token(self):
        token = self.cookie("operator")
        with patch.dict("os.environ",{"SERVICE_SECRET":"a-different-test-secret"}):
            with self.assertRaises(BusinessError):
                auth.identify("Bearer "+token)
            self.assertEqual(auth.identify("Bearer "+self.cookie("operator")),"operator")

    def test_bad_role_credentials_are_rejected(self):
        for role,password in [("editor","editor-demo"),("admin","viewer-demo"),("operator","")]:
            with self.subTest(role=role),self.assertRaises(BusinessError) as rejected:
                auth.sign_in({"role":role,"password":password})
                self.fail("Invalid credentials were accepted")
            self.assertEqual(rejected.exception.status,401)

    def test_demo_has_stable_structured_steps(self):
        status, first = self.command_result("demo")
        self.assertEqual(status,0)
        self.assertGreaterEqual(len(first["steps"]),4)
        status, second = self.command_result("demo")
        self.assertEqual(status,0)
        self.assertEqual(first,second)
        self.assertEqual([r["command"] for r in first["steps"]],[r["command"] for r in second["steps"]])
        self.assertEqual(self.durable("service_events"),[])


class AuditTests(Office):
    def readonly_step(self):
        return next(step for step in read_fixture("replay.json")
                    if step["command"] in dispatch.list_for("viewer") and "status" not in step)

    def test_successful_read_is_audited_once(self):
        step = self.readonly_step()
        result = self.call(step["command"], step["body"], role="viewer")
        recent = self.durable("service_events")
        self.assertIsInstance(result, (dict,list))
        self.assertEqual(len(recent),1)
        self.assertEqual(recent[0]["operation"],step["command"])
        self.assertEqual(recent[0]["role"],"viewer")

    def test_invalid_key_rejected_before_writing(self):
        step = self.readonly_step()
        for key in ("", "é", "a"*97):
            with self.subTest(key=key),self.assertRaises(BusinessError) as error:
                self.call(step["command"],step["body"],role="viewer",key=key)
            self.assertEqual(error.exception.status,400)
        self.assertEqual(self.durable("service_events"),[])

    def test_dynamic_read_does_not_use_cached_reply(self):
        step = self.readonly_step()
        command = step["command"]
        source = dispatch.operations().copy()
        seen = []
        original,roles = source[command]

        def observe(conn, body, role):
            value = original(conn,body,role)
            seen.append(role)
            return value

        source[command] = (observe,roles)
        with patch("domain.commands.OPERATIONS",source):
            self.call(command,step["body"],role="viewer",key="stable-read")
            self.call(command,step["body"],role="viewer",key="stable-read")
        self.assertEqual(seen,["viewer","viewer"])
        self.assertEqual(self.durable("service_replies"),[])

    def test_invalid_role_is_rejected_before_dispatch(self):
        step = self.readonly_step()
        with self.assertRaises(BusinessError) as error:
            self.call(step["command"],step["body"],role="superuser")
        self.assertEqual(error.exception.status,403)
        self.assertEqual(self.durable("service_events"),[])

    def test_cli_demo_does_not_mutate_selected_database(self):
        with storage.transaction(self.path,write=False) as conn:
            snapshot = "\n".join(conn.iterdump())
        with redirect_stdout(io.StringIO()) as out:
            returned = main(["--database",str(self.path),"demo"])
        self.assertEqual(returned,0)
        self.assertIn("steps",json.loads(out.getvalue()))
        with storage.transaction(self.path,write=False) as conn:
            self.assertEqual("\n".join(conn.iterdump()),snapshot)
