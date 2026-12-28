#!/usr/bin/env python3

import socket
import psutil
import select
import glob
import os
import time
from datetime import datetime

try:
    import GPUtil
except Exception:
    GPUtil = None

AMD_PCI_VENDOR = "0x1002"


class GpuReading:
    __slots__ = ("percent", "vram_used_mb", "vram_total_mb", "temperature_c", "backend", "name")

    def __init__(self, percent, vram_used_mb, vram_total_mb, backend, name, temperature_c=None):
        self.percent = max(0, min(100, int(percent)))
        self.vram_used_mb = max(0.0, float(vram_used_mb))
        self.vram_total_mb = max(0.0, float(vram_total_mb))
        self.temperature_c = temperature_c
        self.backend = backend
        self.name = name


def read_int(path):
    try:
        with open(path, "r") as file:
            return int(file.read().strip())
    except Exception:
        return None


def read_text(path):
    try:
        with open(path, "r") as file:
            return file.read().strip()
    except Exception:
        return None


def find_amd_cards():
    cards = []
    for vendor_file in glob.glob("/sys/class/drm/card*/device/vendor"):
        if read_text(vendor_file) == AMD_PCI_VENDOR:
            device_path = os.path.dirname(vendor_file)
            cards.append({
                "card": os.path.basename(os.path.dirname(device_path)),
                "device_path": device_path,
            })
    return cards


def read_amd_gpu():
    cards = find_amd_cards()
    if not cards:
        return None

    device_path = cards[0]["device_path"]
    busy = read_int(os.path.join(device_path, "gpu_busy_percent"))
    vram_total_bytes = read_int(os.path.join(device_path, "mem_info_vram_total"))
    vram_used_bytes = read_int(os.path.join(device_path, "mem_info_vram_used"))

    if busy is None or vram_total_bytes is None or vram_total_bytes == 0:
        return None

    temperature_c = None
    temperature_paths = glob.glob(os.path.join(device_path, "hwmon", "hwmon*", "temp*_input"))
    for temperature_path in sorted(temperature_paths):
        temperature_milli_c = read_int(temperature_path)
        if temperature_milli_c is not None:
            temperature_c = temperature_milli_c / 1000.0
            break

    return GpuReading(
        percent=busy,
        vram_used_mb=(vram_used_bytes or 0) / (1024 * 1024),
        vram_total_mb=vram_total_bytes / (1024 * 1024),
        backend="amdgpu",
        name=read_text(os.path.join(device_path, "product_name")) or "AMD GPU",
        temperature_c=temperature_c,
    )


def read_nvidia_gpu_via_gputil():
    if GPUtil is None:
        return None
    try:
        gpus = GPUtil.getGPUs()
        if not gpus:
            return None

        gpu = gpus[0]
        try:
            temperature_c = float(gpu.temperature)
        except (AttributeError, TypeError, ValueError):
            temperature_c = None

        return GpuReading(
            percent=int(gpu.load * 100),
            vram_used_mb=float(gpu.memoryUsed),
            vram_total_mb=float(gpu.memoryTotal),
            backend="gputil",
            name=getattr(gpu, "name", "NVIDIA GPU"),
            temperature_c=temperature_c,
        )
    except Exception:
        return None


def get_gpu_reading():
    reading = read_amd_gpu()
    if reading is not None:
        return reading
    return read_nvidia_gpu_via_gputil()

HOST = 'localhost'
PORT = 13666

lcd_socket = None
active_view = "cpu"
receive_buffer = ""

def send_command(command):
    "Sends a command to the LCDproc server and prints debug information."
    lcd_socket.sendall((command + "\n").encode("utf-8"))

def setup_screen():
    "Sets up the LCD screen and horizontal bars for CPU and RAM as well as time and date."
    send_command("hello")
    send_command("client_set name {PythonLCD}")

    # Add screen
    send_command("screen_add sysinfo")
    send_command("screen_set sysinfo name {System Info}")
    send_command("screen_set sysinfo heartbeat off")  # Disable heartbeat

    # LCDproc reserves keys on a screen with key_add.
    # MENU3 sends Up and MENU4 sends Down after the G15 key mapping.
    send_command("key_add sysinfo Up Down")

    # Add time widget (left side of first line)
    send_command("widget_add sysinfo time_label string")
    send_command("widget_set sysinfo time_label 1 1 {00:00:00}")  # Placeholder for time
    
    # Add date widget (right side of first line)
    send_command("widget_add sysinfo date_label string")
    send_command("widget_set sysinfo date_label 11 1 {01.01.2023}")  # Placeholder for date

    # Add text widgets for the primary metric and its bar.
    send_command("widget_add sysinfo primary_label string")
    send_command("widget_set sysinfo primary_label 1 2 {CPU}")  # Placeholder
    
    send_command("widget_add sysinfo primary_usage hbar")
    send_command("widget_set sysinfo primary_usage 1 3 0")
    
    # Add text widgets for the secondary metric and its bar.
    send_command("widget_add sysinfo secondary_label string")
    send_command("widget_set sysinfo secondary_label 1 4 {RAM}")
    
    send_command("widget_add sysinfo secondary_usage hbar")
    send_command("widget_set sysinfo secondary_usage 1 5 0")

def get_cpu_temperature():
    "Returns the CPU temperature in degrees Celsius if available."
    # Prefers the k10temp sensor on AMD systems.
    temps = psutil.sensors_temperatures()
    if not temps:
        return None

    # Prefer K10TEMP on AMD systems
    if "k10temp" in temps:
        for entry in temps["k10temp"]:
            if entry.current is not None:
                return entry.current

    # Otherwise prioritize other CPU-relevant sensors
    for sensor_name, sensor_entries in temps.items():
        for entry in sensor_entries:
            if entry.current is None:
                continue
            label = (entry.label or "").lower()
            if sensor_name.lower().startswith("coretemp") or "package" in label or "tctl" in label or "tdie" in label:
                return entry.current

    # Fallback: first available value
    for sensor_entries in temps.values():
        for entry in sensor_entries:
            if entry.current is not None:
                return entry.current

    return None


def update_cpu_view():
    "Updates the CPU and RAM values."
    cpu_percent = int(psutil.cpu_percent())
    ram_percent = int(psutil.virtual_memory().percent)
    cpu_temp = get_cpu_temperature()
    cpu_temp_display = f"{cpu_temp:2.0f}C" if cpu_temp is not None else "n/a"

    send_command(f"widget_set sysinfo primary_label 1 2 {{CPU: {cpu_percent:2}% {cpu_temp_display}}}")
    send_command(f"widget_set sysinfo primary_usage 1 3 {int(cpu_percent * 1.59)}")
    send_command(f"widget_set sysinfo secondary_label 1 4 {{RAM: {ram_percent:2}%}}")
    send_command(f"widget_set sysinfo secondary_usage 1 5 {int(ram_percent * 1.59)}")


def update_gpu_view():
    "Updates the GPU and VRAM values."
    reading = get_gpu_reading()
    if reading is not None and reading.vram_total_mb > 0:
        gpu_percent = reading.percent
        vram_percent = int((reading.vram_used_mb / reading.vram_total_mb) * 100)
        gpu_temp = reading.temperature_c
        gpu_temp_display = f"{gpu_temp:2.0f}C" if gpu_temp is not None else "n/a"
        send_command(f"widget_set sysinfo primary_label 1 2 {{GPU: {gpu_percent:2}% {gpu_temp_display}}}")
        send_command(f"widget_set sysinfo primary_usage 1 3 {int(gpu_percent * 1.59)}")
        send_command(f"widget_set sysinfo secondary_label 1 4 {{VRAM: {vram_percent}%}}")
        send_command(f"widget_set sysinfo secondary_usage 1 5 {int(vram_percent * 1.59)}")
    else:
        send_command("widget_set sysinfo primary_label 1 2 {GPU:  -- n/a}")
        send_command("widget_set sysinfo primary_usage 1 3 0")
        send_command("widget_set sysinfo secondary_label 1 4 {VRAM: --}")
        send_command("widget_set sysinfo secondary_usage 1 5 0")


def update_status_values():
    "Updates the active CPU or GPU view and the common time/date widgets."
    if active_view == "gpu":
        update_gpu_view()
    else:
        update_cpu_view()
    
    # Get current time and date
    current_time = datetime.now().strftime("%H:%M:%S")
    current_date = datetime.now().strftime("%d.%m.%Y")
    
    # Update time widget
    send_command(f"widget_set sysinfo time_label 1 1 {{{current_time}}}")
    
    # Update date widget (right side of the line)
    send_command(f"widget_set sysinfo date_label 11 1 {{{current_date}}}")


def process_key_events():
    "Processes LCDproc key events and switches the active view."
    global active_view, receive_buffer

    readable, _, _ = select.select([lcd_socket], [], [], 0)
    if not readable:
        return

    try:
        chunk = lcd_socket.recv(4096)
    except socket.timeout:
        return
    if not chunk:
        return

    receive_buffer += chunk.decode("utf-8", errors="replace")
    while "\n" in receive_buffer:
        line, receive_buffer = receive_buffer.split("\n", 1)
        fields = line.strip().split()
        if len(fields) >= 2 and fields[0].lower() == "key":
            key_name = fields[1]
            if key_name.lower() in ("up", "down"):
                active_view = "gpu" if active_view == "cpu" else "cpu"
                update_status_values()

def main():
    global lcd_socket
    lcd_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    lcd_socket.connect((HOST, PORT))
    lcd_socket.settimeout(0.1)

    try:
        setup_screen()
        while True:
            process_key_events()
            update_status_values()
            time.sleep(1)
    except KeyboardInterrupt:
        pass
    finally:
        try:
            send_command("key_del sysinfo Up Down")
            send_command("screen_del sysinfo")
        except Exception:
            pass
        lcd_socket.close()


if __name__ == "__main__":
    main()
