"""Shared helpers for cross-platform system monitoring scripts."""

from __future__ import annotations

import socket
import time
from dataclasses import dataclass
from dataclasses import field
from datetime import datetime
import logging
from typing import Optional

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


@dataclass
class RelativeClock:
    """Generate timestamps compatible with the reference dataset style."""

    start_time: float = field(default_factory=time.time)

    def format(self) -> str:
        elapsed = max(0.0, time.time() - self.start_time)
        minutes = int(elapsed // 60)
        seconds = elapsed % 60
        return f"{minutes:02d}:{seconds:04.1f}"


class NetworkSampler:
    """Track network reachability and outbound traffic deltas."""

    def __init__(self, status_check_interval: float = 5.0, connect_timeout: float = 0.8):
        self.status_check_interval = max(0.1, status_check_interval)
        self.connect_timeout = max(0.1, connect_timeout)
        self._last_sent_bytes: Optional[int] = None
        self._last_status: str = 'Offline'
        self._last_status_check = 0.0

    def get_data_send_kb(self) -> float:
        counters = psutil.net_io_counters()
        current_sent = int(counters.bytes_sent) if counters else 0

        if self._last_sent_bytes is None:
            self._last_sent_bytes = current_sent
            return 0.0

        delta_bytes = max(0, current_sent - self._last_sent_bytes)
        self._last_sent_bytes = current_sent
        return delta_bytes / 1024.0

    def get_internet_status(self) -> str:
        now = time.time()
        if now - self._last_status_check < self.status_check_interval:
            return self._last_status

        self._last_status_check = now
        try:
            with socket.create_connection(('8.8.8.8', 53), timeout=self.connect_timeout):
                self._last_status = 'Online'
        except OSError:
            self._last_status = 'Offline'

        return self._last_status


def absolute_timestamp() -> str:
    return datetime.now().strftime('%Y-%m-%d %H:%M:%S')


def sleep_until_next_cycle(cycle_start: float, interval_seconds: float) -> None:
    elapsed = time.perf_counter() - cycle_start
    remaining = interval_seconds - elapsed
    if remaining > 0:
        time.sleep(remaining)


def configure_logging(level: int = logging.INFO) -> logging.Logger:
    logging.basicConfig(
        level=level,
        format='%(asctime)s %(levelname)s %(name)s: %(message)s',
    )
    return logging.getLogger('sysmonitor')
