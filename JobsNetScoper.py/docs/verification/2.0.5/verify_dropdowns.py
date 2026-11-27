"""Verify and capture actual Qt selectors with a documented virtual screen."""
from pathlib import Path
import json
import tempfile
import time
from unittest.mock import patch

from PySide6.QtCore import QPoint, QRect, Qt
from PySide6.QtGui import QPainter
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from netscope.gui.i18n import SUPPORTED_LANGUAGES
from netscope.gui.main import MainWindow
from netscope.gui.preferences import Preferences

ROOT = Path('/workspace/scratch/6a236219b044')
OUT = ROOT / 'JobsNetScoper.py/docs/verification/2.0.5'
FRAMES = ROOT / '.work/update-205/dropdown-frames'
OUT.mkdir(parents=True, exist_ok=True)
FRAMES.mkdir(parents=True, exist_ok=True)
app = QApplication([])
app.setQuitOnLastWindowClosed(False)
checks = []
frames = []

def wait(combo):
    expected = 'closed' if combo.popup_phase in ('closed','closing') else 'open'
    QTest.qWait(combo.ANIMATION_MS + 35)
    deadline = time.monotonic() + 1.2
    while combo.popup_phase != expected and time.monotonic() < deadline:
        QTest.qWait(15)
    app.processEvents()
    assert combo.popup_phase == expected, (expected,combo.popup_phase)

def capture(window):
    result = window.grab()
    painter = QPainter(result)
    try:
        for combo in (window.theme_combo, window.language_combo):
            if combo.popup.isVisible():
                at = combo.popup.mapToGlobal(QPoint()) - window.mapToGlobal(QPoint())
                painter.drawPixmap(at, combo.popup.grab())
    finally:
        painter.end()
    return result

def screenshot(window, combo, name):
    bottom = combo.popup.mapToGlobal(QPoint(0, combo.popup.height())).y() - window.mapToGlobal(QPoint()).y() + 18
    image = capture(window).copy(QRect(0, 0, window.width(), bottom))
    assert image.save(str(OUT / name))
    return image

with tempfile.TemporaryDirectory(prefix='JobsNetScoper-dropdown-check-') as directory:
    pref = Preferences(Path(directory) / 'config.json')
    pref.set('theme', 'light'); pref.set('language', 'zh_CN')
    window = MainWindow(pref, auto_refresh=False)
    window.move(20, 20); window.resize(1500, 980); window.show()
    app.processEvents()
    # Offscreen's default800px virtual screen is smaller than this test window.
    # Supply1920x1080 bounds explicitly; widgets/rows/fonts/animation are realQt.
    patches = [patch.object(combo, '_available_geometry', return_value=QRect(0, 0, 1920, 1080))
               for combo in (window.theme_combo, window.language_combo)]
    for active in patches: active.start()
    try:
        for theme in ('light', 'dark'):
            window.theme_combo.setCurrentIndex(window.theme_combo.findData(theme))
            for language in SUPPORTED_LANGUAGES:
                window.set_language(language, persist=False)
                app.processEvents()
                for name, combo in (('theme', window.theme_combo), ('language', window.language_combo)):
                    assert combo.font().pixelSize() == 18
                    assert combo.caption_content_width() <= combo.caption_rect().width()
                    combo.showPopup(); wait(combo)
                    assert combo.popup_phase == 'open'
                    anchor = combo.mapToGlobal(QPoint(0, combo.height() + combo.POPUP_GAP))
                    assert combo.popup.pos() == anchor, (language, theme, name, combo.popup.pos(), anchor)
                    assert combo._visible_rows == combo.count(), (language, theme, name, combo._visible_rows)
                    view = combo.popup.view
                    assert view.verticalScrollBar().maximum() == 0
                    for row in range(combo.count()):
                        index = combo.model().index(row, 0)
                        bounds = view.visualRect(index)
                        assert view.viewport().rect().contains(bounds), (language, theme, name, row, bounds)
                        icon_width = combo.iconSize().width() + combo.ICON_GAP if combo._popup_has_icons else 0
                        text_width = bounds.width() - 44 - icon_width
                        assert combo.fontMetrics().horizontalAdvance(combo.itemText(row)) <= text_width, (language, theme, name, row)
                    checks.append({'language':language,'theme':theme,'control':name,
                                   'anchor_below':True,'all_rows_visible':True,'text_fits':True,
                                   'rows':combo.count(),'button_width':combo.width(),'popup_height':combo.popup.height()})
                    if language in ('zh_CN', 'bo'):
                        shot = screenshot(window, combo, f'{name}-{language}-{theme}.png')
                        if language == 'zh_CN' and theme == 'light':
                            shot.save(str(ROOT / f'JobsNetScoper_2.0.5_{name}_dropdown.png'))
                    combo.hidePopup(); wait(combo)

        window.set_language('zh_CN', persist=False)
        window.theme_combo.setCurrentIndex(window.theme_combo.findData('light'))
        app.processEvents()
        assert window.theme_combo.width() < window.language_combo.width()

        # Use actual item click to verify deferred selection reaches MainWindow.
        combo = window.theme_combo
        combo.showPopup(); wait(combo)
        row = combo.findData('dark')
        QTest.mouseClick(combo.popup.view.viewport(), Qt.MouseButton.LeftButton,
                         pos=combo.popup.view.visualRect(combo.model().index(row,0)).center())
        wait(combo)
        assert combo.popup_phase == 'closed' and window.theme.mode == 'dark'
        assert pref.get('theme') == 'dark'
        combo.setCurrentIndex(combo.findData('light')); app.processEvents()
        combo = window.language_combo
        combo.showPopup(); wait(combo)
        row = combo.findData('ja')
        QTest.mouseClick(combo.popup.view.viewport(), Qt.MouseButton.LeftButton,
                         pos=combo.popup.view.visualRect(combo.model().index(row,0)).center())
        wait(combo)
        assert combo.popup_phase == 'closed' and window.language_choice == 'ja'
        assert pref.get('language') == 'ja'
        window.set_language('zh_CN', persist=False); app.processEvents()

        # Header reflow must keep an already-open selector attached to its button.
        combo = window.theme_combo
        combo.showPopup(); wait(combo)
        window.resize(1120, 760); app.processEvents(); QTest.qWait(40)
        if combo.popup_phase != 'closed':
            anchor = combo.mapToGlobal(QPoint(0, combo.height()+combo.POPUP_GAP))
            assert combo.popup.pos() == anchor, (combo.popup.pos(),anchor)
        combo.hidePopup(); wait(combo)
        window.resize(1500,980); app.processEvents()

        # A real fixed-top curtain recording. All frames retain the same crop.
        crop_left = max(0, window.theme_group.mapTo(window, QPoint()).x() - 32)
        combo = window.language_combo
        combo.showPopup(); wait(combo)
        bottom = combo.popup.mapToGlobal(QPoint(0, combo.popup.height())).y() - window.mapToGlobal(QPoint()).y() + 22
        crop = QRect(crop_left, 0, window.width()-crop_left, bottom)
        combo.hidePopup(); wait(combo)
        for name, combo in (('theme', window.theme_combo), ('language', window.language_combo)):
            for phase, count in (('idle',6),('opening',8),('open',14),('closing',8),('closed',8)):
                if phase == 'opening': combo.showPopup()
                elif phase == 'closing': combo.hidePopup()
                for _ in range(count):
                    QTest.qWait(30)
                    frame = capture(window).copy(crop)
                    path = FRAMES / f'{len(frames):03}.png'
                    assert frame.save(str(path))
                    frames.append({'frame':len(frames),'control':name,'requested_phase':phase,
                                   'actual_phase':combo.popup_phase,'height':combo.popup.height(),
                                   'visible':combo.popup.isVisible(),'top':combo.popup.y()})
        for name in ('theme','language'):
            group = [f for f in frames if f['control']==name]
            assert len({f['height'] for f in group if f['requested_phase']=='opening'}) > 2
            assert len({f['height'] for f in group if f['requested_phase']=='closing'}) > 2
            assert len({f['top'] for f in group if f['visible']}) == 1
        window.header.grab().save(str(OUT/'header-zh_CN-light.png'))
    finally:
        for active in reversed(patches): active.stop()
        window.close(); window.theme.deleteLater(); window.deleteLater()
        app.processEvents()

result={'checks':checks,'frames':frames,'network_used':False,'virtual_screen':[1920,1080],
        'source':'Real Qt widgets, actual mouse events and property animation; no network discovery',
        'selection_persisted':True,'reflow_anchor_checked':True}
(OUT/'dropdown-checks.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
print(json.dumps({'checks':len(checks),'actual_qt_frames':len(frames),'passed':True}))
