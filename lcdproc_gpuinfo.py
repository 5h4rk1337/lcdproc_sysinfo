#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import os
import glob
import socket
import time
from datetime import datetime

# Optional: NVIDIA-Fallback, wenn vorhanden
try:
    import GPUtil  # wird nur verwendet, wenn keine AMD-GPU gefunden wird
except Exception:
    GPUtil = None

HOST = 'localhost'
PORT = 13666

# ---------- LCDproc-Helfer ----------

def send_command(sock, command: str) -> None:
    sock.sendall((command + "\n").encode("utf-8"))

def setup_screen(sock) -> None:
    send_command(sock, "hello")
    send_command(sock, "client_set name {PythonLCD}")

    send_command(sock, "screen_add sysinfo")
    send_command(sock, "screen_set sysinfo name {System Info}")
    send_command(sock, "screen_set sysinfo heartbeat off")

    send_command(sock, "widget_add sysinfo time_label string")
    send_command(sock, "widget_set sysinfo time_label 1 1 {00:00:00}")

    send_command(sock, "widget_add sysinfo date_label string")
    send_command(sock, "widget_set sysinfo date_label 11 1 {01.01.2023}")

    send_command(sock, "widget_add sysinfo gpu_label string")
    send_command(sock, "widget_set sysinfo gpu_label 1 2 {GPU}")

    send_command(sock, "widget_add sysinfo gpu_usage hbar")
    send_command(sock, "widget_set sysinfo gpu_usage 1 3 0")

    send_command(sock, "widget_add sysinfo vram_label string")
    send_command(sock, "widget_set sysinfo vram_label 1 4 {VRAM}")

    send_command(sock, "widget_add sysinfo vram_usage hbar")
    send_command(sock, "widget_set sysinfo vram_usage 1 5 0")

# ---------- GPU-Ermittlung ----------

AMD_PCI_VENDOR = "0x1002"
NVIDIA_PCI_VENDOR = "0x10de"

class GpuReading:
    __slots__ = ("percent", "vram_used_mb", "vram_total_mb", "backend", "name")
    def __init__(self, percent: int, vram_used_mb: float, vram_total_mb: float, backend: str, name: str):
        self.percent = max(0, min(100, int(percent)))
        self.vram_used_mb = max(0.0, float(vram_used_mb))
        self.vram_total_mb = max(0.0, float(vram_total_mb))
        self.backend = backend  # "amdgpu" oder "gputil"
        self.name = name

def _read_int(path: str) -> int | None:
    try:
        with open(path, "r") as f:
            return int(f.read().strip())
    except Exception:
        return None

def _read_str(path: str) -> str | None:
    try:
        with open(path, "r") as f:
            return f.read().strip()
    except Exception:
        return None

def find_amd_cards() -> list[dict]:
    cards = []
    for vendor_file in glob.glob("/sys/class/drm/card*/device/vendor"):
        vendor = _read_str(vendor_file)
        if vendor == AMD_PCI_VENDOR:
            card_path = os.path.dirname(vendor_file)  # .../cardX/device
            card = {
                "card": os.path.basename(os.path.dirname(card_path)),  # cardX
                "device_path": card_path
            }
            cards.append(card)
    return cards

def read_amd_gpu() -> GpuReading | None:
    """Liest die erste AMD-GPU aus dem Sysfs und liefert Auslastung + VRAM."""
    cards = find_amd_cards()
    if not cards:
        return None

    dev = cards[0]["device_path"]
    # Pfade (Bytes bzw. Prozent)
    busy = _read_int(os.path.join(dev, "gpu_busy_percent"))
    vram_total_b = _read_int(os.path.join(dev, "mem_info_vram_total"))
    vram_used_b  = _read_int(os.path.join(dev, "mem_info_vram_used"))

    # Manche Systeme exposen 'mem_info_vram_used' nicht; dann heuristisch 0
    if busy is None or vram_total_b is None or vram_total_b == 0:
        return None

    if vram_used_b is None:
        vram_used_b = 0

    vram_total_mb = vram_total_b / (1024 * 1024)
    vram_used_mb  = vram_used_b  / (1024 * 1024)

    # Optional: Name ermitteln (PCI Produkt-ID + Subsystem), falls verfügbar
    name = _read_str(os.path.join(dev, "product_name")) or "AMD GPU"

    return GpuReading(
        percent=busy,
        vram_used_mb=vram_used_mb,
        vram_total_mb=vram_total_mb,
        backend="amdgpu",
        name=name
    )

def read_nvidia_gpu_via_gputil() -> GpuReading | None:
    if GPUtil is None:
        return None
    try:
        gpus = GPUtil.getGPUs()
        if not gpus:
            return None
        gpu = gpus[0]
        percent = int(gpu.load * 100)
        vram_used_mb = float(gpu.memoryUsed)
        vram_total_mb = float(gpu.memoryTotal)
        name = getattr(gpu, "name", "NVIDIA GPU")
        return GpuReading(percent, vram_used_mb, vram_total_mb, backend="gputil", name=name)
    except Exception:
        return None

def get_gpu_reading() -> GpuReading | None:
    # Bevorzugt AMD über Sysfs
    reading = read_amd_gpu()
    if reading:
        return reading
    # Fallback: NVIDIA über GPUtil (falls installiert)
    return read_nvidia_gpu_via_gputil()

# ---------- Hauptlogik ----------

def main():
    lcd_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    lcd_socket.connect((HOST, PORT))

    try:
        setup_screen(lcd_socket)

        while True:
            reading = get_gpu_reading()
            if reading is not None and reading.vram_total_mb > 0:
                gpu_percent = reading.percent
                vram_percent = int((reading.vram_used_mb / reading.vram_total_mb) * 100)

                gpu_display = f"{gpu_percent:2d}%"
                vram_display = f"{vram_percent:2d}%"

                # 0..159 Mapping für LCDproc hbar (20 Spalten x ~8 Pixel = 160)
                send_command(lcd_socket, f"widget_set sysinfo gpu_label 1 2 {{GPU:  {gpu_display}}}")
                send_command(lcd_socket, f"widget_set sysinfo gpu_usage 1 3 {int(gpu_percent * 1.59)}")

                send_command(lcd_socket, f"widget_set sysinfo vram_label 1 4 {{VRAM: {vram_display}}}")
                send_command(lcd_socket, f"widget_set sysinfo vram_usage 1 5 {int(vram_percent * 1.59)}")
            else:
                # Keine GPU-Daten verfügbar
                send_command(lcd_socket, "widget_set sysinfo gpu_label 1 2 {GPU:  --}")
                send_command(lcd_socket, "widget_set sysinfo gpu_usage 1 3 0")
                send_command(lcd_socket, "widget_set sysinfo vram_label 1 4 {VRAM: --}")
                send_command(lcd_socket, "widget_set sysinfo vram_usage 1 5 0")

            current_time = datetime.now().strftime("%H:%M:%S")
            current_date = datetime.now().strftime("%d.%m.%Y")
            send_command(lcd_socket, f"widget_set sysinfo time_label 1 1 {{{current_time}}}")
            send_command(lcd_socket, f"widget_set sysinfo date_label 11 1 {{{current_date}}}")

            time.sleep(1)

    except KeyboardInterrupt:
        pass
    finally:
        try:
            send_command(lcd_socket, "screen_del sysinfo")
        except Exception:
            pass
        lcd_socket.close()

if __name__ == "__main__":
    main()

