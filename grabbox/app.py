"""Point d'entrée : assemble moteur, fenêtre et icône de la zone de notification."""
import ctypes
import sys
from pathlib import Path

from PySide6.QtGui import QAction, QFont, QIcon
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from . import system
from .config import ASSETS, ROOT, Config, History
from .engine import Manager
from .ui.dropzone import BlackHole
from .ui.theme import QSS
from .ui.window import MainWindow

SERVER_NAME = "GrabBox-single-instance"


def run():
    # identité propre dans la barre des tâches : sans elle, Windows affiche l'icône de pythonw.exe
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Viisp.GrabBox")
    except Exception:
        pass
    app = QApplication(sys.argv)
    app.setApplicationName("GrabBox")
    app.setWindowIcon(QIcon(str(ASSETS / "grabbox.ico")))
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
    win = MainWindow(manager, cfg, history)

    hole = BlackHole()
    hole.place_default()

    tray = QSystemTrayIcon(QIcon(str(ASSETS / "grabbox.ico")), app)
    tray.setToolTip("GrabBox")
    menu = QMenu()
    open_act = QAction("Ouvrir GrabBox", menu)
    hole_act = QAction("Trou noir flottant", menu)
    hole_act.setCheckable(True)
    hole_act.setChecked(cfg["blackhole"])
    quit_act = QAction("Quitter", menu)

    def set_hole(on):
        cfg.set("blackhole", on)
        hole.setVisible(on)
        hole_act.setChecked(on)
        win.settings.hole.blockSignals(True)
        win.settings.hole.setChecked(on)
        win.settings.hole.blockSignals(False)

    def on_absorbed(urls):
        for u in urls:
            manager.add(u)
        if not win.isVisible():
            tray.showMessage("Absorbé", f"{len(urls)} lien(s) ajouté(s)", QSystemTrayIcon.Information, 2500)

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
        pyw = Path(sys.executable).with_name("pythonw.exe")
        system.set_autostart(on, f'"{pyw}" "{ROOT / "main.py"}" --hidden')

    def quit_app():
        win.quitting = True
        tray.hide()
        app.quit()

    manager.changed.connect(on_change)
    server.newConnection.connect(on_second_launch)
    win.hidden_to_tray.connect(on_hidden_to_tray)
    win.settings.autostart_changed.connect(set_boot)
    hole.dropped.connect(on_absorbed)
    hole.open_requested.connect(show_window)
    hole.hide_requested.connect(lambda: set_hole(False))
    win.settings.blackhole_changed.connect(set_hole)
    hole_act.toggled.connect(set_hole)
    open_act.triggered.connect(show_window)
    quit_act.triggered.connect(quit_app)
    menu.addAction(open_act)
    menu.addAction(hole_act)
    menu.addSeparator()
    menu.addAction(quit_act)
    tray.setContextMenu(menu)
    tray.activated.connect(lambda r: show_window() if r == QSystemTrayIcon.Trigger else None)
    tray.show()

    if "--hidden" not in sys.argv:
        show_window()
    hole.setVisible(cfg["blackhole"])
    code = app.exec()
    server.close()
    sys.exit(code)
