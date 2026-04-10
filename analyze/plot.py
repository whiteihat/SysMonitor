"""交互式监控数据绘图工具。"""

from __future__ import annotations

import argparse
import importlib
from pathlib import Path

try:
    from .data import NUMERIC_FIELDS, load_metrics, summarize_metrics
except ImportError:
    from data import NUMERIC_FIELDS, load_metrics, summarize_metrics


def _get_plt():
    try:
        return importlib.import_module("matplotlib.pyplot")
    except ModuleNotFoundError as exc:
        raise RuntimeError("未安装 matplotlib，请先安装后再绘图。") from exc


def _select_columns(
    available_columns: list[str],
    requested_columns: list[str] | None,
    interactive: bool,
) -> list[str]:
    if interactive:
        print("可用数值列：")
        for idx, column in enumerate(available_columns):
            print(f"  {idx}: {column}")

        selected = input("请输入列索引（空格分隔）：").strip()
        if not selected:
            return []

        parsed: list[str] = []
        for token in selected.split():
            try:
                index = int(token)
            except ValueError:
                continue
            if 0 <= index < len(available_columns):
                parsed.append(available_columns[index])

        # 去重并保持顺序
        return list(dict.fromkeys(parsed))

    if requested_columns:
        return [column for column in requested_columns if column in available_columns]

    return available_columns


def _slice_values(values: list[float], start: int, end: int | None, limit: int | None) -> list[float]:
    sliced = values[start:end]
    if limit is not None:
        return sliced[:limit]
    return sliced


def _plot_line(
    x_axis: list[int],
    series: dict[str, list[float]],
    title: str,
    output: Path,
) -> None:
    plt = _get_plt()
    plt.figure(figsize=(12, 6))
    for name, values in series.items():
        plt.plot(x_axis[: len(values)], values, label=name)
    plt.xlabel("样本索引")
    plt.ylabel("数值")
    plt.title(title)
    plt.grid(True)
    plt.legend()
    plt.tight_layout()
    plt.savefig(output)
    plt.close()


def _plot_histogram(
    series: dict[str, list[float]],
    bins: int,
    title: str,
    output: Path,
) -> None:
    plt = _get_plt()
    plt.figure(figsize=(10, 6))
    for name, values in series.items():
        plt.hist(values, bins=bins, alpha=0.5, label=name)
    plt.xlabel("数值")
    plt.ylabel("频次")
    plt.title(title)
    plt.legend()
    plt.tight_layout()
    plt.savefig(output)
    plt.close()


def _plot_boxplot(
    series: dict[str, list[float]],
    title: str,
    output: Path,
) -> None:
    plt = _get_plt()
    plt.figure(figsize=(10, 6))
    labels = list(series.keys())
    values = [series[label] for label in labels]
    plt.boxplot(values, labels=labels)
    plt.ylabel("数值")
    plt.title(title)
    plt.grid(True)
    plt.tight_layout()
    plt.savefig(output)
    plt.close()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="交互式监控数据绘图工具")
    parser.add_argument("csv_file", help="CSV 文件路径")
    parser.add_argument("--plot", choices=["line", "histogram", "boxplot"], required=True, help="图表类型")
    parser.add_argument("--columns", nargs="+", help="要绘制的列名，不指定则使用所有数值列")
    parser.add_argument("--start", type=int, default=0, help="起始样本索引（包含）")
    parser.add_argument("--end", type=int, help="结束样本索引（不包含）")
    parser.add_argument("--limit", type=int, help="最多绘制 N 个样本")
    parser.add_argument("--bins", type=int, default=50, help="直方图分箱数量")
    parser.add_argument("--title", default="系统监控指标", help="图表标题")
    parser.add_argument("--output", default="plot.png", help="输出图片路径")
    parser.add_argument("--interactive", action="store_true", help="交互式选择绘制列")
    parser.add_argument("--stats", action="store_true", help="绘图前打印统计摘要")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    rows = load_metrics(args.csv_file)
    if not rows:
        print("错误：CSV 文件无可用数据")
        return

    if args.start < 0:
        print("错误：--start 必须大于等于 0")
        return

    available_columns = [column for column in NUMERIC_FIELDS if column in rows[0]]
    selected_columns = _select_columns(available_columns, args.columns, args.interactive)
    if not selected_columns:
        print("错误：没有可绘制的数值列")
        return

    if args.stats:
        summary = summarize_metrics(rows)
        print("数据摘要：")
        for key, value in summary.items():
            print(f"  {key}: {value}")

    series: dict[str, list[float]] = {}
    for column in selected_columns:
        source_values = [float(row[column]) for row in rows]
        values = _slice_values(source_values, args.start, args.end, args.limit)
        if not values:
            print(f"错误：列 {column} 在指定范围内无数据")
            return
        series[column] = values

    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    max_len = max(len(values) for values in series.values())
    x_axis = list(range(args.start, args.start + max_len))

    if args.plot == "line":
        _plot_line(x_axis, series, args.title, output_path)
    elif args.plot == "histogram":
        _plot_histogram(series, args.bins, args.title, output_path)
    else:
        _plot_boxplot(series, args.title, output_path)

    print(f"图表已保存至：{output_path}")


if __name__ == "__main__":
    main()
