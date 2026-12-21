import re
from PyQt6.QtCore import Qt, QSize, QRegularExpression
from PyQt6.QtGui import QColor, QPainter, QFont, QSyntaxHighlighter, QTextCharFormat, QTextCursor, QTextFormat, \
    QKeySequence, QShortcut
from PyQt6.QtWidgets import (QWidget, QPlainTextEdit, QTextEdit, QApplication,
                             QVBoxLayout, QHBoxLayout, QLineEdit, QPushButton, QLabel, QFrame)


# --- ВИДЖЕТ НОМЕРОВ СТРОК ---
class LineNumberArea(QWidget):
    def __init__(self, editor):
        super().__init__(editor)
        self.codeEditor = editor

    def sizeHint(self):
        return QSize(self.codeEditor.line_number_area_width(), 0)

    def paintEvent(self, event):
        self.codeEditor.line_number_area_paint_event(event)


# --- ТЕКСТОВОЕ ПОЛ#1Е (САМ РЕДАКТОР) ---
class InnerEditor(QPlainTextEdit):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.lineNumberArea = LineNumberArea(self)
        self.blockCountChanged.connect(self.update_line_number_area_width)
        self.updateRequest.connect(self.update_line_number_area)
        self.cursorPositionChanged.connect(self.highlight_current_line)
        self.update_line_number_area_width(0)

        # --- ДОБАВЛЕНО: Настройка шрифта и ПРОЗРАЧНОСТИ ---
        font = QFont("JetBrains Mono", 10)
        font.setFamilies(["JetBrains Mono", "Consolas", "Courier New", "monospace"])
        font.setStyleHint(QFont.StyleHint.Monospace)
        self.setFont(font)

        # Важно: убираем рамку и делаем фон виджета прозрачным на уровне палитры
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setStyleSheet("background: transparent;") # Дублируем для надежности

    def line_number_area_width(self):
        digits = 1
        max_num = max(1, self.blockCount())
        while max_num >= 10: max_num /= 10; digits += 1
        return 10 + self.fontMetrics().horizontalAdvance('9') * digits

    def update_line_number_area_width(self, _):
        self.setViewportMargins(self.line_number_area_width(), 0, 0, 0)

    def update_line_number_area(self, rect, dy):
        if dy:
            self.lineNumberArea.scroll(0, dy)
        else:
            self.lineNumberArea.update(0, rect.y(), self.lineNumberArea.width(), rect.height())
        if rect.contains(self.viewport().rect()): self.update_line_number_area_width(0)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        cr = self.contentsRect()
        self.lineNumberArea.setGeometry(cr.left(), cr.top(), self.line_number_area_width(), cr.height())

    def line_number_area_paint_event(self, event):
        painter = QPainter(self.lineNumberArea)

        # --- ИЗМЕНЕНО: Вместо черного цвета #111 делаем легкую полупрозрачность или вообще убираем ---
        # Было: painter.fillRect(event.rect(), QColor("#111"))
        # Стало (легкая подложка, как в HTML дизайне):
        painter.fillRect(event.rect(), QColor(0, 0, 0, 30))

        block = self.firstVisibleBlock()
        blockNumber = block.blockNumber()
        top = self.blockBoundingGeometry(block).translated(self.contentOffset()).top()
        bottom = top + self.blockBoundingRect(block).height()

        while block.isValid() and top <= event.rect().bottom():
            if block.isVisible() and bottom >= event.rect().top():
                number = str(blockNumber + 1)
                # Цвет цифр
                painter.setPen(QColor("#555"))
                painter.drawText(0, int(top), self.lineNumberArea.width() - 4, self.fontMetrics().height(),
                                 Qt.AlignmentFlag.AlignRight, number)
            block = block.next()
            top = bottom
            bottom = top + self.blockBoundingRect(block).height()
            blockNumber += 1

    def highlight_current_line(self):
        extra = []
        if not self.isReadOnly():
            selection = QTextEdit.ExtraSelection()
            # --- ИЗМЕНЕНО: Цвет выделения текущей строки делаем более прозрачным ---
            # Было: #151518 (слишком плотный)
            selection.format.setBackground(QColor(255, 255, 255, 10))  # Очень легкая подсветка
            selection.format.setProperty(QTextFormat.Property.FullWidthSelection, True)
            selection.cursor = self.textCursor()
            selection.cursor.clearSelection()
            extra.append(selection)
        self.setExtraSelections(extra)

    # GO TO DEFINITION
    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and (
                QApplication.keyboardModifiers() & Qt.KeyboardModifier.ControlModifier):
            cursor = self.cursorForPosition(event.pos())
            cursor.select(QTextCursor.SelectionType.WordUnderCursor)
            word = cursor.selectedText()
            if word: self.find_definition(word)
            return
        super().mousePressEvent(event)

    def find_definition(self, word):
        patterns = [f"function\\s+{word}", f"class\\s+{word}", f"(var|let|const)\\s+{word}\\s*="]
        doc = self.document().toPlainText()
        for p in patterns:
            match = re.search(p, doc)
            if match:
                c = QTextCursor(self.document())
                c.setPosition(match.start())
                c.select(QTextCursor.SelectionType.LineUnderCursor)
                self.setTextCursor(c)
                self.centerCursor()
                return


# --- ГЛАВНЫЙ ВИДЖЕТ (РЕДАКТОР + ПОИСК) ---
class CodeEditorWidget(QWidget):
    def __init__(self):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self.editor = InnerEditor()
        layout.addWidget(self.editor)

        # Панель поиска (Стилизованная)
        self.search_panel = QFrame()
        self.search_panel.setStyleSheet("background: #18181b; border-top: 1px solid #333; padding: 4px;")
        self.search_panel.hide()

        sl = QHBoxLayout(self.search_panel)
        sl.setContentsMargins(0, 0, 0, 0)

        sl.addWidget(QLabel("Find:", styleSheet="color: #ccc; margin-left: 5px;"))

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Type text and press Enter...")
        self.search_input.setStyleSheet("background: #222; color: white; border: 1px solid #444; border-radius: 4px;")
        self.search_input.returnPressed.connect(self.find_next)
        sl.addWidget(self.search_input)

        btn_next = QPushButton("Next")
        btn_next.clicked.connect(self.find_next)
        btn_next.setStyleSheet("background: #333; color: white; padding: 2px 10px;")
        sl.addWidget(btn_next)

        btn_close = QPushButton("✕")
        btn_close.clicked.connect(self.search_panel.hide)
        btn_close.setStyleSheet("background: transparent; color: #f87171; font-weight: bold; font-size: 14px;")
        sl.addWidget(btn_close)

        layout.addWidget(self.search_panel)

        # Шорткат
        self.shortcut = QShortcut(QKeySequence("Ctrl+F"), self)
        self.shortcut.activated.connect(self.open_search)

    def open_search(self):
        self.search_panel.show()
        self.search_input.setFocus()
        self.search_input.selectAll()

    def find_next(self):
        text = self.search_input.text()
        if not text: return
        found = self.editor.find(text)
        if not found:
            self.editor.moveCursor(QTextCursor.MoveOperation.Start)
            found = self.editor.find(text)

        if not found:
            self.search_input.setStyleSheet("background: #522; color: white; border: 1px solid #f00;")
        else:
            self.search_input.setStyleSheet("background: #222; color: white; border: 1px solid #444;")

    def set_text(self, text):
        self.editor.setPlainText(text)

    def get_text(self):
        return self.editor.toPlainText()

    def get_document(self):
        return self.editor.document()


# --- ПОДСВЕТКА ---
class SyntaxHighlighter(QSyntaxHighlighter):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.rules = []
        fmt_kwd = QTextCharFormat();
        fmt_kwd.setForeground(QColor("#c084fc"));
        fmt_kwd.setFontWeight(QFont.Weight.Bold)
        fmt_str = QTextCharFormat();
        fmt_str.setForeground(QColor("#4ade80"))
        fmt_com = QTextCharFormat();
        fmt_com.setForeground(QColor("#71717a"))

        kwds = ["function", "var", "let", "const", "return", "if", "else", "new", "class", "this", "async", "await"]
        for k in kwds: self.rules.append((QRegularExpression(r"\b" + k + r"\b"), fmt_kwd))
        self.rules.append((QRegularExpression(r"\".*\""), fmt_str))
        self.rules.append((QRegularExpression(r"\'.*\'"), fmt_str))
        self.rules.append((QRegularExpression(r"//.*"), fmt_com))

    def highlightBlock(self, text):
        if len(text) > 4000:
            return
        for pattern, fmt in self.rules:
            match = pattern.match(text)
            while match.hasMatch():
                self.setFormat(match.capturedStart(), match.capturedLength(), fmt)
                match = pattern.match(text, match.capturedStart() + match.capturedLength())