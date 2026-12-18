"""Run with the API interpreter and a loopback emulator on port 8681."""

import os
import subprocess
import tempfile
import time
from contextlib import closing
from pathlib import Path

from fastapi.testclient import TestClient

from backend.api import create_app
from pipelines.integrated import prepare
from pipelines.store import open_store


def exercise(path):
    with closing(open_store(path)) as db, db:
        prepare(db, 2)
        db.execute("update checkpoint set speed=0")

    with TestClient(create_app(path)) as client:

        def read():
            r = client.get("/api/state")
            if r.status_code == 503:
                return None
            r.raise_for_status()
            d = r.json()
            assert d["balance"]["matched"]
            return d

        def wait_for(predicate):
            deadline = time.monotonic() + 90
            while time.monotonic() < deadline:
                d = read()
                if d and predicate(d):
                    return d
                assert process.poll() is None, process.returncode
                time.sleep(0.1)
            raise TimeoutError("Worker failed to reach checkpoint")

        def control(speed):
            response = client.post(
                "/api/control",
                headers={"X-Transit": "console"},
                json={"speed": speed, "profile": "normal"},
            )
            response.raise_for_status()
            assert response.json()["state"]["speed"] == speed

        command = [
            os.getenv("TRANSIT_BEAM_PYTHON", "work/beam/bin/python"),
            "-m",
            "pipelines.integrated",
            "--db",
            path,
            "--follow",
        ]
        for start in (1, 3):
            process = subprocess.Popen(command)
            try:
                d = wait_for(lambda d: d["worker"] and not d["in_flight"])
                assert d["state"]["tick"] == start and d["state"]["speed"] == 0
                time.sleep(1.4)
                assert read()["state"]["tick"] == start
                control(2)
                d = wait_for(lambda d: d["state"]["tick"] > start)
                control(0)
                assert d["state"]["tick"] == start + 2 and d["run"]["received"] == 72
            finally:
                process.terminate()
                assert process.wait(timeout=90) == 0
            assert not read()["worker"]
        print("Pause, recovery, 2x playback, graceful stop and restart passed")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        exercise(str(Path(folder) / "test.db"))
