#!/bin/sh
# Wait for Android LXC camera_service / boot_completed, then set media.settings.xml
# and restart camera_service so H.264/audio profiles load cleanly on cold boot.
# systemd's default PATH omits /bin and /system/bin, causing lxc-attach execvp 127.
export PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin:/system/bin

for i in $(seq 1 25); do
    bc=$(lxc-attach -n android </dev/null -- getprop sys.boot_completed 2>/dev/null || true)
    cs=$(lxc-attach -n android </dev/null -- getprop init.svc.camera_service 2>/dev/null || true)
    if [ "$bc" = "1" ] || [ "$cs" = "running" ]; then
        lxc-attach -n android </dev/null -- setprop media.settings.xml /vendor/etc/media_profiles_vendor.xml 2>/dev/null || true
        val=$(lxc-attach -n android </dev/null -- getprop media.settings.xml 2>/dev/null || true)
        if [ "$val" = "/vendor/etc/media_profiles_vendor.xml" ]; then
            pid=$(lxc-attach -n android </dev/null -- pidof camera_service 2>/dev/null || true)
            [ -n "$pid" ] && lxc-attach -n android </dev/null -- kill "$pid" 2>/dev/null || true
            exit 0
        fi
    fi
    sleep 1
done
exit 1
