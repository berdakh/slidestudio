"""Deny IP sockets before importing native inference engines in Linux workers."""

import ctypes as c
import errno, os, socket


def offline():
    os.environ.update(
        HF_HUB_OFFLINE="1",
        HF_HUB_DISABLE_TELEMETRY="1",
        DO_NOT_TRACK="1",
        OTEL_SDK_DISABLED="true",
        PIP_DISABLE_PIP_VERSION_CHECK="1",
    )
    lib = c.CDLL("libseccomp.so.2")
    lib.seccomp_init.argtypes = [c.c_uint32]
    lib.seccomp_init.restype = c.c_void_p
    lib.seccomp_syscall_resolve_name.argtypes = [c.c_char_p]
    lib.seccomp_load.argtypes = [c.c_void_p]
    lib.seccomp_release.argtypes = [c.c_void_p]

    class Compare(c.Structure):
        _fields_ = [
            ("arg", c.c_uint),
            ("op", c.c_int),
            ("a", c.c_uint64),
            ("b", c.c_uint64),
        ]

    lib.seccomp_rule_add_array.argtypes = [
        c.c_void_p,
        c.c_uint32,
        c.c_int,
        c.c_uint,
        c.POINTER(Compare),
    ]
    ctx = lib.seccomp_init(0x7FFF0000)
    if not ctx:
        raise RuntimeError("Cannot initialize offline mode")
    try:
        syscall = lib.seccomp_syscall_resolve_name(b"socket")
        for family in (socket.AF_INET, socket.AF_INET6):
            comparison = Compare(0, 4, int(family), 0)
            if lib.seccomp_rule_add_array(
                ctx, 0x50000 | errno.EACCES, syscall, 1, c.byref(comparison)
            ):
                raise RuntimeError("Cannot configure offline mode")
        if lib.seccomp_load(ctx):
            raise RuntimeError("Cannot activate offline mode")
    finally:
        lib.seccomp_release(ctx)


if __name__ == "__main__":
    offline()
    import pytest

    raise SystemExit(pytest.main())
