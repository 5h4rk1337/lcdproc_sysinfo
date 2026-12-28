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
