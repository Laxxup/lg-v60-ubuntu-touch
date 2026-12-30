#!/bin/sh
mkdir -p /vendor/firmware_mnt
mountpoint -q /vendor/firmware_mnt || mount -t vfat -o ro,shortname=lower,uid=1000,gid=1000,dmask=227,fmask=337 /dev/disk/by-partlabel/modem_a /vendor/firmware_mnt || mount -t vfat -o ro,shortname=lower,uid=1000,gid=1000,dmask=227,fmask=337 /dev/sde4 /vendor/firmware_mnt || true
if [ -r /userdata/audio_policy_configuration_fixed.xml ] && [ -e /android/vendor/etc/audio_policy_configuration.xml ]; then
    mountpoint -q /android/vendor/etc/audio_policy_configuration.xml || mount --bind /userdata/audio_policy_configuration_fixed.xml /android/vendor/etc/audio_policy_configuration.xml || true
fi
