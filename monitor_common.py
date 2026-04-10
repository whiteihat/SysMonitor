"""跨平台监控脚本的公共工具。"""

import csv
import time
from dataclasses import dataclass
from dataclasses import field
from datetime import datetime
import logging
from typing import Callable

from sampler.sampler_common import SystemSampler

FIELDNAMES = [
    "cpu_usage (percentage)",
    "ram_usage (GB)",
    "gpu_usage (percentage)",
    "internet_status",
    "power usage (watt)",
    "data send (KB)",
    "date/time",
]


@dataclass
class RelativeClock:
    """生成与参考数据格式兼容的相对时间戳。"""

    start_time: float = field(default_factory=time.time)

    def format(self) -> str:
        """返回格式为 MM:SS.s 的相对时间字符串。"""
        elapsed = max(0.0, time.time() - self.start_time)
        minutes = int(elapsed // 60)
        seconds = elapsed % 60
        return f"{minutes:02d}:{seconds:04.1f}"


def absolute_timestamp() -> str:
    """生成当前绝对时间的格式化字符串。"""
    return datetime.now().strftime('%Y-%m-%d %H:%M:%S')


def sleep_until_next_cycle(cycle_start: float, interval_seconds: float) -> None:
    """根据周期开始时间和目标间隔，计算并睡眠剩余时间。"""
    elapsed = time.perf_counter() - cycle_start
    remaining = interval_seconds - elapsed
    if remaining > 0:
        time.sleep(remaining)


def configure_logging(level: int = logging.INFO) -> logging.Logger:
    """配置统一日志格式并返回根日志器。"""
    logging.basicConfig(
        level=level,
        format='%(asctime)s %(levelname)s %(name)s: %(message)s',
    )
    return logging.getLogger('系统监控')


def build_timestamp_formatter(mode: str) -> Callable[[], str]:
    """根据模式构建时间戳格式化函数。"""
    if mode == "absolute":
        return absolute_timestamp

    clock = RelativeClock()
    return clock.format


def run_monitoring(
    sampler: SystemSampler,
    interval: float,
    output_file: str,
    timestamp_mode: str,
    logger,
) -> None:
    """运行统一监控循环。"""
    format_timestamp = build_timestamp_formatter(timestamp_mode)

    with open(output_file, "w", newline="", encoding="utf-8") as file_handle:
        writer = csv.DictWriter(file_handle, fieldnames=FIELDNAMES)
        writer.writeheader()

        logger.info("监控已启动，按 Ctrl+C 停止，输出文件：%s", output_file)
        cycle_id = 0
        try:
            while True:
                cycle_id += 1
                cycle_start = time.perf_counter()
                sampler.start_cycle(cycle_id)

                writer.writerow(
                    {
                        "cpu_usage (percentage)": round(sampler.get_cpu_usage(), 2),
                        "ram_usage (GB)": round(sampler.get_ram_usage_gb(), 2),
                        "gpu_usage (percentage)": round(sampler.get_xpu_usage(), 2),
                        "internet_status": sampler.get_internet_status(),
                        "power usage (watt)": round(sampler.get_power_usage_watt(), 2),
                        "data send (KB)": round(sampler.get_data_send_kb(), 2),
                        "date/time": format_timestamp(),
                    }
                )
                file_handle.flush()
                sleep_until_next_cycle(cycle_start, interval)
        except KeyboardInterrupt:
            logger.info("用户停止监控")
        finally:
            sampler.close()
