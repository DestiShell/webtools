def get_theme(theme_name='theme-standard', adaptive_bg=None):
    # theme.py
    # --- ЦВЕТОВАЯ ПАЛИТРА (GUI.HTML STYLE) ---
    C = {
        # Основные цвета
        "bg": "#09090b",  # var(--bg-color)
        "bg_glass": "rgba(20, 20, 23, 0.7)",  # var(--bg-glass)
        "bg_panel": "rgba(0, 0, 0, 0.2)",  # Фон панелей
        "sidebar": "rgba(20, 20, 23, 0.95)",
    
        # Границы и разделители
        "border": "rgba(255, 255, 255, 0.08)",
        "border_light": "rgba(255, 255, 255, 0.12)",
        "border_dark": "rgba(0, 0, 0, 0.3)",
    
        "glow_blue": "rgba(59, 130, 246, 20)",  # 0.08 alpha ~ 20 int
        "glow_purple": "rgba(139, 92, 246, 20)",
    
        # Акцентные цвета
        "accent": "#3b82f6",  # Основной синий
        "accent_light": "#60a5fa",
        "accent_dark": "#2563eb",
        "accent_gradient_start": "#3b82f6",
        "accent_gradient_end": "#2563eb",
    
        # Статусные цвета
        "success": "#10b981",
        "success_light": "#34d399",
        "danger": "#ef4444",
        "danger_light": "#f87171",
        "warning": "#f59e0b",
        "warning_light": "#fbbf24",
    
        "text": "#d4d4d8",         # Светло-серый (не белый)
        "text_muted": "#71717a",   # Темно-серый
        "text_active": "#ffffff",
    
        # Цвета для типов файлов
        "js": "#facc15",  # Желтый JS
        "html": "#f97316",  # Оранжевый HTML
        "css": "#8b5cf6",  # Фиолетовый CSS
        "txt": "#a1a1aa",  # Серый для текста
    
        "button_bg": "#18181b",
        "button_border": "#27272a",
    
        "text_disabled": "#71717a",  # Отключенный текст
    
        # Состояния
        "hover": "rgba(255, 255, 255, 0.05)",
        "hover_dark": "rgba(0, 0, 0, 0.1)",
        "active": "rgba(255, 255, 255, 0.08)",
        "active_item": "rgba(59, 130, 246, 0.15)",
        "selection": "rgba(59, 130, 246, 0.3)",
    
        # Тени и эффекты
        "shadow_light": "rgba(59, 130, 246, 0.3)",
        "shadow_medium": "rgba(59, 130, 246, 0.4)",
        "shadow_dark": "rgba(0, 0, 0, 0.5)",
        "glow_accent": "rgba(59, 130, 246, 0.5)",
        "glow_success": "rgba(16, 185, 129, 0.4)",
        "glow_warning": "rgba(245, 158, 11, 0.4)",
    
        # Специальные элементы
        "tab_active": "rgba(255, 255, 255, 0.08)",
        "scroll_handle": "rgba(255, 255, 255, 0.1)",
        "scroll_handle_hover": "rgba(255, 255, 255, 0.2)",
        "line_numbers": "rgba(255, 255, 255, 0.2)",
        "search_highlight": "rgba(245, 158, 11, 0.3)",
    }
    
    
    # --- DYNAMIC THEME OVERRIDES ---
    if theme_name == 'theme-light-glass':
        C['bg'] = '#f8fafc'
        C['bg_glass'] = 'rgba(255, 255, 255, 0.7)'
        C['text'] = '#0f172a'
        C['text_muted'] = '#334155'
        C['text_active'] = '#020617'
        C['border'] = 'rgba(0, 0, 0, 0.1)'
        C['hover'] = 'rgba(0, 0, 0, 0.05)'
        C['active'] = 'rgba(0, 0, 0, 0.08)'
        C['button_bg'] = '#ffffff'
        C['button_border'] = '#e2e8f0'
    elif theme_name == 'theme-ocean-hybrid':
        C['bg'] = '#0f172a'
        C['bg_glass'] = 'rgba(15, 23, 42, 0.7)'
        C['accent'] = '#06b6d4'
        C['text'] = '#cbd5e1'
        C['text_active'] = '#ffffff'
        C['border'] = 'rgba(255, 255, 255, 0.1)'
    elif theme_name == 'theme-sunset':
        C['bg'] = '#1c0a14'
        C['bg_glass'] = 'rgba(42, 18, 21, 0.7)'
        C['accent'] = '#f43f5e'
        C['text'] = '#e2e8f0'
        C['border'] = 'rgba(255, 255, 255, 0.1)'
    elif theme_name == 'theme-cyber-pink':
        C['bg'] = '#1a0b1c'
        C['bg_glass'] = 'rgba(26, 11, 28, 0.7)'
        C['accent'] = '#ec4899'
        C['text'] = '#fbcfe8'
        C['text_active'] = '#ffffff'
        C['border'] = 'rgba(236, 72, 153, 0.2)'
        C['active'] = 'rgba(236, 72, 153, 0.15)'
    elif theme_name == 'theme-mint-light':
        C['bg'] = '#f0fdf4'
        C['bg_glass'] = 'rgba(255, 255, 255, 0.8)'
        C['accent'] = '#10b981'
        C['text'] = '#022c22'
        C['text_muted'] = '#065f46'
        C['text_active'] = '#022c22'
        C['text_disabled'] = '#6ee7b7'
        C['border'] = 'rgba(16, 185, 129, 0.2)'
        C['hover'] = 'rgba(16, 185, 129, 0.1)'
        C['active'] = 'rgba(16, 185, 129, 0.15)'
        C['hover_dark'] = 'rgba(0, 0, 0, 0.05)'
        C['button_bg'] = '#ffffff'
        C['button_border'] = '#6ee7b7'
    elif theme_name == 'theme-amber-glow':
        C['bg'] = '#1c1917'
        C['bg_glass'] = 'rgba(28, 25, 23, 0.8)'
        C['accent'] = '#f59e0b'
        C['text'] = '#d6d3d1'
        C['text_active'] = '#ffffff'
        C['text_muted'] = '#78716c'
        C['border'] = 'rgba(245, 158, 11, 0.15)'
        C['active'] = 'rgba(245, 158, 11, 0.1)'
    elif theme_name == 'theme-lavender-light':
        C['bg'] = '#faf5ff'
        C['bg_glass'] = 'rgba(255, 255, 255, 0.85)'
        C['accent'] = '#a855f7'
        C['text'] = '#3b0764'
        C['text_muted'] = '#6b21a8'
        C['text_active'] = '#2e1065'
        C['text_disabled'] = '#d8b4fe'
        C['border'] = 'rgba(168, 85, 247, 0.2)'
        C['active'] = 'rgba(168, 85, 247, 0.15)'
        C['hover_dark'] = 'rgba(0, 0, 0, 0.05)'
        C['button_bg'] = '#ffffff'
        C['button_border'] = '#e9d5ff'
    elif theme_name == 'theme-soft-peach':
        C['bg'] = '#fff7ed'
        C['bg_glass'] = 'rgba(255, 255, 255, 0.85)'
        C['accent'] = '#f97316'
        C['text'] = '#431407'
        C['text_muted'] = '#9a3412'
        C['text_active'] = '#431407'
        C['text_disabled'] = '#fdba74'
        C['border'] = 'rgba(249, 115, 22, 0.2)'
        C['active'] = 'rgba(249, 115, 22, 0.15)'
        C['hover_dark'] = 'rgba(0, 0, 0, 0.05)'
        C['button_bg'] = '#ffffff'
        C['button_border'] = '#fed7aa'
    elif theme_name == 'theme-neon-cyan':
        C['bg'] = '#083344'
        C['bg_glass'] = 'rgba(8, 51, 68, 0.8)'
        C['accent'] = '#22d3ee'
        C['text'] = '#cffafe'
        C['text_muted'] = '#67e8f9'
        C['text_active'] = '#ffffff'
        C['border'] = 'rgba(34, 211, 238, 0.2)'
        C['active'] = 'rgba(34, 211, 238, 0.15)'
    elif theme_name == 'theme-volcano':
        C['bg'] = '#2a0a0a'
        C['bg_glass'] = 'rgba(42, 10, 10, 0.8)'
        C['accent'] = '#ef4444'
        C['text'] = '#fecaca'
        C['text_muted'] = '#f87171'
        C['text_active'] = '#ffffff'
        C['border'] = 'rgba(239, 68, 68, 0.2)'
        C['active'] = 'rgba(239, 68, 68, 0.15)'
    elif theme_name == 'theme-adaptive':
        bg = adaptive_bg if adaptive_bg else '#083344'
        C['bg'] = bg
        # Calculate a darker glass based on hex (approx)
        C['bg_glass'] = bg
        C['accent'] = '#22d3ee'
        C['text'] = '#cffafe'
        C['text_muted'] = '#67e8f9'
        C['text_active'] = '#ffffff'
        C['border'] = 'rgba(255, 255, 255, 0.15)'
        C['active'] = 'rgba(255, 255, 255, 0.1)'
        C['hover_dark'] = 'rgba(0, 0, 0, 0.2)'
        C['button_bg'] = 'rgba(0, 0, 0, 0.3)'
        C['button_border'] = 'rgba(255, 255, 255, 0.2)'

    STYLESHEET = f"""
    /* === ГЛОБАЛЬНЫЙ СБРОС === */
    * {{
        outline: 0;
        border: none;
        background: transparent;
        selection-background-color: {C['selection']};
    }}
    
    QMainWindow, #MainWindowBg {{
        background-color: {C['bg']};
    }}
    
    QWidget {{
        color: {C['text']};
        font-family: 'Inter', 'Segoe UI', sans-serif;
        font-size: 13px;
    }}
    
    /* === СПЛИТТЕРЫ (РАЗДЕЛИТЕЛИ) === */
    QSplitter::handle {{
        background-color: {C['border']};
        width: 1px;
        height: 1px;
    }}
    
    QSplitter::handle:hover {{
        background-color: rgba(59, 130, 246, 0.3);
    }}
    
    /* === ВКЛАДКИ (TABS) === */
    QTabWidget {{
        background: transparent;
        border: none;
    }}
    
    QTabWidget::pane {{
        border: none;
        background: transparent;
    }}
    
    QTabBar {{
        background: transparent;
        border: none;
        qproperty-drawBase: 0;
    }}
    
    QTabBar::tab {{
        background: {C['hover']};
        color: {C['text_muted']};
        padding: 6px 14px;
        min-width: 120px;
        max-width: 200px;
        border-top-left-radius: 8px;
        border-top-right-radius: 8px;
        border-bottom-left-radius: 0px;
        border-bottom-right-radius: 0px;
        margin-right: 2px;
        margin-top: 6px;
        border: none;
        font-weight: 500;
        font-family: 'Inter', sans-serif;
    }}
    
    QTabBar::tab:hover {{
        background: {C['active']};
        color: {C['text']};
    }}
    
    QTabBar::tab:selected {{
        background: {C.get('button_bg', C['bg_glass'])};
        color: {C['text_active']};
        border-top: 2px solid {C['accent']};
        border-bottom: none;
    }}
    
    QTabBar::close-button {{
        background: transparent;
        border-radius: 4px;
    }}
    QTabBar::close-button:hover {{
        background: rgba(255, 255, 255, 0.1);
    }}
    
    /* === ЛЕВАЯ ПАНЕЛЬ (SIDEBAR) === */
    QFrame#SidePanel {{
        background-color: {C['bg_glass']};
        backdrop-filter: blur(20px);
        border-right: 1px solid {C['border']};
    }}
    
    /* Бренд-хедер */
    QLabel#BrandLabel {{
        font-size: 14px;
        font-weight: 700;
        letter-spacing: 0.5px;
        color: {C['text']};
        padding: 0;
        margin: 0;
    }}
    
    QLabel#TitleLabel {{
        color: {C['text']};
        font-size: 13px;
        font-weight: 600;
        letter-spacing: 0.3px;
        font-family: 'Inter', sans-serif;
    }}
    
    QLabel#BrandAccent {{
        font-size: 14px;
        font-weight: 700;
        letter-spacing: 0.5px;
        color: {C['accent']};
        text-shadow: 0 0 10px {C['glow_accent']};
    }}
    
    /* === ПОЛЕ ПОИСКА === */
    QLineEdit {{
        background-color: {C['hover_dark']};
        border: 1px solid {C['border']};
        border-radius: 6px;
        padding: 8px 12px;
        color: {C['text']};
        font-family: 'Inter', sans-serif;
        selection-background-color: {C['selection']};
    }}
    
    QLineEdit:focus {{
        border: 1px solid {C['accent']};
        box-shadow: 0 0 0 2px rgba(59, 130, 246, 0.2);
    }}
    
    QLineEdit::placeholder {{
        color: {C['text_disabled']};
        opacity: 0.7;
    }}
    
    /* === ДЕРЕВО ФАЙЛОВ === */
    QTreeWidget {{
        background-color: transparent;
        border: none;
        outline: none;
        font-family: 'Inter', sans-serif;
        font-size: 12px;
        padding: 0px;
        margin: 0px;
    }}
    
    /* Элементы дерева */
    QTreeWidget::item {{
        height: 28px;
        color: {C['text_muted']};
        border-radius: 6px;
        padding-left: 8px;
        margin: 2px 5px;
        border: none;
        outline: none;
        background-color: transparent;
    }}
    
    QTreeWidget::item:hover {{
        background-color: {C['hover']};
        color: {C['text']};
    }}
    
    QTreeWidget::item:selected {{
        background-color: {C['active_item']};
        color: {C['accent_light']};
        border: none;
        outline: none;
    }}
    
    QTreeWidget::item:selected:hover {{
        background-color: rgba(59, 130, 246, 0.2);
    }}
    
    /* Ветки дерева (стрелочки) */
    QTreeView::branch {{
        background: transparent;
    }}
    
    QTreeView::branch:has-children:!has-siblings:closed,
    QTreeView::branch:closed:has-children:has-siblings {{
        border-image: none;
        image: none;
    }}
    
    QTreeView::branch:open:has-children:!has-siblings,
    QTreeView::branch:open:has-children:has-siblings {{
        border-image: none;
        image: none;
    }}
    
    /* === ВКЛАДКИ ФАЙЛОВ === */
    QFrame#Tab {{
        background-color: transparent;
        color: {C['text_muted']};
        border-radius: 6px;
        border: 1px solid transparent;
    }}
    
    QFrame#Tab:hover {{
        background-color: rgba(255, 255, 255, 0.05);
    }}
    
    QFrame#Tab[active="true"] {{
        background-color: {C['tab_active']};
        color: {C['text']};
        border: 1px solid {C['border']};
        box-shadow: 0 2px 10px rgba(0, 0, 0, 0.2);
    }}
    
    /* Точка на вкладке */
    QLabel#TabDot {{
        background-color: {C['js']};
        border-radius: 4px;
        box-shadow: 0 0 5px {C['js']}40;
    }}
    
    /* === КНОПКИ === */
    /* Основная кнопка (DOWNLOAD SITE) */
    QPushButton#MainButton {{
        background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
            stop:0 {C['accent_gradient_start']},
            stop:1 {C['accent_gradient_end']});
        color: white;
        border: none;
        border-radius: 6px;
        padding: 10px;
        font-weight: 600;
        font-family: 'Inter', sans-serif;
        font-size: 13px;
        box-shadow: 0 4px 15px {C['shadow_light']};
    }}
    
    QPushButton#MainButton:hover {{
        background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
            stop:0 #4b8bfb,
            stop:1 #3b82f6);
        box-shadow: 0 6px 20px {C['shadow_medium']};
    }}
    
    QPushButton#MainButton:pressed {{
        padding: 11px 10px 9px 10px;
    }}
    
    /* Кнопка Cookie */
    QPushButton#CookieButton {{
        background: rgba(245, 158, 11, 0.1);
        border: 1px solid rgba(245, 158, 11, 0.3);
        color: {C['warning']};
        border-radius: 6px;
        padding: 10px;
        font-weight: 600;
        font-family: 'Inter', sans-serif;
        font-size: 13px;
    }}
    
    QPushButton#CookieButton:hover {{
        background: rgba(245, 158, 11, 0.2);
        border-color: {C['warning']};
        box-shadow: 0 0 10px {C['glow_warning']};
    }}
    
    /* Кнопки действий */
    QPushButton#ActionButton {{
        background-color: rgba(255, 255, 255, 0.05);
        border: 1px solid {C['border']};
        color: {C['text_muted']};
        border-radius: 6px;
        padding: 6px 12px;
        font-size: 12px;
        font-family: 'Inter', sans-serif;
    }}
    
    QPushButton#ActionButton:hover {{
        background-color: rgba(255, 255, 255, 0.1);
        color: white;
    }}
    
    QPushButton#ActionButton:pressed {{
        background-color: rgba(255, 255, 255, 0.08);
    }}
    
    /* Кнопка Inject */
    QPushButton#InjectButton {{
        background-color: rgba(16, 185, 129, 0.1);
        color: {C['success_light']};
        border: 1px solid rgba(16, 185, 129, 0.3);
        padding: 6px 12px;
        border-radius: 6px;
        font-weight: 600;
        font-size: 12px;
        font-family: 'Inter', sans-serif;
    }}
    
    QPushButton#InjectButton:hover {{
        background-color: rgba(16, 185, 129, 0.2);
        border-color: {C['success']};
        box-shadow: 0 0 10px {C['glow_success']};
    }}
    
    QPushButton#InjectButton:pressed {{
        background-color: rgba(16, 185, 129, 0.15);
    }}
    
    /* Кнопка закрытия вкладки */
    QPushButton#CloseTabButton {{
        background-color: transparent;
        color: transparent;       /* <--- По умолчанию НЕВИДИМА (но занимает место) */
        border: none;
        border-radius: 3px;
        font-size: 10px;
        font-weight: bold;
        padding: 0;
        margin: 0;
    }}
    
    QPushButton#CloseTabButton:hover {{
        background-color: rgba(239, 68, 68, 0.15); /* Красный фон */
        color: {C['danger']} !important;           /* Красный крестик */
    }}
    
    /* === ВЕРХНЯЯ ПАНЕЛЬ === */
    QFrame#TopBar {{
        background-color: {C['bg_panel']};
        border-bottom: 1px solid {C['border']};
    }}
    
    /* === РЕДАКТОР КОДА === */
    QPlainTextEdit {{
        /* ИЗМЕНЕНО: Ставим transparent, чтобы видеть градиенты родительского окна */
        background-color: transparent; 
        
        /* Цвет текста */
        color: #d4d4d8; 
        
        font-family: 'JetBrains Mono', 'Consolas', monospace;
        font-size: 14px;
        border: none;
        
        /* Мягкое выделение текста */
        selection-background-color: rgba(59, 130, 246, 0.25);
        selection-color: white;
    }}
    
    /* Область номеров строк */
    QWidget#LineNumberArea {{
        background-color: transparent;
        border-right: 1px solid rgba(255, 255, 255, 0.05); /* Очень легкая граница */
        color: {C['line_numbers']};
        font-family: 'JetBrains Mono', monospace;
        font-size: 13px;
    }}
    
    /* Выделение текущей строки */
    QPlainTextEdit {{
        selection-background-color: {C['selection']};
    }}
    
    QPlainTextEdit QScrollBar:vertical {{
        border-left: 1px solid {C['border']};
    }}
    
    /* === СТАТУС БАР === */
    QFrame#StatusBar {{
        background: rgba(0, 0, 0, 0.4);
        border-top: 1px solid {C['border']};
    }}
    
    QLabel#StatusText {{
        color: {C['text_muted']};
        font-size: 11px;
        font-family: 'Inter', sans-serif;
    }}
    
    QLabel#StatusText[injected="true"] {{
        color: {C['danger']};
    }}
    
    QLabel#StatusDot {{
        background-color: {C['accent']};
        border-radius: 3px;
        box-shadow: 0 0 8px {C['accent']};
    }}
    
    QLabel#StatusDot[injected="true"] {{
        background-color: {C['danger']};
        box-shadow: 0 0 10px {C['danger']};
    }}
    
    /* === ПАНЕЛЬ ПОИСКА В РЕДАКТОРЕ === */
    QFrame#SearchPanel {{
        background-color: #18181b;
        border: 1px solid {C['border']};
        border-radius: 8px;
    }}
    
    /* === СКРОЛЛБАРЫ === */
    /* Вертикальные */
    QScrollBar:vertical {{
        background: transparent;
        width: 6px;
        margin: 0;
        border: none;
    }}
    
    QScrollBar::handle:vertical {{
        background: {C['scroll_handle']};
        min-height: 20px;
        border-radius: 3px;
    }}
    
    QScrollBar::handle:vertical:hover {{
        background: {C['scroll_handle_hover']};
    }}
    
    QScrollBar::add-line:vertical,
    QScrollBar::sub-line:vertical {{
        height: 0;
        border: none;
        background: none;
    }}
    
    QScrollBar::add-page:vertical,
    QScrollBar::sub-page:vertical {{
        background: none;
    }}
    
    /* Горизонтальные */
    QScrollBar:horizontal {{
        background: transparent;
        height: 6px;
        margin: 0;
        border: none;
    }}
    
    QScrollBar::handle:horizontal {{
        background: {C['scroll_handle']};
        min-width: 20px;
        border-radius: 3px;
    }}
    
    QScrollBar::handle:horizontal:hover {{
        background: {C['scroll_handle_hover']};
    }}
    
    QScrollBar::add-line:horizontal,
    QScrollBar::sub-line:horizontal {{
        width: 0;
        border: none;
        background: none;
    }}
    
    QScrollBar::add-page:horizontal,
    QScrollBar::sub-page:horizontal {{
        background: none;
    }}
    
    /* === ПАНЕЛЬ УВЕДОМЛЕНИЙ === */
    QFrame#Notification {{
        background: rgba(20, 20, 23, 0.9);
        border: 1px solid {C['border']};
        border-left: 3px solid {C['success']};
        border-radius: 8px;
        color: white;
        box-shadow: 0 10px 30px {C['shadow_dark']};
        backdrop-filter: blur(10px);
    }}
    
    QFrame#Notification[type="info"] {{
        border-left: 3px solid {C['accent']};
    }}
    
    QFrame#Notification[type="warning"] {{
        border-left: 3px solid {C['warning']};
    }}
    
    QFrame#Notification[type="error"] {{
        border-left: 3px solid {C['danger']};
    }}
    
    /* === ВСПОМОГАТЕЛЬНЫЕ КЛАССЫ === */
    /* Текст меток */
    QLabel {{
        color: {C['text']};
        font-family: 'Inter', sans-serif;
    }}
    
    /* Заголовки */
    QLabel.header {{
        color: {C['text']};
        font-weight: 600;
        font-size: 12px;
    }}
    
    /* Приглушенный текст */
    QLabel.muted {{
        color: {C['text_muted']};
        font-size: 11px;
    }}
    
    /* Информационный текст (правая часть статус бара) */
    QLabel.info {{
        color: {C['text_muted']};
        font-size: 11px;
        font-family: 'Inter', sans-serif;
    }}
    
    /* Группировка */
    QGroupBox {{
        border: 1px solid {C['border']};
        border-radius: 6px;
        margin-top: 10px;
        padding-top: 10px;
        font-weight: bold;
    }}
    
    QGroupBox::title {{
        subcontrol-origin: margin;
        left: 10px;
        padding: 0 5px 0 5px;
        color: {C['text_muted']};
    }}
    
    /* Разделители */
    QFrame#Separator {{
        background-color: {C['border']};
        max-height: 1px;
        min-height: 1px;
    }}
    
    QFrame#Separator.vertical {{
        background-color: {C['border']};
        max-width: 1px;
        min-width: 1px;
    }}
    
    /* Прогресс бар */
    QProgressBar {{
        border: 1px solid {C['border']};
        border-radius: 3px;
        text-align: center;
        background-color: {C['bg_panel']};
    }}
    
    QProgressBar::chunk {{
        background-color: {C['accent']};
        border-radius: 3px;
    }}
    
    /* Тултипы */
    QToolTip {{
        background-color: {C['sidebar']};
        color: {C['text']};
        border: 1px solid {C['border']};
        border-radius: 4px;
        padding: 6px 8px;
        font-size: 12px;
        opacity: 240;
    }}
    
    /* === АНИМАЦИИ И ПЕРЕХОДЫ === */
    /* Плавные переходы для кнопок */
    QPushButton {{
        transition: background-color 0.2s, border-color 0.2s, box-shadow 0.2s;
    }}
    
    /* Плавные переходы для вкладок */
    QFrame#Tab {{
        transition: all 0.2s ease;
    }}
    
    /* Плавное появление/исчезание */
    QWidget {{
        transition: opacity 0.3s ease;
    }}
    
    /* === КОНТЕКСТНОЕ МЕНЮ === */
    QMenu {{
        background-color: {C['sidebar']};
        border: 1px solid {C['border']};
        border-radius: 6px;
        padding: 4px;
    }}
    
    QMenu::item {{
        padding: 6px 24px 6px 12px;
        border-radius: 4px;
        color: {C['text']};
    }}
    
    QMenu::item:selected {{
        background-color: {C['hover']};
    }}
    
    QMenu::item:disabled {{
        color: {C['text_disabled']};
    }}
    
    QMenu::separator {{
        height: 1px;
        background-color: {C['border']};
        margin: 4px 0px;
    }}
    
    /* === ДИАЛОГОВЫЕ ОКНА === */
    QDialog {{
        background-color: {C['sidebar']};
        border: 1px solid {C['border']};
        border-radius: 8px;
    }}
    
    QMessageBox {{
        background-color: {C['sidebar']};
    }}
    
    QMessageBox QLabel {{
        color: {C['text']};
    }}
    
    QMessageBox QPushButton {{
        min-width: 80px;
        padding: 8px 16px;
    }}
    
    /* === СПИСКИ И КОМБОБОКСЫ === */
    QListWidget {{
        background-color: {C['bg_panel']};
        border: 1px solid {C['border']};
        border-radius: 6px;
        outline: none;
    }}
    
    QListWidget::item {{
        padding: 6px 8px;
        border-radius: 4px;
        color: {C['text']};
    }}
    
    QListWidget::item:selected {{
        background-color: {C['selection']};
        color: white;
    }}
    
    QListWidget::item:hover {{
        background-color: {C['hover']};
    }}
    
    QComboBox {{
        background-color: {C['bg_panel']};
        border: 1px solid {C['border']};
        border-radius: 6px;
        padding: 6px;
        min-height: 20px;
        color: {C['text']};
    }}
    
    QComboBox:hover {{
        border-color: {C['accent_light']};
    }}
    
    QComboBox::drop-down {{
        border: none;
        width: 20px;
    }}
    
    QComboBox::down-arrow {{
        image: none;
        border-left: 4px solid transparent;
        border-right: 4px solid transparent;
        border-top: 5px solid {C['text_muted']};
        width: 0;
        height: 0;
        margin-right: 8px;
    }}
    
    QComboBox QAbstractItemView {{
        background-color: {C['sidebar']};
        border: 1px solid {C['border']};
        border-radius: 6px;
        selection-background-color: {C['selection']};
        selection-color: white;
    }}
    
    /* === КНОПКИ ОСНОВНОГО БРАУЗЕРА === */
    /* Кнопки тулбара браузера */
    QPushButton#TopBtn {{
        background: rgba(255, 255, 255, 0.05);
        border: 1px solid {C['border']};
        color: {C['text_muted']};
        border-radius: 6px;
        padding: 6px 12px;
        font-size: 12px;
    }}
    
    QPushButton#TopBtn:hover {{
        background: rgba(255, 255, 255, 0.1);
        color: white;
    }}
    
    /* Кнопка GO */
    QPushButton {{
        background-color: #2d2d2d;
        color: {C['text']};
        border: 1px solid {C['border']};
        border-radius: 6px;
        padding: 6px 12px;
        font-weight: 500;
    }}
    
    QPushButton:hover {{
        background-color: #3e3e3e;
        border-color: {C['border_light']};
    }}
    
    QPushButton:pressed {{
        background-color: #242424;
    }}
    
    /* Кнопка Primary в браузере */
    QPushButton#PrimaryBtn {{
        background-color: {C['accent']};
        color: white;
        border: none;
        border-radius: 6px;
        padding: 8px 16px;
        font-weight: 600;
    }}
    
    QPushButton#PrimaryBtn:hover {{
        background-color: {C['accent_dark']};
    }}
    
    /* Кнопка закладок (звезда) */
    QPushButton#BookmarkBtn {{
        background-color: transparent;
        color: {C['text_muted']};
        border: 1px solid transparent;
        border-radius: 6px;
        padding: 4px 8px;
        font-size: 14px;
    }}
    
    QPushButton#BookmarkBtn:hover {{
        background-color: rgba(255, 255, 255, 0.05);
        color: #fbbf24;
    }}
    
    QPushButton#BookmarkBtn:checked {{
        color: #fbbf24;
        background-color: rgba(251, 191, 36, 0.1);
    }}
    
    /* Кнопка перезагрузки */
    QPushButton#ReloadBtn {{
        background-color: transparent;
        color: {C['text_muted']};
        border: 1px solid transparent;
        border-radius: 6px;
        padding: 4px 8px;
        font-size: 14px;
    }}
    
    QPushButton#ReloadBtn:hover {{
        background-color: rgba(255, 255, 255, 0.05);
        color: {C['accent']};
    }}
    
    /* Панель закладок браузера */
    QToolBar#BookmarksBar {{
        background-color: rgba(0, 0, 0, 0.2);
        border-bottom: 1px solid {C['border']};
        spacing: 5px;
        padding: 4px;
    }}
    
    QToolBar#BookmarksBar::separator {{
        width: 1px;
        background-color: {C['border']};
        margin: 0 5px;
    }}
    
    /* Действия в панели закладок */
    QToolBar#BookmarksBar QToolButton {{
        background-color: transparent;
        color: {C['text_muted']};
        border: 1px solid transparent;
        border-radius: 4px;
        padding: 4px 8px;
        font-size: 12px;
    }}
    
    QToolBar#BookmarksBar QToolButton:hover {{
        background-color: rgba(255, 255, 255, 0.05);
        color: {C['text']};
    }}
    
    /* === ПОЛЕ URL БРАУЗЕРА === */
    QLineEdit#UrlBar {{
        background-color: rgba(0, 0, 0, 0.3);
        border: 1px solid {C['border']};
        border-radius: 6px;
        padding: 8px 12px;
        color: {C['text']};
        font-family: 'Inter', sans-serif;
        font-size: 13px;
        selection-background-color: {C['selection']};
    }}
    
    QLineEdit#UrlBar:focus {{
        border: 1px solid {C['accent']};
        box-shadow: 0 0 0 2px rgba(59, 130, 246, 0.2);
    }}
    
    QLineEdit#UrlBar::placeholder {{
        color: {C['text_disabled']};
        opacity: 0.7;
    }}
    
    /* === ТУЛБАР БРАУЗЕРА === */
    QToolBar {{
        background-color: {C['bg_panel']};
        border-bottom: 1px solid {C['border']};
        spacing: 8px;
        padding: 6px 12px;
    }}
    
    QToolBar::separator {{
        width: 1px;
        background-color: {C['border']};
        margin: 0 8px;
    }}
    
    /* === ВЕРХНЯЯ ПАНЕЛЬ СТУДИО === */
    QFrame#TopBar {{
        background-color: {C['bg_panel']};
        border-bottom: 1px solid {C['border']};
    }}
    
    
    * {{ outline: 0; border: none; background: transparent; margin: 0; padding: 0; }}
    
    QMainWindow {{ background: {C['bg']}; }}
    
    QWidget {{
        color: {C['text']};
        font-family: 'Segoe UI', 'Inter', sans-serif; /* Системный шрифт */
        font-size: 12px; /* Компактный шрифт */
    }}
    
    /* === РАЗДЕЛИТЕЛИ === */
    QSplitter::handle {{ background-color: {C['border']}; width: 1px; }}
    
    /* === ЛЕВАЯ ПАНЕЛЬ === */
    QFrame#SidePanel {{
        background-color: {C['sidebar']};
        border-right: 1px solid {C['border']};
    }}
    
    /* Бренд (Строгий текст) */
    QLabel#BrandLabel {{
        color: {C['text_active']};
        font-weight: 600;
        font-size: 13px;
        letter-spacing: 1px;
    }}
    QLabel#BrandAccent {{
        color: {C['accent']};
        font-weight: 600;
        font-size: 13px;
    }}
    
    /* === ПОЛЕ ПОИСКА (Compact) === */
    QLineEdit {{
        background-color: {C['bg_panel']};
        border: 1px solid {C['border']};
        border-radius: 4px; /* Маленькое скругление */
        padding: 4px 8px;   /* Меньше отступы */
        color: {C['text']};
        font-family: 'JetBrains Mono', monospace; /* Моноширинный для ввода */
        font-size: 11px;
    }}
    QLineEdit:focus {{
        border: 1px solid {C['accent']};
        background-color: #121214;
    }}
    
    /* === ДЕРЕВО ФАЙЛОВ (Compact & Clean) === */
    QTreeWidget {{
        background-color: transparent;
        border: none;
        outline: none;
        /* Используем обычный шрифт, не моноширинный, для чистоты */
        font-family: 'Inter', 'Segoe UI', sans-serif;
        font-size: 13px;
        padding-top: 10px;
    }}
    QTreeWidget::item {{
        height: 26px; /* Высота строки как в VS Code */
        color: #a1a1aa;
        border: none;
        padding-right: 10px;
        /* Отступ слева для текста, чтобы он не лип к иконке */
        margin-left: 0px; 
    }}
    
    /* При наведении */
    QTreeWidget::item:hover {{
        background-color: rgba(255, 255, 255, 0.04);
        color: #e4e4e7;
        border-radius: 4px;
    }}
    
    /* Выбранный элемент */
    QTreeWidget::item:selected {{
        background-color: rgba(59, 130, 246, 0.15); /* Легкий синий фон */
        color: #ffffff;
        border-radius: 4px;
    }}
    
    /* Убираем фокусную рамку (пунктир) */
    QTreeWidget::item:focus {{
        outline: none;
        border: none;
    }}
    
    /* --- СТРЕЛОЧКИ (ВЕТКИ) --- */
    QTreeView::branch {{
        background: transparent;
        border-image: none;
        image: none;
    }}
    
    /* Если хотите скрыть стрелочки совсем (как на некоторых макетах), оставьте пустым.
       Если нужны стрелочки "треугольники", используйте это: */
    
    QTreeView::branch:has-children:!has-siblings:closed,
    QTreeView::branch:closed:has-children:has-siblings {{
        image: url(none); /* Можно нарисовать SVG, но пока скроем стандартные +/-, 
                             PyQt сам нарисует треугольник если стиль Fusion */
    }}
    
    QTreeView::branch:open:has-children:!has-siblings,
    QTreeView::branch:open:has-children:has-siblings {{
        image: url(none);
    }}
    
    /* === ВКЛАДКИ (VS Code Style) === */
    QFrame#Tab {{
        background: transparent;
        border-radius: 6px;           /* Скругление углов */
        margin: 4px 2px;              /* Отступы, чтобы вкладки не слипались */
        padding: 0px;
        border: 1px solid transparent; /* Резерв места под рамку */
    }}
    QFrame#Tab:hover {{ background-color: {C['hover']}; }}
    QFrame#Tab[active="true"] {{
        background-color: rgba(255, 255, 255, 0.08); /* Светлый фон как в gui.html */
        border: 1px solid rgba(255, 255, 255, 0.08); /* Тонкая рамка вокруг */
        color: {C['text_active']};
    }}
    QLabel#TabTitle {{
        font-family: 'Segoe UI', sans-serif;
        font-size: 11px;
        color: {C['text_muted']};
    }}
    QFrame#Tab[active="true"] QPushButton#CloseTabButton {{
        color: {C['text_muted']};
    }}
    
    QFrame#Tab:hover QPushButton#CloseTabButton {{
        color: {C['text_muted']};
    }}
    
    /* === КНОПКИ (Professional / Flat) === */
    QPushButton {{
        background-color: {C['button_bg']};
        border: 1px solid {C['button_border']};
        color: {C['text']};
        border-radius: 4px;
        padding: 6px 12px;
        font-size: 11px;
        font-weight: 500;
        text-transform: uppercase; /* Профессионально */
        letter-spacing: 0.5px;
    }}
    QPushButton:hover {{
        background-color: {C['hover']};
        border-color: {C['text_muted']};
        color: {C['text_active']};
    }}
    QPushButton:pressed {{ background-color: #27272a; }}
    
    /* Акцентная кнопка (Download) - сдержанная */
    QPushButton#MainButton {{
        background-color: rgba(59, 130, 246, 0.1); /* Прозрачный синий */
        border: 1px solid rgba(59, 130, 246, 0.3);
        color: {C['accent']};
    }}
    QPushButton#MainButton:hover {{
        background-color: rgba(59, 130, 246, 0.2);
        border-color: {C['accent']};
    }}
    
    /* Кнопка Inject (Danger/Warning) */
    QPushButton#InjectButton {{
        color: #ef4444;
        border-color: rgba(239, 68, 68, 0.3);
        background: rgba(239, 68, 68, 0.05);
    }}
    QPushButton#InjectButton:hover {{
        background: rgba(239, 68, 68, 0.1);
        border-color: #ef4444;
    }}
    
    /* === РЕДАКТОР === */
    QPlainTextEdit {{
        background-color: rgba(0, 0, 0, 0.3);
        color: #d4d4d8;
        font-family: 'JetBrains Mono', monospace;
        font-size: 13px; /* Код чуть крупнее интерфейса */
        border: none;
    }}
    QWidget#LineNumberArea {{
        background-color: {C['bg']};
        border-right: 1px solid {C['border']};
        color: {C['text_muted']};
        font-size: 11px;
    }}
    
    /* === СТАТУС БАР === */
    QFrame#StatusBar {{
        background: {C['bg']};
        border-top: 1px solid {C['border']};
    }}
    QLabel {{ font-size: 11px; color: {C['text_muted']}; }}
    
    /* === BROWSER NAVBAR (HTML-LIKE) === */
    QToolBar#BrowserToolBar {{
        background: transparent;
        border: none;
        spacing: 8px;
        padding: 10px 14px;
    }}
    
    QPushButton#NavBtn {{
        background: transparent;
        color: {C['text_muted']};
        border: none;
        border-radius: 8px;
        font-size: 16px;
        font-weight: bold;
        min-width: 32px;
        max-width: 32px;
        min-height: 32px;
        max-height: 32px;
    }}
    QPushButton#NavBtn:hover {{
        background: rgba(255, 255, 255, 0.08);
        color: #ffffff;
    }}
    
    QPushButton#ActionBtn {{
        background: transparent;
        color: {C['text_muted']};
        border: none;
        border-radius: 6px;
        padding: 6px 14px;
        font-size: 12px;
        font-weight: 600;
    }}
    QPushButton#ActionBtn:hover {{
        background: rgba(255, 255, 255, 0.05);
        color: #ffffff;
    }}
    
    QLineEdit#UrlBar {{
        background: rgba(255, 255, 255, 0.03);
        border: 1px solid rgba(255, 255, 255, 0.08);
        border-radius: 8px;
        padding: 8px 16px;
        color: #e4e4e7;
        font-family: 'Inter', sans-serif;
        font-size: 13px;
        margin-left: 10px;
        margin-right: 10px;
    }}
    QLineEdit#UrlBar:focus {{
        background: rgba(255, 255, 255, 0.06);
        border: 1px solid #3b82f6;
    }}
    
    /* === Вкладки браузера (HTML/CSS LIKE) === */
    QTabWidget::pane {{
        border: none;
        background: {C['bg']};
    }}
    
    QTabBar {{
        background: #000000;
    }}
    
    QTabBar::tab {{
        background: transparent;
        color: {C['text_muted']};
        padding: 10px 16px;
        border: none;
        border-top-left-radius: 8px;
        border-top-right-radius: 8px;
        border-right: 1px solid rgba(255, 255, 255, 0.03);
        min-width: 140px;
        max-width: 220px;
        font-family: 'Inter', sans-serif;
        font-size: 12px;
        margin-right: 2px;
    }}
    
    QTabBar::tab:selected {{
        background: {C['bg']};
        color: #ffffff;
        border-top: 2px solid {C['accent']};
    }}
    
    QTabBar::tab:hover:!selected {{
        background: rgba(255, 255, 255, 0.04);
        color: #e4e4e7;
    }}
    
    /* === CUSTOM WINDOW TITLE BAR === */
    QWidget#MainWindowBg {{
        background: {C['bg']};
        border: 1px solid rgba(255, 255, 255, 0.15);
    }}
    
    QWidget#TitleBar {{
        background: {C['bg']};
    }}
    
    QLabel#TitleLabel {{
        color: {C['text_muted']};
        font-family: 'Inter', sans-serif;
        font-weight: 500;
        font-size: 11px;
    }}
    
    QPushButton#WindowBtn, QPushButton#WindowCloseBtn {{
        background: transparent;
        color: {C['text_muted']};
        border: none;
        font-size: 14px;
        min-width: 46px;
        max-width: 46px;
        min-height: 30px;
        max-height: 30px;
        padding: 0;
        margin: 0;
        border-radius: 0;
    }}
    
    QPushButton#WindowBtn:hover {{
        background: rgba(255, 255, 255, 0.1);
        color: white;
    }}
    
    QPushButton#WindowCloseBtn {{
        font-size: 12px;
    }}
    
    QPushButton#WindowCloseBtn:hover {{
        background: #ef4444;
        color: white;
    }}
    
    /* === BROWSER QMENU (SETTINGS) === */
    QMenu#SettingsMenu {{
        background-color: #09090b;
        border: 1px solid rgba(255, 255, 255, 0.08);
        border-radius: 8px;
        padding: 8px 4px;
    }}
    
    QMenu#SettingsMenu::item {{
        padding: 8px 24px 8px 16px;
        color: #e4e4e7;
        font-size: 12px;
        font-weight: 500;
        border-radius: 4px;
        margin: 2px 4px;
    }}
    
    QMenu#SettingsMenu::item:selected {{
        background-color: rgba(59, 130, 246, 0.15);
        color: #ffffff;
    }}
    
    QMenu#SettingsMenu::separator {{
        height: 1px;
        background-color: rgba(255, 255, 255, 0.05);
        margin: 4px 12px;
    }}
    
    """
    
    # Дополнительные константы для удобства
    TAB_STYLES = {
        "js": f"background-color: {C['js']}; border-radius: 4px; box-shadow: 0 0 5px {C['js']}40;",
        "html": f"background-color: {C['html']}; border-radius: 4px; box-shadow: 0 0 5px {C['html']}40;",
        "css": f"background-color: {C['css']}; border-radius: 4px; box-shadow: 0 0 5px {C['css']}40;",
        "txt": f"background-color: {C['txt']}; border-radius: 4px; box-shadow: 0 0 5px {C['txt']}40;",
    }
    
    FILE_ICONS = {
        "js": "🟡",
        "html": "🟠",
        "css": "🟣",
        "other": "⚪"
    }
    
    # Градиенты для кнопок
    GRADIENTS = {
        "primary": f"qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 {C['accent_gradient_start']}, stop:1 {C['accent_gradient_end']})",
        "primary_hover": f"qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #4b8bfb, stop:1 #3b82f6)",
        "success": f"qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 {C['success']}, stop:1 #0da271)",
        "warning": f"qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 {C['warning']}, stop:1 #d97706)",
    }
    return C, STYLESHEET
#1