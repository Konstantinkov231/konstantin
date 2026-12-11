"""Integration tests against a real local ASP.NET Core process."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
import uuid
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent
BASE = "http://127.0.0.1:18089"
KEY = "local-test-key-not-a-secret"


def call(path, method="GET", data=None, key=KEY):
    headers = {"Content-Type": "application/json", "X-API-Key": key}
    request = Request(BASE + path, method=method, headers=headers,
                      data=None if data is None else json.dumps(data).encode())
    try:
        response = urlopen(request, timeout=3)
    except HTTPError as error:
        response = error
    with response:
        body = response.read()
        return response.status, json.loads(body) if body else None


class ApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.log = tempfile.TemporaryFile()
        cls.process = subprocess.Popen(
            ["dotnet", str(ROOT / "bin/Release/net10.0/LeadFlow.dll")],
            cwd=ROOT, stdout=cls.log, stderr=cls.log,
            env={**os.environ, "API_KEY": KEY, "ASPNETCORE_URLS": BASE,
                 "ASPNETCORE_ENVIRONMENT": "Production"})
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            if cls.process.poll() is not None:
                break
            try:
                if call("/health")[0] == 200:
                    return
            except (URLError, TimeoutError):
                pass
            time.sleep(0.1)
        cls.process.terminate()
        cls.process.wait(timeout=5)
        cls.log.seek(0)
        output = cls.log.read().decode()
        cls.log.close()
        raise RuntimeError("Server failed to start: " + output)

    @classmethod
    def tearDownClass(cls):
        cls.process.terminate()
        cls.process.wait(timeout=5)
        cls.log.close()

    def create(self):
        return call("/api/leads", "POST", {"name": "Demo", "email": f"{uuid.uuid4()}@example.com"})

    def test_authentication(self):
        self.assertEqual(call("/api/leads", key="wrong")[0], 401)
        self.assertEqual(call("/health", key="")[0], 200)

    def test_create_and_get(self):
        status, lead = self.create()
        self.assertEqual(status, 201)
        self.assertEqual(lead["status"], "new")
        self.assertEqual(call("/api/leads/" + lead["id"]), (200, lead))

    def test_validation(self):
        for data in ({"name": "", "email": "a@example.com"}, {"name": "Demo", "email": "bad"}):
            self.assertEqual(call("/api/leads", "POST", data)[0], 400)

    def test_duplicate_email(self):
        _, lead = self.create()
        self.assertEqual(call("/api/leads", "POST", {"name": "Other", "email": lead["email"].upper()})[0], 409)

    def test_status_and_filter(self):
        _, lead = self.create()
        path = "/api/leads/" + lead["id"] + "/status"
        self.assertEqual(call(path, "PATCH", {"status": "qualified"})[1]["status"], "qualified")
        self.assertEqual(call(path, "PATCH", {"status": "unknown"})[0], 400)
        status, listing = call("/api/leads?status=qualified&pageSize=100")
        self.assertEqual(status, 200)
        self.assertIn(lead["id"], [x["id"] for x in listing["items"]])
        self.assertTrue(all(x["status"] == "qualified" for x in listing["items"]))

    def test_pagination_and_missing(self):
        self.assertEqual(call("/api/leads?page=0")[0], 400)
        self.assertEqual(call("/api/leads?pageSize=101")[0], 400)
        self.assertEqual(call("/api/leads?status=unknown")[0], 400)
        self.assertEqual(call("/api/leads/" + str(uuid.uuid4()))[0], 404)

    def test_csv_import_and_repeat(self):
        command = [sys.executable, str(ROOT / "import_leads.py"), str(ROOT / "sample-leads.csv"), "--url", BASE]
        env = {**os.environ, "API_KEY": KEY}
        dry = subprocess.run(command + ["--dry-run"], env=env, capture_output=True, text=True, check=True)
        self.assertEqual(json.loads(dry.stdout)["created"], 2)
        first = subprocess.run(command, env=env, capture_output=True, text=True, check=True)
        self.assertEqual(json.loads(first.stdout)["created"], 2)
        second = subprocess.run(command, env=env, capture_output=True, text=True, check=True)
        self.assertEqual(json.loads(second.stdout)["duplicates"], 3)


if __name__ == "__main__":
    unittest.main(verbosity=2)
