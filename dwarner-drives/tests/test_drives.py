"""python3 -m unittest discover -s tests   (from the app's folder)"""
import json, os, sys, tempfile, unittest

os.environ["HOST_ROOT"] = "/host"
os.environ.setdefault("DATA_DIR", tempfile.mkdtemp())
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app"))
sys.dont_write_bytecode = True
import collector as c
import server as s

T7 = {"name": "sda", "dev": "8:0", "model": "Samsung PSSD T7", "bus": "USB", "usb": "6-1", "usbMbps": 5000, "size": 2e12,
      "rotational": False, "readAheadKb": 65532, "trim": False, "ioErrors": 0, "temperature": None}


class Parsing(unittest.TestCase):
    def test_mounts_of_an_orange_pi(self):
        text = "\n".join([
            "28 1 259:2 / /host rw,noatime shared:1 - ext4 /dev/nvme0n1p2 rw,errors=remount-ro",
            "93 28 8:1 / /host/media/my\\040ssd rw,relatime shared:47 - ext4 /dev/sda1 rw,stripe=8191",
            "94 28 0:50 / /host/proc rw - proc proc rw",
            "95 28 8:1 /umbrel/app /link ro - ext4 /dev/sda1 rw",
            "96 28 0:60 / /hostile rw - ext4 /dev/sda1 rw",
        ])
        found = c.parse_mounts(text, "/host")
        self.assertEqual([m["point"] for m in found], ["/", "/media/my ssd"])
        self.assertFalse(found[0]["readOnly"])  # "remount-ro" is not "ro"

    def test_events(self):
        text = "\n".join([
            "<6>[  100.0] usb 6-1: reset SuperSpeed Gen 1 USB device number 2 using xhci-hcd",
            "<6>[  101.0] usb 3-1: reset full-speed USB device number 9 using ohci",
            "<6>[  110.0] sd 0:0:0:0: [sda] tag#13 uas_eh_abort_handler 0 uas-tag 1 inflight: CMD",
            "<6>[  111.0] sd 0:0:0:0: [sda] tag#12 uas_eh_abort_handler 0 uas-tag 2 inflight: CMD",
            "<6>[  400.0] sd 0:0:0:0: [sda] tag#12 uas_eh_abort_handler 0 uas-tag 2 inflight: CMD",
            "<3>[  500.0] blk_update_request: I/O error, dev sda, sector 5 op 0x0",
            "<2>[  600.0] EXT4-fs error (device sda1): ext4_lookup:1: inode",
            "<2>[  600.0] EXT4-fs error (device sdab1): other drive",
            "[  601.0] [ T12] nvme nvme0: I/O 5 QID 2 timeout, aborting",
        ])
        events = {(e["disk"], e["kind"]): e for e in c.drive_events(text, [T7, dict(T7, name="nvme0n1", usb=None)], 1000)}
        self.assertEqual({k: v["count"] for k, v in events.items()},
                         {("sda", "reset"): 1, ("sda", "timeout"): 2, ("sda", "io"): 1, ("sda", "fs"): 1, ("nvme0n1", "timeout"): 1})
        self.assertEqual(events[("sda", "io")]["last"], 1500)

    def test_activity(self):
        zero = {k: 0 for k in ("reads", "readBytes", "readMs", "writes", "writeBytes", "writeMs", "busyMs")}
        a = c.disk_activity({"sda": zero}, {"sda": dict(zero, reads=100, readBytes=5e6, readMs=2200, busyMs=4900)}, 5)["sda"]
        self.assertEqual((a["read"], a["readMs"], a["writeMs"], a["busy"]), (1e6, 22, None, 98))
        self.assertEqual(c.disk_activity({"sda": dict(zero, reads=5)}, {"sda": zero}, 5), {})  # counters restarted

    def test_apps_are_summed_over_their_containers(self):
        a, b = "a" * 64, "b" * 64
        io = lambda r, w: c.parse_io_stat("8:0 rbytes=%d wbytes=%d rios=1 wios=1 dbytes=0 dios=0\n7:1 rbytes=9 wbytes=9" % (r, w))
        rows = c.app_activity({a: io(0, 0), b: io(0, 0)}, {a: io(5000, 0), b: io(5000, 10000), "c" * 64: io(9, 9)}, 5,
                              {a: ("verus", "app"), b: ("verus", "electrum"), "c" * 64: ("new", "app")}.get, {"8:0": "sda"})
        self.assertEqual(rows, [{"app": "verus", "disk": "sda", "read": 2000, "write": 2000, "services": {"app": [1000, 0], "electrum": [1000, 2000]}}])

    def test_measure(self):
        with tempfile.TemporaryDirectory() as folder:
            os.mkdir(folder + "/sub")
            with open(folder + "/sub/a", "wb") as f:
                f.write(os.urandom(1 << 20))
                f.flush(); os.fsync(f.fileno())
            os.link(folder + "/sub/a", folder + "/again")
            os.symlink("/usr", folder + "/elsewhere")
            sizes, unreadable = c.measure(folder)
            self.assertEqual((len(sizes), unreadable), (1, 0))
            self.assertTrue(1 << 20 <= sum(sizes.values()) < 1.1 * (1 << 20))

    def test_secrets_in_docker_files_are_not_kept(self):
        with tempfile.TemporaryDirectory() as folder:
            os.mkdir(folder + "/" + "a" * 64)
            with open(folder + "/" + "a" * 64 + "/config.v2.json", "w") as f:
                json.dump({"Name": "/x_app_1", "Config": {"Env": ["PASS=hunter2"], "Labels": {"com.docker.compose.project": "x", "com.docker.compose.service": "app"}}}, f)
            containers = c.Containers()
            containers.folder = folder
            self.assertEqual(containers.owner("a" * 64), ("x", "app"))
            self.assertNotIn("hunter2", repr(vars(containers)))


class Advice(unittest.TestCase):
    def snapshot(self, disk=T7, **extra):
        fs = {"dev": "8:1", "disk": "sda", "part": "sda1", "point": "/media", "fs": "ext4", "readOnly": False, "size": 1e12, "free": 5e11, "used": 5e11, "fsErrors": 0}
        return dict({"events": [], "filesystems": [fs], "disks": [disk]}, **extra)

    def titles(self, snapshot, history=None):
        return [a["title"] for a in s.advise(snapshot, history or {})]

    def test_the_t7(self):
        slow = [{"busy": 98, "reads": 100, "readMs": 22}] * 60
        self.assertEqual(self.titles(self.snapshot(), {"sda": slow}), ["Busy almost all the time", "Slow to answer", "Read-ahead is very high", "No TRIM"])
        self.assertEqual(self.titles(self.snapshot(), {"sda": slow[:20]}), ["Read-ahead is very high", "No TRIM"])  # too early to judge speed

    def test_healthy(self):
        good = dict(T7, readAheadKb=128, trim=True)
        self.assertEqual(self.titles(self.snapshot(good), {"sda": [{"busy": 5, "reads": 50, "readMs": 0.3}] * 60}), [])

    def test_every_event_reads_well(self):
        for kind in ("io", "fs", "timeout", "reset"):
            for count in (1, 3):
                text = s.advise(self.snapshot(events=[{"disk": "sda", "kind": kind, "count": count, "last": 1, "text": ""}]), {})[0]["text"]
                self.assertIn("once" if count == 1 else "3 times", text)

    def test_full(self):
        snap = self.snapshot(dict(T7, readAheadKb=128, trim=True))
        snap["filesystems"][0]["free"] = 3e10
        self.assertEqual([a["level"] for a in s.advise(snap, {})], ["critical"])


if __name__ == "__main__":
    unittest.main()
