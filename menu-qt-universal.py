#!/usr/bin/env python3
import os
import sys
import sqlite3
import subprocess
import configparser
from PyQt5.QtCore import Qt, QSize
from PyQt5.QtGui import QIcon, QKeyEvent
from PyQt5.QtWidgets import (
    QApplication,
    QWidget,
    QScrollArea,
    QGridLayout,
    QToolButton,
    QVBoxLayout,
    QHBoxLayout,
    QPushButton,
    QButtonGroup,
    QSizePolicy,
    QScroller
)
import gi
gi.require_version("Gio", "2.0")
from gi.repository import Gio

# ==========================================
# НАСТРОЙКИ РАЗМЕРОВ (подгоняются под экран)
# ==========================================
MENU_WIDTH = 980       # Ширина области со значками
MENU_HEIGHT = 620      # Высота области со значками
COLUMNS = 8            # Количество значков в одном ряду
BTN_WIDTH = 110        # Ширина одной ячейки
BTN_HEIGHT = 90        # Высота одной ячейки
ICON_SIZE = 48         # Размер самой иконки
# ==========================================


class MainMenu(QWidget):
    def __init__(self):
        super().__init__()

        # 1. Настройки окна для Xorg + Тачскрин
        self.setWindowFlags(
            Qt.Popup |
            Qt.X11BypassWindowManagerHint |
            Qt.NoDropShadowWindowHint
        )
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setFocusPolicy(Qt.StrongFocus)

        # 2. Стилизация через QSS
        self.setStyleSheet("""
            QWidget#MainWindow {
                background-color: rgba(0, 0, 0, 0.78);
                border: 1px solid rgba(255, 255, 255, 0.2);
                border-radius: 6px;
            }
            QScrollArea {
                background: transparent;
                border: none;
            }
            QScrollArea > QWidget > QWidget {
                background: transparent;
            }
            QToolButton {
                background: rgba(255, 255, 255, 0.1);
                border: 1px solid rgba(255, 255, 255, 0.1);
                border-radius: 6px;
                color: white;
                padding: 8px;
            }
            QToolButton:hover {
                background: rgba(255, 255, 255, 0.22);
            }
            QPushButton.TabBtn {
                background: rgba(255, 255, 255, 0.08);
                border: 1px solid rgba(255, 255, 255, 0.15);
                border-radius: 6px;
                color: rgba(255, 255, 255, 0.75);
                font-size: 14px;
                padding: 8px 16px;
            }
            QPushButton.TabBtn:hover {
                background: rgba(255, 255, 255, 0.18);
                color: white;
            }
            QPushButton.TabBtn:checked {
                background: rgba(255, 255, 255, 0.28);
                border: 1px solid rgba(255, 255, 255, 0.45);
                color: white;
            }
            QPushButton#PowerBtn {
                background: rgba(210, 50, 50, 0.15);
                border: 1px solid rgba(255, 100, 100, 0.4);
                border-radius: 6px;
                color: white;
                font-size: 14px;
                padding: 8px 16px;
            }
            QPushButton#PowerBtn:hover {
                background: rgba(220, 60, 60, 0.65);
            }
        """)

        # Основной контейнер-виджет
        self.main_widget = QWidget(self)
        self.main_widget.setObjectName("MainWindow")

        outer_layout = QVBoxLayout(self.main_widget)
        outer_layout.setContentsMargins(14, 14, 14, 14)
        outer_layout.setSpacing(12)

        # Верхняя панель с вкладками и кнопкой выключения
        header_layout = QHBoxLayout()
        header_layout.setSpacing(8)

        self.tab_group = QButtonGroup(self)
        self.tab_group.idClicked.connect(self.on_tab_changed)

        # Список вкладок: (ID, Название на кнопке)
        tabs = [
            (0, "Избранное"),
            (1, "Интернет"),
            (2, "Офис"),
            (3, "Графика"),
            (4, "Все")
        ]

        for tab_id, title in tabs:
            btn = QPushButton(title)
            btn.setProperty("class", "TabBtn")
            btn.setCheckable(True)
            if tab_id == 0:
                btn.setChecked(True)
            self.tab_group.addButton(btn, tab_id)
            header_layout.addWidget(btn)

        header_layout.addStretch()

        # Кнопка выключения
        self.btn_power = QPushButton("Выключить")
        self.btn_power.setObjectName("PowerBtn")
        self.btn_power.setIcon(QIcon.fromTheme("system-shutdown"))
        self.btn_power.clicked.connect(self.shutdown_system)
        header_layout.addWidget(self.btn_power)

        outer_layout.addLayout(header_layout)

        # Область прокрутки
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFixedSize(MENU_WIDTH, MENU_HEIGHT)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        outer_layout.addWidget(self.scroll)

        # Кинетический скроллинг пальцем
        QScroller.grabGesture(self.scroll.viewport(), QScroller.LeftMouseButtonGesture)

        # Контейнер для сетки
        grid_widget = QWidget()
        self.grid_layout = QGridLayout(grid_widget)
        self.grid_layout.setSpacing(12)
        self.grid_layout.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        self.scroll.setWidget(grid_widget)

        # Компоновка самого окна
        window_layout = QVBoxLayout(self)
        window_layout.setContentsMargins(0, 0, 0, 0)
        window_layout.addWidget(self.main_widget)

        # По умолчанию загружаем Избранное (ID = 0)
        self.populate_grid(tab_id=0)

        # Центрирование окна на экране
        self.adjustSize()
        self.center_on_screen()

    def on_tab_changed(self, tab_id):
        self.scroll.verticalScrollBar().setValue(0)
        self.populate_grid(tab_id=tab_id)

    def shutdown_system(self):
        """Вызывает стандартное окно выхода/выключения KDE Plasma"""
        self.close()
        try:
            # Команда для вызова меню завершения работы в KDE
            subprocess.Popen([
                "qdbus", "org.kde.ksmserver", "/KSMServer",
                "logout", "-1", "2", "2"
            ])
        except Exception as e:
            print(f"Не удалось вызвать диалог выключения: {e}")

    def _load_desktop_app(self, desktop_id):
        try:
            return Gio.DesktopAppInfo.new(desktop_id)
        except TypeError:
            return None

    def get_plasma_favorites(self):
        db_path = os.path.expanduser("~/.local/share/kactivitymanagerd/resources/database")
        if not os.path.exists(db_path):
            return []

        favorites = []
        try:
            conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
            cursor = conn.cursor()

            query = """
                SELECT targettedResource 
                FROM ResourceLink 
                WHERE initiatingAgent = 'org.kde.plasma.favorites.applications'
                AND (usedActivity = '00000000-0000-0000-0000-000000000000' OR usedActivity = ':global')
            """
            cursor.execute(query)
            rows = cursor.fetchall()
            conn.close()

            apps_map = {}
            for (resource,) in rows:
                if resource.startswith("applications:"):
                    desktop_id = resource.removeprefix("applications:")
                    app_info = self._load_desktop_app(desktop_id)
                    if app_info and app_info.should_show():
                        apps_map[desktop_id] = app_info

            ordered_ids = self._get_favorites_order()
            for d_id in ordered_ids:
                if d_id in apps_map:
                    favorites.append(apps_map.pop(d_id))

            favorites.extend(apps_map.values())

        except sqlite3.Error as e:
            print(f"Ошибка чтения базы избранного KDE: {e}")

        return favorites

    def _get_favorites_order(self):
        config_path = os.path.expanduser("~/.config/kactivitymanagerd-statsrc")
        if not os.path.exists(config_path):
            return []

        config = configparser.ConfigParser(interpolation=None)
        config.read(config_path, encoding="utf-8")

        ordering_str = ""
        for section in config.sections():
            if "Favorites" in section:
                val = config.get(section, "ordering", fallback="").strip()
                if val:
                    ordering_str = val
                    if section.endswith("-global"):
                        break

        return [
            item.strip().removeprefix("applications:")
            for item in ordering_str.split(",")
            if item.strip().startswith("applications:")
        ]

    def get_apps_by_category(self, category_name=None):
        """Возвращает все приложения или отфильтрованные по XDG-категории"""
        apps = []
        for app in Gio.AppInfo.get_all():
            if not app.should_show():
                continue

            if category_name is None:
                apps.append(app)
            else:
                # Получаем строку категорий из .desktop файла (например, "Network;WebBrowser;")
                categories = app.get_categories() or ""
                if category_name in categories.split(";"):
                    apps.append(app)

        apps.sort(key=lambda a: a.get_display_name().lower())
        return apps

    def clear_grid(self):
        while self.grid_layout.count():
            item = self.grid_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

    def populate_grid(self, tab_id=0):
        self.clear_grid()

        if tab_id == 0:  # Избранное
            apps = self.get_plasma_favorites()



    def populate_grid(self, tab_id=0):
        self.clear_grid()

        if tab_id == 0:  # Избранное
            apps = self.get_plasma_favorites()
            if not apps:
                for d_id in ["systemsettings.desktop", "org.kde.dolphin.desktop", "org.kde.konsole.desktop"]:
                    app_info = self._load_desktop_app(d_id)
                    if app_info:
                        apps.append(app_info)
        elif tab_id == 1:  # Интернет
            apps = self.get_apps_by_category("Network")
        elif tab_id == 2:  # Офис
            apps = self.get_apps_by_category("Office")
        elif tab_id == 3:  # Графика
            apps = self.get_apps_by_category("Graphics")
        else:              # Все приложения
            apps = self.get_apps_by_category(None)

        for index, app in enumerate(apps):
            button = self.create_button(app)
            row = index // COLUMNS
            col = index % COLUMNS
            self.grid_layout.addWidget(button, row, col)

    def create_button(self, app):
        button = QToolButton()
        button.setFixedSize(BTN_WIDTH, BTN_HEIGHT)
        button.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
        button.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)

        display_name = app.get_display_name()
        button.setText(display_name)
        if app.get_description():
            button.setToolTip(app.get_description())

        if len(display_name) > 14:
            button.setText(display_name[:12] + "...")

        gicon = app.get_icon()
        if gicon is not None:
            icon_theme = Gio.Icon.to_string(gicon)
            qicon = QIcon.fromTheme(icon_theme)
            button.setIcon(qicon)
            button.setIconSize(QSize(ICON_SIZE, ICON_SIZE))

        button.clicked.connect(lambda: self.launch_application(app))
        return button

    def launch_application(self, app):
        try:
            app.launch([], None)
        except Exception as error:
            print(f"Не удалось запустить приложение: {error}")
        self.close()

    def center_on_screen(self):
        frame_gm = self.frameGeometry()
        screen = QApplication.desktop().screenNumber(QApplication.desktop().cursor().pos())
        center_point = QApplication.desktop().screenGeometry(screen).center()
        frame_gm.moveCenter(center_point)
        self.move(frame_gm.topLeft())

    def showEvent(self, event):
        super().showEvent(event)
        self.activateWindow()
        self.raise_()
        self.setFocus()

    def keyPressEvent(self, event: QKeyEvent):
        if event.key() == Qt.Key_Escape:
            self.close()
            event.accept()
        else:
            super().keyPressEvent(event)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    menu = MainMenu()
    menu.show()
    sys.exit(app.exec_())
