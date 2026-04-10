"""Jetson 平台采样器。"""

import logging
import re
import shutil
import subprocess

import psutil

from sampler.sampler_common import NetworkSampler


LOGGER = logging.getLogger(__name__)


def parse_tegrastats_line(line):
    """解析一行 tegrastats 输出。"""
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
    """启动 tegrastats 子进程。"""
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


class JetsonSampler:
    """Jetson 平台系统采样器。"""

    def __init__(self, interval: float, network_check_interval: float, network_timeout: float):
        self._interval = max(0.1, interval)
        self._network = NetworkSampler(network_check_interval, network_timeout)
        self._proc = spawn_tegrastats(self._interval)
        self._fallback_cpu_mode = self._proc is None
        self._current_cycle_id = -1
        self._cpu_usage = 0.0
        self._gpu_usage = 0.0
        self._power_watt = 0.0
        self._ram_usage_gb = 0.0

        if self._proc is None:
            LOGGER.warning('未找到 tegrastats，GPU/功耗将回退为 0。')

        psutil.cpu_percent(interval=None)

    def start_cycle(self, cycle_id: int) -> None:
        if cycle_id == self._current_cycle_id:
            return

        self._current_cycle_id = cycle_id
        stats = {
            'cpu_usage (percentage)': 0.0,
            'gpu_usage (percentage)': 0.0,
            'power usage (watt)': 0.0,
        }

        if self._proc is not None and self._proc.stdout is not None:
            line = self._proc.stdout.readline()
            if line:
                stats = parse_tegrastats_line(line)
            elif self._proc.poll() is not None:
                self._proc = None
                self._fallback_cpu_mode = True
                LOGGER.warning('tegrastats 已退出，GPU/功耗将回退为 0。')

        if self._proc is None:
            self._fallback_cpu_mode = True

        if self._fallback_cpu_mode:
            self._cpu_usage = float(psutil.cpu_percent(interval=0))
        else:
            self._cpu_usage = float(stats['cpu_usage (percentage)'])
            if self._cpu_usage == 0.0:
                self._cpu_usage = float(psutil.cpu_percent(interval=0))

        self._gpu_usage = float(stats['gpu_usage (percentage)'])
        self._power_watt = float(stats['power usage (watt)'])
        self._ram_usage_gb = float(psutil.virtual_memory().used / (1024**3))

    def get_cpu_usage(self) -> float:
        return self._cpu_usage

    def get_ram_usage_gb(self) -> float:
        return self._ram_usage_gb

    def get_xpu_usage(self) -> float:
        return self._gpu_usage

    def get_power_usage_watt(self) -> float:
        return self._power_watt

    def get_internet_status(self) -> str:
        return self._network.get_internet_status()

    def get_data_send_kb(self) -> float:
        return self._network.get_data_send_kb()

    def close(self) -> None:
        if self._proc is not None:
            self._proc.terminate()
