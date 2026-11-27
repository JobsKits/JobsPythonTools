from pathlib import Path
import json,tempfile
from unittest.mock import patch
from PySide6.QtCore import QPoint,Qt
from PySide6.QtGui import QPalette
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
from netscope.gui.connections import ConnectionDialog
from netscope.gui.theme import ThemeManager
from netscope.gui.preferences import Preferences
from netscope.gui.i18n import SUPPORTED_LANGUAGES,set_language,apply_language_font
root=Path('/workspace/scratch/6a236219b044')
out=root/'JobsNetScoper.py/docs/verification/2.0.5'
out.mkdir(parents=True,exist_ok=True)
app=QApplication([])
app.setQuitOnLastWindowClosed(False)
records=[]
with tempfile.TemporaryDirectory() as d:
    prefs=Preferences(Path(d)/'config.json')
    prefs.set('theme','light')
    tm=ThemeManager(app,prefs)
    with patch('netscope.gui.connections.platform.system',return_value='Darwin'),patch('netscope.gui.connections.open_connection_url',side_effect=AssertionError('No external connections during UI checks')):
        for theme in ('light','dark'):
            tm.set_mode(theme)
            for lang in SUPPORTED_LANGUAGES:
                set_language(lang);apply_language_font(app,lang)
                dialog=ConnectionDialog({'ip':'192.0.2.20','kind':'device','hostname':'UI preview · fixture device · no network'})
                dialog.share_edit.setText('Data')
                dialog.show();app.processEvents();QTest.qWait(20)
                button_top=dialog.buttons.geometry().top()
                note_bottom=dialog.service_note.geometry().bottom()
                assert button_top-note_bottom<=18,(lang,theme,'gap',button_top,note_bottom)
                assert dialog.close_button.geometry().left()<dialog.connect_button.geometry().left()
                assert dialog.close_button.height()==dialog.connect_button.height()
                assert dialog.close_button.palette().color(QPalette.ColorRole.ButtonText).name()=='#ffffff'
                assert all(c.font().pixelSize()==18 for c in (dialog.address_view,dialog.protocol_combo,dialog.share_edit,dialog.target_view,dialog.close_button,dialog.connect_button))
                assert dialog.device_title.font().pixelSize()==22
                for w in (dialog.address_view,dialog.protocol_combo,dialog.share_edit,dialog.target_view,dialog.close_button,dialog.connect_button,dialog.service_note):
                    assert w.visibleRegion().boundingRect()==w.rect(),(lang,theme,'clipped',w.objectName(),w.rect(),w.visibleRegion().boundingRect())
                normal_height=dialog.height()
                dialog.share_edit.setText('../Data');app.processEvents();QTest.qWait(10)
                assert dialog.status.isVisible()
                assert dialog.status.visibleRegion().boundingRect()==dialog.status.rect()
                dialog.share_edit.setText('Data');app.processEvents();QTest.qWait(10)
                assert not dialog.status.isVisible()
                assert dialog.height()==normal_height,(theme,lang,normal_height,dialog.height())
                path=out/f'connection-{lang}-{theme}.png'
                dialog.grab().save(str(path))
                if lang=='zh_CN' and theme=='light':
                    dialog.grab().save(str(root/'JobsNetScoper_2.0.5_connection.png'))
                records.append({'language':lang,'theme':theme,'size':[dialog.width(),dialog.height()],'font_px':18,'title_px':22,'button_order':'close-left/connect-right','button_gap_from_note':button_top-note_bottom,'close_color':'#bf3343','close_text':'#ffffff','source':'actual Qt, fixture device, no network'})
                dialog.close();dialog.deleteLater();app.processEvents()
    tm.deleteLater();app.processEvents()
(out/'connection-ui-checks.json').write_text(json.dumps(records,ensure_ascii=False,indent=2)+'\n')
print(json.dumps({'checks':len(records),'ok':True}))
