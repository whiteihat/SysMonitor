"""Atlas monitor with unified CSV output format."""

import argparse
import csv
import glob
import logging
import re
import shutil
import subprocess
import time

import psutil

from monitor_common import (
    FIELDNAMES,
    NetworkSampler,
    RelativeClock,
    absolute_timestamp,
    configure_logging,
    sleep_until_next_cycle,
)


LOGGER = logging.getLogger(__name__)


def discover_power_path():
    candidates = []
    candidates.extend(glob.glob('/sys/class/hwmon/hwmon*/power1_input'))
    candidates.extend(glob.glob('/sys/class/power_supply/*/power_now'))

    for path in candidates:
        try:
            with open(path, 'r', encoding='utf-8') as file_handle:
                _ = float(file_handle.read().strip())
            return path
        except (OSError, ValueError):
            continue

    return None


def get_npu_usage(npu_smi_path):
    if not npu_smi_path:
        return 0.0

    try:
        result = subprocess.run(
            [npu_smi_path, 'info', '-t', '2'], capture_output=True, text=True, timeout=2
        )
        if result.returncode != 0:
            return 0.0
        output = result.stdout
        usage_match = re.search(r'Usage\s*:?\s*(\d+(?:\.\d+)?)%', output, re.IGNORECASE)
        if not usage_match:
            usage_match = re.search(r'(\d+(?:\.\d+)?)%', output)
        if usage_match:
            return float(usage_match.group(1))
    except (subprocess.SubprocessError, OSError, ValueError):
        return 0.0

    return 0.0


class CachedNpuSampler:
    def __init__(self, npu_smi_path, refresh_interval_seconds: float):
        self.npu_smi_path = npu_smi_path
        self.refresh_interval_seconds = max(0.1, refresh_interval_seconds)
        self._last_refresh = 0.0
        self._last_value = 0.0

    def usage_percent(self):
        now = time.perf_counter()
        if now - self._last_refresh < self.refresh_interval_seconds:
            return self._last_value

        self._last_value = get_npu_usage(self.npu_smi_path)
        self._last_refresh = now
        return self._last_value


def get_power_watt(power_path):
    if not power_path:
        return 0.0

    try:
        with open(power_path, 'r', encoding='utf-8') as file_handle:
            raw_value = float(file_handle.read().strip())
        if raw_value <= 0:
            return 0.0
        return raw_value / 1_000_000.0
    except (OSError, ValueError):
        return 0.0


def build_timestamp_formatter(mode):
    if mode == 'absolute':
        return absolute_timestamp

    clock = RelativeClock()
    return clock.format


def warmup_cpu_percent():
    psutil.cpu_percent(interval=None)


def main():
    configure_logging()

    parser = argparse.ArgumentParser()
    parser.add_argument('--interval', type=float, default=1.0, help='Sampling interval (seconds)')
    parser.add_argument('--output', type=str, default='system_metrics_atlas.csv', help='Output CSV file')
    parser.add_argument(
        '--timestamp-mode',
        choices=['relative', 'absolute'],
        default='relative',
        help='Timestamp format mode',
    )
    parser.add_argument(
        '--network-check-interval',
        type=float,
        default=5.0,
        help='Seconds between internet status checks',
    )
    parser.add_argument(
        '--network-timeout',
        type=float,
        default=1.5,
        help='Socket timeout for internet reachability checks',
    )
    parser.add_argument(
        '--npu-check-interval',
        type=float,
        default=5.0,
        help='Seconds between npu-smi refreshes',
    )
    args = parser.parse_args()

    npu_smi_path = shutil.which('npu-smi')
    if not npu_smi_path:
        LOGGER.warning('npu-smi not found. NPU usage will stay 0.')

    power_path = discover_power_path()
    if not power_path:
        LOGGER.warning('no readable power sensor path found. Power usage will stay 0.')

    network_sampler = NetworkSampler(
        status_check_interval=args.network_check_interval,
        connect_timeout=args.network_timeout,
    )
    format_timestamp = build_timestamp_formatter(args.timestamp_mode)
    warmup_cpu_percent()
    npu_sampler = CachedNpuSampler(npu_smi_path, args.npu_check_interval)
    psutil.cpu_percent(interval=None)

    with open(args.output, 'w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=FIELDNAMES)
        writer.writeheader()
        LOGGER.info('Monitoring started. Press Ctrl+C to stop. Saving to %s', args.output)
        try:
            while True:
                cycle_start = time.perf_counter()
                cpu_usage = psutil.cpu_percent(interval=0)
                ram_usage = psutil.virtual_memory().used / (1024**3)
                gpu_usage = npu_sampler.usage_percent()
                internet_status = network_sampler.get_internet_status()
                power_usage = get_power_watt(power_path)
                data_send_kb = network_sampler.get_data_send_kb()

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
                sleep_until_next_cycle(cycle_start, args.interval)
        except KeyboardInterrupt:
            LOGGER.info('Stopped by user')


if __name__ == '__main__':
    main()
