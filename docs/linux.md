# Linux setup

`x39ctl` uses the kernel `hidraw` driver through `hidapi`. By default `/dev/hidraw*` is
readable only by root, so add a udev rule.

## udev rule

Create `/etc/udev/rules.d/99-x39ctl.rules`:

```udev
# Redragon / E-YOOSO X-39 PRO
SUBSYSTEM=="hidraw", ATTRS{idVendor}=="36b7", ATTRS{idProduct}=="fd13", MODE="0660", GROUP="plugdev", TAG+="uaccess"
```

Reload and replug the mouse:

```bash
sudo udevadm control --reload-rules
sudo udevadm trigger
```

Make sure your user is in the `plugdev` group (Debian/Ubuntu) or rely on `uaccess` on
systemd-based distributions:

```bash
sudo usermod -aG plugdev "$USER"   # log out and back in afterwards
```

## Dependencies

The `hidapi` Python package needs a HID backend:

- Debian/Ubuntu: `sudo apt install libusb-1.0-0 libudev-dev`
- Fedora: `sudo dnf install libusb1-devel systemd-devel`
- Arch: `sudo pacman -S libusb systemd-libs`

Then install the hardware extra:

```bash
pipx install "x39ctl[hardware]"
```

## GUI

The optional PySide6 app needs the usual desktop runtime libraries. On minimal Debian or
Ubuntu systems install them first:

```bash
sudo apt install libegl1 libxkbcommon0 libdbus-1-3 libxcb-cursor0
pip install "x39ctl[gui]"
x39ctl gui
```

On Wayland, Qt picks the native backend automatically; if the window fails to start, try
`QT_QPA_PLATFORM=xcb x39ctl gui`.

## Troubleshooting

Check that the vendor interface is visible:

```bash
x39ctl devices
```

You should see an interface with `usage_page=0xffa0 usage=1`. If not, the mouse may be in a
different mode or the cable/hub is not passing HID reports.

If you get a permission error, verify the rule and the device node:

```bash
ls -l /dev/hidraw*
udevadm info --query=all --name=/dev/hidrawX | grep -E 'ID_VENDOR_ID|ID_MODEL_ID'
```

Close the official vendor tool before running `x39ctl`; it holds the device open and may
overwrite changes.