"""统一监控入口：根据平台创建对应 Sampler 并执行采样。"""

from __future__ import annotations

import argparse
import logging

from monitor_common import configure_logging, run_monitoring
from sampler.atlas_sampler import AtlasSampler
from sampler.jetson_sampler import JetsonSampler
from sampler.pc_sampler import PCSampler

LOGGER = logging.getLogger(__name__)


def parse_args() -> argparse.Namespace:
    """解析命令行参数。"""
    parser = argparse.ArgumentParser(description='跨平台系统监控统一入口')
    parser.add_argument(
        '--platform',
        choices=['pc', 'jetson', 'atlas'],
        required=True,
        help='选择采样平台：pc / jetson / atlas',
    )
    parser.add_argument('--interval', type=float, default=1.0, help='采样周期（秒）')
    parser.add_argument('--output', type=str, default='system_metrics.csv', help='输出 CSV 文件路径')
    parser.add_argument(
        '--timestamp-mode',
        choices=['relative', 'absolute'],
        default='relative',
        help='时间戳模式：relative=相对时间，absolute=绝对时间',
    )
    parser.add_argument(
        '--network-check-interval',
        type=float,
        default=5.0,
        help='网络状态检测间隔（秒）',
    )
    parser.add_argument(
        '--network-timeout',
        type=float,
        default=1.5,
        help='网络连通性检测超时（秒）',
    )

    # PC 平台参数
    parser.add_argument('--gpu', action='store_true', help='PC 平台启用 NVIDIA GPU 监控')

    # Atlas 平台参数
    parser.add_argument(
        '--npu-check-interval',
        type=float,
        default=5.0,
        help='Atlas 平台 npu-smi 刷新间隔（秒）',
    )

    return parser.parse_args()


def create_sampler(args: argparse.Namespace):
    """根据平台创建采样器实例。"""
    if args.platform == 'pc':
        return PCSampler(
            enable_gpu=args.gpu,
            network_check_interval=args.network_check_interval,
            network_timeout=args.network_timeout,
        )

    if args.platform == 'jetson':
        return JetsonSampler(
            interval=args.interval,
            network_check_interval=args.network_check_interval,
            network_timeout=args.network_timeout,
        )

    return AtlasSampler(
        network_check_interval=args.network_check_interval,
        network_timeout=args.network_timeout,
        npu_check_interval=args.npu_check_interval,
    )


def main() -> None:
    """主函数。"""
    configure_logging()
    args = parse_args()
    sampler = create_sampler(args)
    run_monitoring(sampler, args.interval, args.output, args.timestamp_mode, LOGGER)


if __name__ == '__main__':
    main()
