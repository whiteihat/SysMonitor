# pc_monitor.py
# 用途: 在普通PC上采集CPU + (可选)NVIDIA GPU 利用率
# 依赖: psutil, pynvml(可选)
# 使用: python pc_monitor.py [--gpu] [--interval 1] [--output metrics.csv]

import argparse
import csv
import socket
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


NVML_AVAILABLE = False
PYNVML = None
NVML_HANDLE = None
LAST_SENT_BYTES = psutil.net_io_counters().bytes_sent


def init_nvml():
    global NVML_AVAILABLE, PYNVML, NVML_HANDLE

    try:
        import pynvml as pynvml_module

        pynvml_module.nvmlInit()
        NVML_HANDLE = pynvml_module.nvmlDeviceGetHandleByIndex(0)
        PYNVML = pynvml_module
        NVML_AVAILABLE = True
        print('NVIDIA GPU monitoring enabled')
    except Exception as exc:
        NVML_AVAILABLE = False
        PYNVML = None
        NVML_HANDLE = None
        print(f'Failed to initialize NVML: {exc}. GPU monitoring disabled.')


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


def get_gpu_usage(enabled):
    if not enabled or not NVML_AVAILABLE or PYNVML is None or NVML_HANDLE is None:
        return 0.0

    util = PYNVML.nvmlDeviceGetUtilizationRates(NVML_HANDLE)
    return float(util.gpu)


def format_timestamp():
    return datetime.now().strftime('%M:%S.%f')[:-5]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--gpu', action='store_true', help='Enable NVIDIA GPU monitoring')
    parser.add_argument('--interval', type=float, default=1.0, help='Sampling interval (seconds)')
    parser.add_argument('--output', type=str, default='system_metrics_pc.csv', help='Output CSV file')
    args = parser.parse_args()

    if args.gpu:
        init_nvml()

    with open(args.output, 'w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=FIELDNAMES)
        writer.writeheader()

        print(f'Monitoring started. Press Ctrl+C to stop. Saving to {args.output}')
        try:
            while True:
                cpu_usage = psutil.cpu_percent(interval=args.interval)
                ram_usage = psutil.virtual_memory().used / (1024**3)
                gpu_usage = get_gpu_usage(args.gpu)
                internet_status = get_internet_status()
                power_usage = 0.0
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
        finally:
            if NVML_AVAILABLE and PYNVML is not None:
                PYNVML.nvmlShutdown()


if __name__ == '__main__':
    main()