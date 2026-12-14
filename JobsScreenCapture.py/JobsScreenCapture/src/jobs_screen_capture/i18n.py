"""Desktop language preferences, UI translations, and offline language icons."""

import sys
from functools import lru_cache

from PySide6.QtCore import (
    QCoreApplication,
    QEvent,
    QLibraryInfo,
    QLocale,
    QObject,
    QPointF,
    Qt,
    QTranslator,
    Signal,
)
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap, QPolygonF

LANGUAGES = (
    ("system", "跟随系统"),
    ("zh-Hans", "简体中文"),
    ("zh-Hant", "繁體中文"),
    ("bo", "བོད་ཡིག"),
    ("en", "English"),
    ("ja", "日本語"),
    ("fr", "Français"),
    ("es", "Español"),
    ("de", "Deutsch"),
    ("ru", "Русский"),
    ("ko", "한국어"),
)
_DEFAULT = "zh-Hans"
_CODES = dict(LANGUAGES)
_PREFERENCE = "appearance/language"
_QT_LOCALES = {"zh-Hans": "zh_CN", "zh-Hant": "zh_TW"}
_settings = None
_choice = _DEFAULT
_resolved = _DEFAULT
_events = None
_translator = None


# Columns follow LANGUAGES, omitting the system option and retaining Simplified Chinese as the key.
_CATALOG = r"""
语言|語言|སྐད་ཡིག|Language|言語|Langue|Idioma|Sprache|Язык|언어
跟随系统|跟隨系統|མ་ལག་ལྟར།|Follow system|システムに合わせる|Suivre le système|Seguir el sistema|Systemeinstellung|Как в системе|시스템 설정 따르기
截图|截圖|བརྙན་ཡོལ་པར་ལེན།|Screenshot|スクリーンショット|Capture d’écran|Captura de pantalla|Bildschirmfoto|Снимок экрана|스크린샷
录制（带声音）|錄製（含聲音）|སྒྲ་བཅས་ཕབ་ལེན།|Record with sound|録画（音声あり）|Enregistrer avec le son|Grabar con sonido|Mit Ton aufnehmen|Запись со звуком|소리와 함께 녹화
录制（不带声音）|錄製（無聲音）|སྒྲ་མེད་ཕབ་ལེན།|Record without sound|録画（音声なし）|Enregistrer sans le son|Grabar sin sonido|Ohne Ton aufnehmen|Запись без звука|소리 없이 녹화
选择选区用途。|選擇選取區域的用途。|བདམས་པའི་ས་ཁོངས་ཀྱི་བྱ་བ་འདེམས།|Choose what to do with the selection.|選択範囲の操作を選んでください。|Choisissez quoi faire de la zone sélectionnée.|Elige qué hacer con la zona seleccionada.|Aktion für den ausgewählten Bereich wählen.|Выберите действие для выделенной области.|선택 영역에서 수행할 작업을 고르세요.
选区用途|選取區域用途|བདམས་པའི་ས་ཁོངས་ཀྱི་བྱ་བ།|Selection action|選択範囲の操作|Action pour la zone|Acción para la selección|Aktion für den Bereich|Действие для области|선택 영역 작업
取消|取消|མེད་པར་བཟོ།|Cancel|キャンセル|Annuler|Cancelar|Abbrechen|Отмена|취소
保存|儲存|ཉར།|Save|保存|Enregistrer|Guardar|Speichern|Сохранить|저장
保存…|儲存…|ཉར།…|Save…|保存…|Enregistrer…|Guardar…|Speichern…|Сохранить…|저장…
恢复默认|恢復預設值|སྔོན་སྒྲིག་སླར་གསོ།|Restore defaults|既定値に戻す|Rétablir les réglages par défaut|Restaurar valores predeterminados|Standardeinstellungen wiederherstellen|Восстановить по умолчанию|기본값 복원
请先完成当前框选或录制。|請先完成目前的框選或錄製。|ད་ལྟའི་འདེམས་པའམ་ཕབ་ལེན་སྔོན་ལ་ཚར་དགོས།|Finish the current selection or recording first.|現在の範囲選択または録画を先に完了してください。|Terminez d’abord la sélection ou l’enregistrement en cours.|Termina primero la selección o la grabación actual.|Schließen Sie zuerst die aktuelle Auswahl oder Aufnahme ab.|Сначала завершите текущее выделение или запись.|현재 선택이나 녹화를 먼저 완료하세요.
使用 {modifiers} 和一个字母或数字。|使用 {modifiers} 和一個字母或數字。|{modifiers} དང་ཡི་གེའམ་ཨང་ཀི་གཅིག་སྤྱོད།|Use {modifiers} with one letter or digit.|{modifiers} と英字または数字を 1 つ使ってください。|Utilisez {modifiers} avec une lettre ou un chiffre.|Usa {modifiers} con una letra o un número.|Verwenden Sie {modifiers} mit einem Buchstaben oder einer Ziffer.|Используйте {modifiers} с одной буквой или цифрой.|{modifiers}와 문자 또는 숫자 하나를 사용하세요.
快捷键设置…|快速鍵設定…|མྱུར་མཐེབ་སྒྲིག་སྟངས།…|Keyboard shortcuts…|キーボードショートカット…|Raccourcis clavier…|Atajos de teclado…|Tastenkürzel…|Сочетания клавиш…|단축키 설정…
快捷键设置|快速鍵設定|མྱུར་མཐེབ་སྒྲིག་སྟངས།|Keyboard shortcuts|キーボードショートカット|Raccourcis clavier|Atajos de teclado|Tastenkürzel|Сочетания клавиш|단축키 설정
全局快捷键|全域快速鍵|སྤྱི་ཁྱབ་མྱུར་མཐེབ།|Global shortcuts|グローバルショートカット|Raccourcis globaux|Atajos globales|Globale Tastenkürzel|Глобальные сочетания клавиш|전역 단축키
无法初始化全局快捷键|無法初始化全域快速鍵|སྤྱི་ཁྱབ་མྱུར་མཐེབ་འགོ་འཛུགས་མ་ཐུབ།|Could not initialize global shortcuts|グローバルショートカットを初期化できません|Impossible d’initialiser les raccourcis globaux|No se pudieron inicializar los atajos globales|Globale Tastenkürzel konnten nicht initialisiert werden|Не удалось включить глобальные сочетания клавиш|전역 단축키를 초기화할 수 없습니다
全局快捷键不可用|全域快速鍵無法使用|སྤྱི་ཁྱབ་མྱུར་མཐེབ་སྤྱོད་མི་ཐུབ།|Global shortcuts unavailable|グローバルショートカットを使用できません|Raccourcis globaux indisponibles|Atajos globales no disponibles|Globale Tastenkürzel nicht verfügbar|Глобальные сочетания клавиш недоступны|전역 단축키를 사용할 수 없습니다
每项功能需要使用不同的快捷键。|每項功能須使用不同的快速鍵。|བྱ་བ་རེ་རེར་མྱུར་མཐེབ་མི་འདྲ་བ་དགོས།|Assign a different shortcut to each action.|各操作に異なるショートカットを割り当ててください。|Attribuez un raccourci différent à chaque action.|Asigna un atajo distinto a cada acción.|Verwenden Sie für jede Aktion ein eigenes Tastenkürzel.|Назначьте отдельное сочетание для каждого действия.|작업마다 다른 단축키를 지정하세요.
当前桌面会话没有可用的全局快捷键服务。|目前桌面工作階段沒有可用的全域快速鍵服務。|ད་ལྟའི་མདུན་ངོས་ལ་སྤྱི་ཁྱབ་མྱུར་མཐེབ་ཀྱི་ཞབས་ཞུ་མེད།|Global shortcuts are unavailable in this desktop session.|このデスクトップセッションではグローバルショートカットを使用できません。|Les raccourcis globaux sont indisponibles dans cette session.|Los atajos globales no están disponibles en esta sesión.|In dieser Desktopsitzung sind globale Tastenkürzel nicht verfügbar.|Глобальные сочетания недоступны в этом сеансе.|현재 데스크톱 세션에서 전역 단축키를 사용할 수 없습니다.
录屏保存位置|錄影儲存位置|ཕབ་ལེན་ཉར་ས།|Save recording to|録画の保存先|Enregistrer la vidéo dans|Guardar grabación en|Aufnahme speichern unter|Сохранение записи|녹화 저장 위치
录屏保存目录|錄影儲存資料夾|ཕབ་ལེན་ཉར་སའི་སྣོད་ཐོ།|Recording folder|録画の保存フォルダー|Dossier de la vidéo|Carpeta de grabación|Aufnahmeordner|Папка записи|녹화 폴더
浏览…|瀏覽…|བལྟ།…|Browse…|参照…|Parcourir…|Examinar…|Durchsuchen…|Обзор…|찾아보기…
输入保存目录，直接按回车保存到系统桌面。|輸入儲存資料夾，直接按 Enter 儲存到系統桌面。|ཉར་སའི་སྣོད་ཐོ་འཇུག་པའམ Enter མནན་ནས་མདུན་ངོས་སུ་ཉར།|Enter a folder or press Enter to save to the Desktop.|フォルダーを入力するか、Enter でデスクトップに保存します。|Indiquez un dossier ou appuyez sur Entrée pour utiliser le Bureau.|Introduce una carpeta o pulsa Intro para guardar en el escritorio.|Geben Sie einen Ordner ein oder drücken Sie die Eingabetaste für den Schreibtisch.|Введите папку или нажмите Enter для сохранения на рабочем столе.|폴더를 입력하거나 Enter를 눌러 바탕 화면에 저장하세요.
开始倒计时|開始倒數|ལྡོག་གྲངས་འགོ་འཛུགས།|Start countdown|カウントダウン開始|Lancer le compte à rebours|Iniciar cuenta atrás|Countdown starten|Начать отсчёт|카운트다운 시작
选择录屏保存目录|選擇錄影儲存資料夾|ཕབ་ལེན་ཉར་སའི་སྣོད་ཐོ་འདེམས།|Choose a recording folder|録画の保存フォルダーを選択|Choisir le dossier de la vidéo|Elegir carpeta de grabación|Aufnahmeordner auswählen|Выбор папки для записи|녹화 폴더 선택
找不到系统桌面。请手动选择一个目录。|找不到系統桌面。請手動選擇資料夾。|མདུན་ངོས་མ་རྙེད། སྣོད་ཐོ་ཞིག་འདེམས།|The Desktop was not found. Choose a folder.|デスクトップが見つかりません。フォルダーを選択してください。|Le Bureau est introuvable. Choisissez un dossier.|No se encontró el escritorio. Elige una carpeta.|Der Schreibtisch wurde nicht gefunden. Wählen Sie einen Ordner.|Рабочий стол не найден. Выберите папку.|바탕 화면을 찾을 수 없습니다. 폴더를 선택하세요.
请选择一个已存在的绝对路径。|請選擇已存在的絕對路徑。|ཡོད་བཞིན་པའི་ལམ་ཆ་ཚང་ཞིག་འདེམས།|Choose the full path of an existing folder.|既存のフォルダーの絶対パスを選択してください。|Choisissez le chemin absolu d’un dossier existant.|Elige la ruta absoluta de una carpeta existente.|Wählen Sie den vollständigen Pfad eines vorhandenen Ordners.|Укажите полный путь к существующей папке.|기존 폴더의 절대 경로를 선택하세요.
无法使用这个目录|無法使用此資料夾|སྣོད་ཐོ་འདི་སྤྱོད་མི་ཐུབ།|Folder unavailable|フォルダーを使用できません|Dossier inutilisable|No se puede usar la carpeta|Ordner nicht verwendbar|Папка недоступна|폴더를 사용할 수 없습니다
停止录屏并保存|停止錄影並儲存|ཕབ་ལེན་མཚམས་བཞག་ནས་ཉར།|Stop and save recording|録画を停止して保存|Arrêter et enregistrer la vidéo|Detener y guardar la grabación|Aufnahme stoppen und speichern|Остановить и сохранить запись|녹화 중지 및 저장
从剪贴板贴图|從剪貼簿貼圖|འདྲ་བཤུ་ངོས་ནས་པར་སྦྱོར།|Pin from clipboard|クリップボードから貼り付け|Épingler depuis le presse-papiers|Fijar desde el portapapeles|Aus der Zwischenablage anheften|Закрепить из буфера обмена|클립보드에서 고정
屏幕贴图|螢幕貼圖|བརྙན་ཡོལ་གྱི་པར་སྦྱོར།|Pinned images|画面に貼り付けた画像|Images épinglées|Imágenes fijadas|Angeheftete Bilder|Закреплённые изображения|화면에 고정된 이미지
显示当前组贴图|顯示目前群組貼圖|ད་ལྟའི་ཚོགས་པའི་པར་སྟོན།|Show current group|現在のグループを表示|Afficher le groupe actuel|Mostrar el grupo actual|Aktuelle Gruppe anzeigen|Показать текущую группу|현재 그룹 표시
隐藏当前组贴图|隱藏目前群組貼圖|ད་ལྟའི་ཚོགས་པའི་པར་སྦ།|Hide current group|現在のグループを隠す|Masquer le groupe actuel|Ocultar el grupo actual|Aktuelle Gruppe ausblenden|Скрыть текущую группу|현재 그룹 숨기기
关闭当前组贴图|關閉目前群組貼圖|ད་ལྟའི་ཚོགས་པའི་པར་ཁ་རྒྱག|Close current group|現在のグループを閉じる|Fermer le groupe actuel|Cerrar el grupo actual|Aktuelle Gruppe schließen|Закрыть текущую группу|현재 그룹 닫기
切换贴图组|切換貼圖群組|པར་གྱི་ཚོགས་པ་བརྗེ།|Switch image group|画像グループを切り替え|Changer de groupe d’images|Cambiar grupo de imágenes|Bildgruppe wechseln|Сменить группу изображений|이미지 그룹 전환
新建贴图组…|新增貼圖群組…|པར་ཚོགས་གསར་བཟོ།…|New image group…|新規画像グループ…|Nouveau groupe d’images…|Nuevo grupo de imágenes…|Neue Bildgruppe…|Новая группа изображений…|새 이미지 그룹…
新建贴图组|新增貼圖群組|པར་ཚོགས་གསར་བཟོ།|New image group|新規画像グループ|Nouveau groupe d’images|Nuevo grupo de imágenes|Neue Bildgruppe|Новая группа изображений|새 이미지 그룹
组名称|群組名稱|ཚོགས་པའི་མིང་།|Group name|グループ名|Nom du groupe|Nombre del grupo|Gruppenname|Название группы|그룹 이름
退出时保留贴图|結束時保留貼圖|ཕྱིར་འཐོན་སྐབས་པར་ཉར།|Keep pinned images on quit|終了時に貼り付けた画像を保持|Conserver les images épinglées à la fermeture|Conservar las imágenes fijadas al salir|Angeheftete Bilder beim Beenden behalten|Сохранять закреплённые изображения при выходе|종료 시 고정 이미지 유지
截图历史|截圖記錄|བརྙན་ཡོལ་པར་གྱི་ཟིན་ཐོ།|Screenshot history|スクリーンショット履歴|Historique des captures|Historial de capturas|Bildschirmfoto-Verlauf|История снимков экрана|스크린샷 기록
本次会话尚无截图|此工作階段沒有截圖|ཐེངས་འདིར་བརྙན་ཡོལ་པར་མེད།|No screenshots in this session|このセッションにスクリーンショットはありません|Aucune capture dans cette session|No hay capturas en esta sesión|Keine Bildschirmfotos in dieser Sitzung|В этом сеансе нет снимков|이 세션에 스크린샷이 없습니다
清空本次历史|清除此工作階段的記錄|ཐེངས་འདིའི་ཟིན་ཐོ་གཙང་བཟོ།|Clear session history|このセッションの履歴を消去|Effacer l’historique de la session|Borrar el historial de esta sesión|Sitzungsverlauf löschen|Очистить историю сеанса|세션 기록 지우기
退出|結束|ཕྱིར་འཐོན།|Quit|終了|Quitter|Salir|Beenden|Выход|종료
无法获取屏幕|無法取得螢幕畫面|བརྙན་ཡོལ་གྱི་པར་ལེན་མ་ཐུབ།|Could not capture the screen|画面を取得できません|Impossible de capturer l’écran|No se pudo capturar la pantalla|Bildschirm konnte nicht erfasst werden|Не удалось захватить экран|화면을 캡처할 수 없습니다
需要屏幕录制权限|需要螢幕錄製權限|བརྙན་ཡོལ་ཕབ་ལེན་གྱི་ཆོག་མཆན་དགོས།|Screen recording permission required|画面収録の権限が必要です|Autorisation d’enregistrement de l’écran requise|Se necesita permiso para grabar la pantalla|Berechtigung zur Bildschirmaufnahme erforderlich|Требуется разрешение на запись экрана|화면 녹화 권한 필요
请在「系统设置 → 隐私与安全性 → 屏幕与系统音频录制」允许启动本程序的应用，然后重新启动 Jobs Screen Capture。|請在「系統設定 → 隱私權與安全性 → 螢幕與系統音訊錄製」授權啟動本程式的應用程式，然後重新啟動 Jobs Screen Capture。|མ་ལག་སྒྲིག་སྟངས་ཀྱི་སྒེར་གསང་དང་བདེ་སྲུང་ནང་བརྙན་ཡོལ་དང་མ་ལག་གི་སྒྲ་ཕབ་ལེན་ཆོག་མཆན་སྟེར་ནས Jobs Screen Capture བསྐྱར་དུ་སྒོ་ཕྱེ།|Allow the app that launched Jobs Screen Capture in System Settings → Privacy & Security → Screen & System Audio Recording, then reopen Jobs Screen Capture.|「システム設定 → プライバシーとセキュリティ → 画面とシステムオーディオの録音」で起動元アプリを許可し、Jobs Screen Capture を再起動してください。|Dans Réglages Système → Confidentialité et sécurité → Enregistrement de l’écran et de l’audio système, autorisez l’application de lancement, puis rouvrez Jobs Screen Capture.|Autoriza la aplicación de inicio en Ajustes del Sistema → Privacidad y seguridad → Grabación de pantalla y audio del sistema y vuelve a abrir Jobs Screen Capture.|Erlauben Sie die startende App unter Systemeinstellungen → Datenschutz & Sicherheit → Bildschirm- und Systemaudioaufnahme und öffnen Sie Jobs Screen Capture erneut.|Разрешите приложение запуска в «Системные настройки → Конфиденциальность и безопасность → Запись экрана и системного звука» и перезапустите Jobs Screen Capture.|시스템 설정 → 개인정보 보호 및 보안 → 화면 및 시스템 오디오 녹화에서 실행을 시작한 앱을 허용한 뒤 Jobs Screen Capture를 다시 여세요.
剪贴板没有可贴出的内容|剪貼簿沒有可貼上的內容|འདྲ་བཤུ་ངོས་སུ་སྦྱར་རྒྱུ་མེད།|Nothing to pin from the clipboard|クリップボードに貼り付けられる内容がありません|Le presse-papiers ne contient rien à épingler|No hay nada que fijar en el portapapeles|Die Zwischenablage enthält nichts zum Anheften|В буфере обмена нечего закрепить|클립보드에 고정할 내용이 없습니다
先复制图片、文字、颜色值或图片文件。|先複製圖片、文字、色碼或圖片檔案。|པར་དང་ཡི་གེ ཚོན་མདོག་གམ་པར་ཡིག་སྔོན་ལ་འདྲ་བཤུ་བྱོས།|Copy an image, text, a color value, or an image file first.|先に画像、テキスト、色の値、または画像ファイルをコピーしてください。|Copiez d’abord une image, du texte, une couleur ou un fichier image.|Copia primero una imagen, texto, un valor de color o un archivo de imagen.|Kopieren Sie zuerst ein Bild, Text, einen Farbwert oder eine Bilddatei.|Сначала скопируйте изображение, текст, код цвета или файл изображения.|먼저 이미지, 텍스트, 색상값 또는 이미지 파일을 복사하세요.
默认|預設|སྔོན་སྒྲིག|Default|既定|Par défaut|Predeterminado|Standard|По умолчанию|기본
无法清除贴图备份|無法清除貼圖備份|པར་གྱི་གྲབས་ཉར་སུབ་མ་ཐུབ།|Could not remove the pinned image backup|貼り付け画像のバックアップを削除できません|Impossible de supprimer la sauvegarde des images épinglées|No se pudo eliminar la copia de las imágenes fijadas|Sicherung der angehefteten Bilder konnte nicht gelöscht werden|Не удалось удалить копию закреплённых изображений|고정 이미지 백업을 지울 수 없습니다
无法恢复部分贴图|無法還原部分貼圖|པར་ཁ་ཤས་སླར་གསོ་མ་ཐུབ།|Some pinned images could not be restored|一部の貼り付け画像を復元できません|Certaines images épinglées n’ont pas pu être restaurées|No se pudieron restaurar algunas imágenes fijadas|Einige angeheftete Bilder konnten nicht wiederhergestellt werden|Не удалось восстановить некоторые закреплённые изображения|일부 고정 이미지를 복원할 수 없습니다
无法备份贴图|無法備份貼圖|པར་གྲབས་ཉར་བྱེད་མ་ཐུབ།|Could not back up pinned images|貼り付け画像をバックアップできません|Impossible de sauvegarder les images épinglées|No se pudo hacer una copia de las imágenes fijadas|Angeheftete Bilder konnten nicht gesichert werden|Не удалось создать копию закреплённых изображений|고정 이미지를 백업할 수 없습니다
Esc 快捷键不可用|無法使用 Esc 快速鍵|Esc མྱུར་མཐེབ་སྤྱོད་མི་ཐུབ།|Esc shortcut unavailable|Esc ショートカットを使用できません|Raccourci Échap indisponible|Atajo Esc no disponible|Esc-Tastenkürzel nicht verfügbar|Клавиша Esc недоступна|Esc 단축키를 사용할 수 없습니다
录屏可从托盘菜单停止。|可從系統匣選單停止錄影。|མདུན་ངོས་ཀྱི་འདེམས་བྱང་ནས་ཕབ་ལེན་མཚམས་འཇོག་ཐུབ།|Stop recording from the tray menu.|トレイメニューから録画を停止できます。|Arrêtez l’enregistrement depuis le menu de la zone de notification.|Detén la grabación desde el menú de la bandeja del sistema.|Stoppen Sie die Aufnahme über das Infobereichsmenü.|Остановите запись из меню в области уведомлений.|트레이 메뉴에서 녹화를 중지할 수 있습니다.
无法开始录屏|無法開始錄影|ཕབ་ལེན་འགོ་འཛུགས་མ་ཐུབ།|Could not start recording|録画を開始できません|Impossible de lancer l’enregistrement|No se pudo iniciar la grabación|Aufnahme konnte nicht gestartet werden|Не удалось начать запись|녹화를 시작할 수 없습니다
录屏显示器已断开。|錄影的顯示器已中斷連線。|ཕབ་ལེན་གྱི་བརྙན་ཡོལ་མཐུད་མཚམས་ཆད།|The display being recorded was disconnected.|録画対象のディスプレイが切断されました。|L’écran enregistré a été déconnecté.|La pantalla que se estaba grabando se desconectó.|Der aufgenommene Bildschirm wurde getrennt.|Записываемый дисплей отключён.|녹화 중인 디스플레이의 연결이 끊어졌습니다.
录屏已中断|錄影已中斷|ཕབ་ལེན་བར་ཆད་བྱུང་།|Recording interrupted|録画が中断されました|Enregistrement interrompu|Grabación interrumpida|Aufnahme unterbrochen|Запись прервана|녹화가 중단되었습니다
录屏已保存|錄影已儲存|ཕབ་ལེན་ཉར་ཚར།|Recording saved|録画を保存しました|Vidéo enregistrée|Grabación guardada|Aufnahme gespeichert|Запись сохранена|녹화가 저장되었습니다
无法保存录屏|無法儲存錄影|ཕབ་ལེན་ཉར་མ་ཐུབ།|Could not save the recording|録画を保存できません|Impossible d’enregistrer la vidéo|No se pudo guardar la grabación|Aufnahme konnte nicht gespeichert werden|Не удалось сохранить запись|녹화를 저장할 수 없습니다
正在录屏|正在錄影|ཕབ་ལེན་བཞིན་པ།|Recording|録画中|Enregistrement en cours|Grabando|Aufnahme läuft|Идёт запись|녹화 중
正在保存|正在儲存|ཉར་བཞིན་པ།|Saving|保存中|Enregistrement du fichier|Guardando|Wird gespeichert|Сохранение|저장 중
请在 MacOS 或 WindowsOS 桌面会话运行。|請在 MacOS 或 WindowsOS 桌面工作階段執行。|MacOS ཡང་ན WindowsOS མདུན་ངོས་ནས་འཁོར་སྤྱོད་བྱོས།|Run this app in a MacOS or WindowsOS desktop session.|MacOS または WindowsOS のデスクトップセッションで実行してください。|Lancez cette application dans une session de bureau MacOS ou WindowsOS.|Ejecuta la aplicación en una sesión de escritorio de MacOS o WindowsOS.|Starten Sie die App in einer MacOS- oder WindowsOS-Desktopsitzung.|Запустите приложение в сеансе MacOS или WindowsOS.|MacOS 또는 WindowsOS 데스크톱 세션에서 실행하세요.
当前桌面会话无法使用系统托盘。|目前桌面工作階段無法使用系統匣。|ད་ལྟའི་མདུན་ངོས་ཀྱི་མ་ལག་འདེམས་བྱང་སྤྱོད་མི་ཐུབ།|The system tray is unavailable in this desktop session.|このデスクトップセッションではシステムトレイを使用できません。|La zone de notification est indisponible dans cette session.|La bandeja del sistema no está disponible en esta sesión.|Der Infobereich ist in dieser Desktopsitzung nicht verfügbar.|Область уведомлений недоступна в этом сеансе.|현재 데스크톱 세션에서 시스템 트레이를 사용할 수 없습니다.
已有一个实例正在启动或退出。|已有一個執行個體正在啟動或結束。|མཉེན་ཆས་ཞིག་སྒོ་འབྱེད་དམ་ཁ་རྒྱག་བཞིན་པ།|Another instance is starting or quitting.|別のインスタンスが起動中または終了中です。|Une autre instance se lance ou se ferme.|Hay otra instancia iniciándose o cerrándose.|Eine andere Instanz wird gestartet oder beendet.|Другой экземпляр запускается или закрывается.|다른 인스턴스가 시작되거나 종료되고 있습니다.
{shortcuts}。请在菜单设置中改键，或从菜单启动。|{shortcuts}。請在選單設定中更改快速鍵，或從選單啟動。|{shortcuts} འདེམས་བྱང་ནས་མྱུར་མཐེབ་བརྗེའམ་བྱ་བ་འགོ་འཛུགས་བྱོས།|{shortcuts}. Change the shortcuts in the menu settings, or run the actions from the menu.|{shortcuts}。メニューの設定で変更するか、メニューから操作してください。|{shortcuts}. Modifiez les raccourcis dans les réglages du menu ou lancez les actions depuis le menu.|{shortcuts}. Cambia los atajos en los ajustes del menú o ejecuta las acciones desde el menú.|{shortcuts}. Ändern Sie die Tastenkürzel in den Menüeinstellungen oder verwenden Sie das Menü.|{shortcuts}. Измените сочетания в настройках меню или запускайте действия из меню.|{shortcuts}. 메뉴 설정에서 단축키를 바꾸거나 메뉴에서 작업을 실행하세요.
{shortcut} 无法注册，可能被其它应用占用。|無法註冊 {shortcut}，可能已由其他應用程式使用。|{shortcut} ཐོ་འགོད་མ་ཐུབ། མཉེན་ཆས་གཞན་གྱིས་སྤྱོད་བཞིན་ཡོད་སྲིད།|Could not register {shortcut}. Another app may be using it.|{shortcut} を登録できません。他のアプリが使用している可能性があります。|Impossible d’enregistrer {shortcut}. Une autre application l’utilise peut-être.|No se pudo registrar {shortcut}. Es posible que otra aplicación lo esté usando.|{shortcut} konnte nicht registriert werden. Möglicherweise verwendet eine andere App das Kürzel.|Не удалось зарегистрировать {shortcut}. Возможно, сочетание занято другим приложением.|{shortcut}을(를) 등록할 수 없습니다. 다른 앱에서 사용 중일 수 있습니다.
确定|確定|གཏན་འཁེལ།|OK|OK|OK|Aceptar|OK|ОК|확인
选区所在的显示器已断开，或系统未返回屏幕画面。|選取區域所在的顯示器已中斷連線，或系統未傳回螢幕畫面。|བརྙན་ཡོལ་མཐུད་མཚམས་ཆད་པའམ་མ་ལག་གིས་པར་མ་སྤྲད།|The display was disconnected or the system did not provide an image.|ディスプレイが切断されたか、システムから画像を取得できませんでした。|L’écran a été déconnecté ou le système n’a pas fourni d’image.|La pantalla se desconectó o el sistema no proporcionó una imagen.|Der Bildschirm wurde getrennt oder das System lieferte kein Bild.|Экран отключён или система не предоставила изображение.|디스플레이 연결이 끊겼거나 시스템에서 화면 이미지를 제공하지 않았습니다.
选区过大，无法分配截图空间。|選取區域過大，無法配置截圖空間。|བདམས་པའི་ས་ཁོངས་ཆེ་དྲགས་པས་པར་ཉར་ས་མི་འདང་།|The selection is too large to allocate a screenshot.|選択範囲が大きすぎて画像を作成できません。|La zone est trop grande pour créer une capture.|La selección es demasiado grande para crear una captura.|Der Bereich ist zu groß für ein Bildschirmfoto.|Область слишком велика для создания снимка.|선택 영역이 너무 커서 스크린샷을 만들 수 없습니다.
无法捕获显示器「{name}」的画面。|無法擷取顯示器「{name}」的畫面。|བརྙན་ཡོལ་{name} གི་པར་ལེན་མ་ཐུབ།|Could not capture the display “{name}”.|ディスプレイ「{name}」の画面を取得できません。|Impossible de capturer l’écran « {name} ».|No se pudo capturar la pantalla «{name}».|Der Bildschirm „{name}“ konnte nicht erfasst werden.|Не удалось захватить экран «{name}».|‘{name}’ 디스플레이의 화면을 캡처할 수 없습니다.
系统未返回可用的屏幕画面。请检查录屏权限或显示器连接。|系統未傳回可用的螢幕畫面。請檢查錄影權限或顯示器連線。|མ་ལག་གིས་བརྙན་ཡོལ་པར་མ་སྤྲད། ཆོག་མཆན་དང་བརྙན་ཡོལ་གྱི་མཐུད་ཁ་ཞིབ་བཤེར་བྱོས།|No screen image was available. Check recording permissions and display connections.|画面を取得できません。画面収録の権限とディスプレイ接続を確認してください。|Aucune image reçue. Vérifiez les autorisations de capture et la connexion de l’écran.|No se recibió ninguna imagen. Comprueba los permisos y la conexión de la pantalla.|Kein Bildschirmbild verfügbar. Prüfen Sie Berechtigungen und Bildschirmverbindungen.|Изображение недоступно. Проверьте разрешения и подключение экрана.|화면 이미지를 얻지 못했습니다. 녹화 권한과 디스플레이 연결을 확인하세요.
框选屏幕区域|框選螢幕區域|བརྙན་ཡོལ་གྱི་ས་ཁོངས་འདེམས།|Select a screen region|画面範囲を選択|Sélectionner une zone de l’écran|Seleccionar una zona de la pantalla|Bildschirmbereich auswählen|Выбор области экрана|화면 영역 선택
选区像素尺寸|選取區域像素尺寸|བདམས་པའི་ས་ཁོངས་ཀྱི་པར་རྡུལ་ཆེ་ཆུང་།|Selection size in pixels|選択範囲のピクセル寸法|Dimensions de la zone en pixels|Tamaño de la selección en píxeles|Auswahlgröße in Pixeln|Размер области в пикселях|선택 영역 픽셀 크기
下一步|下一步|གོམ་པ་རྗེས་མ།|Continue|次へ|Continuer|Continuar|Weiter|Далее|다음
拖动框选屏幕区域   ·   A 当前屏   ·   Esc 取消   ·   C 复制色值|拖曳框選螢幕區域   ·   A 目前螢幕   ·   Esc 取消   ·   C 複製色碼|ས་ཁོངས་འདེམས།   ·   A ད་ལྟའི་བརྙན་ཡོལ།   ·   Esc མེད་པར་བཟོ།   ·   C ཚོན་མདོག་འདྲ་བཤུ།|Drag to select   ·   A Current display   ·   Esc Cancel   ·   C Copy color|ドラッグで選択   ·   A 現在の画面   ·   Esc キャンセル   ·   C 色をコピー|Glissez pour sélectionner   ·   A Écran actuel   ·   Échap Annuler   ·   C Copier la couleur|Arrastra para seleccionar   ·   A Pantalla actual   ·   Esc Cancelar   ·   C Copiar color|Ziehen zum Auswählen   ·   A Aktueller Bildschirm   ·   Esc Abbrechen   ·   C Farbe kopieren|Выделите область   ·   A Текущий экран   ·   Esc Отмена   ·   C Копировать цвет|드래그하여 선택   ·   A 현재 화면   ·   Esc 취소   ·   C 색상 복사
录屏倒计时|錄影倒數|ཕབ་ལེན་གྱི་ལྡོག་གྲངས།|Recording countdown|録画カウントダウン|Compte à rebours d’enregistrement|Cuenta atrás de grabación|Aufnahme-Countdown|Отсчёт до записи|녹화 카운트다운
系统音频停止时出错：{error}|停止系統音訊時發生錯誤：{error}|མ་ལག་སྒྲ་བཀག་སྐབས་ནོར་འཁྲུལ། {error}|Could not stop system audio: {error}|システム音声の停止に失敗しました: {error}|Erreur à l’arrêt de l’audio système : {error}|Error al detener el audio del sistema: {error}|Fehler beim Stoppen des Systemtons: {error}|Ошибка остановки системного звука: {error}|시스템 오디오 중지 오류: {error}
系统返回了无效的 PCM 音频格式。|系統傳回無效的 PCM 音訊格式。|མ་ལག་གིས PCM སྒྲ་རྣམ་པ་ནོར་བ་སྤྲད།|The system returned an invalid PCM audio format.|システムから無効な PCM 形式を受信しました。|Le système a fourni un format PCM non valide.|El sistema devolvió un formato de audio PCM no válido.|Das System hat ein ungültiges PCM-Audioformat geliefert.|Система вернула недопустимый формат PCM.|시스템에서 잘못된 PCM 오디오 형식을 반환했습니다.
系统音频处理队列已满。|系統音訊處理佇列已滿。|མ་ལག་སྒྲའི་སྒུག་ཐོ་གང་འདུག|The system audio processing queue is full.|システム音声の処理キューがいっぱいです。|La file de traitement audio est pleine.|La cola de procesamiento de audio está llena.|Die Warteschlange für den Systemton ist voll.|Очередь обработки системного звука заполнена.|시스템 오디오 처리 대기열이 가득 찼습니다.
无法采集系统声音：{reason}|無法擷取系統聲音：{reason}|མ་ལག་སྒྲ་ཕབ་མ་ཐུབ། {reason}|Could not capture system audio: {reason}|システム音声を取得できません: {reason}|Impossible de capturer l’audio système : {reason}|No se pudo capturar el audio del sistema: {reason}|Systemton konnte nicht erfasst werden: {reason}|Не удалось захватить системный звук: {reason}|시스템 오디오를 캡처할 수 없습니다: {reason}
等待屏幕画面超时，请检查屏幕录制权限和显示器连接。|等待螢幕畫面逾時，請檢查螢幕錄製權限及顯示器連線。|བརྙན་ཡོལ་པར་སྒུག་དུས་ཚད་ལས་བརྒལ། ཆོག་མཆན་དང་མཐུད་ཁ་ཞིབ་བཤེར་བྱོས།|Timed out waiting for screen frames. Check permissions and display connections.|画面の受信がタイムアウトしました。権限とディスプレイ接続を確認してください。|Délai d’attente des images dépassé. Vérifiez les autorisations et les connexions.|Se agotó el tiempo de espera de la imagen. Comprueba los permisos y las conexiones.|Zeitüberschreitung beim Warten auf Bildschirmbilder. Prüfen Sie Berechtigungen und Verbindungen.|Истекло время ожидания кадров. Проверьте разрешения и подключение экрана.|화면 프레임 대기 시간이 초과되었습니다. 권한과 디스플레이 연결을 확인하세요.
等待音源启动超时，请检查系统音频权限和默认输出设备。|等待音源啟動逾時，請檢查系統音訊權限和預設輸出裝置。|སྒྲའི་འབྱུང་ཁུངས་འགོ་འཛུགས་དུས་ཚད་ལས་བརྒལ། ཆོག་མཆན་དང་སྒྲ་ཐོན་ས་ཞིབ་བཤེར་བྱོས།|Timed out waiting for audio. Check system audio permissions and the default output device.|音声の開始がタイムアウトしました。権限と既定の出力機器を確認してください。|Délai d’attente de l’audio dépassé. Vérifiez les autorisations et la sortie par défaut.|Se agotó el tiempo de espera del audio. Comprueba los permisos y la salida predeterminada.|Zeitüberschreitung beim Audiostart. Prüfen Sie Berechtigungen und das Standard-Ausgabegerät.|Истекло время запуска звука. Проверьте разрешения и устройство вывода по умолчанию.|오디오 대기 시간이 초과되었습니다. 시스템 오디오 권한과 기본 출력 장치를 확인하세요.
无法获取选区画面，请检查显示器连接和屏幕录制权限。|無法取得選取區域畫面，請檢查顯示器連線及錄製權限。|བདམས་པའི་ས་ཁོངས་ཀྱི་པར་ལེན་མ་ཐུབ། མཐུད་ཁ་དང་ཆོག་མཆན་ཞིབ་བཤེར་བྱོས།|Could not capture the selection. Check the display connections and recording permissions.|選択範囲を取得できません。ディスプレイ接続と収録権限を確認してください。|Impossible de capturer la zone. Vérifiez les connexions et les autorisations.|No se pudo capturar la selección. Comprueba las conexiones y los permisos.|Auswahl konnte nicht erfasst werden. Prüfen Sie Verbindungen und Berechtigungen.|Не удалось захватить область. Проверьте подключение экрана и разрешения.|선택 영역을 캡처할 수 없습니다. 디스플레이 연결과 녹화 권한을 확인하세요.
视频编码器没有输出有效画面。|視訊編碼器未輸出有效畫面。|བརྙན་གྱི་ཨང་སྒྲིག་ཆས་ཀྱིས་པར་འཐོན་མ་ཐུབ།|The video encoder did not produce a valid frame.|動画エンコーダーから有効なフレームを取得できませんでした。|L’encodeur vidéo n’a produit aucune image valide.|El codificador de vídeo no generó un fotograma válido.|Der Videoencoder hat kein gültiges Bild ausgegeben.|Видеокодировщик не создал корректный кадр.|비디오 인코더가 유효한 프레임을 생성하지 못했습니다.
矩形|矩形|གྲུ་བཞི་ནར་མོ།|Rectangle|四角形|Rectangle|Rectángulo|Rechteck|Прямоугольник|사각형
椭圆|橢圓|སྒོ་ང་དབྱིབས།|Ellipse|楕円|Ellipse|Elipse|Ellipse|Эллипс|타원
直线|直線|ཐིག་དྲང་།|Line|直線|Ligne|Línea|Linie|Линия|직선
箭头|箭頭|མདའ་རྩེ།|Arrow|矢印|Flèche|Flecha|Pfeil|Стрелка|화살표
画笔|畫筆|རི་མོའི་སྨྱུ་གུ།|Brush|ブラシ|Pinceau|Pincel|Pinsel|Кисть|브러시
荧光笔|螢光筆|མངོན་གསལ་སྨྱུ་གུ།|Highlighter|蛍光ペン|Surligneur|Resaltador|Textmarker|Маркер|형광펜
文字|文字|ཡི་གེ།|Text|文字|Texte|Texto|Text|Текст|텍스트
马赛克|馬賽克|པར་རྡུལ་སྒྲིབ།|Pixelate|モザイク|Pixelliser|Pixelar|Verpixeln|Пикселизация|모자이크
模糊|模糊|རབ་རིབ།|Blur|ぼかし|Flou|Desenfoque|Weichzeichnen|Размытие|흐리게
橡皮擦|橡皮擦|སུབ་ཆས།|Eraser|消しゴム|Gomme|Borrador|Radierer|Ластик|지우개
PNG 图片|PNG 圖片|PNG པར།|PNG image|PNG 画像|Image PNG|Imagen PNG|PNG-Bild|Изображение PNG|PNG 이미지
JPEG 图片|JPEG 圖片|JPEG པར།|JPEG image|JPEG 画像|Image JPEG|Imagen JPEG|JPEG-Bild|Изображение JPEG|JPEG 이미지
BMP 图片|BMP 圖片|BMP པར།|BMP image|BMP 画像|Image BMP|Imagen BMP|BMP-Bild|Изображение BMP|BMP 이미지
保存图片|儲存圖片|པར་ཉར།|Save image|画像を保存|Enregistrer l’image|Guardar imagen|Bild speichern|Сохранить изображение|이미지 저장
保存失败|儲存失敗|ཉར་མ་ཐུབ།|Could not save|保存できません|Échec de l’enregistrement|No se pudo guardar|Speichern fehlgeschlagen|Не удалось сохранить|저장 실패
无法写入图片：\n{filename}|無法寫入圖片：\n{filename}|པར་ཡིག་འབྲི་མ་ཐུབ།\n{filename}|Could not write image:\n{filename}|画像を書き込めません:\n{filename}|Impossible d’écrire l’image :\n{filename}|No se pudo escribir la imagen:\n{filename}|Bild konnte nicht geschrieben werden:\n{filename}|Не удалось записать изображение:\n{filename}|이미지를 쓸 수 없습니다:\n{filename}
截图标注画布|截圖標註畫布|བརྙན་ཡོལ་པར་གྱི་མཆན་འགོད་ངོས།|Screenshot annotation canvas|スクリーンショット注釈のキャンバス|Zone d’annotation de la capture|Lienzo de anotación de capturas|Zeichenfläche für Bildschirmfoto-Anmerkungen|Область разметки снимка|스크린샷 주석 캔버스
添加文字|新增文字|ཡི་གེ་སྣོན།|Add text|文字を追加|Ajouter du texte|Añadir texto|Text hinzufügen|Добавить текст|텍스트 추가
JobsScreenCapture · 图片编辑|JobsScreenCapture · 圖片編輯|JobsScreenCapture · པར་རྩོམ་སྒྲིག|JobsScreenCapture · Image editor|JobsScreenCapture · 画像編集|JobsScreenCapture · Éditeur d’images|JobsScreenCapture · Editor de imágenes|JobsScreenCapture · Bildeditor|JobsScreenCapture · Редактор изображений|JobsScreenCapture · 이미지 편집기
编辑工具|編輯工具|རྩོམ་སྒྲིག་ལག་ཆ།|Editor tools|編集ツール|Outils d’édition|Herramientas de edición|Bearbeitungswerkzeuge|Инструменты редактирования|편집 도구
标注工具|標註工具|མཆན་འགོད་ལག་ཆ།|Annotation tools|注釈ツール|Outils d’annotation|Herramientas de anotación|Anmerkungswerkzeuge|Инструменты разметки|주석 도구
颜色|顏色|ཚོན་མདོག|Color|色|Couleur|Color|Farbe|Цвет|색상
选择标注颜色|選擇標註顏色|མཆན་གྱི་ཚོན་མདོག་འདེམས།|Choose annotation color|注釈の色を選択|Choisir la couleur d’annotation|Elegir color de anotación|Anmerkungsfarbe auswählen|Выбор цвета разметки|주석 색상 선택
标注粗细|標註粗細|མཆན་ཐིག་གི་སྦོམ་ཕྲ།|Stroke width|線の太さ|Épaisseur du trait|Grosor del trazo|Strichbreite|Толщина линии|선 두께
撤销|復原|ཕྱིར་འཐེན།|Undo|元に戻す|Annuler la modification|Deshacer|Rückgängig|Отменить действие|실행 취소
重做|重做|བསྐྱར་དུ་བྱོས།|Redo|やり直す|Rétablir|Rehacer|Wiederholen|Повторить действие|다시 실행
缩小|縮小|ཆུང་དུ་གཏོང་།|Zoom out|縮小|Zoom arrière|Alejar|Verkleinern|Уменьшить|축소
适应|調整大小|མཐུན་པར་བཟོ།|Fit|表示範囲に合わせる|Ajuster|Ajustar|Einpassen|Вписать|맞춤
放大|放大|ཆེ་རུ་གཏོང་།|Zoom in|拡大|Zoom avant|Acercar|Vergrößern|Увеличить|확대
输出|輸出|ཕྱིར་འདོན།|Output|出力|Sortie|Salida|Ausgabe|Вывод|출력
复制|複製|འདྲ་བཤུ།|Copy|コピー|Copier|Copiar|Kopieren|Копировать|복사
应用到贴图|套用到貼圖|སྦྱར་པའི་པར་ལ་སྤྱོད།|Apply to pinned image|貼り付け画像に適用|Appliquer à l’image épinglée|Aplicar a la imagen fijada|Auf angeheftetes Bild anwenden|Применить к закреплённому изображению|고정 이미지에 적용
贴到屏幕|貼到螢幕|བརྙན་ཡོལ་ལ་སྦྱོར།|Pin to screen|画面に貼り付け|Épingler à l’écran|Fijar a la pantalla|Am Bildschirm anheften|Закрепить на экране|화면에 고정
标注颜色|標註顏色|མཆན་གྱི་ཚོན་མདོག|Annotation color|注釈の色|Couleur d’annotation|Color de anotación|Anmerkungsfarbe|Цвет разметки|주석 색상
已复制到剪贴板|已複製到剪貼簿|འདྲ་བཤུ་ངོས་སུ་འདྲ་བཤུ་བྱས།|Copied to clipboard|クリップボードにコピーしました|Copié dans le presse-papiers|Copiado al portapapeles|In die Zwischenablage kopiert|Скопировано в буфер обмена|클립보드에 복사했습니다
已保存图片|已儲存圖片|པར་ཉར་ཚར།|Image saved|画像を保存しました|Image enregistrée|Imagen guardada|Bild gespeichert|Изображение сохранено|이미지가 저장되었습니다
JobsScreenCapture · 贴图|JobsScreenCapture · 貼圖|JobsScreenCapture · སྦྱར་པའི་པར།|JobsScreenCapture · Pinned image|JobsScreenCapture · 貼り付け画像|JobsScreenCapture · Image épinglée|JobsScreenCapture · Imagen fijada|JobsScreenCapture · Angeheftetes Bild|JobsScreenCapture · Закреплённое изображение|JobsScreenCapture · 고정 이미지
滚轮缩放 · 右键打开贴图菜单|滾輪縮放 · 按右鍵打開貼圖選單|འཁོར་ལོས་ཆེ་ཆུང་བཟོ། · གཡས་མཐེབ་ཀྱིས་འདེམས་བྱང་འབྱེད།|Scroll to zoom · Right-click for options|ホイールで拡大縮小 · 右クリックでメニュー|Défilez pour zoomer · Clic droit pour les options|Desplaza para ampliar · Clic derecho para ver opciones|Scrollen zum Zoomen · Rechtsklick für Optionen|Колесо для масштаба · Правый клик для меню|휠로 확대 및 축소 · 오른쪽 클릭으로 메뉴 열기
编辑…|編輯…|རྩོམ་སྒྲིག…|Edit…|編集…|Modifier…|Editar…|Bearbeiten…|Изменить…|편집…
复制图片|複製圖片|པར་འདྲ་བཤུ།|Copy image|画像をコピー|Copier l’image|Copiar imagen|Bild kopieren|Копировать изображение|이미지 복사
保存图片…|儲存圖片…|པར་ཉར།…|Save image…|画像を保存…|Enregistrer l’image…|Guardar imagen…|Bild speichern…|Сохранить изображение…|이미지 저장…
复制颜色 {color}|複製色碼 {color}|ཚོན་མདོག {color} འདྲ་བཤུ།|Copy color {color}|色 {color} をコピー|Copier la couleur {color}|Copiar color {color}|Farbe {color} kopieren|Копировать цвет {color}|색상 {color} 복사
向左旋转|向左旋轉|གཡོན་ལ་བསྐོར།|Rotate left|左に回転|Pivoter à gauche|Girar a la izquierda|Nach links drehen|Повернуть влево|왼쪽으로 회전
向右旋转|向右旋轉|གཡས་ལ་བསྐོར།|Rotate right|右に回転|Pivoter à droite|Girar a la derecha|Nach rechts drehen|Повернуть вправо|오른쪽으로 회전
水平翻转|水平翻轉|འཕྲེད་དུ་སློག|Flip horizontally|左右反転|Retourner horizontalement|Voltear horizontalmente|Horizontal spiegeln|Отразить по горизонтали|좌우 반전
垂直翻转|垂直翻轉|གཞུང་དུ་སློག|Flip vertically|上下反転|Retourner verticalement|Voltear verticalmente|Vertikal spiegeln|Отразить по вертикали|상하 반전
提高透明度|提高透明度|དྭངས་ཚད་སྤེལ།|Increase transparency|透明度を上げる|Augmenter la transparence|Aumentar transparencia|Transparenz erhöhen|Увеличить прозрачность|투명도 높이기
降低透明度|降低透明度|དྭངས་ཚད་ཉུང་དུ་གཏོང་།|Decrease transparency|透明度を下げる|Réduire la transparence|Reducir transparencia|Transparenz verringern|Уменьшить прозрачность|투명도 낮추기
恢复大小|恢復大小|ཆེ་ཆུང་སླར་གསོ།|Restore size|元のサイズに戻す|Rétablir la taille|Restaurar tamaño|Größe wiederherstellen|Восстановить размер|크기 복원
缩略图|縮圖|པར་ཆུང་།|Thumbnail|サムネイル|Miniature|Miniatura|Miniaturansicht|Миниатюра|미리 보기
鼠标穿透|滑鼠穿透|ཙི་གུའི་མནོན་པ་བརྒྱུད།|Click-through|クリックを透過|Laisser passer les clics|Dejar pasar los clics|Klicks durchlassen|Пропускать щелчки|클릭 통과
暂停 GIF|暫停 GIF|GIF གནས་སྐབས་འཇོག|Pause GIF|GIF を一時停止|Mettre le GIF en pause|Pausar GIF|GIF pausieren|Приостановить GIF|GIF 일시 정지
播放 GIF|播放 GIF|GIF འགྲེམས།|Play GIF|GIF を再生|Lire le GIF|Reproducir GIF|GIF abspielen|Воспроизвести GIF|GIF 재생
下一帧|下一個畫格|པར་རྗེས་མ།|Next frame|次のフレーム|Image suivante|Fotograma siguiente|Nächstes Einzelbild|Следующий кадр|다음 프레임
播放速度|播放速度|འགྲེམས་མྱུར་ཚད།|Playback speed|再生速度|Vitesse de lecture|Velocidad de reproducción|Wiedergabegeschwindigkeit|Скорость воспроизведения|재생 속도
隐藏|隱藏|སྦ།|Hide|隠す|Masquer|Ocultar|Ausblenden|Скрыть|숨기기
关闭|關閉|ཁ་རྒྱག|Close|閉じる|Fermer|Cerrar|Schließen|Закрыть|닫기
"""


def _read_catalog():
    codes = [code for code, _ in LANGUAGES if code != "system"]
    messages = {}
    for row in _CATALOG.strip().splitlines():
        if not row:
            continue
        values = row.replace(r"\n", "\n").split("|")
        translations = dict(zip(codes, values, strict=True))
        messages[values[0]] = translations
    return messages


_MESSAGES = _read_catalog()


def _system_preferences():
    if sys.platform == "darwin":
        try:
            from Foundation import NSLocale

            return NSLocale.preferredLanguages()
        except (ImportError, OSError):
            pass
    return QLocale.system().uiLanguages()


def _system_language() -> str:
    for preference in _system_preferences():
        language, *qualifiers = preference.lower().replace("_", "-").split("-")
        if language == "zh":
            if "hans" in qualifiers:
                return "zh-Hans"
            if "hant" in qualifiers or {"tw", "hk", "mo"}.intersection(qualifiers):
                return "zh-Hant"
            return "zh-Hans"
        if language in _CODES:
            return language
    return _DEFAULT


class _LanguageEvents(QObject):
    changed = Signal()

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Type.LocaleChange and _choice == "system":
            language = _system_language()
            if language != _resolved:
                _update_language(language)
                self.changed.emit()
        return super().eventFilter(watched, event)


def language_changes():
    """Return the notification signal used by the tray and open windows."""
    global _events
    if _events is None:
        app = QCoreApplication.instance()
        _events = _LanguageEvents(app)
        if app is not None:
            app.installEventFilter(_events)
    return _events.changed


def _update_language(language: str):
    global _resolved, _translator
    _resolved = language
    app = QCoreApplication.instance()
    if app is None:
        return
    if _translator is not None:
        app.removeTranslator(_translator)
        _translator.deleteLater()
        _translator = None
    translator = QTranslator(app)
    path = QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)
    if translator.load("qtbase_" + _QT_LOCALES.get(language, language), path):
        app.installTranslator(translator)
        _translator = translator
    else:
        translator.deleteLater()


def configure(settings):
    """Read the saved language before constructing the application's windows."""
    global _settings, _choice
    _settings = settings
    saved = settings.value(_PREFERENCE, _DEFAULT, type=str)
    _choice = saved if saved in _CODES else _DEFAULT
    language_changes()
    _update_language(_system_language() if _choice == "system" else _choice)


def set_language(code: str):
    """Save a language or the system preference and notify presentation code."""
    global _choice
    if code not in _CODES:
        raise ValueError(f"Unknown UI language: {code!r}")
    if code == _choice:
        return
    _choice = code
    if _settings is not None:
        _settings.setValue(_PREFERENCE, code)
        _settings.sync()
    _update_language(_system_language() if code == "system" else code)
    language_changes().emit()


def current_language() -> str:
    return _choice


def active_language() -> str:
    return _resolved


def tr(source: str, /, **fields) -> str:
    """Translate a UI string and interpolate any dynamic fields."""
    translated = _MESSAGES.get(source, {}).get(_resolved, source)
    return translated.format(**fields) if fields else translated


def _star(painter, x, y, radius, color):
    from math import cos, pi, sin

    points = []
    for index in range(10):
        angle = pi * (index / 5 - 0.5)
        distance = radius if index % 2 == 0 else radius * 0.38
        points.append(QPointF(x + cos(angle) * distance, y + sin(angle) * distance))
    painter.setBrush(QColor(color))
    painter.drawPolygon(QPolygonF(points))


@lru_cache
def language_icon(code: str) -> QIcon:
    """Draw the language's representative flag without platform emoji fonts."""
    width, height = 22, 14
    pixmap = QPixmap(width * 2, height * 2)
    pixmap.setDevicePixelRatio(2)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(Qt.PenStyle.NoPen)

    if code in {"zh-Hans", "zh-Hant", "bo"}:
        painter.fillRect(0, 0, width, height, QColor("#de2910"))
        _star(painter, 4.0, 4.0, 2.2, "#ffde00")
        for x, y in ((7, 1.4), (8.3, 2.8), (8.3, 4.8), (7, 6.0)):
            _star(painter, x, y, 0.65, "#ffde00")
    elif code == "en":
        painter.fillRect(0, 0, width, height, QColor("#ffffff"))
        for stripe in range(0, 14, 2):
            painter.fillRect(0, stripe, width, 1, QColor("#b31942"))
        painter.fillRect(0, 0, 9, 8, QColor("#294276"))
        painter.setPen(QPen(QColor("#ffffff"), 1))
        for y in (2, 4, 6):
            for x in (2, 4, 6):
                painter.drawPoint(x, y)
    elif code == "ja":
        painter.fillRect(0, 0, width, height, QColor("#ffffff"))
        painter.setBrush(QColor("#bc002d"))
        painter.drawEllipse(7, 3, 8, 8)
    elif code == "fr":
        for x, bar, color in ((0, 7, "#0055a4"), (7, 8, "#ffffff"), (15, 7, "#ef4135")):
            painter.fillRect(x, 0, bar, height, QColor(color))
    elif code == "es":
        painter.fillRect(0, 0, width, height, QColor("#aa151b"))
        painter.fillRect(0, 3, width, 8, QColor("#f1bf00"))
        painter.fillRect(6, 5, 3, 4, QColor("#aa151b"))
        painter.fillRect(7, 6, 1, 2, QColor("#f1bf00"))
    elif code in {"de", "ru"}:
        colors = (
            ("#000000", "#dd0000", "#ffce00")
            if code == "de"
            else ("#ffffff", "#0039a6", "#d52b1e")
        )
        for y, bar, color in zip((0, 5, 10), (5, 5, 4), colors, strict=True):
            painter.fillRect(0, y, width, bar, QColor(color))
    elif code == "ko":
        painter.fillRect(0, 0, width, height, QColor("#ffffff"))
        painter.setBrush(QColor("#0047a0"))
        painter.drawEllipse(7, 3, 8, 8)
        painter.setBrush(QColor("#cd2e3a"))
        painter.drawPie(7, 3, 8, 8, 0, 180 * 16)
        painter.drawEllipse(7, 5, 4, 4)
        painter.setBrush(QColor("#0047a0"))
        painter.drawEllipse(11, 5, 4, 4)
        painter.setPen(QPen(QColor("#111111"), 0.65))
        for x, y, slope in ((4, 2, -1), (17, 2, 1), (4, 10, 1), (17, 10, -1)):
            for offset in range(3):
                painter.drawLine(x - 1, y + offset, x + 1, y + offset + slope)
    else:
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor("#377ac1"), 1))
        painter.drawEllipse(5, 1, 12, 12)
        painter.drawEllipse(8, 1, 6, 12)
        painter.drawLine(5, 7, 17, 7)

    painter.end()
    return QIcon(pixmap)
