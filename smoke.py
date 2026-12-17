"""Exercise the HTTP entry point without secrets or an external provider."""

import json
import shutil
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path

import requests

with tempfile.TemporaryDirectory() as tmp:
    for file in [*Path(".").glob("*.py"), Path("index.html"), Path("config.json")]:
        shutil.copy(file, tmp)
    config = json.loads(Path("config.json").read_text())
    base = "http://127.0.0.1:" + str(config["port"])
    process = subprocess.Popen([sys.executable, "server.py"], cwd=tmp)
    try:
        for _ in range(80):
            if process.poll() is not None:
                raise RuntimeError("Stop the running server before this check.")
            try:
                response = requests.get(base + "/config", timeout=2)
                break
            except requests.ConnectionError:
                time.sleep(0.2)
        else:
            raise RuntimeError("Startup timeout")
        assert process.poll() is None
        config = response.json()
        values = {k: v for k, l, t, v, *_ in config["fields"]}
        if "event" in values:
            values["event"] = values["resources"] = "test-" + uuid.uuid4().hex
        assert requests.post(base + "/run", json=values, timeout=10).status_code == 403
        response = requests.post(
            base + "/run",
            json=values,
            headers={"X-Session": config["session"]},
            timeout=15,
        )
        assert response.ok, response.text
        assert response.json()["cards"]
        print(config["name"], response.json()["title"])
    finally:
        process.terminate()
        process.wait(timeout=10)
