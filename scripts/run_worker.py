import argparse
import os
import signal
import sys
import time
from pathlib import Path


def _setup_path() -> None:
    project_root = Path(__file__).resolve().parents[1]
    api_dir = project_root / "apps" / "api"
    sys.path.append(str(api_dir))


def main() -> int:
    parser = argparse.ArgumentParser(description="Operator_Hub 独立执行 Worker")
    parser.add_argument("--once", action="store_true", help="仅执行一次队列调度后退出")
    parser.add_argument("--sleep", type=float, default=1.0, help="空轮询睡眠时间（秒）")
    parser.add_argument("--env-file", default="", help="可选 .env 路径")
    args = parser.parse_args()

    if args.env_file:
        os.environ["ENV_FILE"] = args.env_file

    _setup_path()

    from app.main import app

    worker = app.state.execution_worker
    if args.once:
        result = worker.run_once()
        print(f"[worker] dispatched leased={result.leased} completed={result.completed} failed={result.failed}")
        return 0

    stop = False

    def _handle_stop(*_args):
        nonlocal stop
        stop = True

    signal.signal(signal.SIGINT, _handle_stop)
    signal.signal(signal.SIGTERM, _handle_stop)

    print("[worker] starting execution worker...")
    worker.start()
    try:
        while not stop:
            time.sleep(max(args.sleep, 0.1))
    finally:
        print("[worker] stopping execution worker...")
        worker.stop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
