# SysMonitor

SysMonitor 是一个跨平台系统监控项目，分为两部分：

- 实时监控：按固定周期采样 CPU、内存、GPU/NPU、功耗、网络状态和发送流量，并写入 CSV。
- 离线后处理：对监控 CSV 做统计汇总、离线样本识别、尖峰分析和交互式绘图。

## 项目结构

```text
.
├── monitor.py                # 统一监控入口
├── monitor_common.py         # 监控公共逻辑：字段、时间戳、循环、日志
├── sampler/
│   ├── sampler_common.py      # 采样协议与网络采样器
│   ├── pc_sampler.py         # PC 平台采样器
│   ├── jetson_sampler.py     # Jetson 平台采样器
│   └── atlas_sampler.py      # Atlas 平台采样器
├── analyze/
│   ├── __init__.py           # 后处理包导出
│   ├── data.py               # 离线统计、异常检测、移动平均、尖峰提取
│   └── plot.py               # 交互式绘图工具
├── pyproject.toml            # 项目配置与依赖
├── system_metrics.csv        # 参考输出样例
├── 修改报告.md              # 开发过程与变更说明
└── README.md                 # 使用文档
```

## 运行环境

- Python 3.10 或更高版本
- Windows / Linux / Jetson / Atlas 均可使用对应平台采样器
- 推荐使用 uv 管理环境

## 依赖

当前项目依赖如下：

- `psutil`：CPU、内存、网络流量采样
- `pynvml`：PC 平台 NVIDIA GPU 采样，可选
- `matplotlib`：离线交互式绘图

Jetson 和 Atlas 还会依赖系统命令或系统接口：

- Jetson：`tegrastats`
- Atlas：`npu-smi`，以及可读取的 sysfs 功耗路径

## 安装方法

### 使用 uv

```bash
uv sync
```

如果你只想单独安装依赖，也可以直接：

```bash
uv add psutil pynvml matplotlib
```

### 使用 pip

```bash
python -m venv .venv
.venv\Scripts\activate
pip install psutil pynvml matplotlib
```

## 实时监控

统一入口是 `monitor.py`。它会根据 `--platform` 选择对应采样器，并把结果写入 CSV。

### 通用参数

- `--platform {pc,jetson,atlas}`：选择平台
- `--interval`：采样周期，默认 1 秒
- `--output`：输出 CSV 路径，默认 `system_metrics.csv`
- `--timestamp-mode {relative,absolute}`：时间戳模式，默认 `relative`
- `--network-check-interval`：网络连通性缓存刷新间隔，默认 5 秒
- `--network-timeout`：网络连通性检测超时，默认 1.5 秒

### PC 平台

```bash
uv run monitor.py --platform pc --output system_metrics.csv
python monitor.py --platform pc --output system_metrics.csv
```

可选启用 NVIDIA GPU 采样：

```bash
uv run monitor.py --platform pc --gpu --output system_metrics.csv
python monitor.py --platform pc --gpu --output system_metrics.csv
```

### Jetson 平台

```bash
uv run monitor.py --platform jetson --interval 1 --output system_metrics.csv
python monitor.py --platform jetson --interval 1 --output system_metrics.csv
```

Jetson 依赖 `tegrastats`。如果命令不存在，GPU 和功耗会自动回退为 0，CPU 与内存仍可采样。

### Atlas 平台

```bash
uv run monitor.py --platform atlas --output system_metrics.csv
python monitor.py --platform atlas --output system_metrics.csv
```

Atlas 支持额外的 NPU 刷新周期控制：

```bash
uv run monitor.py --platform atlas --npu-check-interval 5 --output system_metrics.csv
python monitor.py --platform atlas --npu-check-interval 5 --output system_metrics.csv
```

### 输出字段

CSV 默认包含 7 列：

- `cpu_usage (percentage)`
- `ram_usage (GB)`
- `gpu_usage (percentage)`
- `internet_status`
- `power usage (watt)`
- `data send (KB)`
- `date/time`

## 离线后处理

`analyze/data.py` 提供纯数据处理能力，适合脚本、Notebook 或后续自动化分析。

可用函数包括：

- `load_metrics`：读取 CSV 并规范化数值列
- `summarize_metrics`：统计总样本数、在线/离线计数、均值、最小值、最大值
- `detect_offline_rows`：找出离线样本行号
- `moving_average`：移动平均
- `top_k_spikes`：提取某个指标的前 K 个峰值

## 交互式绘图

绘图入口在 `analyze/plot.py`，支持命令行交互选择列，也支持直接通过参数指定绘图方式。

### 折线图

```bash
uv run -m analyze.plot metrics.csv --plot line --columns "cpu_usage (percentage)" "gpu_usage (percentage)" --output cpu_gpu.png
python -m analyze.plot metrics.csv --plot line --columns "cpu_usage (percentage)" "gpu_usage (percentage)" --output cpu_gpu.png
```

### 直方图

```bash
uv run -m analyze.plot metrics.csv --plot histogram --columns "cpu_usage (percentage)" --bins 50 --output cpu_hist.png
python -m analyze.plot metrics.csv --plot histogram --columns "cpu_usage (percentage)" --bins 50 --output cpu_hist.png
```

### 箱线图

```bash
uv run -m analyze.plot metrics.csv --plot boxplot --output all_box.png
python -m analyze.plot metrics.csv --plot boxplot --output all_box.png
```

### 交互式选择列

如果不指定 `--columns`，可以加上 `--interactive`，程序会列出可用数值列并等待输入索引：

```bash
uv run -m analyze.plot metrics.csv --plot line --interactive --output plot.png
python -m analyze.plot metrics.csv --plot line --interactive --output plot.png
```

### 常用绘图参数

- `--start`：起始样本索引，默认 0
- `--end`：结束样本索引，不包含
- `--limit`：最多绘制多少条样本
- `--bins`：直方图分箱数量
- `--title`：图表标题
- `--stats`：绘图前打印统计摘要

## 设计说明

- 实时监控与离线后处理已经分层，监控主链路不依赖绘图库。
- 平台采样器保留软降级策略，缺少外部工具时不会直接中断整个监控流程。
- `analyze/plot.py` 采用延迟导入 `matplotlib`，避免后处理统计功能被绘图库依赖拖累。

## 使用建议

先运行监控生成 CSV，再用 `analyze.data` 做统计，最后按需要用 `analyze.plot` 出图。这条链路最适合复盘和交付。
