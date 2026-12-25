import hashlib
import io
import os
import tempfile
import unittest
import zipfile
from unittest import mock
import get_models


class Models(unittest.TestCase):
    def setUp(self):
        self.folder = os.path.join(tempfile.mkdtemp(), "models")
        self.data = {"a.onnx": b"A" * 5000, "b.onnx": os.urandom(9000)}
        blob = io.BytesIO()
        with zipfile.ZipFile(blob, "w", zipfile.ZIP_DEFLATED) as z:
            for name, data in self.data.items():
                z.writestr("TabunKoko/models/" + name, data)
        self.blob = blob.getvalue()
        sums = {n: hashlib.sha256(d).hexdigest() for n, d in self.data.items()}
        for target, value in (("MODELS", sums), ("RemoteFile", lambda url: io.BytesIO(self.blob))):
            patch = mock.patch.object(get_models, target, value)
            patch.start()
            self.addCleanup(patch.stop)

    def test_fetches_only_what_is_missing(self):
        os.makedirs(self.folder)
        with open(os.path.join(self.folder, "a.onnx"), "wb") as f:
            f.write(b"mine")
        get_models.fetch(self.folder)
        with open(os.path.join(self.folder, "a.onnx"), "rb") as f:
            self.assertEqual(f.read(), b"mine")
        with open(os.path.join(self.folder, "b.onnx"), "rb") as f:
            self.assertEqual(f.read(), self.data["b.onnx"])
        self.assertEqual(get_models.missing(self.folder), [])

    def test_a_damaged_file_is_never_kept(self):
        get_models.MODELS["b.onnx"] = "0" * 64
        with self.assertRaises(OSError):
            get_models.fetch(self.folder)
        self.assertEqual(sorted(os.listdir(self.folder)), ["a.onnx"])


if __name__ == "__main__":
    unittest.main()
