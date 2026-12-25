"""Tests for Win32 input helpers in switcher.py."""
import ctypes
import unittest
from switcher import INPUT


class SwitcherStructTests(unittest.TestCase):
    def test_win32_input_struct_size(self):
        expected = 40 if ctypes.sizeof(ctypes.c_void_p) == 8 else 28
        self.assertEqual(ctypes.sizeof(INPUT), expected)


if __name__ == "__main__":
    unittest.main()
