"""Native desktop entry and repeatable, network-free GUI smoke checks."""

from __future__ import annotations

import argparse
import json
import math
import os
from pathlib import Path
import sys
import tempfile

from .. import __version__
from .i18n import current_language, language_options, tr


def _delay(value: str) -> float:
    number = float(value)
    if not math.isfinite(number) or not 0 <= number <= 3600:
        raise argparse.ArgumentTypeError("退出延迟必须在 0 到 3600 秒之间。")
    return number


def add_arguments(parser: argparse.ArgumentParser) -> None:
    """Keep GUI help available even when Qt has not been installed yet."""
    parser.add_argument("--demo", action="store_true", help="打开合成演示拓扑，不扫描或读取本机网络")
    parser.add_argument("--theme", choices=("system", "light", "dark"), help="启动时采用指定主题")
    parser.add_argument("--language", choices=tuple(code for _title, code in language_options()),
                        help="启动时采用指定界面语言，system 跟随系统")
    parser.add_argument("--screenshot", type=Path, help="窗口完成布局后保存真实 GUI 截图 PNG")
    parser.add_argument("--self-test", type=Path, help="随 --demo 写入 GUI 自检 JSON，使用临时配置与报告目录")
    parser.add_argument("--quit-after", type=_delay, help="首个任务结束后等待指定秒数再关闭窗口")


def main(argv: list[str] | None = None) -> int:
    """Run the Qt application; network jobs only start after a visible action."""
    parser = argparse.ArgumentParser(prog="JobsNetScoper gui", description="JobsNetScoper 原生桌面网络拓扑")
    add_arguments(parser)
    args = parser.parse_args(argv)
    if args.self_test and not args.demo:
        parser.error("--self-test 需要同时指定 --demo，以保证自检不访问网络。")
    try:
        from PySide6.QtCore import QTimer
        from PySide6.QtWidgets import QApplication
    except ImportError as exc:
        raise RuntimeError(
            "GUI 需要 PySide6。请使用压缩包内对应系统的启动脚本，或执行 "
            "python -m pip install PySide6==6.10.3 后重试。"
        ) from exc
    from .main import MainWindow
    from .preferences import Preferences

    temporary = tempfile.TemporaryDirectory(prefix="JobsNetScoper-gui-check-") if args.self_test else None
    preferences = Preferences(Path(temporary.name) / "config.json") if temporary else Preferences()
    if args.theme:
        preferences.set("theme", args.theme)
    if args.language:
        preferences.set("language", args.language)
    application = QApplication.instance() or QApplication(["JobsNetScoper"])
    application.setApplicationName("JobsNetScoper")
    application.setApplicationVersion(__version__)
    application.setOrganizationName("JobsNetScoper")
    application.setQuitOnLastWindowClosed(True)
    window = MainWindow(preferences=preferences, auto_refresh=not args.demo)
    window.show()
    state = {"ready": False, "captured": False, "exit_code": 0}

    def announce_ready():
        """Allow launchers to close only after the actual window is initialized."""
        application.processEvents()
        if not window.isVisible():
            state["exit_code"] = 1
            application.exit(1)
            return
        ready_path = os.environ.get("JOBSNETSCOPE_READY_FILE")
        if ready_path:
            try:
                Path(ready_path).write_text("ready", encoding="utf-8")
            except OSError as exc:
                window.show_error("启动状态文件写入失败：" + str(exc))
                state["exit_code"] = 1
        state["ready"] = True
        if args.demo:
            request = {"kind": "demo"}
            if temporary:
                request["output_dir"] = str(Path(temporary.name) / "report")
            window.start_job(request)
        elif args.quit_after is not None or args.screenshot:
            # The scheduled interfaces job is already queued by MainWindow.
            QTimer.singleShot(200, schedule_capture)

    def save_evidence():
        """Capture real Qt widgets after layout, then schedule a clean shutdown."""
        if state["captured"] or window.busy:
            return
        state["captured"] = True
        application.processEvents()
        try:
            if args.screenshot:
                destination = args.screenshot.expanduser().resolve()
                destination.parent.mkdir(parents=True, exist_ok=True)
                if not window.grab().save(str(destination), "PNG"):
                    raise OSError("Qt 未能写入 GUI 截图：" + str(destination))
            if args.self_test:
                checks = {
                    "window_visible": window.isVisible(),
                    "demo_label_visible": window.mode_badge.text() == tr("演示数据"),
                    "demo_report": bool(window.report and window.report.get("mode") == "demo"),
                    "topology_drawn": len(window.graph.nodes) >= 5,
                    "terminal_readonly": window.logs.view.isReadOnly(),
                    "terminal_contains_logs": len(window.logs.records) > 0,
                    "task_finished": not window.busy and window._last_success,
                    "export_available": window.export_button.isEnabled(),
                }
                result = {"ok": all(checks.values()), "version": __version__, "checks": checks,
                          "node_count": len(window.graph.nodes), "device_count": len(window.report.get("devices", [])) if window.report else 0,
                          "qt_platform": application.platformName(), "theme": window.theme.mode,
                          "language": current_language(), "language_choice": window.language_choice,
                          "source": "real Qt widget rendering; synthetic demo; no network discovery"}
                destination = args.self_test.expanduser().resolve()
                destination.parent.mkdir(parents=True, exist_ok=True)
                destination.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                if not result["ok"]:
                    state["exit_code"] = 1
        except Exception as exc:
            state["exit_code"] = 1
            window.show_error("GUI 验证输出失败：" + str(exc))
            if sys.stderr is not None:
                print(str(exc), file=sys.stderr)
        if args.quit_after is not None:
            QTimer.singleShot(round(args.quit_after * 1000), window.close)

    def schedule_capture(*_):
        """Delay one frame so fit-to-view and queued signals settle."""
        if not window.busy and (args.screenshot or args.self_test or args.quit_after is not None):
            QTimer.singleShot(250, save_evidence)

    window.task_finished.connect(schedule_capture)
    QTimer.singleShot(0, announce_ready)
    try:
        code = application.exec()
        return state["exit_code"] or code
    finally:
        if temporary:
            temporary.cleanup()


if __name__ == "__main__":
    raise SystemExit(main())
