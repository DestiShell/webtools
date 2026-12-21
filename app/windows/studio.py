# studio.py
import os
from urllib.parse import urlparse
from PyQt6.QtCore import Qt, QUrl, pyqtSignal, QSize, QPoint, QPointF
from PyQt6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QTreeWidget, QTreeWidgetItem, QSplitter, QLabel,
    QPushButton, QLineEdit, QFileDialog, QMessageBox, QTreeWidgetItemIterator, QFrame,
    QHeaderView, QGraphicsDropShadowEffect, QScrollBar, QStyleFactory
)
from PyQt6.QtGui import QColor, QFont, QCursor, QPalette, QLinearGradient, QPainter, QTextCursor, QRadialGradient, \
    QBrush, QPixmap, QIcon, QPen

try:
    import jsbeautifier

    HAS_BEAUTIFIER = True
except:
    HAS_BEAUTIFIER = False

from app.ui.editor_widgets import CodeEditorWidget, SyntaxHighlighter
from app.core.proxy_core import ORIGINAL_CACHE, NETWORK_CACHE, USER_INJECTIONS, DISABLED_INJECTIONS, is_text_ctype
from app.ui.theme import get_theme
C, STYLESHEET = get_theme('theme-standard')


class CloseTabButton(QPushButton):
    """Кнопка закрытия, которая рисует себя сама через QPainter (без картинок и шрифтов)"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(20, 20)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setObjectName("CloseTabButton")

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        # 1. Определяем цвета
        # Проверяем, активна ли вкладка (родитель)
        is_tab_active = self.parent().property("active") == "true"
        is_hovered = self.underMouse()
        is_tab_hovered = self.parent().underMouse()

        # Логика видимости (как вы просили: только если активна или навели на вкладку)
        if not is_tab_active and not is_tab_hovered:
            return  # Не рисуем ничего (прозрачно)

        if is_hovered:
            # При наведении на сам крестик: красная подложка + белый крестик
            bg_color = QColor(239, 68, 68, 40)  # Полупрозрачный красный фон
            icon_color = QColor("#ef4444")  # Ярко-красный крест

            # Рисуем фон
            painter.setBrush(bg_color)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawRoundedRect(self.rect(), 4, 4)
        else:
            # Обычное состояние (серый крест)
            icon_color = QColor("#71717a")

            # 2. Рисуем сам крестик (X)
        pen = QPen(icon_color)
        pen.setWidthF(1.5)  # Толщина линий (можно сделать 2.0 для жирности)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)  # Закругленные концы линий
        painter.setPen(pen)

        # Координаты (центруем крестик)
        # Размер кнопки 20x20. Отступ (padding) = 6px, значит крестик 8x8px
        pad = 6
        rect = self.rect()

        # Линия \
        painter.drawLine(pad, pad, rect.width() - pad, rect.height() - pad)
        # Линия /
        painter.drawLine(rect.width() - pad, pad, pad, rect.height() - pad)

class IconProvider:
    """Генерирует красивые иконки программно, чтобы не тащить файлы картинок"""

    @staticmethod
    def make_icon(color_hex, type="dot"):
        pixmap = QPixmap(16, 16)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        if type == "dot":
            # Рисуем цветную точку
            painter.setBrush(QColor(color_hex))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawEllipse(4, 4, 8, 8)

        elif type == "folder":
            # Рисуем папку
            painter.setBrush(QColor("#71717a"))  # Цвет папки
            painter.setPen(Qt.PenStyle.NoPen)
            # Упрощенная форма папки
            painter.drawRect(2, 4, 12, 9)
            painter.drawRect(2, 2, 6, 2)

        elif type == "globe":
            # Иконка сайта (глобус - просто кружок с обводкой)
            painter.setPen(QColor("#a1a1aa"))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawEllipse(2, 2, 12, 12)
            painter.drawLine(2, 8, 14, 8)

        painter.end()
        return QIcon(pixmap)

class GlassFrame(QFrame):
    """Кастомный фрейм со стеклянным эффектом"""

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        # Полупрозрачный фон с размытием
        painter.fillRect(self.rect(), QColor(20, 20, 23, 178))

        # Тонкая обводка
        painter.setPen(QColor(255, 255, 255, 20))
        painter.drawRect(self.rect())


class StudioWindow(QMainWindow):
    request_cookie_dump = pyqtSignal()
    request_reload = pyqtSignal()
    request_full_clone = pyqtSignal()
    request_open_cookies = pyqtSignal()
    request_open_scanner = pyqtSignal()

    def __init__(self):
        super().__init__()
        self.setWindowTitle("WebStudio Pro")
        self.resize(1400, 900)
        self.setStyleSheet(STYLESHEET)

        # Устанавливаем стиль Fusion для лучшего внешнего вида
        from PyQt6.QtWidgets import QStyleFactory
        self.setStyle(QStyleFactory.create('Fusion'))


        # Инициализация переменных ДО создания виджетов
        self.current_tabs = {}  # URL -> вкладка
        self.active_tab = None
        self.current_file_url = None
        self.current_file_type = ""

        central = QWidget()
        central.setObjectName("CentralWidget")
        self.setCentralWidget(central)
        main_layout = QHBoxLayout(central)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setHandleWidth(1)
        splitter.setStyleSheet("""
            QSplitter::handle {
                background-color: rgba(255, 255, 255, 0.05);
            }
            QSplitter::handle:hover {
                background-color: rgba(59, 130, 246, 0.3);
            }
        """)
        main_layout.addWidget(splitter)

        # === ЛЕВАЯ ПАНЕЛЬ ===
        side_panel = GlassFrame()
        side_panel.setObjectName("SidePanel")
        side_panel.setMinimumWidth(280)
        side_panel.setMaximumWidth(320)

        side_layout = QVBoxLayout(side_panel)
        side_layout.setContentsMargins(0, 0, 0, 0)
        side_layout.setSpacing(0)

        # 1. Бренд-хедер
        brand_frame = QFrame()
        brand_frame.setFixedHeight(60)
        brand_frame.setStyleSheet("""
            QFrame {
                background-color: transparent;
                border-bottom: 1px solid rgba(255, 255, 255, 0.08);
            }
        """)

        brand_layout = QHBoxLayout(brand_frame)
        brand_layout.setContentsMargins(20, 0, 20, 0)
        brand_layout.setSpacing(8)

        # Иконка молнии
        lightning_label = QLabel("⚡")
        lightning_label.setStyleSheet("""
            QLabel {
                font-size: 20px;
                color: #3b82f6;
            }
        """)
        brand_layout.addWidget(lightning_label)

        # Текст бренда
        brand_label = QLabel("WEB")
        brand_label.setObjectName("BrandLabel")
        brand_label.setStyleSheet("""
            QLabel#BrandLabel {
                font-size: 14px;
                font-weight: 700;
                letter-spacing: 0.5px;
                color: white;
                margin: 0;
                padding: 0;
            }
        """)
        brand_layout.addWidget(brand_label)

        # Акцентный текст
        accent_label = QLabel("STUDIO")
        accent_label.setObjectName("BrandAccent")
        brand_layout.addWidget(accent_label)

        brand_layout.addStretch()
        side_layout.addWidget(brand_frame)

        # 2. Поиск
        search_frame = QFrame()
        search_frame.setFixedHeight(70)
        search_frame.setStyleSheet("""
            QFrame {
                background-color: transparent;
            }
        """)

        search_layout = QVBoxLayout(search_frame)
        search_layout.setContentsMargins(15, 15, 15, 15)

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Search files...")
        self.search_input.returnPressed.connect(self.perform_global_search)
        search_layout.addWidget(self.search_input)

        side_layout.addWidget(search_frame)

        # 3. Заголовок дерева файлов
        tree_header = QLabel("SOURCE TREE")
        tree_header.setStyleSheet("""
            QLabel {
                color: #a1a1aa;
                font-size: 11px;
                font-weight: 600;
                padding: 0px 20px 8px 20px;
                background-color: transparent;
            }
        """)
        side_layout.addWidget(tree_header)

        # 4. Дерево файлов
        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.setRootIsDecorated(True)
        self.tree.setIndentation(15)
        self.tree.setAnimated(True)

        # Убираем все рамки и выделения
        self.tree.setFocusPolicy(Qt.FocusPolicy.NoFocus)

        self.tree.header().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.tree.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)

        self.tree.itemDoubleClicked.connect(self.load_file)
        self.tree.itemClicked.connect(self.on_item_clicked)

        side_layout.addWidget(self.tree, 1)

        # 5. Нижняя панель с кнопками
        bottom_panel = QFrame()
        bottom_panel.setObjectName("BottomPanel")
        bottom_panel.setFixedHeight(160)

        bottom_layout = QVBoxLayout(bottom_panel)
        bottom_layout.setContentsMargins(15, 15, 15, 15)
        bottom_layout.setSpacing(10)

        # Кнопка Download Site (Клонирование)
        self.btn_download = QPushButton("📥 CLONE FULL SITE")
        self.btn_download.setObjectName("MainButton")
        self.btn_download.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_download.clicked.connect(lambda: self.request_full_clone.emit())

        # Добавляем тень
        shadow = QGraphicsDropShadowEffect()
        shadow.setBlurRadius(15)
        shadow.setColor(QColor(59, 130, 246, 76))
        shadow.setOffset(0, 4)
        self.btn_download.setGraphicsEffect(shadow)

        bottom_layout.addWidget(self.btn_download)

        # Кнопка Save Cookies
        self.btn_cookies = QPushButton("🍪 SAVE COOKIES")
        self.btn_cookies.setObjectName("CookieButton")
        self.btn_cookies.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_cookies.clicked.connect(lambda: self.request_cookie_dump.emit())
        bottom_layout.addWidget(self.btn_cookies)

        # Кнопка Clear Network
        self.btn_clear_net = QPushButton("🧹 CLEAR NETWORK")
        self.btn_clear_net.setObjectName("CookieButton")
        self.btn_clear_net.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_clear_net.clicked.connect(self.clear_network)
        bottom_layout.addWidget(self.btn_clear_net)

        side_layout.addWidget(bottom_panel)
        splitter.addWidget(side_panel)

        # === ПРАВАЯ ПАНЕЛЬ ===
        right_panel = QWidget()
        right_panel.setObjectName("RightPanel")
        right_layout = QVBoxLayout(right_panel)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(0)

        # Верхняя панель с вкладками
        self.top_bar = QFrame()
        self.top_bar.setObjectName("TopBar")
        self.top_bar.setFixedHeight(50)

        self.tb_layout = QHBoxLayout(self.top_bar)
        self.tb_layout.setContentsMargins(20, 0, 20, 0)
        self.tb_layout.setSpacing(10)

        # Контейнер для реальных вкладок
        self.tabs_container = QWidget()
        self.tabs_layout = QHBoxLayout(self.tabs_container)
        self.tabs_layout.setContentsMargins(0, 0, 0, 0)
        self.tabs_layout.setSpacing(5)

        # Здесь будут реальные вкладки файлов
        self.tabs_layout.addStretch()

        self.tb_layout.addWidget(self.tabs_container)
        self.tb_layout.addStretch()

        # Панель действий
        actions_container = QWidget()
        actions_layout = QHBoxLayout(actions_container)
        actions_layout.setContentsMargins(0, 0, 0, 0)
        actions_layout.setSpacing(10)

        # Кнопка Find
        self.btn_find = QPushButton("🔍 Find")
        self.btn_find.setObjectName("ActionButton")
        self.btn_find.setCursor(Qt.CursorShape.PointingHandCursor)
        actions_layout.addWidget(self.btn_find)

        # Кнопка Reset
        self.btn_reset = QPushButton("↺ Reset")
        self.btn_reset.setObjectName("ActionButton")
        self.btn_reset.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_reset.clicked.connect(self.reset_code)
        actions_layout.addWidget(self.btn_reset)

        # Кнопка Save File
        self.btn_save_file = QPushButton("💾 Save File")
        self.btn_save_file.setObjectName("ActionButton")
        self.btn_save_file.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_save_file.clicked.connect(self.save_current_file)
        actions_layout.addWidget(self.btn_save_file)

        # Кнопка Inject
        self.btn_inject = QPushButton("⚡ Inject Payload")
        self.btn_inject.setObjectName("InjectButton")
        self.btn_inject.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_inject.clicked.connect(self.inject_code)
        actions_layout.addWidget(self.btn_inject)

        # Кнопка Reload
        self.btn_reload = QPushButton("⟳ Reload Browser")
        self.btn_reload.setObjectName("ActionButton")
        self.btn_reload.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_reload.setStyleSheet("background: #0ea5e9; color: white; border: none; padding: 6px 14px; border-radius: 6px;")
        self.btn_reload.clicked.connect(lambda: self.request_reload.emit())
        actions_layout.addWidget(self.btn_reload)

        self.tb_layout.addWidget(actions_container)
        right_layout.addWidget(self.top_bar)

        # Редактор кода - СОЗДАЕМ ПЕРЕД подключением сигналов
        self.editor_widget = CodeEditorWidget()
        self.highlighter = SyntaxHighlighter(self.editor_widget.get_document())
        right_layout.addWidget(self.editor_widget)

        # Теперь можно подключить кнопку Find к редактору
        self.btn_find.clicked.connect(self.editor_widget.open_search)

        # Статус бар с реальной информацией
        self.status_bar = QFrame()
        self.status_bar.setObjectName("StatusBar")
        self.status_bar.setFixedHeight(30)

        self.status_layout = QHBoxLayout(self.status_bar)
        self.status_layout.setContentsMargins(20, 0, 20, 0)

        # Левая часть: индикатор
        self.status_left = QWidget()
        self.left_layout = QHBoxLayout(self.status_left)
        self.left_layout.setContentsMargins(0, 0, 0, 0)
        self.left_layout.setSpacing(6)

        self.status_dot = QLabel()
        self.status_dot.setObjectName("StatusDot")
        self.status_dot.setFixedSize(6, 6)
        self.left_layout.addWidget(self.status_dot)

        self.status_text = QLabel("Ready")
        self.status_text.setObjectName("StatusText")
        self.left_layout.addWidget(self.status_text)

        self.status_layout.addWidget(self.status_left)
        self.status_layout.addStretch()

        # Правая часть: реальная информация о позиции
        self.status_right = QWidget()
        self.right_layout_info = QHBoxLayout(self.status_right)
        self.right_layout_info.setContentsMargins(0, 0, 0, 0)
        self.right_layout_info.setSpacing(20)

        # Будем обновлять эти метки
        self.label_encoding = QLabel("UTF-8")
        self.label_language = QLabel("")
        self.label_position = QLabel("Ln 1, Col 1")

        for label in [self.label_encoding, self.label_language, self.label_position]:
            label.setStyleSheet("""
                QLabel {
                    color: #a1a1aa;
                    font-size: 11px;
                    font-family: 'Inter', sans-serif;
                }
            """)
            self.right_layout_info.addWidget(label)

        self.status_layout.addWidget(self.status_right)
        right_layout.addWidget(self.status_bar)

        splitter.addWidget(right_panel)
        splitter.setStretchFactor(1, 1)

        # Подключаем обновление позиции курсора - ПОСЛЕ создания редактора
        self.editor_widget.editor.cursorPositionChanged.connect(self.update_cursor_position)

    def update_cursor_position(self):
        """Обновляет позицию курсора в статус баре"""
        cursor = self.editor_widget.editor.textCursor()
        line = cursor.blockNumber() + 1
        column = cursor.columnNumber() + 1
        self.label_position.setText(f"Ln {line}, Col {column}")

    def clear_network(self):
        """Очищает дерево файлов и кэш"""
        self.tree.clear()
        NETWORK_CACHE.clear()
        self.active_tab = None
        self.current_tabs.clear()
        # Очищаем физические вкладки GUI
        for i in reversed(range(self.tabs_layout.count())):
            widget = self.tabs_layout.itemAt(i).widget()
            if widget is not None:
                widget.setParent(None)
        self.editor_widget.editor.setPlainText("")
        self.status_text.setText("Network Cleared")
        self.status_dot.setStyleSheet("background-color: #71717a; border-radius: 3px;")

    def save_current_file(self):
        """Сохраняет текущий выбранный файл на диск"""
        if not self.active_tab:
            QMessageBox.warning(self, "Ошибка", "Нет активного файла для сохранения!")
            return
            
        url = self.current_tabs.get(self.active_tab)
        if not url: return
        
        content = NETWORK_CACHE.get(url)
        if not content: return
        
        filename = url.split("/")[-1]
        if not filename: filename = "index.html"
        if "?" in filename: filename = filename.split("?")[0]
            
        path, _ = QFileDialog.getSaveFileName(self, "Сохранить файл", filename)
        if path:
            try:
                data = content.encode("utf-8") if isinstance(content, str) else content
                with open(path, "wb") as f:
                    f.write(data)
                QMessageBox.information(self, "Успех", f"Файл {filename} успешно сохранен!")
            except Exception as e:
                QMessageBox.critical(self, "Ошибка", f"Не удалось сохранить: {str(e)}")

    def create_file_tab(self, url, filename):
        """Создает вкладку для реального файла"""
        # Определяем тип файла и цвет
        if ".js" in filename or "javascript" in url:
            file_type = "js"
            color = "#facc15"
        elif ".css" in filename:
            file_type = "css"
            color = "#8b5cf6"
        elif ".html" in filename:
            file_type = "html"
            color = "#f97316"
        else:
            file_type = "txt"
            color = "#a1a1aa"

        # Создаем вкладку
        tab = QFrame()
        tab.setObjectName("Tab")
        tab.setProperty("active", "false")
        tab.setCursor(Qt.CursorShape.PointingHandCursor)
        tab.setFixedHeight(30)

        layout = QHBoxLayout(tab)
        layout.setContentsMargins(12, 0, 12, 0)
        layout.setSpacing(8)

        # Точка цвета файла
        dot = QLabel()
        dot.setFixedSize(8, 8)
        dot.setStyleSheet(f"""
            QLabel {{
                background-color: {color};
                border-radius: 4px;
                box-shadow: 0 0 5px {color}40;
            }}
        """)
        layout.addWidget(dot)

        # Название файла (белый текст)
        label = QLabel(filename)
        label.setStyleSheet("""
            QLabel {
                color: #a1a1aa;
                font-size: 12px;
                font-family: 'Inter', sans-serif;
            }
        """)
        layout.addWidget(label)

        # Кнопка закрытия
        close_btn = CloseTabButton(tab)
        close_btn.setObjectName("CloseTabButton")  # <--- ВАЖНО: Даем имя для CSS
        close_btn.setFixedSize(20, 20)  # Чуть больше область клика
        close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        # Стили убираем отсюда, они будут в theme.py для гибкости

        close_btn.clicked.connect(lambda: self.close_tab(url))
        layout.addWidget(close_btn)

        # Сохраняем данные
        tab.url = url
        tab.filename = filename
        tab.file_type = file_type
        tab.color = color

        # Обработчик клика
        tab.mousePressEvent = lambda e: self.activate_file_tab(tab, url)

        return tab

    def activate_file_tab(self, tab, url):
        """Активирует вкладку файла и загружает его"""
        # Деактивируем все вкладки
        for existing_tab in self.current_tabs.values():
            existing_tab.setProperty("active", "false")
            existing_tab.style().polish(existing_tab)

        # Активируем выбранную
        tab.setProperty("active", "true")
        tab.style().polish(tab)
        self.active_tab = tab

        # Загружаем файл
        self.load_file_from_url(url)

        # Обновляем информацию о языке
        self.label_language.setText(tab.file_type.upper())

    def close_tab(self, url):
        """Закрывает вкладку файла"""
        if url in self.current_tabs:
            tab = self.current_tabs[url]

            # Удаляем из layout
            self.tabs_layout.removeWidget(tab)
            tab.deleteLater()
            del self.current_tabs[url]

            # Если это была активная вкладка, активируем другую
            if self.active_tab == tab and self.current_tabs:
                next_url, next_tab = next(iter(self.current_tabs.items()))
                self.activate_file_tab(next_tab, next_url)
            elif not self.current_tabs:
                # Нет открытых вкладок
                self.active_tab = None
                self.editor_widget.set_text("")
                self.status_text.setText("Ready")
                self.label_language.setText("")

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)  # Сглаживание

        # 1. Заливаем основным черным цветом (#09090b)
        painter.fillRect(self.rect(), QColor(C['bg']))

        # Размеры окна
        w = self.width()
        h = self.height()

        # 2. Градиент 1: Синий (Слева сверху - 10% 20%)
        # radial-gradient(circle at 10% 20%, rgba(59, 130, 246, 0.08) 0%, transparent 40%)
        # 0.08 * 255 ≈ 20 (альфа канал)

        blue_center = QPointF(w * 0.1, h * 0.2)
        radius_1 = max(w, h) * 0.6  # Радиус примерно 60% экрана

        grad1 = QRadialGradient(blue_center, radius_1)
        r, g, b = C['glow_blue']
        grad1.setColorAt(0, QColor(r, g, b, 25))  # Центр (немного ярче, 25 alpha)
        grad1.setColorAt(0.5, QColor(r, g, b, 0))  # Края прозрачные

        painter.fillRect(self.rect(), QBrush(grad1))

        # 3. Градиент 2: Фиолетовый (Справа снизу - 90% 80%)
        # radial-gradient(circle at 90% 80%, rgba(139, 92, 246, 0.08) 0%, transparent 40%)

        purple_center = QPointF(w * 0.9, h * 0.8)
        radius_2 = max(w, h) * 0.6

        grad2 = QRadialGradient(purple_center, radius_2)
        r2, g2, b2 = C['glow_purple']
        grad2.setColorAt(0, QColor(r2, g2, b2, 25))
        grad2.setColorAt(0.5, QColor(r2, g2, b2, 0))

        painter.fillRect(self.rect(), QBrush(grad2))

    def add_log(self, url, method, ctype):
        """Добавляет запись в дерево файлов"""
        if not url or not is_text_ctype(ctype, url):
            return

        parsed = QUrl(url)
        host = parsed.host()
        if not host:
            return

        path = parsed.path()
        if path.startswith("/"):
            path = path[1:]
        parts = [p for p in path.split("/") if p]
        if not parts:
            parts = ["index.html"]

        root = self._find_or_create_root(host)
        parent = root

        # Создаем папки
        for folder in parts[:-1]:
            parent = self._find_or_create_folder(parent, folder)

        # Создаем файл
        filename = parts[-1]
        item = self._find_or_create_file(parent, filename, url, ctype)

        # Автоматически разворачиваем корень
        root.setExpanded(True)

    def _find_or_create_root(self, host):
        """Находит или создает корневой элемент для хоста"""
        for i in range(self.tree.topLevelItemCount()):
            item = self.tree.topLevelItem(i)
            if item.text(0) == host:  # Убрали эмодзи из сравнения
                return item

        # Создаем новый корень
        item = QTreeWidgetItem(self.tree)
        item.setText(0, host)  # Только текст
        item.setIcon(0, IconProvider.make_icon(None, "globe"))  # Иконка отдельно
        item.setForeground(0, QColor("#e4e4e7"))

        # Шрифт для корня можно сделать чуть жирнее
        f = item.font(0)
        f.setBold(True)
        item.setFont(0, f)

        item.setExpanded(True)
        return item

    def _find_or_create_folder(self, parent, folder_name):
        """Находит или создает папку"""
        for i in range(parent.childCount()):
            item = parent.child(i)
            if item.text(0) == folder_name:
                return item

        # Создаем новую папку
        item = QTreeWidgetItem(parent)
        item.setText(0, folder_name)
        item.setIcon(0, IconProvider.make_icon(None, "folder"))  # Иконка папки
        item.setForeground(0, QColor("#a1a1aa"))
        return item

    def _find_or_create_file(self, parent, filename, url, ctype):
        """Находит или создает файл с правильной иконкой"""
        for i in range(parent.childCount()):
            item = parent.child(i)
            if item.data(0, Qt.ItemDataRole.UserRole) == url:
                return item

        # Определяем цвет точки
        color = "#a1a1aa"  # Серый по умолчанию
        if ".js" in filename or "javascript" in ctype:
            color = "#facc15"  # Yellow
        elif ".css" in filename:
            color = "#8b5cf6"  # Purple
        elif ".html" in filename:
            color = "#f97316"  # Orange

        # Создаем новый файл
        item = QTreeWidgetItem(parent)
        item.setData(0, Qt.ItemDataRole.UserRole, url)
        item.setText(0, filename)  # Чистый текст без пробелов и эмодзи
        item.setIcon(0, IconProvider.make_icon(color, "dot"))  # Цветная точка
        item.setForeground(0, QColor("#d4d4d8"))
        item.setToolTip(0, url)

        return item

    def on_item_clicked(self, item, column):
        """Обработчик клика по элементу дерева"""
        url = item.data(0, Qt.ItemDataRole.UserRole)
        if url:
            # Если файл уже открыт, активируем его вкладку
            if url in self.current_tabs:
                self.activate_file_tab(self.current_tabs[url], url)
            else:
                # Иначе создаем новую вкладку и открываем файл
                filename = item.text(0)
                self.open_file_in_new_tab(url, filename)

    def open_url_in_editor(self, url):
        """Открывает URL из Network Inspector прямо в Studio"""
        if not url:
            return
        self.add_log(url, "GET", "text/plain")
        filename = url.split("/")[-1].split("?")[0] or "index.html"
        if url in self.current_tabs:
            self.activate_file_tab(self.current_tabs[url], url)
        else:
            self.open_file_in_new_tab(url, filename)
        self.show()
        self.raise_()
        self.activateWindow()

    def open_file_in_new_tab(self, url, filename):
        """Открывает файл в новой вкладке"""
        # Создаем вкладку
        tab = self.create_file_tab(url, filename)

        # Добавляем в layout перед stretch
        self.tabs_layout.insertWidget(self.tabs_layout.count() - 1, tab)

        # Сохраняем
        self.current_tabs[url] = tab

        # Активируем
        self.activate_file_tab(tab, url)

    def load_file_from_url(self, url):
        """Загружает файл по URL"""
        self.current_file_url = url

        # Обновляем статус
        filename = url.split("/")[-1]
        if not filename:
            filename = "index.html"

        self.status_text.setText(f"Editing: {filename}")

        # Загружаем контент
        content = USER_INJECTIONS.get(url, ORIGINAL_CACHE.get(url, NETWORK_CACHE.get(url, "")))

        # Форматируем если нужно
        if HAS_BEAUTIFIER and len(content) < 500000:
            try:
                if url.endswith(".js"):
                    content = jsbeautifier.beautify(content)
                elif url.endswith(".html"):
                    content = jsbeautifier.beautify_html(content)
            except Exception as e:
                print(f"Formatting error: {e}")

        self.editor_widget.set_text(content)

        # Сбрасываем статус инъекции
        self.status_dot.setProperty("injected", "false")
        self.status_dot.style().polish(self.status_dot)

    def paintEvent(self, event):
        """Рисуем фон 1-в-1 как в CSS radial-gradient"""
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        # 1. Заливаем основной темный фон (#09090b)
        painter.fillRect(self.rect(), QColor("#09090b"))

        width = self.width()
        height = self.height()

        # 2. Эмуляция CSS: radial-gradient(circle at 10% 20%, rgba(59, 130, 246, 0.08) 0%, transparent 40%)
        # Синее свечение слева сверху
        # Центр (10% ширины, 20% высоты), радиус (около 50% ширины для мягкости)
        grad_blue = QRadialGradient(width * 0.1, height * 0.2, width * 0.5)
        grad_blue.setColorAt(0, QColor(59, 130, 246, 25))  # Немного усилил прозрачность для видимости
        grad_blue.setColorAt(1, QColor(0, 0, 0, 0))  # Прозрачный
        painter.fillRect(self.rect(), QBrush(grad_blue))

        # 3. Эмуляция CSS: radial-gradient(circle at 90% 80%, rgba(139, 92, 246, 0.08) 0%, transparent 40%)
        # Фиолетовое свечение справа снизу
        grad_purple = QRadialGradient(width * 0.9, height * 0.8, width * 0.6)
        grad_purple.setColorAt(0, QColor(139, 92, 246, 25))
        grad_purple.setColorAt(1, QColor(0, 0, 0, 0))
        painter.fillRect(self.rect(), QBrush(grad_purple))

    def load_file(self, item):
        """Обработчик двойного клика по файлу"""
        url = item.data(0, Qt.ItemDataRole.UserRole)
        if not url:
            # Это папка - переключаем раскрытие
            item.setExpanded(not item.isExpanded())
            return

        filename = item.text(0).split(" ")[-1]

        # Если файл еще не открыт, открываем его
        if url not in self.current_tabs:
            self.open_file_in_new_tab(url, filename)

    def perform_global_search(self):
        """Поиск по дереву файлов"""
        text = self.search_input.text().lower()
        it = QTreeWidgetItemIterator(self.tree, QTreeWidgetItemIterator.IteratorFlag.All)

        if text:
            # Сначала скрываем все
            while it.value():
                it.value().setHidden(True)
                it += 1
            it = QTreeWidgetItemIterator(self.tree, QTreeWidgetItemIterator.IteratorFlag.All)

        matches = 0
        while it.value():
            item = it.value()
            match = False

            if not text:
                item.setHidden(False)
                match = True
            else:
                # Проверяем имя файла
                if text in item.text(0).lower():
                    match = True

                # Проверяем URL
                url = item.data(0, Qt.ItemDataRole.UserRole)
                if not match and url and url in NETWORK_CACHE:
                    if text in NETWORK_CACHE[url].lower():
                        match = True

            if match:
                matches += 1
                item.setHidden(False)
                # Показываем родителей
                parent = item.parent()
                while parent:
                    parent.setHidden(False)
                    parent.setExpanded(True)
                    parent = parent.parent()

            it += 1

        if text:
            self.status_text.setText(f"Found {matches} matches.")
        else:
            self.status_text.setText("Ready")

    def inject_code(self):
        """Инжектирует код через прокси"""
        if self.current_file_url:
            USER_INJECTIONS[self.current_file_url] = self.editor_widget.get_text()

            # Меняем статус
            self.status_dot.setProperty("injected", "true")
            self.status_dot.style().polish(self.status_dot)

            self.status_text.setText("INJECTION ACTIVE (Proxy Intercept)")
            self.status_text.setStyleSheet("""
                QLabel#StatusText {
                    color: #ef4444;
                    font-size: 11px;
                    font-family: 'Inter', sans-serif;
                }
            """)

    def reset_code(self):
        """Сбрасывает инжектированный код"""
        if self.current_file_url and self.current_file_url in USER_INJECTIONS:
            del USER_INJECTIONS[self.current_file_url]

            # Возвращаем нормальный статус
            self.status_dot.setProperty("injected", "false")
            self.status_dot.style().polish(self.status_dot)

            self.status_text.setText("System Ready.")
            self.status_text.setStyleSheet("""
                QLabel#StatusText {
                    color: #a1a1aa;
                    font-size: 11px;
                    font-family: 'Inter', sans-serif;
                }
            """)

            # Перезагружаем файл
            self.load_file_from_url(self.current_file_url)

    def dump_site(self):
        """Сохраняет весь сайт на диск"""
        folder = QFileDialog.getExistingDirectory(self, "Save Site")
        if not folder:
            return

        count = 0
        for url, content in NETWORK_CACHE.items():
            try:
                p = urlparse(url)
                path = p.path
                if not path or path == "/":
                    path = "/index.html"
                elif path.endswith("/"):
                    path = path + "index.html"

                if path.startswith("/"):
                    path = path[1:]

                full_path = os.path.join(folder, p.netloc, path)
                os.makedirs(os.path.dirname(full_path), exist_ok=True)

                with open(full_path, "w", encoding="utf-8") as f:
                    f.write(content)
                count += 1
            except Exception as e:
                print(f"Error saving {url}: {e}")

        # Показываем уведомление
        msg_box = QMessageBox(self)
        msg_box.setWindowTitle("Site Dump Complete")
        msg_box.setText(f"✅ Successfully saved {count} files to:\n{folder}")
        msg_box.setStyleSheet("""
            QMessageBox {
                background-color: #09090b;
                color: #e4e4e7;
            }
            QMessageBox QLabel {
                color: #e4e4e7;
            }
            QMessageBox QPushButton {
                background-color: #3b82f6;
                color: white;
                border: none;
                padding: 8px 16px;
                border-radius: 6px;
                font-weight: 600;
            }
            QMessageBox QPushButton:hover {
                background-color: #4b8bfb;
            }
        """)
        msg_box.exec()
        # 1