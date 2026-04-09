# jetson_monitor.py
# 用途: 在Jetson Orin上采集系统资源 (CPU/GPU/RAM/Power)
# 依赖: psutil, tegrastats
# 使用: python jetson_monitor.py [--interval 1] [--output metrics.csv]

import argparse
import csv
import re
import socket
import subprocess
from datetime import datetime

import psutil


FIELDNAMES = [
    'cpu_usage (percentage)',
    'ram_usage (GB)',
    'gpu_usage (percentage)',
    'internet_status',
    'power usage (watt)',
    'data send (KB)',
    'date/time',
]


LAST_SENT_BYTES = psutil.net_io_counters().bytes_sent


def get_internet_status():
    try:
        socket.create_connection(('8.8.8.8', 53), timeout=1)
        return 'Online'
    except OSError:
        return 'Offline'


def get_data_send_kb():
    global LAST_SENT_BYTES

    current_sent = psutil.net_io_counters().bytes_sent
    delta_bytes = max(0, current_sent - LAST_SENT_BYTES)
    LAST_SENT_BYTES = current_sent
    return delta_bytes / 1024.0


def parse_tegrastats_line(line):
    data = {'cpu_usage (percentage)': 0.0, 'gpu_usage (percentage)': 0.0, 'power usage (watt)': 0.0}

    cpu_match = re.search(r'CPU \[([^\]]+)\]', line)
    if cpu_match:
        for part in cpu_match.group(1).split(','):
            part = part.strip()
            cpu_value = re.search(r'(\d+(?:\.\d+)?)%', part)
            if cpu_value:
                data['cpu_usage (percentage)'] = float(cpu_value.group(1))
                break

    gpu_match = re.search(r'GPU\s+(\d+(?:\.\d+)?)%', line)
    if gpu_match:
        data['gpu_usage (percentage)'] = float(gpu_match.group(1))

    power_match = re.search(r'(?:POM_5V_IN|VDD_IN)\s+(\d+)/(\d+)', line)
    if power_match:
        data['power usage (watt)'] = float(power_match.group(1)) / 1000.0

    return data


def format_timestamp():
    return datetime.now().strftime('%M:%S.%f')[:-5]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--interval', type=float, default=1.0, help='Sampling interval (seconds)')
    parser.add_argument('--output', type=str, default='system_metrics_jetson.csv', help='Output CSV file')
    args = parser.parse_args()

    interval_ms = max(1, int(args.interval * 1000))
    proc = subprocess.Popen(
        ['tegrastats', '--interval', str(interval_ms)],
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
    )

    with open(args.output, 'w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=FIELDNAMES)
        writer.writeheader()
        print(f'Monitoring started. Press Ctrl+C to stop. Saving to {args.output}')
        try:
            for line in proc.stdout:
                stats = parse_tegrastats_line(line)
                ram_usage = psutil.virtual_memory().used / (1024**3)
                row = {
                    'cpu_usage (percentage)': round(stats['cpu_usage (percentage)'], 2),
                    'ram_usage (GB)': round(ram_usage, 2),
                    'gpu_usage (percentage)': round(stats['gpu_usage (percentage)'], 2),
                    'internet_status': get_internet_status(),
                    'power usage (watt)': round(stats['power usage (watt)'], 2),
                    'data send (KB)': round(get_data_send_kb(), 2),
                    'date/time': format_timestamp(),
                }
                writer.writerow(row)
                f.flush()
        except KeyboardInterrupt:
            print('\nStopped by user')
        finally:
            proc.terminate()


if __name__ == '__main__':
    main()
