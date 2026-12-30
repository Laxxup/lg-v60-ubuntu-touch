#!/bin/sh

# Doing a part of Android'''s first stage init. They have to be done in the mount
# hook or mounting things can clober what we'''re doing.

mknod -m 666 "${LXC_ROOTFS_MOUNT}/dev/null" c 1 3
mknod -m 600 "${LXC_ROOTFS_MOUNT}/dev/kmsg" c 1 11
mknod -m 666 "${LXC_ROOTFS_MOUNT}/dev/random" c 1 8
mknod -m 666 "${LXC_ROOTFS_MOUNT}/dev/urandom" c 1 9

# Don'''t expose the raw commandline to unprivileged processes.
chmod 440 "${LXC_ROOTFS_MOUNT}/proc/cmdline"

# Here we'''re doing the opposite of Android 7'''s init, but apparently
# Android 9 doesn'''t have /socket anymore, so save a bind mount.
if [ -w "${LXC_ROOTFS_MOUNT}" ]; then
    ln -s /dev/socket "${LXC_ROOTFS_MOUNT}/socket"
fi

# Timelm halium-13: bind-mount SELinux-patched vndservicemanager (VNDK 33)
if [ -x /userdata/vndservicemanager_v33_patched ] && [ -e "${LXC_ROOTFS_MOUNT}/vendor/bin/vndservicemanager" ]; then
    mount --bind /userdata/vndservicemanager_v33_patched "${LXC_ROOTFS_MOUNT}/vendor/bin/vndservicemanager" &&         echo "$(date) bound vndservicemanager_v33_patched OK" > /userdata/vndsm-hook.log ||         echo "$(date) bind FAILED" > /userdata/vndsm-hook.log
else
    echo "$(date) missing src or target (${LXC_ROOTFS_MOUNT}/vendor/bin/vndservicemanager)" > /userdata/vndsm-hook.log
fi

# Timelm halium-13: remove empty <profile name=""/> that breaks PulseAudio droid parser
if [ -r /userdata/audio_policy_configuration_fixed.xml ] && [ -e "${LXC_ROOTFS_MOUNT}/vendor/etc/audio_policy_configuration.xml" ]; then
    mount --bind /userdata/audio_policy_configuration_fixed.xml "${LXC_ROOTFS_MOUNT}/vendor/etc/audio_policy_configuration.xml" || true
fi
