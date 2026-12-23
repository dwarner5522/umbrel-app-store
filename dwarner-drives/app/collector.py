#!/usr/bin/env python3
"""Drive Manager collector - reads the state of the host's drives, and changes nothing.

Stdlib only. Runs in a container that has no network and sees the host's files under
HOST_ROOT. At startup it gives up root and keeps two capabilities: CAP_DAC_READ_SEARCH
(read any file, write none) and CAP_SYSLOG (read the kernel log). It hands what it
finds to the web container over a Unix socket, one JSON object per line.
"""
import ctypes
import json
import os
import platform
import re
import socket
import stat
import sys
import threading
import time

HOST_ROOT = os.environ.get("HOST_ROOT", "/host").rstrip("/")
APP_DATA_DIR = os.environ.get("APP_DATA_DIR", "")  # this app's folder, as the host sees it
SOCKET_PATH = os.environ.get("SOCKET_PATH", "/link/collector.sock")
SAMPLE_SECONDS = 5
SLOW_SECONDS = 60  # free space, drive details, kernel log
SCAN_EVERY = 12 * 3600  # how often the size of every app is measured

SKIP_DISKS = re.compile(r"^(loop|zram|ram|sr|fd|nbd|mtdblock)\d*|^mmcblk\d+(boot|rpmb)")
LOCAL_FS = {"ext2", "ext3", "ext4", "xfs", "btrfs", "f2fs", "vfat", "exfat", "ntfs", "ntfs3", "fuseblk", "zfs"}
CONTAINER_ID = re.compile(r"^[0-9a-f]{64}$")

libc = ctypes.CDLL(None, use_errno=True)


def log(*args):
    print(time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), *args, flush=True)


# ---------------------------------------------------------------------------
# Privileges

CAP_DAC_READ_SEARCH, CAP_SYSLOG = 2, 34


def capability_bounding(cap):
    return libc.prctl(23, cap, 0, 0, 0) == 1  # PR_CAPBSET_READ


def drop_privileges(uid=65534):
    """From root to an ordinary user that can read everything and write nothing."""
    if os.geteuid() != 0:
        return
    if libc.prctl(8, 1, 0, 0, 0) != 0:  # PR_SET_KEEPCAPS
        raise OSError(ctypes.get_errno(), "prctl")
    os.setgroups([])
    os.setresgid(uid, uid, uid)
    os.setresuid(uid, uid, uid)
    keep = 0
    for cap in (CAP_DAC_READ_SEARCH, CAP_SYSLOG):
        if capability_bounding(cap):
            keep |= 1 << cap
    header = (ctypes.c_uint32 * 2)(0x20080522, 0)
    low, high = keep & 0xFFFFFFFF, keep >> 32
    data = (ctypes.c_uint32 * 6)(low, low, 0, high, high, 0)  # effective, permitted, inheritable
    if libc.capset(header, data) != 0:
        raise OSError(ctypes.get_errno(), "capset")
    libc.prctl(38, 1, 0, 0, 0)  # PR_SET_NO_NEW_PRIVS


def lower_priority():
    """Lowest CPU and disk priority for the calling thread."""
    try:
        os.setpriority(os.PRIO_PROCESS, 0, 19)
    except OSError:
        pass
    number = {"x86_64": 251, "aarch64": 30}.get(platform.machine())
    if number:
        libc.syscall(number, 1, 0, 3 << 13)  # ioprio_set(this thread, idle class)


# ---------------------------------------------------------------------------
# Small readers

def host(path):
    return HOST_ROOT + path


def read(path, default=""):
    try:
        with open(path, errors="replace") as f:
            return f.read().strip()
    except OSError:
        return default


def read_int(path, default=None):
    try:
        return int(read(path), 0)
    except ValueError:
        return default


# ---------------------------------------------------------------------------
# Drives and file systems

def list_disks():
    try:
        return sorted(d for d in os.listdir("/sys/block") if not SKIP_DISKS.match(d) and read_int("/sys/block/%s/size" % d, 0))
    except OSError:
        return []


def usb_ancestor(sys_path):
    """The USB device a disk hangs off, e.g. 6-1, or None."""
    found = None
    for part in sys_path.split("/"):
        if re.match(r"^\d+-\d+(\.\d+)*$", part):
            found = part
    return found


def drive_temperature(disk):
    base = "/sys/block/%s/device" % disk
    for folder in (base, base + "/device", base + "/hwmon"):
        try:
            names = [n for n in os.listdir(folder) if n.startswith("hwmon")]
        except OSError:
            continue
        for name in names:
            for path in ("%s/%s/temp1_input" % (folder, name),):
                value = read_int(path)
                if value:
                    return round(value / 1000)
    return None


def disk_details(disk):
    base = "/sys/block/" + disk
    usb = usb_ancestor(os.path.realpath(base))
    if disk.startswith("nvme"):
        bus = "NVMe"
    elif usb:
        bus = "USB"
    elif disk.startswith("mmcblk"):
        bus = {"SD": "SD card", "MMC": "eMMC"}.get(read(base + "/device/type"), "SD card or eMMC")
    elif disk.startswith("dm-"):
        bus = "Mapped"
    elif disk.startswith("md"):
        bus = "RAID"
    elif disk.startswith("vd"):
        bus = "Virtual"
    else:
        bus = "SATA"
    vendor = read(base + "/device/vendor")
    model = read(base + "/device/model") or read(base + "/device/name") or read(base + "/dm/name")
    # SATA drives report the vendor "ATA"; NVMe has a PCI number there
    if vendor and vendor != "ATA" and not vendor.startswith("0x") and vendor.lower() not in model.lower():
        model = "%s %s" % (vendor, model)
    return {
        "name": disk,
        "dev": read(base + "/dev"),
        "model": " ".join(model.split()),
        "bus": bus,
        "usb": usb,
        "usbMbps": read_int("/sys/bus/usb/devices/%s/speed" % usb) if usb else None,
        "size": (read_int(base + "/size", 0) or 0) * 512,
        "rotational": read_int(base + "/queue/rotational") == 1,
        "readAheadKb": read_int(base + "/queue/read_ahead_kb"),
        "trim": (read_int(base + "/queue/discard_max_bytes", 0) or 0) > 0,
        "ioErrors": read_int(base + "/device/ioerr_cnt"),
        "temperature": drive_temperature(disk),
    }


def unescape(text):
    return re.sub(r"\\([0-7]{3})", lambda m: chr(int(m.group(1), 8)), text)


def parse_mounts(text, root):
    """The host's mounts of local file systems, from this process's own mountinfo."""
    mounts = []
    for line in text.splitlines():
        left, _, right = line.partition(" - ")
        left, right = left.split(), right.split()
        if len(left) < 6 or len(right) < 2 or right[0] not in LOCAL_FS:
            continue
        point = unescape(left[4])
        if root:
            if point != root and not point.startswith(root + "/"):
                continue
            point = point[len(root):] or "/"
        if point.startswith(("/snap/", "/var/lib/docker/", "/proc/")):
            continue
        super_options = right[2].split(",") if len(right) > 2 else []
        mounts.append({"dev": left[2], "root": left[3], "point": point, "fs": right[0], "source": unescape(right[1]),
                       "readOnly": "ro" in super_options})
    return mounts


def parent_disk(dev, source):
    """sda for 8:1, nvme0n1 for 259:2; None when it can't be told (e.g. ZFS)."""
    path = os.path.realpath("/sys/dev/block/" + dev)
    if not os.path.exists(path):  # btrfs has a made-up device number
        path = os.path.realpath("/sys/class/block/" + os.path.basename(source or "-"))
    if not os.path.exists(path):
        return None, None
    name = os.path.basename(path)
    if os.path.exists(path + "/partition"):
        return os.path.basename(os.path.dirname(path)), name
    return name, name


def filesystems():
    best = {}
    for mount in parse_mounts(read("/proc/self/mountinfo"), HOST_ROOT):
        # one entry per file system: the plainest of its mounts
        rank = (mount["root"] != "/", len(mount["point"]))
        if mount["dev"] not in best or rank < best[mount["dev"]][0]:
            best[mount["dev"]] = (rank, mount)
    result = []
    for _, mount in best.values():
        try:
            space = os.statvfs(host(mount["point"]) or "/")
        except OSError:
            continue
        if not space.f_blocks:
            continue
        disk, part = parent_disk(mount["dev"], mount["source"])
        result.append({
            "dev": mount["dev"], "disk": disk, "part": part or mount["source"], "point": mount["point"], "fs": mount["fs"],
            "readOnly": mount["readOnly"],
            "size": space.f_blocks * space.f_frsize,
            "free": space.f_bavail * space.f_frsize,
            "used": (space.f_blocks - space.f_bfree) * space.f_frsize,
            "fsErrors": read_int("/sys/fs/ext4/%s/errors_count" % part) if part else None,
        })
    return sorted(result, key=lambda f: f["point"])


# ---------------------------------------------------------------------------
# Kernel log

LOG_LINE = re.compile(r"^(?:<\d+>)?\[\s*(\d+\.\d+)\]\s?(?:\[[^\]]*\]\s?)?(.*)$")


def kernel_log():
    size = libc.klogctl(10, None, 0)  # SYSLOG_ACTION_SIZE_BUFFER
    if size <= 0:
        return None
    buffer = ctypes.create_string_buffer(size)
    length = libc.klogctl(3, buffer, size)  # SYSLOG_ACTION_READ_ALL
    if length < 0:
        return None
    return buffer.raw[:length].decode("utf-8", "replace")


def drive_events(text, disks, boot_time):
    """Drive trouble in the kernel log. Lines within a minute count as one incident."""
    names = "|".join(sorted((re.escape(d["name"]) for d in disks), key=len, reverse=True))
    if not names:
        return []
    usb = {d["usb"]: d["name"] for d in disks if d["usb"]}
    patterns = [
        ("io", re.compile(r"(?:I/O|critical (?:medium|target)) error, dev (%s)\b" % names)),
        ("fs", re.compile(r"EXT4-fs error \(device (%s)p?\d*\)" % names)),
        ("fs", re.compile(r"(?:BTRFS|XFS)[^:]*(?:error|corruption)[^:]*\b(%s)p?\d*\b" % names, re.I)),
        ("timeout", re.compile(r"\[(%s)\] tag#\d+ uas_eh_abort_handler" % names)),
    ]
    found = {}
    for line in text.splitlines():
        match = LOG_LINE.match(line)
        if not match:
            continue
        seconds, message = float(match.group(1)), match.group(2)
        kind = disk = None
        for name, pattern in patterns:
            hit = pattern.search(message)
            if hit:
                kind, disk = name, hit.group(1)
                break
        else:
            hit = re.match(r"usb (\S+): reset \S+(?: \S+)* USB device", message)
            if hit and hit.group(1) in usb:
                kind, disk = "reset", usb[hit.group(1)]
            hit = re.match(r"nvme (nvme\d+): .*(?:timeout|controller is down|resetting)", message)
            if hit:
                disk = next((d["name"] for d in disks if d["name"].startswith(hit.group(1) + "n")), None)
                kind = "timeout" if disk else None
        if not kind:
            continue
        event = found.setdefault((disk, kind), {"disk": disk, "kind": kind, "count": 0, "last": None, "text": ""})
        when = boot_time + seconds
        if event["last"] is None or when - event["last"] > 60:
            event["count"] += 1
        event["last"], event["text"] = when, message[:200]
    return sorted(found.values(), key=lambda e: -e["last"])


def boot_time():
    for line in read("/proc/stat").splitlines():
        if line.startswith("btime "):
            return int(line.split()[1])
    return time.time() - float(read("/proc/uptime", "0").split()[0])


# ---------------------------------------------------------------------------
# Activity: whole drives, and each app's containers

def disk_counters(disks):
    counters = {}
    for disk in disks:
        fields = [int(x) for x in read("/sys/block/%s/stat" % disk).split()]
        if len(fields) >= 11:
            counters[disk] = {"reads": fields[0], "readBytes": fields[2] * 512, "readMs": fields[3],
                              "writes": fields[4], "writeBytes": fields[6] * 512, "writeMs": fields[7], "busyMs": fields[9]}
    return counters


def disk_activity(before, after, seconds):
    activity = {}
    for disk, now in after.items():
        old = before.get(disk)
        if not old or seconds <= 0 or any(now[k] < old[k] for k in now):
            continue
        d = {k: now[k] - old[k] for k in now}
        activity[disk] = {
            "read": d["readBytes"] / seconds, "write": d["writeBytes"] / seconds,
            "reads": d["reads"] / seconds, "writes": d["writes"] / seconds,
            "readMs": d["readMs"] / d["reads"] if d["reads"] else None,
            "writeMs": d["writeMs"] / d["writes"] if d["writes"] else None,
            "busy": min(100.0, d["busyMs"] / (seconds * 10)),
        }
    return activity


class Containers:
    """Which app a container belongs to, read from Docker's own files."""

    def __init__(self):
        root = "/var/lib/docker"
        try:
            root = json.loads(read(host("/etc/docker/daemon.json"), "{}")).get("data-root") or root
        except (ValueError, AttributeError):
            pass
        self.folder = host(root) + "/containers"
        self.known = {}

    def owner(self, container):
        if container not in self.known:
            try:
                config = json.loads(read("%s/%s/config.v2.json" % (self.folder, container)))
                labels = (config.get("Config") or {}).get("Labels") or {}
                name = (config.get("Name") or "").lstrip("/")
            except (ValueError, AttributeError):
                return None
            # only these two labels are kept: the file also holds the app's settings
            self.known[container] = (labels.get("com.docker.compose.project") or name,
                                     labels.get("com.docker.compose.service") or name)
        return self.known[container]


def parse_io_stat(text):
    result = {}
    for line in text.splitlines():
        parts = line.split()
        values = dict(p.split("=", 1) for p in parts[1:] if "=" in p)
        if parts and "rbytes" in values:
            result[parts[0]] = (int(values["rbytes"]), int(values.get("wbytes", 0)))
    return result


def container_counters():
    """Bytes read and written per container and drive (cgroup v2)."""
    result = {}
    base = host("/sys/fs/cgroup")
    for folder, prefix, suffix in ((base + "/system.slice", "docker-", ".scope"), (base + "/docker", "", "")):
        try:
            names = os.listdir(folder)
        except OSError:
            continue
        for name in names:
            if not (name.startswith(prefix) and name.endswith(suffix)):
                continue
            container = name[len(prefix):len(name) - len(suffix)]
            if CONTAINER_ID.match(container):
                result[container] = parse_io_stat(read("%s/%s/io.stat" % (folder, name)))
    return result


def app_activity(before, after, seconds, owner, disk_of):
    rows = {}
    for container, devices in after.items():
        old = before.get(container)
        who = owner(container)
        if old is None or not who or seconds <= 0:
            continue
        for dev, (rbytes, wbytes) in devices.items():
            disk = disk_of.get(dev)
            if not disk:
                continue
            r0, w0 = old.get(dev, (0, 0))
            read_rate, write_rate = max(0, rbytes - r0) / seconds, max(0, wbytes - w0) / seconds
            if read_rate + write_rate < 1:
                continue
            row = rows.setdefault((who[0], disk), {"app": who[0], "disk": disk, "read": 0, "write": 0, "services": {}})
            row["read"] += read_rate
            row["write"] += write_rate
            service = row["services"].setdefault(who[1], [0, 0])
            service[0] += read_rate
            service[1] += write_rate
    return sorted(rows.values(), key=lambda r: -(r["read"] + r["write"]))


# ---------------------------------------------------------------------------
# Size of each app

def apps_folder():
    return os.path.dirname(APP_DATA_DIR.rstrip("/")) if APP_DATA_DIR else ""


def list_apps():
    folder = host(apps_folder())
    apps = {}
    try:
        entries = [e for e in os.scandir(folder) if e.is_dir()]
    except OSError:
        return apps
    for entry in entries:
        manifest = read(entry.path + "/umbrel-app.yml")
        if not manifest:
            continue
        match = re.search(r"^name:\s*(.+?)\s*$", manifest, re.M)
        apps[entry.name] = match.group(1).strip("\"'") if match else entry.name
    return apps


def measure(path, pause=0.02, every=200):
    """Bytes on disk under path per device number, the way du counts them. Never follows links."""
    sizes, seen, stack, count, unreadable = {}, set(), [path], 0, 0
    while stack:
        folder = stack.pop()
        try:
            with os.scandir(folder) as entries:
                for entry in entries:
                    try:
                        info = entry.stat(follow_symlinks=False)
                    except OSError:
                        unreadable += 1
                        continue
                    if stat.S_ISDIR(info.st_mode):
                        stack.append(entry.path)
                    elif info.st_nlink > 1:
                        if (info.st_dev, info.st_ino) in seen:
                            continue
                        seen.add((info.st_dev, info.st_ino))
                    dev = "%d:%d" % (os.major(info.st_dev), os.minor(info.st_dev))
                    sizes[dev] = sizes.get(dev, 0) + info.st_blocks * 512
                    count += 1
                    if pause and count % every == 0:
                        time.sleep(pause)  # leave the drive to the apps
        except FileNotFoundError:
            pass
        except OSError:
            unreadable += 1
    return sizes, unreadable


# ---------------------------------------------------------------------------
# Main loop

class Collector:
    def __init__(self):
        self.lock = threading.Lock()
        self.sizes = {"apps": {}, "finished": None, "scanning": False, "progress": ""}
        self.rescan = threading.Event()
        self.containers = Containers()

    def scan_forever(self):
        lower_priority()
        while True:
            finished = self.sizes["finished"]
            wait = max(0, finished + SCAN_EVERY - time.time()) if finished else 0
            self.rescan.wait(wait)
            self.rescan.clear()
            started = time.time()
            apps, results = sorted(list_apps()), {}
            with self.lock:
                self.sizes["scanning"] = True
            for index, app in enumerate(apps):
                with self.lock:
                    self.sizes["progress"] = "%d of %d" % (index + 1, len(apps))
                # an app's folder can itself be a link to another drive
                sizes, unreadable = measure(os.path.realpath("%s/%s" % (host(apps_folder()), app)))
                results[app] = {"bytes": sizes, "unreadable": unreadable}
                with self.lock:
                    self.sizes["apps"][app] = results[app]
            with self.lock:
                self.sizes = {"apps": results, "finished": time.time(), "scanning": False, "progress": ""}
            log("Measured %d apps in %d s" % (len(apps), time.time() - started))

    def slow(self):
        disks = [disk_details(d) for d in list_disks()]
        text = kernel_log()
        return {
            "disks": disks,
            "filesystems": filesystems(),
            "apps": list_apps(),
            "appsFolder": apps_folder(),
            "logReadable": text is not None,
            "events": drive_events(text or "", disks, boot_time()),
            "bootTime": boot_time(),
        }

    def listen(self, reader):
        """After its first line, the web container only ever sends 'rescan'."""
        try:
            for line in reader:
                message = json.loads(line)
                if message.get("rescan") and not self.sizes["scanning"]:
                    self.rescan.set()
        except (OSError, ValueError, AttributeError):
            pass

    def run(self):
        connection = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        connection.connect(SOCKET_PATH)
        reader = connection.makefile("r", encoding="utf-8")
        hello = json.loads(reader.readline() or "{}")  # the sizes it saved last time
        saved = hello.get("sizes")
        if not self.sizes["finished"] and saved and saved.get("finished"):
            self.sizes.update(apps=saved["apps"], finished=saved["finished"])
        if not any(t.name == "scan" for t in threading.enumerate()):
            threading.Thread(target=self.scan_forever, name="scan", daemon=True).start()
        threading.Thread(target=self.listen, args=(reader,), daemon=True).start()
        log("Connected to the dashboard")

        slow, slow_at = None, 0
        disks = list_disks()
        before, apps_before, then = disk_counters(disks), container_counters(), time.monotonic()
        while True:
            if not slow or time.monotonic() - slow_at >= SLOW_SECONDS:
                slow, slow_at = self.slow(), time.monotonic()
            time.sleep(SAMPLE_SECONDS)
            disks = [d["name"] for d in slow["disks"]]
            after, apps_after, now = disk_counters(disks), container_counters(), time.monotonic()
            with self.lock:
                sizes = json.loads(json.dumps(self.sizes))
            snapshot = dict(
                slow, time=time.time(), sizes=sizes, activity=disk_activity(before, after, now - then),
                appActivity=app_activity(apps_before, apps_after, now - then, self.containers.owner,
                                         {d["dev"]: d["name"] for d in slow["disks"]}),
                appActivityAvailable=bool(apps_after),
            )
            connection.sendall((json.dumps(snapshot) + "\n").encode())
            before, apps_before, then = after, apps_after, now


def main():
    drop_privileges()
    collector = Collector()
    while True:
        try:
            collector.run()
        except OSError as error:
            log("Not connected to the dashboard:", error)
        time.sleep(3)


if __name__ == "__main__":
    sys.exit(main())
