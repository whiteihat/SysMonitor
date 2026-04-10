"""监控数据的离线后处理工具。"""

from __future__ import annotations

import csv
from pathlib import Path
from statistics import mean
from typing import Iterable

NUMERIC_FIELDS = (
    "cpu_usage (percentage)",
    "ram_usage (GB)",
    "gpu_usage (percentage)",
    "power usage (watt)",
    "data send (KB)",
)

OFFLINE_LABEL = "Offline"


def _to_float(value: str) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def load_metrics(csv_path: str | Path) -> list[dict[str, str | float]]:
    """读取监控 CSV 并对数值列做基础类型转换。"""
    path = Path(csv_path)
    rows: list[dict[str, str | float]] = []

    with path.open("r", encoding="utf-8", newline="") as file_handle:
        reader = csv.DictReader(file_handle)
        for row in reader:
            normalized: dict[str, str | float] = dict(row)
            for key in NUMERIC_FIELDS:
                normalized[key] = _to_float(str(row.get(key, "0")))
            rows.append(normalized)

    return rows


def summarize_metrics(rows: Iterable[dict[str, str | float]]) -> dict[str, float | int]:
    """计算常见统计量，用于结果回看和报告汇总。"""
    row_list = list(rows)
    if not row_list:
        return {
            "total_rows": 0,
            "online_rows": 0,
            "offline_rows": 0,
        }

    summary: dict[str, float | int] = {
        "total_rows": len(row_list),
        "online_rows": sum(1 for row in row_list if str(row.get("internet_status", "")) == "Online"),
    }
    summary["offline_rows"] = int(summary["total_rows"]) - int(summary["online_rows"])

    for key in NUMERIC_FIELDS:
        values = [_to_float(str(row.get(key, 0.0))) for row in row_list]
        summary[f"{key}.avg"] = round(mean(values), 4)
        summary[f"{key}.min"] = round(min(values), 4)
        summary[f"{key}.max"] = round(max(values), 4)

    return summary


def detect_offline_rows(rows: Iterable[dict[str, str | float]]) -> list[int]:
    """返回离线样本的行下标（从 0 开始）。"""
    result: list[int] = []
    for idx, row in enumerate(rows):
        if str(row.get("internet_status", "")) == OFFLINE_LABEL:
            result.append(idx)
    return result


def moving_average(values: Iterable[float], window: int) -> list[float]:
    """计算简单移动平均。"""
    if window <= 0:
        raise ValueError("window 必须大于 0")

    source = list(values)
    if not source:
        return []

    output: list[float] = []
    for idx in range(len(source)):
        left = max(0, idx - window + 1)
        segment = source[left : idx + 1]
        output.append(sum(segment) / len(segment))
    return output


def top_k_spikes(
    rows: Iterable[dict[str, str | float]],
    metric: str,
    k: int = 5,
) -> list[dict[str, float | str]]:
    """按指标值降序返回前 k 个尖峰样本。"""
    if k <= 0:
        return []

    indexed_rows: list[tuple[int, dict[str, str | float]]] = list(enumerate(rows))
    sorted_rows = sorted(
        indexed_rows,
        key=lambda item: _to_float(str(item[1].get(metric, 0.0))),
        reverse=True,
    )

    result: list[dict[str, float | str]] = []
    for idx, row in sorted_rows[:k]:
        result.append(
            {
                "index": float(idx),
                "metric_value": _to_float(str(row.get(metric, 0.0))),
                "date/time": str(row.get("date/time", "")),
            }
        )
    return result
