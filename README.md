![G15](https://github.com/user-attachments/assets/7d7be5be-21a5-40f8-85cc-95b9b4d87a59)

# LCDproc sysinfo

Displays time and date plus either CPU/RAM or GPU/VRAM usage on a Logitech G15 LCD.

## Controls

Press LCD button `MENU3` or `MENU4` to switch between the CPU/RAM and GPU/VRAM views.

The applet reserves `Up` and `Down` through the LCDproc `key_add` command. The G15 mapping uses `MENU3=Up` and `MENU4=Down`.

## Dependencies

- Python 3
- `psutil`
- An LCDproc server on `localhost:13666`
- For NVIDIA fallback: optional `GPUtil`

AMD GPUs are read directly from `/sys/class/drm`; NVIDIA GPUs use `GPUtil` when available.

## Installation

Clone the repository and install the Python dependencies:

```bash
git clone https://github.com/5h4rk1337/lcdproc_sysinfo.git
cd lcdproc_sysinfo
python3 -m pip install --user psutil
```

Alternatively, install the dependencies listed in `requirements.txt`:

```bash
python3 -m pip install --user -r requirements.txt
```

`GPUtil` is optional and commented out in `requirements.txt`. Install it separately only if you need the NVIDIA GPU fallback:

```bash
python3 -m pip install --user GPUtil
```

Install LCDproc using the package manager of your Linux distribution. The G15 LCDd section must use the following key mappings:

```ini
[g15]
KeyMap_C=Up
KeyMap_D=Down
```

Make sure `LCDd.conf` enables the `g15` driver:

```ini
Driver=g15
```
If the g15 driver is missing, take a look at this issue: https://github.com/lcdproc/lcdproc/issues/208

Start LCDd and then run the applet:

```bash
LCDd -c /usr/local/etc/LCDd.conf -f
./lcdproc_sysinfo.py
```

Keep LCDd running while the applet is active.
