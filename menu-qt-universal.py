#!/usr/bin/env python3
import os
import sqlite3
import sys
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

        # 2. Стилизация через QSS (добавлены стили для кнопок вкладок)
        self.setStyleSheet("""
            QWidget#MainWindow {
                background-color: rgba(0, 0, 0, 0.75);
                border: 1px solid rgba(255, 255, 255, 0.2);
                border-radius: 4px;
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
                border-radius: 4px;
                color: white;
                padding: 10px;
            }
            QToolButton:hover {
                background: rgba(255, 255, 255, 0.2);
            }
            QPushButton.TabBtn {
                background: rgba(255, 255, 255, 0.08);
                border: 1px solid rgba(255, 255, 255, 0.15);
                border-radius: 4px;
                color: rgba(255, 255, 255, 0.75);
                font-size: 14px;
                padding: 6px 16px;
            }
            QPushButton.TabBtn:hover {
                background: rgba(255, 255, 255, 0.15);
                color: white;
            }
            QPushButton.TabBtn:checked {
                background: rgba(255, 255, 255, 0.25);
                border: 1px solid rgba(255, 255, 255, 0.4);
                color: white;
                font-weight: bold;
            }
        """)

        # Основной контейнер-виджет
        self.main_widget = QWidget(self)
        self.main_widget.setObjectName("MainWindow")

        # Главный вертикальный Layout
        outer_layout = QVBoxLayout(self.main_widget)
        outer_layout.setContentsMargins(12, 12, 12, 12)
        outer_layout.setSpacing(10)

        # Верхняя панель с переключателями
        header_layout = QHBoxLayout()
        header_layout.setSpacing(8)

        self.btn_fav = QPushButton("Избранное")
        self.btn_fav.setProperty("class", "TabBtn")
        self.btn_fav.setCheckable(True)
        self.btn_fav.setChecked(True)

        self.btn_all = QPushButton("Все приложения")
        self.btn_all.setProperty("class", "TabBtn")
        self.btn_all.setCheckable(True)

        self.tab_group = QButtonGroup(self)
        self.tab_group.addButton(self.btn_fav, 0)
        self.tab_group.addButton(self.btn_all, 1)
        self.tab_group.idClicked.connect(self.on_tab_changed)

        header_layout.addWidget(self.btn_fav)
        header_layout.addWidget(self.btn_all)
        header_layout.addStretch()
        outer_layout.addLayout(header_layout)

        # Прокрутка
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFixedSize(980, 620)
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

        # По умолчанию загружаем Избранное
        self.populate_grid(only_favorites=True)

        # Центрирование окна на экране
        self.adjustSize()
        self.center_on_screen()

    def on_tab_changed(self, tab_id):
        # Сбрасываем прокрутку наверх при переключении
        self.scroll.verticalScrollBar().setValue(0)
        self.populate_grid(only_favorites=(tab_id == 0))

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
            # Открываем базу в режиме "только чтение" (uri=True), чтобы не блокировать kactivitymanagerd
            conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
            cursor = conn.cursor()

            # Запрашиваем все приложения из глобального избранного
            query = """
                SELECT targettedResource 
                FROM ResourceLink 
                WHERE initiatingAgent = 'org.kde.plasma.favorites.applications'
                AND (usedActivity = '00000000-0000-0000-0000-000000000000' OR usedActivity = ':global')
            """
            cursor.execute(query)
            rows = cursor.fetchall()
            conn.close()

            # Собираем словарь доступных приложений: {desktop_id: app_info}
            apps_map = {}
            for (resource,) in rows:
                if resource.startswith("applications:"):
                    desktop_id = resource.removeprefix("applications:")
                    app_info = self._load_desktop_app(desktop_id)
                    if app_info and app_info.should_show():
                        apps_map[desktop_id] = app_info

            # Читаем порядок сортировки из statsrc (если пользователь менял порядок иконок)
            ordered_ids = self._get_favorites_order()
            
            # Сначала добавляем те, что есть в списке сортировки
            for d_id in ordered_ids:
                if d_id in apps_map:
                    favorites.append(apps_map.pop(d_id))
            
            # Затем добавляем остальные (свежедобавленные пользователем)
            favorites.extend(apps_map.values())

        except sqlite3.Error as e:
            print(f"Ошибка чтения базы избранного KDE: {e}")

        return favorites

    def _get_favorites_order(self):
        """Вспомогательный метод для получения пользовательского порядка иконок из statsrc"""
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





    def get_all_applications(self):
        apps = [app for app in Gio.AppInfo.get_all() if app.should_show()]
        apps.sort(key=lambda a: a.get_display_name().lower())
        return apps

    def clear_grid(self):
        while self.grid_layout.count():
            item = self.grid_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

    def populate_grid(self, only_favorites=True):
        self.clear_grid()

        if only_favorites:
            apps = self.get_plasma_favorites()
            if not apps:
                for d_id in ["systemsettings.desktop", "org.kde.dolphin.desktop", "org.kde.konsole.desktop"]:
                    app_info = self._load_desktop_app(d_id)
                    if app_info:
                        apps.append(app_info)
        else:
            apps = self.get_all_applications()

        max_columns = 8
        for index, app in enumerate(apps):
            button = self.create_button(app)
            row = index // max_columns
            col = index % max_columns
            self.grid_layout.addWidget(button, row, col)

    def create_button(self, app):
        button = QToolButton()
        button.setFixedSize(110, 90)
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
            button.setIconSize(QSize(48, 48))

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



