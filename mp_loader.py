"""Import MediaPipe so that it also works from a folder with a non-ASCII path.

MediaPipe's native code cannot open files below e.g. C:\\Users\\太郎\\Downloads. In that
case the few model files TabunKoko needs are copied once to an ASCII-only folder
and MediaPipe reads them there.
"""
import filecmp
import os
import shutil

MODULES = ("face_detection", "face_landmark", "hand_landmark", "palm_detection")


def _bases():
    """Folders that are ASCII on practically every Windows PC and writable without admin rights."""
    for var in ("ProgramData", "PUBLIC"):
        path = os.environ.get(var)
        if path and path.isascii():
            yield os.path.join(path, "TabunKoko")


def _files(folder):
    return sorted(os.path.relpath(os.path.join(r, f), folder) for r, _, fs in os.walk(folder)
                  for f in fs if f.endswith((".tflite", ".binarypb", ".txt")))


def ascii_root(package_dir, bases=None):
    """Return a folder holding `mediapipe/modules/...` that MediaPipe can read, or None if it needs no help."""
    if package_dir.isascii():
        return None
    error = None
    for base in (_bases() if bases is None else bases):
        try:
            for module in MODULES:
                src = os.path.join(package_dir, "modules", module)
                dst = os.path.join(base, "mediapipe", "modules", module)
                os.makedirs(dst, exist_ok=True)
                for name in _files(src):
                    a, b = os.path.join(src, name), os.path.join(dst, name)
                    # Compare contents: an interrupted copy or another version must not be used.
                    if not (os.path.isfile(b) and filecmp.cmp(a, b, shallow=False)):
                        os.makedirs(os.path.dirname(b), exist_ok=True)
                        shutil.copyfile(a, b)
            return base
        except OSError as e:
            error = e
    raise OSError(f"MediaPipe cannot run from {package_dir}: move TabunKoko to a folder "
                  f"with only English letters, such as C:\\TabunKoko ({error})")


def load():
    """Return the `mediapipe` module, ready to use wherever TabunKoko is installed."""
    import mediapipe as mp
    from mediapipe.python import solution_base

    root = ascii_root(os.path.dirname(os.path.abspath(mp.__file__)))
    if root is not None:
        # solution_base finds the model folder three levels above its own __file__.
        solution_base.__file__ = os.path.join(root, "mediapipe", "python", "solution_base.py")
    return mp
