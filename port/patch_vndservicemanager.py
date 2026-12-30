#!/usr/bin/env python3
"""Reproduce vndservicemanager_v33_patched from LineageOS 20.0 /vendor/bin/vndservicemanager.

Disables the SELinux check aborts inside android::Access::Access() so vendor
binder services run on a non-SELinux (AppArmor-only) Halium 13 kernel.
"""
import hashlib
import sys
from pathlib import Path

ORIG_SHA256 = "4c7dcc6306279b50cf723dbc8565a5692931a410ba45681c16c5a95762174fdf"
PATCHED_SHA256 = "7df5daf37f53126706d64e4accdb7f86e2043821c9963924ddc2b9691f786995"

# (offset, expected_bytes_hex, replacement_bytes_hex, description)
PATCHES = [
    (0x50AC, "8001f837", "1f2003d5", "tbnz w0, #31, 0x50dc -> nop (selinux_status_open)"),
    (0x50B8, "c0030035", "1f2003d5", "cbnz w0, 0x5130 -> nop (getcon)"),
    (0x55D4, "f7150094", "00008052", "bl selinux_check_access@plt -> mov w0, #0"),
    (0x5768, "92150094", "00008052", "bl selinux_check_access@plt -> mov w0, #0"),
]


def main() -> int:
    if len(sys.argv) != 3:
        print(f"Usage: {sys.argv[0]} <orig_vndservicemanager> <output_path>", file=sys.stderr)
        return 2
    src, dst = Path(sys.argv[1]), Path(sys.argv[2])
    data = bytearray(src.read_bytes())
    src_hash = hashlib.sha256(data).hexdigest()
    if src_hash != ORIG_SHA256:
        raise SystemExit(f"Unexpected input SHA-256: {src_hash} (expected {ORIG_SHA256})")
    for offset, old_hex, new_hex, desc in PATCHES:
        old_b, new_b = bytes.fromhex(old_hex), bytes.fromhex(new_hex)
        if data[offset : offset + 4] != old_b:
            raise SystemExit(f"Mismatch at {hex(offset)} ({desc}): {data[offset:offset+4].hex()}")
        data[offset : offset + 4] = new_b
    out_hash = hashlib.sha256(data).hexdigest()
    if out_hash != PATCHED_SHA256:
        raise SystemExit(f"Unexpected output SHA-256: {out_hash} (expected {PATCHED_SHA256})")
    dst.write_bytes(data)
    dst.chmod(0o755)
    print(f"OK: {dst} ({len(data)} bytes, sha256={out_hash})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
