"""Point d'entrée : assemble moteur, fenêtre et icône de la zone de notification."""
import ctypes
import sys
from pathlib import Path

from PySide6.QtGui import QAction, QFont, QIcon
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from . import autoupdate, system, updater
from .config import ASSETS, DATA, ROOT, Config, History
from .engine import Manager, prewarm
from .ui.theme import QSS
from .ui.window import MainWindow
from .version import VERSION

SERVER_NAME = "GrabBox-single-instance"


def run():
    # identité propre dans la barre des tâches : sans elle, Windows affiche l'icône de pythonw.exe
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Viisp.GrabBox")
    except Exception:
        pass
    app = QApplication(sys.argv)
    app.setApplicationName("GrabBox")
    app.setWindowIcon(QIcon(str(ASSETS / "app.ico")))
    app.setQuitOnLastWindowClosed(False)
    app.setStyle("Fusion")
    font = QFont("Segoe UI Variable Text")
    font.setPixelSize(13)
    app.setFont(font)
    app.setStyleSheet(QSS)

    # une seule instance : un second lancement rouvre la fenêtre de la première
    probe = QLocalSocket()
    probe.connectToServer(SERVER_NAME)
    if probe.waitForConnected(400):
        probe.write(b"show")
        probe.waitForBytesWritten(400)
        sys.exit(0)
    QLocalServer.removeServer(SERVER_NAME)
    server = QLocalServer()
    server.listen(SERVER_NAME)

    cfg, history = Config(), History()
    manager = Manager(cfg)
    prewarm()
    updater.check_later()     # yt-dlp à jour en arrière-plan, pris au prochain lancement
    win = MainWindow(manager, cfg, history)

    tray = QSystemTrayIcon(QIcon(str(ASSETS / "app.ico")), app)
    tray.setToolTip("GrabBox")
    menu = QMenu()
    open_act = QAction("Ouvrir GrabBox", menu)
    quit_act = QAction("Quitter", menu)

    def show_window():
        if win.isMinimized():
            win.showNormal()
        win.show()
        win.raise_()
        win.activateWindow()

    def on_second_launch():
        conn = server.nextPendingConnection()
        if conn:
            conn.disconnected.connect(conn.deleteLater)
        show_window()

    def on_change(job):
        if job.status == "done" and job.kind != "page" and not getattr(job, "logged", False):
            job.logged = True
            history.add(job)
            if cfg["notify"] and not win.isVisible():
                tray.showMessage("Téléchargement terminé", job.filename or job.title, QSystemTrayIcon.Information, 4000)

    def on_hidden_to_tray():
        if not cfg["tray_hint_shown"]:
            cfg.set("tray_hint_shown", True)
            tray.showMessage("GrabBox reste actif", "Clique sur l'icône près de l'horloge pour rouvrir la fenêtre.",
                             QSystemTrayIcon.Information, 5000)

    def set_boot(on):
        if getattr(sys, "frozen", False):
            command = f'"{sys.executable}" --hidden'
        else:
            command = f'"{Path(sys.executable).with_name("pythonw.exe")}" "{ROOT / "main.py"}" --hidden'
        system.set_autostart(on, command)

    def quit_app():
        win.quitting = True
        tray.hide()
        manager.shutdown()
        app.quit()

    manager.changed.connect(on_change)
    server.newConnection.connect(on_second_launch)
    win.hidden_to_tray.connect(on_hidden_to_tray)
    win.settings.autostart_changed.connect(set_boot)
    open_act.triggered.connect(show_window)
    quit_act.triggered.connect(quit_app)
    menu.addAction(open_act)
    menu.addSeparator()
    menu.addAction(quit_act)
    tray.setContextMenu(menu)
    tray.activated.connect(lambda r: show_window() if r == QSystemTrayIcon.Trigger else None)
    tray.show()

    # mise à jour de GrabBox elle-même (pas seulement yt-dlp) : jamais pendant un téléchargement
    busy_states = ("info", "queued", "downloading", "processing")
    upd = autoupdate.Updater(
        "GrabBox", "grabbox", VERSION, auto=lambda: cfg["auto_update"], quit_app=quit_app, data_dir=DATA,
        busy=lambda: any(j.status in busy_states for j in manager.jobs.values()),
        relaunch_args=lambda: "" if win.isVisible() else "--hidden", parent_window=lambda: win if win.isVisible() else None)
    upd.start()

    if "--hidden" not in sys.argv:
        show_window()
    code = app.exec()
    server.close()
    sys.exit(code)
