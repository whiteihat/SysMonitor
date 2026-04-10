"""PC 平台采样器。"""

import logging
from typing import Any

import psutil

from sampler.sampler_common import NetworkSampler


LOGGER = logging.getLogger(__name__)


class NvidiaGpuSampler:
    """NVIDIA GPU 利用率采样器。"""

    def __init__(self):
        self.available = False
        self._pynvml: Any = None
        self._handle: Any = None

    def initialize(self):
        try:
            import pynvml
        except ImportError:
            LOGGER.warning('未安装 pynvml，GPU 监控已禁用。')
            return

        try:
            pynvml.nvmlInit()
            self._handle = pynvml.nvmlDeviceGetHandleByIndex(0)
            self._pynvml = pynvml
            self.available = True
            LOGGER.info('NVIDIA GPU 监控已启用')
        except Exception as exc:
            LOGGER.warning('NVML 初始化失败：%s，GPU 监控已禁用。', exc)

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


class PCSampler:
    """PC 平台系统采样器。"""

    def __init__(
        self,
        enable_gpu: bool,
        network_check_interval: float,
        network_timeout: float,
    ):
        self._network = NetworkSampler(network_check_interval, network_timeout)
        self._gpu_sampler = NvidiaGpuSampler()
        self._enable_gpu = enable_gpu
        self._current_cycle_id = -1
        self._cpu_usage = 0.0
        self._ram_usage_gb = 0.0

        if self._enable_gpu:
            self._gpu_sampler.initialize()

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
        if not self._enable_gpu:
            return 0.0
        return self._gpu_sampler.usage_percent()

    def get_power_usage_watt(self) -> float:
        # windows PC 环境通常没有统一可靠的系统功耗接口。
        return 0.0

    def get_internet_status(self) -> str:
        return self._network.get_internet_status()

    def get_data_send_kb(self) -> float:
        return self._network.get_data_send_kb()

    def close(self) -> None:
        self._gpu_sampler.close()