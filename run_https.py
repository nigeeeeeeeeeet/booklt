"""HTTPS для локальної розробки: TLS-термінатор на стандартній бібліотеці Python.

Запуск:  python run_https.py
Сайт:    https://127.0.0.1:8443  (проксіює на Django runserver 127.0.0.1:8000)

Сертификат самопідписаний (certs/), тому браузер покаже попередження —
це нормально для локального ключа; трафік при цьому справді шифрується TLS 1.2/1.3.
Якщо runserver уже запущений окремо — скрипт просто підключається до нього.
"""
import http.client
import http.server
import os
import shutil
import socket
import ssl
import subprocess
import sys
import time
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
CERT_DIR = BASE_DIR / "certs"
CERT_FILE = CERT_DIR / "dev-cert.pem"
KEY_FILE = CERT_DIR / "dev-key.pem"
LISTEN_HOST, LISTEN_PORT = "127.0.0.1", 8443
UPSTREAM_HOST, UPSTREAM_PORT = "127.0.0.1", 8000
HOP_HEADERS = {
    "connection", "keep-alive", "proxy-authenticate", "proxy-authorization",
    "te", "trailer", "transfer-encoding", "upgrade",
}


def find_openssl():
    found = shutil.which("openssl")
    if found:
        return found
    for candidate in (
        r"C:\Program Files\Git\usr\bin\openssl.exe",
        r"C:\Program Files\Git\mingw64\bin\openssl.exe",
        r"C:\Program Files (x86)\Git\usr\bin\openssl.exe",
    ):
        if Path(candidate).exists():
            return candidate
    return None


def ensure_cert():
    if CERT_FILE.exists() and KEY_FILE.exists():
        return
    openssl = find_openssl()
    if not openssl:
        sys.exit("openssl не знайдено. Встановіть Git for Windows або OpenSSL і повторіть.")
    CERT_DIR.mkdir(exist_ok=True)
    subprocess.run(
        [openssl, "req", "-x509", "-newkey", "rsa:2048", "-sha256", "-days", "825", "-nodes",
         "-keyout", str(KEY_FILE), "-out", str(CERT_FILE),
         "-subj", "/CN=BookIt Dev",
         "-addext", "subjectAltName=DNS:localhost,IP:127.0.0.1"],
        check=True, capture_output=True,
    )
    print(f"[https] Створено самопідписаний сертифікат: {CERT_FILE}")


def port_open(host, port):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.4)
        return s.connect_ex((host, port)) == 0


def start_runserver():
    if port_open(UPSTREAM_HOST, UPSTREAM_PORT):
        print(f"[https] Django вже слухає {UPSTREAM_HOST}:{UPSTREAM_PORT} — використовую його.")
        return None
    proc = subprocess.Popen(
        [sys.executable, "manage.py", "runserver", f"{UPSTREAM_HOST}:{UPSTREAM_PORT}"],
        cwd=BASE_DIR,
    )
    for _ in range(60):
        if port_open(UPSTREAM_HOST, UPSTREAM_PORT):
            print(f"[https] Django runserver запущено (pid {proc.pid}).")
            return proc
        if proc.poll() is not None:
            sys.exit("[https] runserver завершився з помилкою — див. лог вище.")
        time.sleep(0.5)
    proc.terminate()
    sys.exit("[https] runserver не піднявся за 30 с.")


def stop_runserver(proc):
    if proc is None or proc.poll() is not None:
        return
    if os.name == "nt":
        # runserver з autoreload тримає дочірній процес — вбиваємо все дерево.
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True)
    else:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()


class ProxyHandler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        sys.stderr.write("[https] %s - %s\n" % (self.address_string(), fmt % args))

    def _read_body(self):
        if self.headers.get("Transfer-Encoding", "").lower() == "chunked":
            chunks = []
            while True:
                size = int(self.rfile.readline().strip().split(b";")[0], 16)
                if size == 0:
                    self.rfile.readline()
                    break
                chunks.append(self.rfile.read(size))
                self.rfile.read(2)
            return b"".join(chunks)
        length = int(self.headers.get("Content-Length") or 0)
        return self.rfile.read(length) if length else None

    def _proxy(self):
        body = self._read_body()
        headers = {k: v for k, v in self.headers.items() if k.lower() not in HOP_HEADERS}
        headers["X-Forwarded-For"] = self.client_address[0]
        headers["X-Forwarded-Proto"] = "https"
        headers["Host"] = self.headers.get("Host", f"{LISTEN_HOST}:{LISTEN_PORT}")
        conn = http.client.HTTPConnection(UPSTREAM_HOST, UPSTREAM_PORT, timeout=60)
        try:
            conn.request(self.command, self.path, body=body, headers=headers)
            resp = conn.getresponse()
            data = resp.read()
            self.send_response(resp.status)
            for key, value in resp.getheaders():
                if key.lower() in HOP_HEADERS | {"content-length"}:
                    continue
                self.send_header(key, value)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(data)
        except (ConnectionError, OSError, http.client.HTTPException) as exc:
            self.send_error(502, f"Upstream unavailable: {exc}")
        finally:
            conn.close()

    do_GET = do_POST = do_PUT = do_PATCH = do_DELETE = do_HEAD = do_OPTIONS = _proxy


def main():
    ensure_cert()
    proc = start_runserver()
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.load_cert_chain(CERT_FILE, KEY_FILE)
    server = http.server.ThreadingHTTPServer((LISTEN_HOST, LISTEN_PORT), ProxyHandler)
    server.daemon_threads = True
    server.socket = context.wrap_socket(server.socket, server_side=True)
    print(f"[https] Сайт доступний: https://{LISTEN_HOST}:{LISTEN_PORT}  (Ctrl+C — зупинити)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        stop_runserver(proc)
        print("[https] Зупинено.")


if __name__ == "__main__":
    main()