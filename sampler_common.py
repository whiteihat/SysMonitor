"""采样器统一协议定义。"""

from __future__ import annotations

import socket
import time
from typing import Optional, Protocol

import psutil


class SystemSampler(Protocol):
    """系统采样器协议：每个检测指标对应单独接口。"""

    def start_cycle(self, cycle_id: int) -> None:
        """开始一个新的采样周期，准备本周期缓存数据。"""
        ...

    def get_cpu_usage(self) -> float:
        """获取 CPU 使用率（百分比）。"""
        ...

    def get_ram_usage_gb(self) -> float:
        """获取已用内存（GB）。"""
        ...

    def get_xpu_usage(self) -> float:
        """获取 GPU/NPU 使用率（百分比）。不支持时返回 0。"""
        ...

    def get_power_usage_watt(self) -> float:
        """获取功耗（瓦特）。不支持时返回 0。"""
        ...

    def get_internet_status(self) -> str:
        """获取网络连通状态，返回 Online 或 Offline。"""
        ...

    def get_data_send_kb(self) -> float:
        """获取本周期发送数据增量（KB）。"""
        ...

    def close(self) -> None:
        """释放采样器资源。"""
        ...


class NetworkSampler:
    """网络状态与发送流量增量采样器。"""

    def __init__(
        self, status_check_interval: float = 5.0, connect_timeout: float = 1.5
    ):
        self.status_check_interval = max(0.1, status_check_interval)
        self.connect_timeout = max(0.1, connect_timeout)
        self._last_sent_bytes: Optional[int] = None
        self._last_status: str = "Offline"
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
            with socket.create_connection(
                ("8.8.8.8", 53), timeout=self.connect_timeout
            ):
                self._last_status = "Online"
        except OSError:
            self._last_status = "Offline"

        return self._last_status
