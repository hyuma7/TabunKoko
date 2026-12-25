"""Use an iPhone (or any phone with a browser) as the camera over the local network.

The PC serves one small web page over HTTPS, because Safari only opens the camera
on HTTPS pages. The page sends JPEG frames straight to this PC. Nothing goes
through the internet, no app is needed on the phone and no image is ever saved.

- The server runs only while the phone is the chosen camera.
- It listens on one private address of this PC, never on a public one.
- Every request needs the random key contained in the QR code.
"""
from collections import deque
import datetime
import hmac
import http.server
import ipaddress
import json
import os
import secrets
import socket
import ssl
import threading
import time
from urllib.parse import parse_qs, urlsplit

ROOT = os.path.dirname(os.path.abspath(__file__))
STORE = os.path.join(ROOT, "phone_link")
PAGE = os.path.join(ROOT, "phone_page.html")
PORT = 8443
MAX_FRAME = 8 * 1024 * 1024
LOST_AFTER = 2.0          # s without a frame: treat the phone as disconnected
FULL_FPS, IDLE_FPS = 30, 10  # idle: enough to react at once, but the phone stays cooler
SIZES = {"auto": (1280, 720), "1080p": (1920, 1080), "720p": (1280, 720), "480p": (640, 480)}
_HOME_NETS = [ipaddress.ip_network(n) for n in ("192.168.0.0/16", "10.0.0.0/8", "172.16.0.0/12")]


def is_home_address(ip):
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return False
    return any(addr in net for net in _HOME_NETS if addr.version == 4)


def rank_addresses(ips, default=None):
    """Private addresses only, the one the phone can most likely reach first."""
    home = [ip for ip in dict.fromkeys(ips) if is_home_address(ip)]
    order = lambda ip: (ip != default, next(i for i, net in enumerate(_HOME_NETS) if ipaddress.ip_address(ip) in net))
    return sorted(home, key=order)


def local_addresses():
    default = None
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("192.0.2.1", 9))  # only asks Windows for the route; UDP connect sends nothing
            default = s.getsockname()[0]
    except OSError:
        pass
    try:
        ips = [info[4][0] for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)]
    except OSError:
        ips = []
    return rank_addresses(([default] if default else []) + ips, default)


def _load_key(folder):
    """The key in the QR code. Kept, so the page stays valid after a restart."""
    path = os.path.join(folder, "key.txt")
    try:
        with open(path, encoding="ascii") as f:
            key = f.read().strip()
        if len(key) >= 20:
            return key
    except (OSError, ValueError):
        pass
    key = secrets.token_urlsafe(18)
    with open(path, "w", encoding="ascii") as f:
        f.write(key)
    return key


def _certificate(folder, ip):
    """Self-signed certificate for this address, renewed a month before it expires."""
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID
    path = os.path.join(folder, f"cert-{ip}.pem")
    now = datetime.datetime.now(datetime.timezone.utc)
    try:
        with open(path, "rb") as f:
            if x509.load_pem_x509_certificate(f.read()).not_valid_after_utc - now > datetime.timedelta(days=30):
                return path
    except (OSError, ValueError):
        pass
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "TabunKoko")])
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - datetime.timedelta(days=1))
            .not_valid_after(now + datetime.timedelta(days=390))  # iOS refuses more than 398 days
            .add_extension(x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address(ip))]), critical=False)
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
            .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
            .sign(key, hashes.SHA256()))
    with open(path, "wb") as f:
        f.write(cert.public_bytes(serialization.Encoding.PEM))
        f.write(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                  serialization.NoEncryption()))
    return path


class _Server(http.server.ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False  # on Windows "reuse" would let two programs share the port

    def __init__(self, address, handler, context, link):
        self.context, self.link = context, link
        super().__init__(address, handler)

    def get_request(self):
        # The TLS handshake runs in the connection's own thread, so a client that
        # connects and stays silent cannot block the others.
        sock, addr = super().get_request()
        sock.settimeout(15)
        return self.context.wrap_socket(sock, server_side=True, do_handshake_on_connect=False), addr

    def verify_request(self, request, client_address):
        return self.link.allow_any or is_home_address(client_address[0])

    def handle_error(self, request, client_address):
        pass  # dropped connections and refused certificates are normal here


class _Handler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"  # keeps the connection open between frames
    disable_nagle_algorithm = True
    server_version, sys_version = "TabunKoko", ""

    def log_message(self, *_args):
        pass

    def _reply(self, code, body=b"", kind="text/plain; charset=utf-8"):
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        if code >= 400:
            self.send_header("Connection", "close")
            self.close_connection = True
        self.end_headers()
        self.wfile.write(body)

    def _query(self):
        """(path, parameters) when the key is right, otherwise answers 403."""
        if self.server.link.server is not self.server:  # another camera was chosen: drop open connections
            self._reply(503)
            return None, {}
        url = urlsplit(self.path)
        args = {k: v[0] for k, v in parse_qs(url.query).items()}
        if not hmac.compare_digest(args.get("k", "").encode(), self.server.link.key.encode()):
            self._reply(403, "Scan the QR code in TabunKoko again.\nTabunKoko の QR コードをもう一度読み取ってください。".encode())
            return None, args
        return url.path, args

    def do_GET(self):
        path, _ = self._query()
        if path is None:
            return
        if path != "/":
            return self._reply(404)
        with open(PAGE, "rb") as f:
            self._reply(200, f.read(), "text/html; charset=utf-8")

    def do_POST(self):
        path, args = self._query()
        if path is None:
            return
        try:
            size, number = int(self.headers.get("Content-Length", "")), int(args.get("n", ""))
        except ValueError:
            return self._reply(400)
        if path != "/frame" or not 0 < size <= MAX_FRAME:
            return self._reply(404 if path != "/frame" else 413)
        data = self.rfile.read(size)
        if len(data) == size:
            answer = self.server.link.receive(args.get("s", "")[:40], number, data)
            self._reply(200, json.dumps(answer).encode(), "application/json")


class PhoneCamera:
    """The phone as a camera: read() and release() like the webcam's frame grabber."""

    def __init__(self, folder=STORE, port=PORT, allow_any=False, clock=time.monotonic):
        self.folder, self.port, self.allow_any, self.clock = folder, port, allow_any, clock
        self.key = self.ip = self.server = None
        self.addresses = []
        self.fps, self.size = FULL_FPS, SIZES["auto"]
        self._cond = threading.Condition()
        self._reset()

    def _reset(self):
        self._data = None
        self._seq = self._read_seq = 0
        self._session, self._number, self._retired = None, -1, deque(maxlen=50)
        self._times = deque(maxlen=30)

    # ── Connection ──

    def start(self, ip=None):
        """Listen on `ip`, or on the best private address. Raises OSError when there is none."""
        self.release()
        self.addresses = [ip] if self.allow_any else local_addresses()
        if not self.addresses:
            raise OSError("no local network")
        self.ip = ip if ip in self.addresses else self.addresses[0]
        os.makedirs(self.folder, exist_ok=True)
        self.key = _load_key(self.folder)
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        context.load_cert_chain(_certificate(self.folder, self.ip))
        for port in ([self.port] if self.port == 0 else range(self.port, self.port + 10)):
            try:
                self.server = _Server((self.ip, port), _Handler, context, self)
                break
            except OSError:
                if port in (0, self.port + 9):
                    raise
        threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": .2}, daemon=True).start()

    @property
    def url(self):
        return f"https://{self.ip}:{self.server.server_address[1]}/?k={self.key}" if self.server else None

    def release(self):
        server, self.server = self.server, None
        if server is not None:
            server.shutdown()
            server.server_close()
        with self._cond:
            self._reset()
            self._cond.notify_all()

    # ── Frames ──

    def receive(self, session, number, data):
        """Keep the newest frame. The phone that connected last wins; the answer steers it."""
        with self._cond:
            if session in self._retired:
                return {"replaced": True}
            if session != self._session:
                if self._session is not None:
                    self._retired.append(self._session)
                self._session, self._number = session, -1
                self._times.clear()
            if number > self._number:  # two uploads run in parallel and can overtake each other
                self._number, self._data = number, data
                self._seq += 1
                self._times.append(self.clock())
                self._cond.notify_all()
        return {"fps": self.fps, "w": self.size[0], "h": self.size[1]}

    def read(self, timeout=.5):
        """(True, BGR image) for the next new frame, or (False, None) when none arrives in time."""
        import cv2
        import numpy as np
        with self._cond:
            if not self._cond.wait_for(lambda: self._seq != self._read_seq and self._data is not None, timeout):
                return False, None
            self._read_seq, data = self._seq, self._data
        try:
            image = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
        except cv2.error:
            image = None
        return image is not None, image

    @property
    def connected(self):
        times = self._times
        return bool(times) and self.clock() - times[-1] < LOST_AFTER

    @property
    def measured_fps(self):
        times = list(self._times)
        return round((len(times) - 1) / max(1e-3, times[-1] - times[0])) if len(times) > 1 else 0
