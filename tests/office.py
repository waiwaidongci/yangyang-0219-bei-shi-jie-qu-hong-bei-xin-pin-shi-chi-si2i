"""Provide an isolated SQLite store with the same office data as the CLI."""
import tempfile
import unittest
from pathlib import Path

from app import seed
from runtime import dispatch, storage
from runtime.errors import BusinessError


class Office(unittest.TestCase):
    def setUp(self):
        environment = tempfile.TemporaryDirectory()
        self.addCleanup(environment.cleanup)
        self.path = Path(environment.name) / "office.sqlite3"
        seed(self.path)

    def call(self, command, body, role="admin", key=None):
        return dispatch.invoke(command, body, role, self.path, key)

    def reject(self, status, command, body, role="admin"):
        with self.assertRaises(BusinessError) as caught:
            self.call(command, body, role)
        self.assertEqual(caught.exception.status, status)
        return caught.exception.code

    def durable(self, table):
        with storage.transaction(self.path, write=False) as conn:
            return [dict(row) for row in conn.execute("SELECT * FROM " + table)]
