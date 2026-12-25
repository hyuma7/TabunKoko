"""Fetch the two model files on the first start.

They are too large for Git, so they come from the release of the original
TabunKoko. Only the needed parts of its ZIP are downloaded (about 185 of 346 MB),
and each file is checked before use.
"""
import hashlib
import io
import os
import sys
import urllib.request
import zipfile

ROOT = os.path.dirname(os.path.abspath(__file__))
URL = "https://github.com/raspy135/TabunKoko/releases/download/v0.1.1/TabunKoko-win64.zip"
MODELS = {
    "aether-v6-nano.onnx": "572a31466a8cb8ea4199c6bebc9a03c2b1af6939af9621a60be4ff71ccfb264e",
    "unigaze_b16_joint_fp16.onnx": "ba039bc2c17537a21914b0dee3705052ae0eedeac0c16ffb32accb9e9708de61",
}


class RemoteFile(io.RawIOBase):
    """A file on a web server, read piece by piece with HTTP range requests."""

    def __init__(self, url):
        with urllib.request.urlopen(urllib.request.Request(url, method="HEAD"), timeout=30) as r:
            self.url, self.size, self.pos = r.url, int(r.headers["Content-Length"]), 0

    def seekable(self):
        return True

    def readable(self):
        return True

    def tell(self):
        return self.pos

    def seek(self, offset, whence=0):
        self.pos = offset + (0, self.pos, self.size)[whence]
        return self.pos

    def readinto(self, buffer):
        end = min(self.pos + len(buffer), self.size)
        if end <= self.pos:
            return 0
        request = urllib.request.Request(self.url, headers={"Range": f"bytes={self.pos}-{end - 1}"})
        with urllib.request.urlopen(request, timeout=60) as r:
            if r.status != 206:
                raise OSError("The server does not support partial downloads")
            data = r.read()
        buffer[:len(data)] = data
        self.pos += len(data)
        return len(data)


def missing(folder):
    return [name for name in MODELS if not os.path.isfile(os.path.join(folder, name))]


def fetch(folder, url=URL):
    names = missing(folder)
    if not names:
        return
    os.makedirs(folder, exist_ok=True)
    with zipfile.ZipFile(io.BufferedReader(RemoteFile(url), 8 * 1024 * 1024)) as archive:
        for name in names:
            info = archive.getinfo(f"TabunKoko/models/{name}")
            path, digest, done = os.path.join(folder, name), hashlib.sha256(), 0
            with archive.open(info) as src, open(path + ".part", "wb") as out:
                while chunk := src.read(1024 * 1024):
                    out.write(chunk)
                    digest.update(chunk)
                    done += len(chunk)
                    print(f"\r  {name}  {done * 100 // info.file_size}%", end="", flush=True)
            print()
            if digest.hexdigest() != MODELS[name]:
                os.remove(path + ".part")
                raise OSError(f"{name} is damaged, please try again")
            os.replace(path + ".part", path)


if __name__ == "__main__":
    try:
        fetch(os.path.join(ROOT, "models"))
    except (OSError, KeyError, zipfile.BadZipFile) as exc:
        sys.exit(f"\nCould not download the models: {exc}")
