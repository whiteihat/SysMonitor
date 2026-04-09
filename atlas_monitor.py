# atlas_monitor.py
# 用途: 在升腾Atlas 200i DK A2上采集系统资源 (CPU + NPU)
# 依赖: psutil, subprocess调用npu-smi
# 使用: python atlas_monitor.py [--interval 1] [--output metrics.csv]

import argparse
import csv
import glob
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


def get_npu_usage():
    try:
        result = subprocess.run(
            ['npu-smi', 'info', '-t', '2'], capture_output=True, text=True, timeout=2
        )
        output = result.stdout
        usage_match = re.search(r'(?:Usage:\s*)?(\d+(?:\.\d+)?)%', output)
        if usage_match:
            return float(usage_match.group(1))
    except Exception:
        pass

    return 0.0


def get_power_watt():
    power_paths = []
    power_paths.extend(glob.glob('/sys/class/hwmon/hwmon*/power1_input'))
    power_paths.extend(glob.glob('/sys/class/power_supply/*/power_now'))

    for path in power_paths:
        try:
            with open(path, 'r', encoding='utf-8') as file_handle:
                raw_value = float(file_handle.read().strip())
            if raw_value <= 0:
                continue
            return raw_value / 1_000_000.0
        except Exception:
            continue

    return 0.0


def format_timestamp():
    return datetime.now().strftime('%M:%S.%f')[:-5]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--interval', type=float, default=1.0, help='Sampling interval (seconds)')
    parser.add_argument('--output', type=str, default='system_metrics_atlas.csv', help='Output CSV file')
    args = parser.parse_args()

    with open(args.output, 'w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=FIELDNAMES)
        writer.writeheader()
        print(f'Monitoring started. Press Ctrl+C to stop. Saving to {args.output}')
        try:
            while True:
                cpu_usage = psutil.cpu_percent(interval=args.interval)
                ram_usage = psutil.virtual_memory().used / (1024**3)
                gpu_usage = get_npu_usage()
                internet_status = get_internet_status()
                power_usage = get_power_watt()
                data_send_kb = get_data_send_kb()

                writer.writerow(
                    {
                        'cpu_usage (percentage)': round(cpu_usage, 2),
                        'ram_usage (GB)': round(ram_usage, 2),
                        'gpu_usage (percentage)': round(gpu_usage, 2),
                        'internet_status': internet_status,
                        'power usage (watt)': round(power_usage, 2),
                        'data send (KB)': round(data_send_kb, 2),
                        'date/time': format_timestamp(),
                    }
                )
                f.flush()
        except KeyboardInterrupt:
            print('\nStopped by user')


if __name__ == '__main__':
    main()
