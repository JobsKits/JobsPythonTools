"""Scrollable, searchable read-only terminal with predictable follow behaviour."""

from __future__ import annotations

from collections import deque
from datetime import datetime
from pathlib import Path
import re

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFontDatabase, QKeySequence, QSyntaxHighlighter, QTextCharFormat, QTextCursor
from PySide6.QtWidgets import (QApplication, QCheckBox, QFileDialog, QFrame,
                               QHBoxLayout, QLabel, QLineEdit, QMenu, QPlainTextEdit, QPushButton,
                               QVBoxLayout)
from .dropdown import AnchoredComboBox
from .i18n import tr, translate_text
from .icons import icon


class LogHighlighter(QSyntaxHighlighter):
    """Highlight level words and timestamps without converting text into HTML."""

    def __init__(self, document):
        super().__init__(document)
        self.tokens = {}

    def highlightBlock(self, text):
        """Apply semantic foregrounds to one plain-text log record."""
        if not self.tokens:
            return
        timestamp = QTextCharFormat()
        timestamp.setForeground(QColor(self.tokens["muted"]))
        self.setFormat(0, min(10, len(text)), timestamp)
        for level, token in (("ERROR", "danger"), ("WARN", "warning"), ("SUCCESS", "positive"), ("INFO", "accent")):
            match = re.search(r"\[" + level + r"\]", text)
            if match:
                style = QTextCharFormat()
                style.setForeground(QColor(self.tokens[token]))
                style.setFontWeight(600)
                self.setFormat(match.start(), match.end() - match.start(), style)
                break


class LogPanel(QFrame):
    """Bottom terminal with a bounded buffer; scrolling up never loses position."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("logPanel")
        self.records = deque(maxlen=5000)
        self._appending = False
        self._tokens = {}
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        top = QHBoxLayout()
        top.setSpacing(8)
        top.setContentsMargins(14, 9, 12, 9)
        title = self.title = QLabel(tr("运行终端"))
        title.setObjectName("sectionTitle")
        top.addWidget(title)
        self.count_label = QLabel(tr("{count} 条", count=0))
        self.count_label.setObjectName("muted")
        top.addWidget(self.count_label)
        top.addStretch()
        self.level = AnchoredComboBox()
        self.level.addItems([tr("全部级别"), "INFO", "WARN", "ERROR"])
        self.level.setAccessibleName(tr("日志级别筛选"))
        self.level.currentIndexChanged.connect(self._rebuild)
        top.addWidget(self.level)
        self.search = QLineEdit()
        self.search.setPlaceholderText(tr("搜索日志"))
        self.search.setMaximumWidth(220)
        self.search.setAccessibleName(tr("搜索运行日志"))
        self.search.textChanged.connect(self._rebuild)
        top.addWidget(self.search)
        self.follow = QCheckBox(tr("跟随最新"))
        self.follow.setChecked(True)
        self.follow.toggled.connect(self._follow_changed)
        top.addWidget(self.follow)
        self._buttons = []
        for text, callback in (("复制", self.copy_logs), ("保存", self.save_dialog), ("清屏", self.clear)):
            button = QPushButton(tr(text))
            self._buttons.append((button, text))
            button.clicked.connect(callback)
            top.addWidget(button)
        layout.addLayout(top)
        self.view = QPlainTextEdit()
        self.view.setObjectName("terminal")
        self.view.setReadOnly(True)
        self.view.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.view.setMaximumBlockCount(5000)
        self.view.setMinimumHeight(95)
        self.view.setAccessibleName(tr("实时运行日志，可上下滚动和复制"))
        self.view.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.view.customContextMenuRequested.connect(self._show_context_menu)
        font = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont)
        font.setPointSizeF(10)
        self.view.setFont(font)
        self.highlighter = LogHighlighter(self.view.document())
        self.view.verticalScrollBar().valueChanged.connect(self._scrolled)
        layout.addWidget(self.view, 1)

    def _show_context_menu(self, position):
        """Use translated labels and the text editor's native selection actions."""
        menu = QMenu(self.view)
        menu.setObjectName("logContextMenu")
        menu.setToolTipsVisible(True)
        color = self._tokens.get("text", self.view.palette().text().color().name())
        valid_selection = bool(self.view.textCursor().selectedText().strip())
        select_all = menu.addAction(icon("list", color), tr("全选"))
        select_all.setObjectName("logSelectAll")
        select_all.setShortcut(QKeySequence.StandardKey.SelectAll)
        select_all.setEnabled(not self.view.document().isEmpty())
        select_all.triggered.connect(self.view.selectAll)
        delete = menu.addAction(icon("clear", color), tr("删除"))
        delete.setObjectName("logDeleteSelection")
        delete.setToolTip(tr("从终端移除选中的日志行"))
        delete.setEnabled(valid_selection)
        delete.triggered.connect(self.delete_selection)
        copy = menu.addAction(icon("copy", color), tr("复制"))
        copy.setObjectName("logCopySelection")
        copy.setShortcut(QKeySequence.StandardKey.Copy)
        copy.setEnabled(valid_selection)
        copy.triggered.connect(self.view.copy)
        try:
            menu.exec(self.view.viewport().mapToGlobal(position))
        finally:
            menu.deleteLater()

    def retranslate(self):
        """Translate controls and known app messages; retain the raw log buffer."""
        self.title.setText(tr("运行终端"))
        self.count_label.setText(tr("{count} 条", count=len(self.records)))
        blocked = self.level.blockSignals(True)
        self.level.setItemText(0, tr("全部级别"))
        self.level.blockSignals(blocked)
        self.level.setMinimumWidth(self.level.ideal_width(minimum=100, include_all=True))
        self.level.setAccessibleName(tr("日志级别筛选"))
        self.search.setPlaceholderText(tr("搜索日志"))
        self.search.setAccessibleName(tr("搜索运行日志"))
        self.follow.setText(tr("跟随最新"))
        self.follow.setAccessibleName(tr("跟随最新"))
        self.view.setAccessibleName(tr("实时运行日志，可上下滚动和复制"))
        for button, source in self._buttons:
            button.setText(tr(source))
            button.setAccessibleName(tr(source))
        self._rebuild()

    def set_theme(self, tokens: dict):
        """Recolor syntax together with the whole application theme."""
        self._tokens = dict(tokens)
        self.level.set_theme(tokens)
        self.level.setMinimumWidth(self.level.ideal_width(minimum=100, include_all=True))
        self.highlighter.tokens = dict(tokens)
        self.highlighter.rehighlight()

    def _matches(self, record: tuple[str, str, str]) -> bool:
        """Apply level and plain substring search to a record."""
        stamp, level, message = record
        return (self.level.currentIndex() == 0 or level == self.level.currentText()) and (
            not self.search.text() or self.search.text().casefold() in
            (stamp + level + message + translate_text(message)).casefold())

    def append(self, level: str, message: str):
        """Append a log record while preserving a reader's scrollback position."""
        level = str(level).upper().replace("WARNING", "WARN")
        if level not in ("INFO", "WARN", "ERROR", "SUCCESS"):
            level = "INFO"
        message = re.sub(r"[\x00-\x08\x0b-\x1f\x7f]", " ", str(message))[:12000]
        record = (datetime.now().strftime("%H:%M:%S"), level, message)
        full = len(self.records) == self.records.maxlen
        self.records.append(record)
        if full:
            self._rebuild()
        elif self._matches(record):
            self._append_visible(self._format(record))
        self.count_label.setText(tr("{count} 条", count=len(self.records)))

    @staticmethod
    def _format(record: tuple[str, str, str], *, localized: bool = True) -> str:
        """Render a record into copyable terminal text."""
        message = translate_text(record[2]) if localized else record[2]
        return f"{record[0]}  [{record[1]}]  {message}"

    def _append_visible(self, text: str):
        """Use the document end without moving the user's selection or viewport."""
        self._appending = True
        bar = self.view.verticalScrollBar()
        previous = bar.value()
        cursor = QTextCursor(self.view.document())
        cursor.movePosition(QTextCursor.MoveOperation.End)
        if self.view.document().characterCount() > 1:
            cursor.insertBlock()
        cursor.insertText(text)
        if self.follow.isChecked():
            bar.setValue(bar.maximum())
        else:
            bar.setValue(previous)
        self._appending = False

    def _rebuild(self, *_args):
        """Refresh visible filtered records without clearing the underlying buffer."""
        self._appending = True
        previous = self.view.verticalScrollBar().value()
        horizontal = self.view.horizontalScrollBar().value()
        cursor = self.view.textCursor()
        positions = []
        for position in (cursor.anchor(), cursor.position()):
            probe = QTextCursor(self.view.document())
            probe.setPosition(position)
            positions.append((probe.blockNumber(), probe.positionInBlock()))
        self.view.setPlainText("\n".join(self._format(r) for r in self.records if self._matches(r)))
        restored = QTextCursor(self.view.document())
        for index, (number, column) in enumerate(positions):
            block = self.view.document().findBlockByNumber(number)
            if block.isValid():
                restored.setPosition(block.position() + min(column, max(0, block.length() - 1)),
                                     QTextCursor.MoveMode.MoveAnchor if index == 0 else QTextCursor.MoveMode.KeepAnchor)
        self.view.setTextCursor(restored)
        bar = self.view.verticalScrollBar()
        bar.setValue(bar.maximum() if self.follow.isChecked() else min(previous, bar.maximum()))
        self.view.horizontalScrollBar().setValue(horizontal)
        self._appending = False

    def _scrolled(self, value: int):
        """Manual scrollback switches off follow instead of snapping back down."""
        if not self._appending and value < self.view.verticalScrollBar().maximum() - 2:
            self.follow.setChecked(False)

    def _follow_changed(self, checked: bool):
        """An explicit follow action moves to the newest available log line."""
        if checked:
            self.view.verticalScrollBar().setValue(self.view.verticalScrollBar().maximum())

    def clear(self):
        """Clear only the in-memory terminal; existing log files remain intact."""
        self.records.clear()
        self.view.clear()
        self.count_label.setText(tr("{count} 条", count=0))

    def delete_selection(self):
        """Remove the selected terminal records, retaining filtered-out and on-disk logs."""
        cursor = self.view.textCursor()
        if not cursor.selectedText().strip():
            return
        document = self.view.document()
        first = document.findBlock(cursor.selectionStart()).blockNumber()
        last = document.findBlock(cursor.selectionEnd() - 1).blockNumber()
        # A multiline record spans several blocks. Account for old blocks the
        # editor trimmed at its block limit before mapping the selection.
        spans = [self._format(record).count("\n") + 1 if self._matches(record) else 0 for record in self.records]
        position = document.blockCount() - sum(spans)
        kept = []
        for record, span in zip(self.records, spans):
            if not span or position > last or position + span <= first:
                kept.append(record)
            position += span
        self.records.clear()
        self.records.extend(kept)
        cursor.setPosition(cursor.selectionStart())
        self.view.setTextCursor(cursor)
        self._rebuild()
        self.count_label.setText(tr("{count} 条", count=len(self.records)))

    def copy_logs(self):
        """Copy selected text when present, otherwise all visible log lines."""
        text = self.view.textCursor().selectedText().replace("\u2029", "\n") or self.view.toPlainText()
        QApplication.clipboard().setText(text)

    def save_to(self, path: Path):
        """Save all retained records as UTF-8 text independently of active filters."""
        Path(path).write_text("\n".join(self._format(r, localized=False) for r in self.records) + "\n", encoding="utf-8")

    def save_dialog(self):
        """Let the user choose a log file and surface filesystem failures inline."""
        name, _ = QFileDialog.getSaveFileName(self, tr("保存运行日志"), "JobsNetScoper.log", tr("日志文件 (*.log);;文本文件 (*.txt)"))
        if name:
            try:
                self.save_to(Path(name))
                self.append("SUCCESS", "日志已保存：" + name)
            except OSError as exc:
                self.append("ERROR", "日志保存失败：" + str(exc))
