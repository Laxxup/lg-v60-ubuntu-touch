# LG V60 ThinQ 5G (`timelm`) - Ubuntu Touch 24.04

Experimental unofficial port. No warranty.

| | |
| --- | --- |
| Device | LG V60 ThinQ 5G (`LM-V600VM`) |
| OS | Ubuntu Touch 24.04 (Halium 13) |
| Base firmware | Android 13 (`LM-V600EA` `EA 40g`) |
| Kernel | Linux `4.19.325` ([source](https://github.com/LineageOS/android_kernel_lge_sm8250/tree/lineage-24.0)) |
| Downloads | [Releases](https://github.com/Laxxup/lg-v60-ubuntu-touch/releases/tag/v2026.12.29) |

## Status

- **Working:** display, notch layout, speaker, mic, 3.5 mm jack, BT A2DP, Wi-Fi, camera, vibration, fingerprint (screen on/off), deep suspend, LTE, SMS, 3G calls, Waydroid (GPU, net, audio, Play Store).
- **Not working:** VoLTE (calls fall back to 3G).
- **Untested:** Hi-Fi Quad DAC, other variants, dedicated UBports `recovery.img`.

## Screenshots

| Lockscreen | Panel | Settings | Camera |
| --- | --- | --- | --- |
| ![Lockscreen](docs/screenshots/00_lockscreen_udfps.jpg) | ![Panel](docs/screenshots/01_panel_expanded.jpg) | ![Settings](docs/screenshots/03_settings.jpg) | ![Camera](docs/screenshots/06_camera.jpg) |

<details>
<summary>More screenshots</summary>

| About | App drawer | Multitasking | Network |
| --- | --- | --- | --- |
| ![About](docs/screenshots/02_about.jpg) | ![App drawer](docs/screenshots/04_app_drawer.jpg) | ![Multitasking](docs/screenshots/05_multitasking_kernel.jpg) | ![Network](docs/screenshots/07_network.png) |

</details>

## Install

Requires an unlocked bootloader and Android 13 `vendor_a` (crossflash to `LM-V600EA` `EA 40g` if you're on another firmware or Android 14+).

Boot into **bootloader fastboot** (not `fastbootd`). Flashing `ubuntu.img` wipes `userdata`. Back up `boot_a`/`dtbo_a` (or `_b`) and your NV/EFS/persist partitions first, and never flash `boot.img` to `recovery` (`sda20`/`sda21`).

**Fastboot script (recommended):** download `ubuntu-touch-24.04-timelm-v2026.12.29-fastboot.zip`.

```sh
unzip ubuntu-touch-24.04-timelm-v2026.12.29-fastboot.zip
chmod +x install.sh && ./install.sh
```

**UBports Installer:**

```sh
ubports-installer -f timelm-ubports-installer.yml
```

**Manual fastboot:** download `ut-24.04-timelm-v2026.12.29-installer.zip` and `SHA256SUMS`. Use `a` or `b` for `<slot>`.

```sh
sha256sum -c --ignore-missing SHA256SUMS
unzip ut-24.04-timelm-v2026.12.29-installer.zip boot.img dtbo.img ubuntu.img
fastboot getvar current-slot
fastboot flash boot_<slot> boot.img
fastboot flash dtbo_<slot> dtbo.img
fastboot flash userdata ubuntu.img
fastboot reboot
```

To roll back, flash your backed-up `boot_<slot>` and `dtbo_<slot>` and reboot.

<details>
<summary>Notes for porters and kernel build</summary>

- `sw43103` `fp_lhbm`: writing `2` (`READY`) pushes the panel to `0x6A9` and stops `0` from restoring backlight. `timelm-udfps-bridge.py` switches `1`/`0` directly with a black dim layer while `fp_lhbm=1`.
- Screen-off UDFPS (`sw42902`): writing `1 0 380 2056 320 320` to `/sys/devices/virtual/input/lge_touch/longpress` emits `TOUCH_GESTURE_WAKEUP=LONG_DOWN`/`LONG_UP` over netlink.
- `vndservicemanager_v33_patched`: Apache-2.0 LineageOS 20.0 / AOSP binary with 4 instructions patched to bypass SELinux status checks when running without SELinux. Reproduce from your own `vendor.img` with [`port/patch_vndservicemanager.py`](port/patch_vndservicemanager.py) (binary is not in git).
- `port/overlay/system/userdata/` holds bind-mount sources because `/android/vendor` is read-only.
- Waydroid: `/etc/apparmor.d/usr.bin.lxc-start` is disabled because LXC 5.0.3 here initializes LSM as `nop` and blocks Waydroid's `/init` mount with `EACCES`. It still uses namespaces, UID isolation, and separate `/dev/binderfs/anbox-*` nodes.
- VoLTE: vendor IMS daemons run and `qcrild` exposes `IImsRadio@1.0..@1.7`, but `ofono-binder-plugin-ext-qti` gets `GENERIC_FAILURE` (`error=2`) on `getImsRegistrationState` and `rmnet_data2` stays down.

```sh
git clone https://github.com/LineageOS/android_kernel_lge_sm8250 -b lineage-24.0
cd android_kernel_lge_sm8250
git checkout e97fe6cc15ce6ab908f19bc13f853db34037af29
git apply /path/to/lg-v60-ubuntu-touch/port/kernel_timelm_4.19.325.patch
cp /path/to/lg-v60-ubuntu-touch/port/timelm-halium.config arch/arm64/configs/

export PATH="/path/to/clang-r450784e/bin:$PATH"
make O=out ARCH=arm64 CC=clang CLANG_TRIPLE=aarch64-linux-gnu- \
  CROSS_COMPILE=aarch64-linux-gnu- CROSS_COMPILE_ARM32=arm-linux-gnueabi- \
  LLVM=1 LLVM_IAS=1 \
  vendor/kona-perf_defconfig vendor/timelm.config timelm-halium.config
make -j$(nproc) O=out ARCH=arm64 CC=clang CLANG_TRIPLE=aarch64-linux-gnu- \
  CROSS_COMPILE=aarch64-linux-gnu- CROSS_COMPILE_ARM32=arm-linux-gnueabi- \
  LLVM=1 LLVM_IAS=1 Image dtbs modules
```

</details>

<details>
<summary>Licenses</summary>

Upstream licenses apply (see [`LICENSE`](LICENSE) for GPL-2.0). No proprietary LG/Qualcomm blobs or `ABL_ENG` images are included.

- `port/kernel_timelm_4.19.325.patch`, `port/timelm-halium.config`: GPL-2.0-only (LineageOS `android_kernel_lge_sm8250`, `brazeau.r/kernel_lge_sm8250`)
- `port/patch_vndservicemanager.py`, `userdata/audio_policy_configuration_fixed.xml`: Apache-2.0 (LineageOS 20.0 / AOSP `SDK 33`)
- `usr/share/lomiri/**`, `usr/lib/waydroid/**`, `etc/pulse/touch.pa`, `lib/udev/rules.d/*`, `device-hacks`, `mount.sh`: GPL-3.0-or-later (UBports, Waydroid, `brazeau.r/lge_timelm`)

</details>

## Credits

UBports, Halium, LineageOS ([`android_kernel_lge_sm8250`](https://github.com/LineageOS/android_kernel_lge_sm8250)), [`brazeau.r/lge_timelm`](https://gitlab.com/brazeau.r/lge_timelm), [`brazeau.r/kernel_lge_sm8250`](https://gitlab.com/brazeau.r/kernel_lge_sm8250), Waydroid.
