#!/usr/bin/env python3
"""Synthetic config and optional real Nginx HTTP/TLS proxy fixtures; no LIVE access."""
import contextlib
import http.client
import http.cookiejar
import http.server
import shutil
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import ausmalwiese_goatcounter_lan_proxy_v1 as m

IP, CIDR = "192.168.42.5", "192.168.42.0/24"  # synthetic only


class ConfigTests(unittest.TestCase):
    def test_exact_listener_and_private_backend(self):
        config = m.render(IP, CIDR)
        self.assertIn(f"listen {IP}:9195 ssl;", config)
        self.assertEqual(config.count("listen "), 1)
        self.assertIn(f'if ($http_host != "{IP}:9195")', config)
        self.assertIn(f"allow {CIDR};\n        deny all;", config)
        self.assertIn("proxy_pass http://127.0.0.1:9194/;", config)
        self.assertIn(f"proxy_set_header Host {m.UPSTREAM};", config)
        self.assertIn("proxy_set_header X-Forwarded-Proto https;", config)
        self.assertIn('proxy_set_header Authorization "";', config)
        self.assertIn("proxy_next_upstream off;", config)
        self.assertIn("access_log off;", config)
        self.assertNotIn("listen 0.0.0.0", config)

    def test_owner_opt_in_http_mode(self):
        config = m.render(IP, CIDR, lan_http=True)
        self.assertIn(f"listen {IP}:9195;", config)
        self.assertEqual(config.count("listen "), 1)
        self.assertNotIn("ssl_certificate", config)
        self.assertNotIn("ssl_protocols", config)
        self.assertIn(f'if ($http_host != "{IP}:9195")', config)
        self.assertIn(f"allow {CIDR};\n        deny all;", config)
        self.assertIn("proxy_pass http://127.0.0.1:9194/;", config)
        self.assertIn(f"proxy_set_header Host {m.UPSTREAM};", config)
        self.assertIn("proxy_set_header X-Forwarded-Proto http;", config)
        self.assertIn("proxy_set_header Scheme http;", config)
        self.assertIn(f"http://{IP}:9195$1;", config)
        self.assertIn(f"proxy_cookie_domain {m.UPSTREAM} {IP};", config)
        self.assertIn('proxy_set_header Authorization "";', config)
        self.assertIn("location ~* ^/(?:api(?:/|$)|count(?:[./]|$)) { return 404; }", config)
        self.assertNotIn("proxy_cookie_flags", config)

    def test_reject_unsafe_scope_and_injection(self):
        for ip, cidr in [("0.0.0.0", "0.0.0.0/0"), ("127.0.0.1", "127.0.0.0/24"),
                         ("8.8.8.8", "8.8.8.0/24"), (IP, "192.168.0.0/16"),
                         (IP, "192.168.43.0/24"), (IP, "192.168.42.5/24"),
                         ("192.168.42.0", CIDR), ("192.168.42.255", CIDR),
                         (IP + "; include /tmp/x", CIDR), ("::1", "::/64")]:
            for lan_http in (False, True):
                with self.subTest(ip=ip, cidr=cidr, lan_http=lan_http), self.assertRaises(ValueError):
                    m.render(ip, cidr, lan_http=lan_http)

    def test_tls_and_route_contract(self):
        config = m.render(IP, CIDR)
        self.assertIn("ssl_protocols TLSv1.2 TLSv1.3;", config)
        self.assertIn("ssl_certificate /run/goatcounter-lan/tls.crt;", config)
        self.assertIn("ssl_certificate_key /run/goatcounter-lan/tls.key;", config)
        self.assertIn(f"proxy_cookie_domain {m.UPSTREAM} {IP};", config)
        self.assertIn(f"https://{IP}:9195$1;", config)
        self.assertIn("location ~* ^/(?:api(?:/|$)|count(?:[./]|$)) { return 404; }", config)


class Backend(http.server.BaseHTTPRequestHandler):
    """Fake native login/settings handler; no GoatCounter binary or real data."""
    def log_message(self, *_):
        pass

    def do_GET(self):
        self.handle_request()

    def do_POST(self):
        self.handle_request()

    def handle_request(self):
        self.server.calls.append(self.path)
        if (self.headers.get("Host") != m.UPSTREAM
                or self.headers.get("X-Forwarded-Proto") != self.server.scheme
                or self.headers.get("Scheme") != self.server.scheme
                or self.headers.get("Authorization") is not None
                or self.headers.get("X-Forwarded-For") is not None):
            self.send_error(400)
            return
        if self.path == "/user/requestlogin" and self.command == "POST":
            self.rfile.read(int(self.headers["Content-Length"]))
            self.send_response(303)
            self.send_header("Location", f"https://{m.UPSTREAM}/settings/main")
            secure = "; Secure" if self.server.scheme == "https" else ""
            self.send_header("Set-Cookie", f"fixture=ok; Domain={m.UPSTREAM}; Path=/{secure}; HttpOnly; SameSite=Lax")
        elif self.path == "/settings/main":
            if self.headers.get("Cookie") != "fixture=ok":
                self.send_response(303)
                self.send_header("Location", "/user/new")
            elif self.command == "POST":
                body = self.rfile.read(int(self.headers["Content-Length"]))
                self.send_response(303 if body == b"csrf=fixture&retention=365" else 403)
                self.send_header("Location", "/settings/main")
            else:
                self.send_response(200)
        elif self.path == "/user/new" or self.path == "/style.css":
            self.send_response(200)
        else:
            self.send_response(418)
        self.end_headers()


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


@unittest.skipUnless(shutil.which("nginx") and shutil.which("openssl"),
                     "optional Nginx/OpenSSL fixture dependencies not installed")
class ProxyTests(unittest.TestCase):
    def test_tls_login_settings_and_boundary(self):
        self.exercise_proxy("https")

    def test_http_login_settings_and_boundary(self):
        self.exercise_proxy("http")

    def exercise_proxy(self, scheme):
        with tempfile.TemporaryDirectory(prefix="gc-lan-fixture-") as temp:
            root = Path(temp)
            cert, key = root / "tls.crt", root / "tls.key"
            if scheme == "https":
                subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes",
                                "-days", "1", "-subj", "/CN=127.0.0.1",
                                "-addext", "subjectAltName=IP:127.0.0.1", "-keyout", str(key),
                                "-out", str(cert)], check=True, stdout=subprocess.DEVNULL,
                               stderr=subprocess.DEVNULL, timeout=15)
            server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Backend)
            server.calls = []
            server.scheme = scheme
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            self.addCleanup(server.server_close)
            self.addCleanup(server.shutdown)
            port = free_port()
            # Replace only synthetic coordinates and temp paths: no production
            # address, cert, credentials or fixed listener used by the fixture.
            config = (m.render(IP, CIDR, lan_http=scheme == "http").replace(IP, "127.0.0.1")
                      .replace(CIDR, "127.0.0.1/32").replace("9195", str(port))
                      .replace("127.0.0.1:9194/", f"127.0.0.1:{server.server_port}/")
                      .replace("/run/goatcounter-lan/", str(root) + "/")
                      .replace("/tmp/goatcounter-lan-", str(root) + "/"))
            config_file = root / "nginx.conf"
            config_file.write_text(config)
            subprocess.run(["nginx", "-t", "-p", str(root), "-c", str(config_file)],
                           check=True, capture_output=True, timeout=5)
            proxy = subprocess.Popen(["nginx", "-p", str(root), "-c", str(config_file),
                                      "-g", "daemon off; master_process off;"],
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            try:
                deadline = time.monotonic() + 5
                while time.monotonic() < deadline:
                    if proxy.poll() is not None:
                        self.fail("synthetic Nginx exited")
                    try:
                        with socket.create_connection(("127.0.0.1", port), timeout=.2):
                            break
                    except OSError:
                        time.sleep(.05)
                else:
                    self.fail("synthetic Nginx not ready")
                context = ssl.create_default_context(cafile=str(cert)) if scheme == "https" else None

                def request(path, method="GET", body=None, headers=None, source="127.0.0.1"):
                    cls = http.client.HTTPSConnection if scheme == "https" else http.client.HTTPConnection
                    options = {"context": context} if scheme == "https" else {}
                    with contextlib.closing(cls(
                            "127.0.0.1", port, timeout=4, source_address=(source, 0),
                            **options)) as client:
                        client.request(method, path, body=body, headers=headers or {})
                        response = client.getresponse()
                        response.read()
                        return response.status, response.headers

                self.assertEqual(request("/settings/main")[0], 303)
                self.assertEqual(request("/user/new")[0], 200)
                self.assertEqual(request("/style.css")[0], 200)
                status, headers = request("/user/requestlogin", "POST", "fixture=login", {
                    "Content-Type": "application/x-www-form-urlencoded",
                    "Authorization": "synthetic", "X-Forwarded-For": "synthetic",
                    "X-Forwarded-Proto": "spoofed", "Scheme": "spoofed"})
                self.assertEqual(status, 303)
                self.assertEqual(headers["Location"], f"{scheme}://127.0.0.1:{port}/settings/main")
                cookie = headers["Set-Cookie"]
                self.assertIn("Domain=127.0.0.1", cookie)
                self.assertEqual("; Secure;" in cookie, scheme == "https")
                self.assertIn("HttpOnly; SameSite=Lax", cookie)
                # Exercise a real cookie jar and redirect-following client.
                jar = http.cookiejar.CookieJar()
                opener = urllib.request.build_opener(
                    urllib.request.ProxyHandler({}), urllib.request.HTTPSHandler(context=context),
                    urllib.request.HTTPCookieProcessor(jar))
                url = f"{scheme}://127.0.0.1:{port}"
                with opener.open(url + "/user/requestlogin", data=b"fixture=login", timeout=4) as page:
                    self.assertEqual(page.status, 200)
                    self.assertEqual(page.geturl(), url + "/settings/main")
                self.assertEqual(len(list(jar)), 1)
                self.assertEqual(request("/settings/main", headers={"Cookie": "fixture=ok"})[0], 200)
                self.assertEqual(request("/settings/main", "POST", "csrf=fixture&retention=365",
                                         {"Cookie": "fixture=ok"})[0], 303)
                self.assertEqual(request("/settings/main", "POST", "csrf=wrong",
                                         {"Cookie": "fixture=ok"})[0], 403)
                calls = len(server.calls)
                for path in ("/count", "/count.js", "/api", "/api/v0/count", "/%61pi/v0/count",
                             "/api%2fv0/count", "/COUNT", "/x/../count", "//api/v0/count"):
                    self.assertEqual(request(path)[0], 404, path)
                self.assertEqual(request("/settings/main", headers={"Host": "other.invalid"})[0], 421)
                self.assertEqual(request("/settings/main", source="127.0.0.2")[0], 403)
                self.assertEqual(len(server.calls), calls)
            finally:
                proxy.terminate()
                proxy.wait(timeout=5)


if __name__ == "__main__":
    unittest.main()
