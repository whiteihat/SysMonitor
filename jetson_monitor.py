"""Jetson monitor with unified CSV output format."""

import argparse
import csv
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


def spawn_tegrastats(interval_seconds):
    tegrastats_path = shutil.which('tegrastats')
    if not tegrastats_path:
        return None

    interval_ms = max(1, int(interval_seconds * 1000))
    return subprocess.Popen(
        [tegrastats_path, '--interval', str(interval_ms)],
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
        bufsize=1,
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--interval', type=float, default=1.0, help='Sampling interval (seconds)')
    parser.add_argument('--output', type=str, default='system_metrics_jetson.csv', help='Output CSV file')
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
    args = parser.parse_args()

    configure_logging()

    network_sampler = NetworkSampler(
        status_check_interval=args.network_check_interval,
        connect_timeout=args.network_timeout,
    )
    relative_clock = RelativeClock()
    proc = spawn_tegrastats(args.interval)
    fallback_cpu_mode = False

    if args.timestamp_mode == 'absolute':
        format_timestamp = absolute_timestamp
    else:
        format_timestamp = relative_clock.format

    psutil.cpu_percent(interval=None)

    with open(args.output, 'w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=FIELDNAMES)
        writer.writeheader()
        LOGGER.info('Monitoring started. Press Ctrl+C to stop. Saving to %s', args.output)
        if proc is None:
            LOGGER.warning('tegrastats not found. GPU/power metrics will stay 0.')
        try:
            while True:
                cycle_start = time.perf_counter()
                stats = {
                    'cpu_usage (percentage)': 0.0,
                    'gpu_usage (percentage)': 0.0,
                    'power usage (watt)': 0.0,
                }

                if proc is not None and proc.stdout is not None:
                    line = proc.stdout.readline()
                    if line:
                        stats = parse_tegrastats_line(line)
                    elif proc.poll() is not None:
                        proc = None
                        fallback_cpu_mode = True
                        LOGGER.warning('tegrastats exited. GPU/power metrics will stay 0.')

                if proc is None:
                    fallback_cpu_mode = True

                if fallback_cpu_mode:
                    cpu_usage = psutil.cpu_percent(interval=args.interval)
                else:
                    cpu_usage = stats['cpu_usage (percentage)']
                    if cpu_usage == 0.0:
                        cpu_usage = psutil.cpu_percent(interval=0)

                ram_usage = psutil.virtual_memory().used / (1024**3)
                row = {
                    'cpu_usage (percentage)': round(cpu_usage, 2),
                    'ram_usage (GB)': round(ram_usage, 2),
                    'gpu_usage (percentage)': round(stats['gpu_usage (percentage)'], 2),
                    'internet_status': network_sampler.get_internet_status(),
                    'power usage (watt)': round(stats['power usage (watt)'], 2),
                    'data send (KB)': round(network_sampler.get_data_send_kb(), 2),
                    'date/time': format_timestamp(),
                }
                writer.writerow(row)
                f.flush()
                if not fallback_cpu_mode:
                    sleep_until_next_cycle(cycle_start, args.interval)
        except KeyboardInterrupt:
            LOGGER.info('Stopped by user')
        finally:
            if proc is not None:
                proc.terminate()


if __name__ == '__main__':
    main()
