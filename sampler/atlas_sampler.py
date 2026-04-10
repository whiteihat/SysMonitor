"""Atlas 平台采样器。"""

import glob
import logging
import re
import shutil
import subprocess
import time

import psutil

from sampler.sampler_common import NetworkSampler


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
    """NPU 利用率缓存采样器，按刷新周期复用上次值。"""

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


class AtlasSampler:
    """Atlas 平台系统采样器。"""

    def __init__(self, network_check_interval: float, network_timeout: float, npu_check_interval: float):
        self._network = NetworkSampler(network_check_interval, network_timeout)
        self._current_cycle_id = -1
        self._cpu_usage = 0.0
        self._ram_usage_gb = 0.0

        self._npu_smi_path = shutil.which('npu-smi')
        if not self._npu_smi_path:
            LOGGER.warning('未找到 npu-smi，NPU 利用率将回退为 0。')

        self._power_path = discover_power_path()
        if not self._power_path:
            LOGGER.warning('未找到可读取的功耗路径，功耗将回退为 0。')

        self._npu_sampler = CachedNpuSampler(self._npu_smi_path, npu_check_interval)
        psutil.cpu_percent(interval=None)

    def start_cycle(self, cycle_id: int) -> None:
        if cycle_id == self._current_cycle_id:
            return

        self._current_cycle_id = cycle_id
        self._cpu_usage = float(psutil.cpu_percent(interval=0))
        self._ram_usage_gb = float(psutil.virtual_memory().used / (1024**3))

    def get_cpu_usage(self) -> float:
        return self._cpu_usage

    def get_ram_usage_gb(self) -> float:
        return self._ram_usage_gb

    def get_xpu_usage(self) -> float:
        return self._npu_sampler.usage_percent()

    def get_power_usage_watt(self) -> float:
        return get_power_watt(self._power_path)

    def get_internet_status(self) -> str:
        return self._network.get_internet_status()

    def get_data_send_kb(self) -> float:
        return self._network.get_data_send_kb()

    def close(self) -> None:
        return None
