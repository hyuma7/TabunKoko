import http.client
import json
import os
import socket
import ssl
import tempfile
import threading
import time
import unittest
import cv2
import numpy as np
from phone_camera import PhoneCamera, is_home_address, rank_addresses


def jpeg(value, size=(64, 36)):
    return cv2.imencode(".jpg", np.full((size[1], size[0], 3), value, np.uint8))[1].tobytes()


class Addresses(unittest.TestCase):
    def test_only_home_networks(self):
        self.assertTrue(all(map(is_home_address, ("192.168.0.5", "10.1.2.3", "172.20.0.1"))))
        for ip in ("203.0.113.9", "8.8.8.8", "100.91.0.1", "169.254.3.4", "127.0.0.1", "172.32.0.1", "::1", "x"):
            self.assertFalse(is_home_address(ip), ip)

    def test_public_default_route_is_never_offered(self):
        ips = ["203.0.113.9", "172.30.96.1", "192.168.0.133", "100.91.74.101", "192.168.0.133"]
        self.assertEqual(rank_addresses(ips, "203.0.113.9"), ["192.168.0.133", "172.30.96.1"])
        self.assertEqual(rank_addresses(ips, "172.30.96.1")[0], "172.30.96.1")
        self.assertEqual(rank_addresses(["203.0.113.9"]), [])


class Server(unittest.TestCase):
    def setUp(self):
        self.cam = PhoneCamera(folder=tempfile.mkdtemp(), port=0, allow_any=True)
        self.cam.start("127.0.0.1")
        self.addCleanup(self.cam.release)
        self.port = self.cam.server.server_address[1]
        self.conn = self.connect()

    def connect(self):
        trust = ssl.create_default_context(cafile=os.path.join(self.cam.folder, "cert-127.0.0.1.pem"))
        conn = http.client.HTTPSConnection("127.0.0.1", self.port, context=trust, timeout=5)  # checks the certificate
        self.addCleanup(conn.close)
        return conn

    def post(self, data, n, session="a", key=None, conn=None):
        conn = conn or self.conn
        conn.request("POST", f"/frame?k={key or self.cam.key}&s={session}&n={n}", data)
        r = conn.getresponse()
        return r.status, r.read()

    def test_page_needs_the_key(self):
        self.conn.request("GET", f"/?k={self.cam.key}")
        r = self.conn.getresponse()
        self.assertEqual(r.status, 200)
        self.assertIn(b"getUserMedia", r.read())
        for path in ("/", "/?k=wrong", "/?k=%E3%81%82"):
            c = self.connect()
            c.request("GET", path)
            self.assertEqual(c.getresponse().status, 403)
        self.assertEqual(self.post(jpeg(1), 1, key="wrong", conn=self.connect())[0], 403)
        self.assertFalse(self.cam.connected)

    def test_frame_arrives_once_and_answer_steers_the_phone(self):
        self.cam.fps, self.cam.size = 10, (1920, 1080)
        status, body = self.post(jpeg(200), 1)
        self.assertEqual((status, json.loads(body)), (200, {"fps": 10, "w": 1920, "h": 1080}))
        ok, image = self.cam.read()
        self.assertTrue(ok and self.cam.connected)
        self.assertEqual(image.shape, (36, 64, 3))
        self.assertAlmostEqual(float(image.mean()), 200, delta=3)
        self.assertEqual(self.cam.read(timeout=.05), (False, None))

    def test_late_frame_never_replaces_a_newer_one(self):
        self.post(jpeg(50), 2)
        self.post(jpeg(250), 1)
        self.assertAlmostEqual(float(self.cam.read()[1].mean()), 50, delta=3)

    def test_newest_phone_wins(self):
        self.post(jpeg(10), 9, "old")
        self.assertNotIn(b"replaced", self.post(jpeg(20), 1, "new")[1])
        self.assertEqual(json.loads(self.post(jpeg(30), 10, "old")[1]), {"replaced": True})
        self.assertAlmostEqual(float(self.cam.read()[1].mean()), 20, delta=3)

    def test_broken_image_and_oversized_upload(self):
        self.assertEqual(self.post(b"not a jpeg", 1)[0], 200)
        self.assertEqual(self.cam.read(), (False, None))
        self.conn.putrequest("POST", f"/frame?k={self.cam.key}&s=a&n=2")
        self.conn.putheader("Content-Length", str(10 ** 9))
        self.conn.endheaders()
        self.assertEqual(self.conn.getresponse().status, 413)

    def test_silent_client_does_not_block_the_phone(self):
        with socket.create_connection(("127.0.0.1", self.port)):
            t0 = time.monotonic()
            self.assertEqual(self.post(jpeg(90), 1)[0], 200)
            self.assertLess(time.monotonic() - t0, 2)

    def test_choosing_another_camera_stops_an_open_connection(self):
        self.post(jpeg(90), 1)
        self.cam.release()
        self.assertIsNone(self.cam.url)
        try:
            self.assertEqual(self.post(jpeg(90), 2)[0], 503)
        except (OSError, http.client.HTTPException):
            pass  # closed at once is fine as well
        self.assertFalse(self.cam.connected)

    def test_key_and_certificate_survive_a_restart(self):
        key, cert = self.cam.key, os.path.join(self.cam.folder, "cert-127.0.0.1.pem")
        with open(cert, "rb") as f:
            before = f.read()
        self.cam.start("127.0.0.1")
        self.assertEqual(self.cam.key, key)
        with open(cert, "rb") as f:
            self.assertEqual(f.read(), before)

    def test_keeps_up_with_720p_at_30_fps(self):
        noise = np.random.default_rng(0).integers(0, 60, (90, 160, 3), np.uint8)
        data = cv2.imencode(".jpg", cv2.resize(noise, (1280, 720)))[1].tobytes()
        got, stop = [], threading.Event()

        def reader():
            while not stop.is_set():
                if self.cam.read(.2)[0]:
                    got.append(time.monotonic())
        t = threading.Thread(target=reader)
        t.start()
        t0 = time.monotonic()
        for n in range(1, 46):
            self.post(data, n)
            time.sleep(max(0., t0 + n / 30 - time.monotonic()))
        took = time.monotonic() - t0
        stop.set()
        t.join()
        self.assertLess(took, 1.8)
        self.assertGreater(len(got), 38)


if __name__ == "__main__":
    unittest.main()
