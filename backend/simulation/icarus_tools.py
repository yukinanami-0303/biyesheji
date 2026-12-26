"""运行 Icarus Verilog，并为每个子进程设置 UCRT64 的 DLL 搜索路径。"""

import os
from pathlib import Path
import subprocess


DEFAULT_ICARUS_BIN = Path(r"D:\MSYS2\ucrt64\bin")


def run_icarus(
    executable: str,
    *args: str,
    cwd: str | Path,
    bin_dir: str | Path = DEFAULT_ICARUS_BIN,
    timeout: float = 15,
) -> subprocess.CompletedProcess[str]:
    """运行 iverilog.exe 或 vvp.exe，返回输出及退出码供评分脚本检查。"""
    if executable not in {"iverilog.exe", "vvp.exe"}:
        raise ValueError(f"不支持的 Icarus Verilog 命令：{executable}")

    tool_dir = Path(bin_dir).resolve()
    env = os.environ.copy()
    original_path = env.get("PATH")
    env["PATH"] = (
        os.pathsep.join((str(tool_dir), original_path))
        if original_path
        else str(tool_dir)
    )

    return subprocess.run(
        [str(tool_dir / executable), *args],
        cwd=cwd,
        env=env,
        capture_output=True,
        text=True,
        errors="replace",
        timeout=timeout,
    )
