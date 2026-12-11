"""Encrypt the Gmail token with Windows DPAPI: only this Windows user on this computer can read it back."""
import base64
import ctypes
import sys

UI_FORBIDDEN = 0x1


class _Blob(ctypes.Structure):
    _fields_ = [("size", ctypes.c_uint32), ("data", ctypes.POINTER(ctypes.c_char))]


def _call(function, data: bytes) -> bytes:
    if sys.platform != "win32":
        raise RuntimeError("the Gmail token can only be stored on Windows")
    buffer = ctypes.create_string_buffer(data, len(data))
    given = _Blob(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_char)))
    result = _Blob()
    if not function(ctypes.byref(given), None, None, None, None, UI_FORBIDDEN, ctypes.byref(result)):
        raise OSError(ctypes.get_last_error(), "Windows could not encrypt or decrypt the Gmail token")
    try:
        return ctypes.string_at(result.data, result.size)
    finally:
        ctypes.windll.kernel32.LocalFree(result.data)


def protect(text: str) -> str:
    return base64.b64encode(_call(ctypes.windll.crypt32.CryptProtectData, text.encode())).decode()


def unprotect(stored: str) -> str:
    return _call(ctypes.windll.crypt32.CryptUnprotectData, base64.b64decode(stored)).decode()
