#!/usr/bin/env python3
"""Drive Manager dashboard - serves the page and turns the collector's readings into advice.

Stdlib only. This container has no access to the host's files: everything it knows
comes from collector.py over a Unix socket.
"""
import http.server
import json
import os
import socket
import threading
import time
from collections import deque

HERE = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.environ.get("DATA_DIR", os.path.join(HERE, "data"))
PORT = int(os.environ.get("PORT", 8080))
SOCKET_PATH = os.path.join(DATA_DIR, "collector.sock")
SIZES_FILE = os.path.join(DATA_DIR, "sizes.json")
HISTORY = 360  # samples of 5 seconds: half an hour
RECENT = 60  # the five minutes the advice looks at
STALE_SECONDS = 180  # the collector is quiet while it waits on a slow drive

GB = 1000 ** 3


def log(*args):
    print(time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), *args, flush=True)


# ---------------------------------------------------------------------------
# Advice

def average(values):
    values = [v for v in values if v is not None]
    return sum(values) / len(values) if values else None


def advise(snapshot, history):
    """What deserves attention, worst first. level: critical, warning or info."""
    found = []

    def add(level, disk, title, text):
        found.append({"level": level, "disk": disk, "title": title, "text": text})

    for event in snapshot["events"]:
        times = "once" if event["count"] == 1 else "%d times" % event["count"]
        level, title, text = {
            "io": ("critical", "Read or write errors",
                   "The system could not read or write part of this drive (%s since the last restart). Back up what matters on it, then check its cable and power."),
            "fs": ("critical", "File system errors",
                   "The file system on this drive reported damage (%s since the last restart). Back up what matters, then have it checked while it is not in use."),
            "timeout": ("warning", "Drive stopped answering",
                        "Requests to this drive timed out (%s since the last restart). Check its cable, port and power supply."),
            "reset": ("warning", "USB connection was reset",
                      "The USB link to this drive was reset (%s since the last restart). Check its cable, port and power supply."),
        }[event["kind"]]
        add(level, event["disk"], title, text % times)

    hard_disks = {d["name"] for d in snapshot["disks"] if d["rotational"]}
    kinds = {(e["disk"], e["kind"]) for e in snapshot["events"]}
    for fs in snapshot["filesystems"]:
        if fs["fsErrors"] and (fs["disk"], "fs") not in kinds:
            add("critical", fs["disk"], "File system errors",
                "The file system at %s has recorded %d errors. Back up what matters, then have it checked while it is not in use." % (fs["point"], fs["fsErrors"]))
        if fs["size"] > 4 * GB and not fs["readOnly"]:
            percent = 100 * (1 - fs["free"] / fs["size"])
            if percent >= 95:
                add("critical", fs["disk"], "Almost full", "%s is %d%% full. Apps can fail or lose data when a drive fills up." % (fs["point"], percent))
            elif percent >= 85:
                add("warning", fs["disk"], "Getting full", "%s is %d%% full.%s" % (
                    fs["point"], percent, "" if fs["disk"] in hard_disks else " SSDs also slow down when they are nearly full."))

    for disk in snapshot["disks"]:
        name = disk["name"]
        recent = list(history.get(name, ()))[-RECENT:]
        busy = average([s["busy"] for s in recent])
        reads = sum(s["reads"] for s in recent)
        latency = sum((s["readMs"] or 0) * s["reads"] for s in recent) / reads if reads else None
        if len(recent) >= RECENT and busy >= 80:
            add("warning", name, "Busy almost all the time",
                "It was busy %d%% of the last five minutes. Apps that share this drive have to wait for each other." % busy)
        if len(recent) >= RECENT and not disk["rotational"] and reads / len(recent) >= 5 and latency >= 5:
            add("warning", name, "Slow to answer",
                "Reads took %.1f ms on average in the last five minutes. A healthy SSD usually needs less than 1 ms." % latency)
        if (disk["readAheadKb"] or 0) > 4096:
            add("warning", name, "Read-ahead is very high",
                "The system may read up to %d MB for every small request. Databases, which nodes rely on, get much slower. 128 KB is the usual value."
                % round(disk["readAheadKb"] / 1024))
        if disk["bus"] == "USB" and disk["usbMbps"] and disk["usbMbps"] < 5000:
            add("warning", name, "Slow USB connection",
                "It is connected at %d Mbit/s. A USB 3 port and cable give at least 5,000 Mbit/s." % disk["usbMbps"])
        if disk["temperature"] and disk["temperature"] >= 70:
            add("warning", name, "Running hot", "The drive reports %d °C. SSDs slow themselves down when they get too hot." % disk["temperature"])
        used = any(fs["disk"] == name for fs in snapshot["filesystems"])
        if used and not disk["trim"] and not disk["rotational"] and disk["bus"] in ("USB", "SATA", "NVMe"):
            add("info", name, "No TRIM",
                "The system can't tell this drive which space is free. SSDs can get slower at writing over time without it. USB adapters often don't support it.")

    order = {"critical": 0, "warning": 1, "info": 2}
    return sorted(found, key=lambda f: order[f["level"]])


# ---------------------------------------------------------------------------
# State

class State:
    def __init__(self):
        self.lock = threading.Lock()
        self.snapshot = None
        self.received = None
        self.history = {}
        self.connection = None
        self.saved_at = None
        try:
            with open(SIZES_FILE) as f:
                self.sizes = json.load(f)
            self.saved_at = self.sizes.get("finished")
        except (OSError, ValueError, AttributeError):
            self.sizes = None

    def update(self, snapshot):
        with self.lock:
            self.snapshot, self.received = snapshot, time.time()
            for disk, activity in snapshot["activity"].items():
                self.history.setdefault(disk, deque(maxlen=HISTORY)).append(dict(activity, time=snapshot["time"]))
            finished = snapshot["sizes"]["finished"]
            save = finished and finished != self.saved_at and not snapshot["sizes"]["scanning"]
        if save:
            self.sizes, self.saved_at = {"apps": snapshot["sizes"]["apps"], "finished": finished}, finished
            try:
                with open(SIZES_FILE + ".tmp", "w") as f:
                    json.dump(self.sizes, f)
                os.replace(SIZES_FILE + ".tmp", SIZES_FILE)
            except OSError as error:
                log("Could not save the sizes:", error)

    def view(self):
        with self.lock:
            if not self.snapshot:
                return {"ready": False}
            history = {d: [{"time": s["time"], "busy": round(s["busy"], 1)} for s in h] for d, h in self.history.items()}
            return dict(self.snapshot, ready=True, stale=time.time() - self.received > STALE_SECONDS,
                        history=history, advice=advise(self.snapshot, self.history))

    def rescan(self):
        connection = self.connection
        if not connection:
            return False
        try:
            connection.sendall(b'{"rescan": true}\n')
            return True
        except OSError:
            return False


state = State()


def receive_forever():
    try:
        os.unlink(SOCKET_PATH)
    except FileNotFoundError:
        pass
    listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    listener.bind(SOCKET_PATH)
    os.chmod(SOCKET_PATH, 0o666)  # the collector runs as another user
    listener.listen(1)
    while True:
        connection, _ = listener.accept()
        log("Collector connected")
        try:
            connection.sendall((json.dumps({"sizes": state.sizes}) + "\n").encode())
            state.connection = connection
            for line in connection.makefile("r", encoding="utf-8"):
                state.update(json.loads(line))
        except (OSError, ValueError, KeyError, TypeError) as error:
            log("Lost the collector:", repr(error))
        finally:
            state.connection = None
            connection.close()


# ---------------------------------------------------------------------------
# HTTP

class Handler(http.server.BaseHTTPRequestHandler):
    def reply(self, status, body, kind="application/json"):
        if not isinstance(body, bytes):
            body = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = self.path.split("?")[0]
        if path == "/":
            with open(os.path.join(HERE, "index.html"), "rb") as f:
                self.reply(200, f.read(), "text/html; charset=utf-8")
        elif path == "/api/state":
            self.reply(200, state.view())
        else:
            self.reply(404, {"error": "Not found"})

    def do_POST(self):
        # other sites can't send this header, so they can't press the button for you
        if self.path == "/api/rescan" and self.headers.get("X-Drive-Manager"):
            self.reply(200, {"ok": state.rescan()})
        else:
            self.reply(404, {"error": "Not found"})

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    threading.Thread(target=receive_forever, daemon=True).start()
    log("Dashboard on port", PORT)
    http.server.ThreadingHTTPServer(("", PORT), Handler).serve_forever()
