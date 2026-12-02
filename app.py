from __future__ import annotations

import traceback
from pathlib import Path
from tkinter import messagebox


def main() -> None:
    try:
        from bilidownloader.gui import run

        run()
    except Exception:
        log_path = Path(__file__).with_name("error.log")
        details = traceback.format_exc()
        try:
            log_path.write_text(details, encoding="utf-8")
        except OSError:
            pass
        try:
            messagebox.showerror(
                "启动失败",
                "程序无法启动。\n\n"
                f"错误详情已写入：\n{log_path}\n\n"
                "请先双击 setup.bat 完成安装后再试。",
            )
        except Exception:
            pass


if __name__ == "__main__":
    main()
