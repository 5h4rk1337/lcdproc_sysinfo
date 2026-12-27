#!/bin/python3

import socket
import psutil
import time
from datetime import datetime

HOST = 'localhost'
PORT = 13666

lcd_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
lcd_socket.connect((HOST, PORT))

def send_command(command):
    "Sends a command to the LCDproc server and prints debug information."
    # print(f"Sending: {command}") # Debug
    lcd_socket.sendall((command + "\n").encode("utf-8"))

def setup_screen():
    "Sets up the LCD screen and horizontal bars for CPU and RAM as well as time and date."
    send_command("hello")
    send_command("client_set name {PythonLCD}")

    # Add screen
    send_command("screen_add sysinfo")
    send_command("screen_set sysinfo name {System Info}")
    send_command("screen_set sysinfo heartbeat off")  # Disable heartbeat
    
    # Add time widget (left side of first line)
    send_command("widget_add sysinfo time_label string")
    send_command("widget_set sysinfo time_label 1 1 {00:00:00}")  # Placeholder for time
    
    # Add date widget (right side of first line)
    send_command("widget_add sysinfo date_label string")
    send_command("widget_set sysinfo date_label 11 1 {01.01.2023}")  # Placeholder for date

    # Add text widget for CPU label (one line above the bar)
    send_command("widget_add sysinfo cpu_label string")
    send_command("widget_set sysinfo cpu_label 1 2 {CPU}")  # CPU label above CPU bar
    
    # Add CPU usage as horizontal bar
    send_command("widget_add sysinfo cpu_usage hbar")
    send_command("widget_set sysinfo cpu_usage 1 3 0")  # Initial position and value for CPU usage
#    send_command("widget_set sysinfo cpu_usage length 20")  # Length of the bar to 20 (display width)
    
    # Add text widget for RAM label (one line above the bar)
    send_command("widget_add sysinfo ram_label string")
    send_command("widget_set sysinfo ram_label 1 4 {RAM}")  # RAM label above RAM bar
    
    # Add RAM usage as horizontal bar
    send_command("widget_add sysinfo ram_usage hbar")
    send_command("widget_set sysinfo ram_usage 1 5 0")  # Initial position and value for RAM usage
#    send_command("widget_set sysinfo ram_usage length 20")  # Length of the bar to 20 (display width)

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


def update_screen():
    "Updates the horizontal bars for CPU and RAM usage as well as the time and date."
    # Get current CPU and RAM usage as integers
    cpu_percent = int(psutil.cpu_percent())  # Rounds to the nearest integer
    ram_percent = int(psutil.virtual_memory().percent)  # Rounds to the nearest integer

    # Get CPU temperature
    cpu_temp = get_cpu_temperature()
    cpu_temp_display = f"{cpu_temp:2.0f}C" if cpu_temp is not None else "n/a"

    # Get RAM usage in GB and total RAM capacity
    # ram_used_gb = psutil.virtual_memory().used / (1024 ** 3)  # Convert bytes to GB
    # ram_total_gb = psutil.virtual_memory().total / (1024 ** 3)  # Convert bytes to GB

    # Format the percentages and RAM usage in GB
    cpu_display = f"{cpu_percent:2}%"  # e.g. ' 9%' or '45%'
    # ram_display = f"{ram_percent:2}% {ram_used_gb:3.1f}GB/{ram_total_gb:3.1f}GB" #Display can't show all characters.
    ram_display = f"{ram_percent:2}% "

    # Update CPU bar
    send_command(f"widget_set sysinfo cpu_label 1 2 {{CPU: {cpu_display} {cpu_temp_display}}}")
    send_command(f"widget_set sysinfo cpu_usage 1 3 {int(cpu_percent * 1.59)}") # Multiplier to use full display width
#    send_command(f"widget_set sysinfo cpu_usage 1 3 159") # Test full length of the bar.

    # Update RAM bar
    send_command(f"widget_set sysinfo ram_label 1 4 {{RAM: {ram_display}}}")
    send_command(f"widget_set sysinfo ram_usage 1 5 {int(ram_percent * 1.59)}") # Multiplier to use full display width
    
    # Get current time and date
    current_time = datetime.now().strftime("%H:%M:%S")
    current_date = datetime.now().strftime("%d.%m.%Y")
    
    # Update time widget
    send_command(f"widget_set sysinfo time_label 1 1 {{{current_time}}}")
    
    # Update date widget (right side of the line)
    send_command(f"widget_set sysinfo date_label 11 1 {{{current_date}}}")

try:
    setup_screen()
    while True:
        update_screen()
        time.sleep(1)  # Update every second
except KeyboardInterrupt:
    pass
finally:
    # Remove screen and close connection
    send_command("screen_del sysinfo")
    lcd_socket.close()
