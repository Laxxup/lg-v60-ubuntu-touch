#!/usr/bin/env python3
"""Allocate isolated binderfs nodes for Waydroid (anbox-binder, anbox-vndbinder,
anbox-hwbinder) without touching lxc@android's binder/hwbinder/vndbinder nodes."""
import fcntl
import os
import sys

BINDERFS = "/dev/binderfs"
CONTROL = os.path.join(BINDERFS, "binder-control")
# _IOWR('b', 1, struct binderfs_device { char name[256]; __u32 major; __u32 minor; })
BINDER_CTL_ADD = 0xC1086201
NAMES = ("anbox-binder", "anbox-vndbinder", "anbox-hwbinder")


def main():
    if not os.path.exists(CONTROL):
        print(f"timelm-waydroid-binder: missing {CONTROL}", file=sys.stderr)
        return 1
    with open(CONTROL, "rb+", buffering=0) as ctl:
        for name in NAMES:
            dev_node = os.path.join(BINDERFS, name)
            link_path = os.path.join("/dev", name)
            if not os.path.exists(dev_node):
                buf = bytearray(264)
                nb = name.encode("ascii")
                buf[:len(nb)] = nb
                fcntl.ioctl(ctl.fileno(), BINDER_CTL_ADD, buf)
                os.chmod(dev_node, 0o666)
                print(f"timelm-waydroid-binder: created {dev_node}")
            if not os.path.lexists(link_path):
                os.symlink(dev_node, link_path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
