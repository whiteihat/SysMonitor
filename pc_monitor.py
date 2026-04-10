"""PC monitor with unified CSV output format."""

import argparse
import csv
import logging
import time
from typing import Any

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


class NvidiaGpuSampler:
    def __init__(self):
        self.available = False
        self._pynvml: Any = None
        self._handle: Any = None

    def initialize(self):
        try:
            import pynvml
        except ImportError:
            LOGGER.warning('pynvml is not installed. GPU monitoring disabled.')
            return

        try:
            pynvml.nvmlInit()
            self._handle = pynvml.nvmlDeviceGetHandleByIndex(0)
            self._pynvml = pynvml
            self.available = True
            LOGGER.info('NVIDIA GPU monitoring enabled')
        except Exception as exc:
            LOGGER.warning('Failed to initialize NVML: %s. GPU monitoring disabled.', exc)

    def usage_percent(self) -> float:
        if not self.available or self._pynvml is None or self._handle is None:
            return 0.0

        try:
            util = self._pynvml.nvmlDeviceGetUtilizationRates(self._handle)
            return float(util.gpu)
        except Exception:
            return 0.0

    def close(self):
        if self.available and self._pynvml is not None:
            try:
                self._pynvml.nvmlShutdown()
            except Exception:
                pass


def main():
    configure_logging()

    parser = argparse.ArgumentParser()
    parser.add_argument('--gpu', action='store_true', help='Enable NVIDIA GPU monitoring')
    parser.add_argument('--interval', type=float, default=1.0, help='Sampling interval (seconds)')
    parser.add_argument('--output', type=str, default='system_metrics_pc.csv', help='Output CSV file')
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

    network_sampler = NetworkSampler(
        status_check_interval=args.network_check_interval,
        connect_timeout=args.network_timeout,
    )
    relative_clock = RelativeClock()
    gpu_sampler = NvidiaGpuSampler()

    if args.gpu:
        gpu_sampler.initialize()

    def format_timestamp():
        if args.timestamp_mode == 'absolute':
            return absolute_timestamp()
        return relative_clock.format()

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
                gpu_usage = gpu_sampler.usage_percent() if args.gpu else 0.0
                internet_status = network_sampler.get_internet_status()
                power_usage = 0.0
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
        finally:
            gpu_sampler.close()


if __name__ == '__main__':
    main()