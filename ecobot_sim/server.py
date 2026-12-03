"""Real-time HTTP server for the 9-organ 3D EcoBot Bio-Robot Digital Twin."""

from __future__ import annotations

from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import threading
import time
from typing import Any, Dict

from physics import EcoBotSimulation

HOST = "127.0.0.1"
PORT = 8765
STATIC_DIR = os.path.dirname(os.path.abspath(__file__))


class SimulationRunner:
    """Thread-safe 20 Hz real-time simulation loop."""

    def __init__(self) -> None:
        self.sim = EcoBotSimulation(seed=42)
        self.lock = threading.Lock()
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._loop, daemon=True)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def _loop(self) -> None:
        last = time.perf_counter()
        while not self._stop.is_set():
            now = time.perf_counter()
            dt = now - last
            last = now
            with self.lock:
                self.sim.step(dt)
            time.sleep(0.05)

    def snapshot(self) -> Dict[str, Any]:
        with self.lock:
            return self.sim.to_dict()


RUNNER = SimulationRunner()


class ReusableHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True


class EcoBotHandler(BaseHTTPRequestHandler):
    """Serves static assets, vendor Three.js scripts, and JSON APIs."""

    def log_message(self, format: str, *args: Any) -> None:
        return

    def _send_file(self, rel_path: str, content_type: str) -> None:
        full_path = os.path.join(STATIC_DIR, rel_path)
        if not os.path.isfile(full_path):
            self.send_error(HTTPStatus.NOT_FOUND, "File not found")
            return
        with open(full_path, "rb") as f:
            data = f.read()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _send_json(self, payload: Dict[str, Any], status: int = HTTPStatus.OK) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self) -> Dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0"))
        if length <= 0:
            return {}
        raw = self.rfile.read(length)
        return json.loads(raw.decode("utf-8"))

    def do_GET(self) -> None:
        if self.path == "/favicon.ico":
            self.send_response(HTTPStatus.NO_CONTENT)
            self.end_headers()
            return
        if self.path == "/" or self.path.startswith("/index.html"):
            self._send_file("index.html", "text/html; charset=utf-8")
            return
        if self.path == "/vendor/three.min.js":
            self._send_file(os.path.join("vendor", "three.min.js"), "application/javascript; charset=utf-8")
            return
        if self.path == "/vendor/OrbitControls.js":
            self._send_file(os.path.join("vendor", "OrbitControls.js"), "application/javascript; charset=utf-8")
            return
        if self.path == "/api/state":
            self._send_json(RUNNER.snapshot())
            return
        self.send_error(HTTPStatus.NOT_FOUND, "Not found")

    def do_POST(self) -> None:
        data = self._read_json()
        with RUNNER.lock:
            sim = RUNNER.sim
            if self.path == "/api/feed":
                key = str(data.get("feedstock_key", "waste_food"))
                mode = str(data.get("mode", "arena"))
                amount = float(data.get("amount_ml", 8.5))
                if mode == "inject":
                    sim.feed_mouth(key, amount)
                else:
                    x = float(data.get("x", sim._rng.uniform(0.20, sim.ARENA_WIDTH_M - 0.20)))
                    y = float(data.get("y", sim._rng.uniform(0.20, sim.ARENA_HEIGHT_M - 0.20)))
                    sim.add_food_patch(x, y, key, amount)
            elif self.path == "/api/purge":
                sim.purge_waste()
            elif self.path == "/api/heat":
                action = data.get("action", "toggle")
                if action == "place":
                    x = float(data.get("x", 1.36))
                    y = float(data.get("y", 0.62))
                    temp_c = float(data.get("temp_c", 74.0))
                    sim.add_heat_source(x, y, temp_c=temp_c)
                else:
                    sim.toggle_heat(data.get("active"))
            elif self.path == "/api/config":
                if "paused" in data:
                    sim.paused = bool(data["paused"])
                if "speed_multiplier" in data:
                    sim.speed_multiplier = max(1.0, min(20.0, float(data["speed_multiplier"])))
                if "pump_rate_ul_min" in data:
                    sim.pump_rate_ul_min = max(73.0, min(500.0, float(data["pump_rate_ul_min"])))
                if "closed_loop_stabilizer" in data:
                    sim.closed_loop_stabilizer = bool(data["closed_loop_stabilizer"])
            elif self.path == "/api/reset":
                sim.reset()
            else:
                self.send_error(HTTPStatus.NOT_FOUND, "Unknown endpoint")
                return
            state = sim.to_dict()
        self._send_json(state)


def main() -> None:
    RUNNER.start()
    server = ReusableHTTPServer((HOST, PORT), EcoBotHandler)
    print(f"EcoBot 3D Digital Twin running at http://{HOST}:{PORT}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        RUNNER.stop()
        server.server_close()


if __name__ == "__main__":
    main()
