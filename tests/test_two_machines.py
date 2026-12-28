"""The SBC and the printer, each with its own Klipper: which one is followed, macros on both, import, uninstall."""
import json, os, re, shutil, subprocess, sys, tempfile, threading, time, unittest, urllib.error, urllib.parse, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MACRO = "[gcode_macro Pippo]\ngcode:\n    G28\n"
LINE = '{action_respond_info("OCPM:plug:ON")}'


class Machine:
    """Moonraker of one machine; up=False: it does not answer. ready=False: its Klipper is not the one in use."""
    def __init__(self, ready):
        self.up, self.ready, self.print, self.store, self.restarts = True, ready, "standby", [], 0
        self.files = {"printer.cfg": MACRO, "plugins/x.cfg": MACRO, "oc-cfg-sync-backup/printer.cfg": MACRO}
        m = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a): pass
            def out(self, body, code=200):
                raw = body if isinstance(body, bytes) else json.dumps(body).encode()
                self.send_response(code); self.send_header("Content-Length", str(len(raw))); self.end_headers(); self.wfile.write(raw)
            def do_GET(self):
                if not m.up: self.connection.close(); return
                u = urllib.parse.urlsplit(self.path); path = urllib.parse.unquote(u.path)
                if path == "/server/info": return self.out({"result": {"klippy_state": "ready" if m.ready else "error"}})
                if path == "/printer/info": return self.out({"result": {"state": "ready" if m.ready else "error"}})
                if path == "/server/files/list": return self.out({"result": [{"path": f, "size": 9} for f in m.files]})
                if path == "/server/gcode_store": return self.out({"result": {"gcode_store": m.store[-80:]}})
                if path.startswith("/server/files/config/"):
                    f = m.files.get(path[21:]); return self.out(f.encode() if f is not None else {}, 200 if f is not None else 404)
                if not m.ready: return self.out({}, 503)
                if path == "/printer/objects/list": return self.out({"result": {"objects": ["extruder"]}})
                return self.out({"result": {"status": {"print_stats": {"state": m.print}, "extruder": {"temperature": 25, "target": 0},
                                                       "heater_bed": {"temperature": 25, "target": 0}, "toolhead": {}, "webhooks": {"state": "ready"}}}})
            def do_POST(self):
                body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                if not m.up: self.connection.close(); return
                if self.path == "/printer/restart": m.restarts += 1
                if self.path == "/server/files/upload":
                    part = re.search(rb'name="path"\r\n\r\n(.*?)\r\n.*filename="([^"]+)"\r\n.*?\r\n\r\n(.*)\r\n--', body, re.S)
                    folder = part[1].decode(); m.files[(folder + "/" if folder else "") + part[2].decode()] = part[3].decode()
                self.out({"result": "ok"})
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), H); self.server.daemon_threads = True
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()


class Plug(BaseHTTPRequestHandler):
    """A plug, and the API Server of the printer that tells the mode."""
    got, mode, cmds, sent, rc = [], "tunneled", [], [], 0      # cmds: the commands of the bridge; the default is an old API Server
    def do_POST(self):
        Plug.sent.append((self.path, json.loads(self.rfile.read(int(self.headers["Content-Length"])))))
        raw = json.dumps({"success": Plug.rc == 0, "rc": Plug.rc, "timeout": False, "stdout": '{"changed": 2, "missing": []}\n', "stderr": "no gcode block"}).encode()
        self.send_response(200); self.send_header("Content-Length", str(len(raw))); self.end_headers(); self.wfile.write(raw)
    def log_message(self, *a): pass
    def do_GET(self):
        if self.path == "/api/status":
            if Plug.mode is None: self.connection.close(); return
            raw = json.dumps({"mode": Plug.mode}).encode()
        elif self.path.startswith("/api/data/"): raw = b"{}"             # the choice for the touchscreen
        elif self.path == "/api/cmd": raw = json.dumps({"commands": Plug.cmds}).encode()
        else: Plug.got.append(self.path); raw = b"{}"
        self.send_response(200); self.send_header("Content-Length", str(len(raw))); self.end_headers(); self.wfile.write(raw)


def wait(cond, seconds=25):
    end = time.time() + seconds
    while time.time() < end:
        if cond(): return True
        time.sleep(0.2)
    return False


class Two(unittest.TestCase):
    PORT = 18891

    def setUp(self):
        self.sbc, self.printer = Machine(True), Machine(True); self.printer.up = False
        self.plug = ThreadingHTTPServer(("127.0.0.1", 0), Plug); threading.Thread(target=self.plug.serve_forever, daemon=True).start()
        Plug.got, Plug.mode, Plug.cmds, Plug.sent, Plug.rc = [], "tunneled", [], [], 0
        self.home = tempfile.mkdtemp(); self.data = self.home + "/data"; os.makedirs(self.data)
        port = self.plug.server_address[1]
        self.device = {"id": "plug", "name": "plug", "label": "Plug", "enabled": True, "device_type": "http",
                       "params": {"on_url": "http://127.0.0.1:%d/on" % port, "off_url": "http://127.0.0.1:%d/off" % port, "token": "s3"}}
        self.env = dict(os.environ, HOME=self.home, OC_PM_DATA=self.data, OC_PM_PORT=str(self.PORT), OC_PRINTER_HOST="127.0.0.1",
                        OC_PRINTER_API_PORT=str(port), OC_PRINTER_MOONRAKER_PORT=str(self.printer.port), OC_PM_MAINTENANCE="1",
                        OC_OWN_MOONRAKER="http://127.0.0.1:%d" % self.sbc.port, PYTHONDONTWRITEBYTECODE="1")
        self.proc = None

    def tearDown(self):
        if self.proc: self.proc.terminate(); self.proc.wait(5)
        shutil.rmtree(self.home, ignore_errors=True)

    def start(self):
        self.log = open(self.home + "/log", "w")
        self.proc = subprocess.Popen([sys.executable, ROOT + "/app/power_manager.py"], env=self.env, stdout=self.log, stderr=self.log)
        self.assertTrue(wait(lambda: self.call("/api/triggers") is not None))

    def call(self, path, body=None):
        r = urllib.request.Request("http://127.0.0.1:%d%s" % (self.PORT, path), data=body and json.dumps(body).encode(),
                                   headers={"Content-Type": "application/json"} if body else {})
        try:
            with urllib.request.urlopen(r, timeout=20) as x: return json.load(x)
        except urllib.error.HTTPError as e: return json.load(e)
        except OSError: return None

    def trigger(self):
        self.call("/api/config", {"devices": [self.device]})
        self.call("/api/triggers", {"triggers": [{"id": "t1", "kind": "macro", "macro": "PIPPO", "device_id": "plug", "action": "on"}]})

    def test_tunneled_through_the_api_server(self):
        self.start(); self.trigger()
        message = lambda: self.call("/api/triggers")["status"]["message"]
        self.assertTrue(wait(lambda: "update api-server" in message()), message())
        self.assertEqual(Plug.sent, [])
        Plug.cmds = ["ocpm-lines"]                                       # updated meanwhile: done by itself, once
        self.assertTrue(wait(lambda: "Printer: 2 file(s) updated, read when Klipper starts there" in message()), message())
        time.sleep(3)
        self.assertEqual(Plug.sent, [("/api/cmd/ocpm-lines", {"items": [["PIPPO", "plug:ON", "start"]]})])
        self.call("/api/triggers", {"triggers": []})
        self.assertTrue(wait(lambda: len(Plug.sent) == 2)); self.assertEqual(Plug.sent[1][1], {"items": []})
        Plug.rc = 1; self.trigger()
        self.assertTrue(wait(lambda: "Printer: no gcode block" in message()), message())

    def test_macros_on_both_and_mode(self):
        self.start(); self.trigger()
        self.assertTrue(wait(lambda: LINE in self.sbc.files["printer.cfg"] and self.sbc.restarts == 1), open(self.home + "/log").read())
        self.assertEqual(self.sbc.files["plugins/x.cfg"], MACRO)                    # the files of the plugins, the backups: never
        self.assertEqual(self.sbc.files["oc-cfg-sync-backup/printer.cfg"], MACRO)
        self.assertTrue(wait(lambda: "Printer: done at the next switch to SoC mode" in self.call("/api/triggers")["status"]["message"]))
        self.assertEqual(self.printer.files["printer.cfg"], MACRO)
        self.sbc.store = [{"message": "// OCPM:plug:ON", "time": 5.0, "type": "response"}]
        self.assertTrue(wait(lambda: Plug.got == ["/on"]))
        # SoC mode: the printer gets the line too; an old line of its console is not news
        self.printer.store = [{"message": "// OCPM:plug:ON", "time": 3.0, "type": "response"}]
        Plug.mode, self.printer.up, self.sbc.ready = "soc", True, False
        self.assertTrue(wait(lambda: LINE in self.printer.files["printer.cfg"] and self.printer.restarts == 1))
        self.assertTrue(wait(lambda: self.call("/api/status")["mode"] == "soc")); time.sleep(3)
        self.assertEqual(Plug.got, ["/on"])
        self.printer.store.append({"message": "// OCPM:plug:ON", "time": 9.0, "type": "response"})
        self.assertTrue(wait(lambda: Plug.got == ["/on", "/on"]))
        # thousands of messages, the old line still in the console: it runs once
        for k in range(45):
            self.printer.store = self.printer.store[-2:] + [{"message": "m%d.%d" % (k, i), "time": 10.0 + k, "type": "response"} for i in range(78)]
            self.printer.store[1] = {"message": "// OCPM:plug:ON", "time": 9.0, "type": "response"}
            time.sleep(1.05)
        self.assertEqual(Plug.got, ["/on", "/on"])
        # changed in SoC mode: the Klipper of the SBC is not in use, its file is written without a restart
        self.call("/api/triggers", {"triggers": []})
        self.assertTrue(wait(lambda: self.printer.files["printer.cfg"] == MACRO and self.sbc.files["printer.cfg"] == MACRO))
        self.assertEqual(self.sbc.restarts, 1)
        self.assertTrue(wait(lambda: "read when Klipper starts there" in self.call("/api/triggers")["status"]["message"], 30), self.call("/api/triggers"))

    def test_printer_switched_off_and_on(self):
        self.start(); self.trigger()
        self.sbc.print = "printing"
        self.assertIn("blocked", self.call("/api/action", {"device_id": "plug", "action": "off"})["error"])
        self.sbc.print = "standby"
        self.assertTrue(self.call("/api/action", {"device_id": "plug", "action": "off"})["ok"])
        Plug.mode, self.sbc.ready = None, False                                     # the printer has no power now
        self.assertIn("refusing", self.call("/api/action", {"device_id": "plug", "action": "off"})["error"])
        self.assertTrue(self.call("/api/action", {"device_id": "plug", "action": "on"})["ok"])
        self.assertEqual(Plug.got, ["/off", "/on"])

    def test_never_this_sbc(self):
        self.start()
        for params in ({"target": "sbc"}, {"address": "127.0.0.1"}, {"address": "localhost:7125"}):
            r = self.call("/api/test", {"device": {"id": "h", "name": "h", "device_type": "shutdown_host", "params": params}})
            self.assertIn("runs", r["error"])

    def test_uninstall_keeps_the_triggers(self):
        self.start(); self.trigger()
        self.assertTrue(wait(lambda: LINE in self.sbc.files["printer.cfg"]))
        self.assertTrue(wait(lambda: self.call("/api/triggers")["status"]["state"] == "done"))
        self.proc.terminate(); self.proc.wait(5)
        subprocess.run([sys.executable, ROOT + "/app/power_manager.py", "--remove-config"], env=self.env, timeout=60, check=True, stdout=subprocess.DEVNULL)
        self.assertEqual(self.sbc.files["printer.cfg"], MACRO)
        self.start()                                                                # installed again: the line is back by itself
        self.assertTrue(wait(lambda: LINE in self.sbc.files["printer.cfg"]))

    def test_import(self):
        self.start(); self.trigger()
        self.assertTrue(wait(lambda: self.call("/api/triggers")["status"]["state"] == "done"))
        there = tempfile.mkdtemp()
        fake = tempfile.mkdtemp(); os.makedirs(fake + "/app"); os.makedirs(fake + "/scripts")
        shutil.copy(ROOT + "/app/import_settings.py", fake + "/app/"); open(fake + "/scripts/oc_other.py", "w").write("print('127.0.0.1')\n")
        def run():
            return subprocess.run([sys.executable, "-I", fake + "/app/import_settings.py", there], stdout=subprocess.PIPE,
                                  universal_newlines=True, env=dict(self.env, OC_PM_OTHER_PORT=str(self.PORT))).stdout
        out = run()
        self.assertIn("1 devices, 1 triggers", out); self.assertIn("Plug (token)", out)
        c = json.load(open(there + "/config.json")); self.assertEqual(c["devices"][0]["params"]["token"], "")
        self.assertEqual(os.stat(there + "/config.json").st_mode & 0o777, 0o600)
        self.assertEqual(json.load(open(there + "/triggers.json"))["todo"], ["Printer", "SBC"])
        self.assertEqual(run(), "")                                                 # already there: never overwritten


if __name__ == "__main__":
    unittest.main(verbosity=1)
