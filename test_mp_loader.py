import os
import tempfile
import unittest

import mp_loader


class MediaPipeLoaderTests(unittest.TestCase):
    def test_plain_folder_needs_no_copy(self):
        self.assertIsNone(mp_loader.ascii_root(r"C:\TabunKoko\mediapipe", bases=()))

    def test_japanese_folder_gets_ascii_copy_and_repairs_a_broken_one(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = os.path.join(tmp, "太郎", "mediapipe")
            for m in mp_loader.MODULES:
                os.makedirs(os.path.join(src, "modules", m))
                with open(os.path.join(src, "modules", m, "a.tflite"), "wb") as f:
                    f.write(b"model")
            base = os.path.join(tmp, "out")
            copy = os.path.join(base, "mediapipe", "modules", "palm_detection", "a.tflite")
            self.assertEqual(mp_loader.ascii_root(src, bases=[base]), base)
            with open(copy, "wb") as f:
                f.write(b"mod")  # cut off half-way
            mp_loader.ascii_root(src, bases=[base])
            with open(copy, "rb") as f:
                self.assertEqual(f.read(), b"model")

    def test_unwritable_everywhere_explains_what_to_do(self):
        with tempfile.TemporaryDirectory() as tmp:
            blocker = os.path.join(tmp, "file")
            open(blocker, "w").close()
            with self.assertRaisesRegex(OSError, "English letters"):
                mp_loader.ascii_root(os.path.join(tmp, "太郎"), bases=[blocker])

    def test_every_app_module_is_in_the_portable_build(self):
        import ast
        import build_portable
        root = build_portable.ROOT
        for name in build_portable.APP_FILES:
            if name.endswith(".py"):
                with open(os.path.join(root, name), encoding="utf-8") as f:
                    tree = ast.parse(f.read())
                for node in ast.walk(tree):
                    mods = ([a.name for a in node.names] if isinstance(node, ast.Import)
                            else [node.module] if isinstance(node, ast.ImportFrom) and node.module else [])
                    for m in mods:
                        if os.path.isfile(os.path.join(root, m + ".py")):
                            self.assertIn(m + ".py", build_portable.APP_FILES, f"{name} imports {m}")


if __name__ == "__main__":
    unittest.main()
