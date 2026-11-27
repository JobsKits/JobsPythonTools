"""监控面板、平台入口和采集状态的界面文案。Created by Jobs."""

from __future__ import annotations


DEFAULT_LANGUAGE = "zh-CN"
LANGUAGES = {
    "zh-CN": "简体中文",
    "zh-TW": "繁體中文",
    "bo": "བོད་ཡིག",
    "en": "English",
    "ja": "日本語",
    "fr": "Français",
    "es": "Español",
    "de": "Deutsch",
    "ru": "Русский",
    "ko": "한국어",
}

# 各行先写消息键，后续各列与 LANGUAGES 的顺序一致。
_CHROME = """
title|整机监控|系統監控|མ་ལག་ལྟ་ཞིབ།|System monitor|システムモニター|Moniteur système|Monitor del sistema|Systemmonitor|Мониторинг системы|시스템 모니터
language|语言|語言|སྐད་ཡིག|Language|言語|Langue|Idioma|Sprache|Язык|언어
theme|主题|主題|བཟོ་ལྟ།|Theme|テーマ|Thème|Tema|Darstellung|Тема|테마
system|跟随系统|跟隨系統|མ་ལག་ལྟར།|System|システム設定|Système|Sistema|System|Системная|시스템 설정
light|白天|淺色|དཀར་པོ།|Light|ライト|Clair|Claro|Hell|Светлая|라이트
dark|黑夜|深色|ནག་པོ།|Dark|ダーク|Sombre|Oscuro|Dunkel|Тёмная|다크
collector_connecting|等待采样|等待取樣|གཞི་གྲངས་ལེན་པར་སྒུག|Waiting for data|データ待ち|En attente de données|Esperando datos|Warte auf Messwerte|Ожидание данных|데이터 대기 중
live|实时|即時|དུས་ཐོག|Live|リアルタイム|En direct|En directo|Live|В реальном времени|실시간
collection_error|采集异常|取樣異常|གཞི་གྲངས་ལེན་པར་ནོར་འཁྲུལ།|Sampling error|計測エラー|Erreur de collecte|Error de captura|Messfehler|Ошибка сбора данных|수집 오류
summary|最近 60 个采样点|最近 60 個取樣點|ཉེ་བའི་ཚད་ལེན་ 60|Last 60 samples|直近 60 サンプル|60 derniers relevés|Últimas 60 muestras|Letzte 60 Messwerte|Последние 60 замеров|최근 측정값 60개
reading_hardware|正在读取硬件状态…|正在讀取硬體狀態…|སྲ་ཆས་ཀྱི་གནས་སྟངས་ཀློག་བཞིན་པ།|Reading hardware status…|ハードウェアの状態を取得中…|Lecture de l’état du matériel…|Leyendo el estado del hardware…|Hardwarestatus wird gelesen…|Чтение состояния оборудования…|하드웨어 상태 확인 중…
memory|内存|記憶體|དྲན་མཛོད།|Memory|メモリ|Mémoire|Memoria|Arbeitsspeicher|Память|메모리
memory_waiting|正在采集内存数据…|正在讀取記憶體資料…|དྲན་མཛོད་ཀྱི་གཞི་གྲངས་ལེན་བཞིན་པ།|Reading memory data…|メモリ情報を取得中…|Lecture des données mémoire…|Leyendo datos de memoria…|Speicherdaten werden gelesen…|Чтение данных о памяти…|메모리 데이터 확인 중…
upload|上行|上傳|ཡར་གཏོང་།|Upload|送信|Envoi|Subida|Upload|Отправка|업로드
download|下行|下載|མར་ལེན།|Download|受信|Réception|Bajada|Download|Получение|다운로드
network_waiting|正在建立网卡计数基线…|正在讀取網路介面的初始計數…|དྲ་སྦྲེལ་འཇུག་སྒོའི་ཐོག་མའི་གྲངས་ཀ་ལེན་བཞིན་པ།|Reading initial network counters…|ネットワークの初期カウンターを取得中…|Lecture des compteurs réseau initiaux…|Leyendo los contadores iniciales de red…|Netzwerkzähler werden eingelesen…|Чтение начальных счётчиков сети…|초기 네트워크 카운터 확인 중…
interval|刷新间隔|更新間隔|གསར་སྒྱུར་གྱི་བར་ཡུན།|Refresh interval|更新間隔|Intervalle d’actualisation|Intervalo|Aktualisierungsintervall|Интервал обновления|새로 고침 간격
seconds|{value} 秒|{value} 秒|སྐར་ཆ་ {value}|{value} s|{value} 秒|{value} s|{value} s|{value} s|{value} с|{value}초
network_interface|监控网卡|監控介面|དྲ་སྦྲེལ་འཇུག་སྒོ།|Network adapter|監視アダプター|Carte réseau|Adaptador de red|Netzwerkadapter|Сетевой адаптер|네트워크 어댑터
refresh_interfaces|刷新网卡|重新整理介面|དྲ་སྦྲེལ་འཇུག་སྒོ་གསར་སྒྱུར།|Refresh adapters|アダプターを更新|Actualiser les cartes|Actualizar adaptadores|Adapter aktualisieren|Обновить адаптеры|어댑터 새로 고침
taskbar_toggle|显示任务栏监控条|顯示工作列監控列|ལས་སྒྲོམ་གྱི་ལྟ་ཞིབ་སྟོན།|Show taskbar monitor|タスクバーに表示|Afficher le moniteur dans la barre des tâches|Mostrar en la barra de tareas|In der Taskleiste anzeigen|Показывать монитор на панели задач|작업 표시줄 모니터 표시
floating_toggle|显示桌面悬浮条|顯示桌面浮動列|ཅོག་ངོས་ཀྱི་འཕྱོ་བའི་ལྟ་ཞིབ་སྟོན།|Show floating monitor|フローティング表示|Afficher le moniteur flottant|Mostrar el monitor flotante|Schwebenden Monitor anzeigen|Показывать плавающий монитор|떠 있는 모니터 표시
reset_position|重置位置|重設位置|གནས་ས་སོར་ཆུད།|Reset position|位置をリセット|Réinitialiser la position|Restablecer posición|Position zurücksetzen|Сбросить положение|위치 초기화
windows_note|可拖动监控条，避免遮住任务栏图标。|可拖曳監控列，避免遮擋工作列圖示。|ལས་སྒྲོམ་གྱི་མཚོན་རྟགས་མི་འགེབས་པར་ལྟ་ཞིབ་སྒྲོམ་དྲུད།|Drag the monitor to keep taskbar icons visible.|タスクバーのアイコンが隠れない位置へドラッグできます。|Déplacez le moniteur pour laisser les icônes de la barre des tâches visibles.|Arrastra el monitor para dejar visibles los iconos de la barra de tareas.|Verschieben Sie den Monitor, damit Taskleistensymbole sichtbar bleiben.|Перетащите монитор, чтобы оставить значки панели задач видимыми.|작업 표시줄 아이콘이 보이도록 모니터를 드래그할 수 있습니다.
mac_note|再次打开面板时，点击菜单栏监控图标。|按一下選單列的監控圖示即可重新開啟面板。|བཀའ་ཐོའི་སྒྲོམ་གྱི་ལྟ་ཞིབ་རྟགས་མནན་ནས་པང་ངོས་བསྐྱར་འབྱེད།|Click the menu bar monitor to reopen this panel.|メニューバーのモニターからこのパネルを再表示できます。|Cliquez sur le moniteur dans la barre des menus pour rouvrir ce panneau.|Haz clic en el monitor de la barra de menús para volver a abrir el panel.|Klicken Sie auf den Monitor in der Menüleiste, um dieses Fenster erneut zu öffnen.|Нажмите на монитор в строке меню, чтобы снова открыть панель.|메뉴 막대의 모니터를 클릭하면 이 패널을 다시 열 수 있습니다.
retry|重新采集|重新取樣|བསྐྱར་དུ་གཞི་གྲངས་ལེན།|Sample again|再計測|Relancer la collecte|Volver a medir|Erneut messen|Повторить сбор|다시 수집
hide_panel|收起面板|收合面板|པང་ངོས་སྦེད།|Hide panel|パネルを隠す|Masquer le panneau|Ocultar panel|Fenster ausblenden|Скрыть панель|패널 숨기기
quit|退出|結束|ཕྱིར་འཐོན།|Quit|終了|Quitter|Salir|Beenden|Выйти|종료
auto_interface|自动 · 活跃物理网卡|自動 · 使用中的實體網路介面|རང་འགུལ། · ལས་ཀ་བྱེད་པའི་དྲ་སྦྲེལ་འཇུག་སྒོ།|Auto · Active physical adapters|自動 · 有効な物理アダプター|Auto · Cartes physiques actives|Auto · Adaptadores físicos activos|Auto · Aktive physische Adapter|Авто · Активные физические адаптеры|자동 · 활성 물리 어댑터
auto|自动|自動|རང་འགུལ།|Auto|自動|Auto|Auto|Auto|Авто|자동
no_active_interfaces|无活动网卡|無使用中的網路介面|ལས་ཀ་བྱེད་པའི་དྲ་སྦྲེལ་འཇུག་སྒོ་མེད།|No active adapters|有効なアダプターなし|Aucune carte active|No hay adaptadores activos|Keine aktiven Adapter|Нет активных адаптеров|활성 어댑터 없음
no_interfaces|暂无可用网卡|沒有可用的網路介面|སྤྱོད་ཐུབ་པའི་དྲ་སྦྲེལ་འཇུག་སྒོ་མེད།|No adapters available|利用可能なアダプターなし|Aucune carte disponible|No hay adaptadores disponibles|Keine Adapter verfügbar|Нет доступных адаптеров|사용 가능한 어댑터 없음
network_hint|网卡 {name} · 字节/秒|介面 {name} · 位元組/秒|དྲ་སྦྲེལ་འཇུག་སྒོ་ {name} · སྐར་ཆ་རེའི་བྷའི་ཊི།|Adapter {name} · bytes/s|アダプター {name} · バイト/秒|Carte {name} · octets/s|Adaptador {name} · bytes/s|Adapter {name} · Byte/s|Адаптер {name} · байт/с|어댑터 {name} · 바이트/초
show_details|查看监控详情|查看監控詳細資料|ལྟ་ཞིབ་ཀྱི་ཞིབ་ཕྲ་སྟོན།|Show monitor details|モニターの詳細を表示|Afficher les détails du moniteur|Ver detalles del monitor|Monitordetails anzeigen|Показать подробности мониторинга|모니터 세부 정보 보기
reset_bar_position|重置监控条位置|重設監控列位置|ལྟ་ཞིབ་སྒྲོམ་གྱི་གནས་ས་སོར་ཆུད།|Reset monitor position|モニターの位置をリセット|Réinitialiser la position du moniteur|Restablecer la posición del monitor|Monitorposition zurücksetzen|Сбросить положение монитора|모니터 위치 초기화
quit_app|退出 Jobs System Monitor|結束 Jobs System Monitor|Jobs System Monitor ནས་ཕྱིར་འཐོན།|Quit Jobs System Monitor|Jobs System Monitor を終了|Quitter Jobs System Monitor|Salir de Jobs System Monitor|Jobs System Monitor beenden|Выйти из Jobs System Monitor|Jobs System Monitor 종료
click_to_view|点击查看详情|按一下查看詳細資料|མནན་ནས་ཞིབ་ཕྲ་ལྟ།|Click to view details|クリックして詳細を表示|Cliquer pour afficher les détails|Haz clic para ver los detalles|Klicken, um Details anzuzeigen|Нажмите, чтобы увидеть подробности|클릭하여 세부 정보 보기
bar_tooltip|点击看详情，拖动调整位置，右键打开菜单。|按一下查看詳細資料，拖曳以移動，按右鍵開啟選單。|མནན་ནས་ཞིབ་ཕྲ་ལྟ། དྲུད་ནས་གནས་ས་སྤོ། གཡས་མཐེབ་མནན་ནས་བཀའ་ཐོ་འབྱེད།|Click for details, drag to move, or right-click for the menu.|クリックで詳細、ドラッグで移動、右クリックでメニューを開きます。|Cliquez pour les détails, faites glisser pour déplacer ou cliquez droit pour le menu.|Haz clic para ver detalles, arrastra para mover o usa el botón derecho para abrir el menú.|Klicken für Details, ziehen zum Verschieben, Rechtsklick für das Menü.|Нажмите для просмотра, перетащите для перемещения или щёлкните правой кнопкой для меню.|클릭하여 세부 정보 보기, 드래그하여 이동, 우클릭으로 메뉴 열기
no_tray|系统托盘不可用。通过监控条重新打开详情。|系統匣無法使用。請透過監控列重新開啟詳細資料。|མ་ལག་གི་སྡེར་སྒྲོམ་སྤྱོད་མི་ཐུབ། ལྟ་ཞིབ་སྒྲོམ་ནས་ཞིབ་ཕྲ་བསྐྱར་འབྱེད།|The system tray is unavailable. Use the floating monitor to reopen details.|システムトレイを利用できません。フローティングモニターから詳細を開けます。|La zone de notification est indisponible. Rouvrez les détails depuis le moniteur flottant.|La bandeja del sistema no está disponible. Vuelve a abrir los detalles desde el monitor flotante.|Der Infobereich ist nicht verfügbar. Öffnen Sie die Details über den schwebenden Monitor.|Область уведомлений недоступна. Откройте подробности через плавающий монитор.|시스템 트레이를 사용할 수 없습니다. 떠 있는 모니터에서 세부 정보를 다시 여세요.
already_running|监控已在运行。请点击菜单栏或托盘图标。|監控已在執行。請按一下選單列或系統匣圖示。|ལྟ་ཞིབ་ལས་ཀ་བྱེད་བཞིན་པ། བཀའ་ཐོའི་སྒྲོམ་མམ་སྡེར་སྒྲོམ་གྱི་རྟགས་མནན།|The monitor is already running. Click its menu bar or tray icon.|モニターは起動済みです。メニューバーまたはトレイのアイコンをクリックしてください。|Le moniteur est déjà ouvert. Cliquez sur son icône dans la barre des menus ou la zone de notification.|El monitor ya se está ejecutando. Haz clic en su icono en la barra de menús o en la bandeja.|Der Monitor läuft bereits. Klicken Sie auf sein Symbol in der Menüleiste oder im Infobereich.|Монитор уже запущен. Нажмите его значок в строке меню или области уведомлений.|모니터가 이미 실행 중입니다. 메뉴 막대나 트레이 아이콘을 클릭하세요.
startup_failed|启动失败|啟動失敗|འགོ་འཛུགས་མ་ཐུབ།|Could not start|起動できませんでした|Échec du démarrage|No se pudo iniciar|Start fehlgeschlagen|Не удалось запустить|시작하지 못했습니다
log_path|日志文件 {path}|記錄檔 {path}|ཟིན་ཐོའི་ཡིག་ཆ་ {path}|Log file {path}|ログファイル {path}|Fichier journal {path}|Archivo de registro {path}|Protokolldatei {path}|Файл журнала {path}|로그 파일 {path}
sampling_failed|采集失败。可点击重新采集。|取樣失敗。可重新取樣。|གཞི་གྲངས་ལེན་མ་ཐུབ། བསྐྱར་ལེན་མནན།|Sampling failed. Select Sample again to retry.|計測できませんでした。「再計測」でやり直せます。|La collecte a échoué. Relancez-la pour réessayer.|Falló la captura. Pulsa Volver a medir para reintentar.|Messung fehlgeschlagen. Wählen Sie „Erneut messen“.|Сбор данных не удался. Нажмите «Повторить сбор».|수집에 실패했습니다. 다시 수집을 선택하세요.
cpu_error|CPU 数据读取失败|無法讀取 CPU 資料|CPU གི་གཞི་གྲངས་ཀློག་མ་ཐུབ།|Could not read CPU data|CPU 情報を取得できませんでした|Lecture des données du processeur impossible|No se pudieron leer los datos de CPU|CPU-Daten konnten nicht gelesen werden|Не удалось прочитать данные о ЦП|CPU 데이터를 읽지 못했습니다
memory_error|内存数据读取失败|無法讀取記憶體資料|དྲན་མཛོད་ཀྱི་གཞི་གྲངས་ཀློག་མ་ཐུབ།|Could not read memory data|メモリ情報を取得できませんでした|Lecture des données mémoire impossible|No se pudieron leer los datos de memoria|Speicherdaten konnten nicht gelesen werden|Не удалось прочитать данные о памяти|메모리 데이터를 읽지 못했습니다
network_error|网卡数据读取失败|無法讀取網路介面資料|དྲ་སྦྲེལ་འཇུག་སྒོའི་གཞི་གྲངས་ཀློག་མ་ཐུབ།|Could not read adapter data|アダプターの情報を取得できませんでした|Lecture des données réseau impossible|No se pudieron leer los datos del adaptador|Adapterdaten konnten nicht gelesen werden|Не удалось прочитать данные адаптера|어댑터 데이터를 읽지 못했습니다
"""

_TRAFFIC = """
traffic|应用流量|App 流量|མཉེན་ཆས་ཀྱི་དྲ་རྒྱུན།|App traffic|アプリの通信量|Trafic par application|Tráfico por aplicación|App-Datenverkehr|Трафик приложений|앱별 트래픽
traffic_scope|全部接口|所有介面|འཇུག་སྒོ་ཚང་མ།|All interfaces|全インターフェース|Toutes les interfaces|Todas las interfaces|Alle Schnittstellen|Все интерфейсы|모든 인터페이스
traffic_help|双击应用或按右方向键展开明细。|按兩下 App 或按向右鍵展開詳細資料。|མཉེན་ཆས་ཐེངས་གཉིས་མནན་པའམ་གཡས་མཐེབ་མནན་ནས་ཞིབ་ཕྲ་ལྟ།|Double-click an app or press Right Arrow to view details.|アプリをダブルクリックするか右矢印キーを押すと、詳細が開きます。|Double-cliquez sur une application ou appuyez sur la flèche droite pour afficher les détails.|Haz doble clic en una aplicación o pulsa la flecha derecha para ver los detalles.|Doppelklicken Sie auf eine App oder drücken Sie die Pfeiltaste nach rechts, um Details zu öffnen.|Дважды нажмите на приложение или нажмите стрелку вправо, чтобы открыть подробности.|앱을 두 번 클릭하거나 오른쪽 화살표 키로 펼치세요.
process|应用 / 进程|App / 程序|མཉེན་ཆས། / བྱ་རིམ།|App / Process|アプリ / プロセス|Application / Processus|Aplicación / Proceso|App / Prozess|Приложение / Процесс|앱 / 프로세스
traffic_waiting|正在建立应用流量基线…|正在讀取 App 流量的初始計數…|མཉེན་ཆས་ཀྱི་དྲ་རྒྱུན་གྲངས་ཀ་ལེན་བཞིན་པ།|Reading initial app traffic counters…|アプリの通信量を計測中…|Lecture des compteurs initiaux par application…|Leyendo los contadores iniciales por aplicación…|App-Datenverkehr wird gemessen…|Сбор начальных счётчиков трафика приложений…|앱 트래픽 초기 카운터 확인 중…
traffic_empty|当前没有产生流量的应用。|目前沒有產生流量的 App。|ད་ལྟ་དྲ་རྒྱུན་སྤྱོད་པའི་མཉེན་ཆས་མེད།|No apps are sending or receiving data.|通信中のアプリはありません。|Aucune application n’envoie ou ne reçoit de données.|Ninguna aplicación está enviando ni recibiendo datos.|Keine App sendet oder empfängt gerade Daten.|Приложения сейчас не передают данные.|현재 데이터를 보내거나 받는 앱이 없습니다.
traffic_unavailable|当前系统不支持采集应用流量。|目前系統不支援 App 流量取樣。|མ་ལག་འདིས་མཉེན་ཆས་ཀྱི་དྲ་རྒྱུན་ལེན་མི་ཐུབ།|App traffic sampling is unavailable on this system.|このシステムではアプリごとの通信量を計測できません。|La mesure du trafic par application est indisponible sur ce système.|La medición por aplicación no está disponible en este sistema.|Auf diesem System lässt sich der App-Datenverkehr nicht messen.|В этой системе недоступен сбор трафика по приложениям.|이 시스템에서는 앱별 트래픽을 수집할 수 없습니다.
traffic_failed|应用流量采集失败。请重新采集。|無法取得 App 流量。請重新取樣。|མཉེན་ཆས་ཀྱི་དྲ་རྒྱུན་ལེན་མ་ཐུབ། བསྐྱར་དུ་ལེན།|Could not sample app traffic. Try sampling again.|アプリの通信量を計測できませんでした。再計測してください。|Impossible de mesurer le trafic par application. Relancez la collecte.|No se pudo medir el tráfico por aplicación. Vuelve a medir.|App-Datenverkehr konnte nicht gemessen werden. Messen Sie erneut.|Не удалось собрать данные о трафике приложений. Повторите сбор.|앱별 트래픽을 수집하지 못했습니다. 다시 수집하세요.
traffic_permission|当前账户没有读取应用流量的权限。|目前帳號沒有讀取 App 流量的權限。|ད་ལྟའི་རྩིས་ཐོར་མཉེན་ཆས་ཀྱི་དྲ་རྒྱུན་ལྟ་བའི་ཆོག་མཆན་མེད།|This account lacks permission to read app traffic.|このアカウントにはアプリの通信量を読み取る権限がありません。|Ce compte n’a pas l’autorisation de consulter le trafic par application.|Esta cuenta no tiene permiso para leer el tráfico por aplicación.|Dieses Konto darf den App-Datenverkehr nicht lesen.|У этой учётной записи нет разрешения на просмотр трафика приложений.|이 계정에는 앱 트래픽을 읽을 권한이 없습니다.
traffic_threads_unavailable|系统未提供线程级流量归属。|系統未提供執行緒層級的流量歸屬。|མ་ལག་ནས་ལས་རྒྱུན་རེའི་དྲ་རྒྱུན་མི་སྟོན།|Thread-level attribution is unavailable.|スレッド別の通信量は取得できません。|Attribution par fil d’exécution indisponible.|No hay atribución por hilo.|Zuordnung zu Threads nicht verfügbar.|Распределение трафика по потокам недоступно.|스레드별 트래픽 출처를 확인할 수 없습니다.
connections|连接|連線|སྦྲེལ་མཐུད།|Connections|接続|Connexions|Conexiones|Verbindungen|Соединения|연결
connection|连接|連線|སྦྲེལ་མཐུད།|Connection|接続|Connexion|Conexión|Verbindung|Соединение|연결
thread|线程 {id}|執行緒 {id}|ལས་རྒྱུན་ {id}|Thread {id}|スレッド {id}|Fil {id}|Hilo {id}|Thread {id}|Поток {id}|스레드 {id}
pid|PID {pid}|PID {pid}|PID {pid}|PID {pid}|PID {pid}|PID {pid}|PID {pid}|PID {pid}|PID {pid}|PID {pid}
no_connections|本次采样暂无连接明细。|本次取樣沒有連線詳細資料。|ད་ཐེངས་སྦྲེལ་མཐུད་ཀྱི་ཞིབ་ཕྲ་མེད།|No connection details in this sample.|今回の計測には接続の詳細がありません。|Aucun détail de connexion pour cette mesure.|Esta muestra no contiene detalles de conexión.|Diese Messung enthält keine Verbindungsdetails.|В этом замере нет данных о соединениях.|이 샘플에 연결 세부 정보가 없습니다.
"""

_GPU = """
gpu_waiting|等待采样|等待取樣|ཚད་ལེན་པར་སྒུག|Waiting for sample|計測待ち|En attente de mesure|Esperando la medición|Warte auf Messwert|Ожидание замера|측정 대기 중
gpu_unsupported|此系统暂不支持 GPU 利用率采集。|此系統不支援 GPU 使用率取樣。|མ་ལག་འདིས་ GPU བེད་སྤྱོད་ཚད་ལེན་མི་ཐུབ།|GPU utilization sampling is unavailable on this system.|このシステムでは GPU 使用率を計測できません。|La mesure de l’utilisation du GPU est indisponible sur ce système.|La medición del uso de GPU no está disponible en este sistema.|Die GPU-Auslastung ist auf diesem System nicht messbar.|В этой системе недоступен замер загрузки GPU.|이 시스템에서는 GPU 사용률을 수집할 수 없습니다.
gpu_macos_unavailable|当前 macOS / GPU 驱动未提供利用率。|目前 macOS / GPU 驅動程式未提供使用率。|macOS སམ་ GPU སྐུལ་ཆས་ཀྱིས་བེད་སྤྱོད་ཚད་མི་སྟོན།|This macOS GPU driver does not expose utilization.|現在の macOS/GPU ドライバーは使用率を提供していません。|Ce pilote GPU macOS ne fournit pas le taux d’utilisation.|Este controlador de GPU de macOS no ofrece datos de uso.|Dieser macOS-GPU-Treiber meldet keine Auslastung.|Драйвер GPU в macOS не предоставляет данные о загрузке.|현재 macOS GPU 드라이버가 사용률을 제공하지 않습니다.
gpu_macos_reading|IORegistry · 最忙 GPU 的利用率|IORegistry · 使用率最高的 GPU|IORegistry · ལས་བྲེལ་ཆེ་ཤོས་ཀྱི་ GPU བེད་སྤྱོད་ཚད།|IORegistry · Busiest GPU|IORegistry · 最も使用率の高い GPU|IORegistry · GPU le plus sollicité|IORegistry · GPU con más actividad|IORegistry · Am stärksten ausgelastete GPU|IORegistry · Самый загруженный GPU|IORegistry · 사용률이 가장 높은 GPU
gpu_windows_waiting|正在等待 Windows GPU Engine 的有效数据。|正在等待 Windows GPU Engine 的有效資料。|Windows GPU Engine གི་གཞི་གྲངས་ལ་སྒུག་བཞིན་པ།|Waiting for valid Windows GPU Engine data.|Windows GPU Engine の有効なデータを待っています。|En attente de données Windows GPU Engine valides.|Esperando datos válidos de Windows GPU Engine.|Warte auf gültige Windows GPU Engine-Daten.|Ожидание данных Windows GPU Engine.|Windows GPU Engine의 유효한 데이터 대기 중입니다.
gpu_windows_reading|Windows GPU Engine · 最忙引擎的利用率|Windows GPU Engine · 使用率最高的引擎|Windows GPU Engine · ལས་བྲེལ་ཆེ་ཤོས་ཀྱི་སྒུལ་ཆས་བེད་སྤྱོད་ཚད།|Windows GPU Engine · Busiest engine|Windows GPU Engine · 最も使用率の高いエンジン|Windows GPU Engine · Moteur le plus sollicité|Windows GPU Engine · Motor con más actividad|Windows GPU Engine · Am stärksten ausgelastete Engine|Windows GPU Engine · Самый загруженный движок|Windows GPU Engine · 사용률이 가장 높은 엔진
gpu_retry|GPU 暂不可用，60 秒后重试。{error}|GPU 暫時無法使用，60 秒後重試。{error}|GPU གནས་སྐབས་སྤྱོད་མི་ཐུབ། སྐར་ཆ་ 60 རྗེས་སུ་བསྐྱར་ལེན། {error}|GPU unavailable. Retrying in 60 seconds. {error}|GPU を計測できません。60 秒後に再試行します。{error}|GPU indisponible. Nouvel essai dans 60 secondes. {error}|GPU no disponible. Nuevo intento en 60 segundos. {error}|GPU nicht verfügbar. Neuer Versuch in 60 Sekunden. {error}|GPU недоступен. Повтор через 60 секунд. {error}|GPU를 사용할 수 없습니다. 60초 후 다시 시도합니다. {error}
"""

_MESSAGES = {}
for catalog in (_CHROME, _TRAFFIC, _GPU):
    for row in catalog.strip().splitlines():
        key, *translations = row.split("|")
        _MESSAGES[key] = dict(zip(LANGUAGES, translations, strict=True))


def normalize_language(value: object) -> str:
    """无效或旧配置统一回退至简体中文。"""
    return value if isinstance(value, str) and value in LANGUAGES else DEFAULT_LANGUAGE


def translate(language: str, key: str, **values: object) -> str:
    """返回所选语言的消息，按需填入数值、路径或进程标识。"""
    message = _MESSAGES[key][normalize_language(language)]
    return message.format(**values) if values else message
