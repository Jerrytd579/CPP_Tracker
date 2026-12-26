"""White application surfaces, including Qt menus and file dialogs."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPalette

# Each room has a dark ink for labels on white and a brighter pen for video.
ROOM_INKS = ('#145b42', '#80440a', '#603d7a', '#8a3546', '#565622')
ROOM_PENS = ('#66ecd1', '#ffbf71', '#deb0fd', '#ffacc0', '#e7e877')
VIDEO_MATTE = '#f4f5f3'

STYLESHEET = '''
QWidget {
    background-color: #ffffff;
    color: #252924;
    font-family: "Segoe UI", sans-serif;
    font-size: 13px;
    selection-background-color: #d8ebde;
    selection-color: #18291e;
}
QMainWindow, QDialog, QMenu, QScrollArea, QTabWidget::pane { background-color: white; }
QScrollArea, QTabWidget::pane, QTabBar { border: 0; }
QGroupBox {
    border: 1px solid #d5d9d3;
    border-radius: 7px;
    margin-top: 10px;
    padding: 12px 9px 8px;
    font-weight: 600;
}
QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 5px; color: #414a41; }
QTabBar::tab {
    background-color: white;
    color: #535c54;
    border-bottom: 2px solid #d8dcd6;
    padding: 7px 14px;
}
QTabBar::tab:hover { background-color: #f3f5f1; }
QTabBar::tab:selected { color: #184c35; border-bottom: 3px solid #285d41; font-weight: 700; }
QLabel { background-color: transparent; }
QLabel#brand { font-size: 23px; font-weight: 750; letter-spacing: 1px; color: #1e241f; }
QLabel#muted { color: #535d55; font-size: 12px; }
QLabel#summary {
    background-color: #f3f5f2; color: #26392c;
    border: 1px solid #d5dbd3; border-radius: 6px;
    padding: 10px 12px; font-size: 15px; font-weight: 600;
}
QPushButton {
    background-color: #ffffff; color: #293229;
    border: 1px solid #b9c2b9; border-radius: 5px;
    padding: 6px 10px; font-weight: 600;
}
QPushButton:hover { background-color: #f2f5f0; border-color: #849483; }
QPushButton:pressed { background-color: #e6ede5; }
QPushButton#primary { background-color: #26563e; border-color: #26563e; color: #ffffff; }
QPushButton#primary:hover { background-color: #1e4933; }
QPushButton#primary:pressed { background-color: #153a29; }
QPushButton:disabled, QPushButton#primary:disabled { background-color: #f3f4f2; border-color: #e0e3de; color: #6c736c; }
QLineEdit, QSpinBox, QComboBox, QListWidget {
    background-color: #ffffff; color: #222722;
    border: 1px solid #bbc3ba; border-radius: 4px; padding: 4px 6px;
}
QComboBox QAbstractItemView, QMenu { background-color: #ffffff; color: #222722; border: 1px solid #bbc3ba; }
QCheckBox { spacing: 6px; }
QCheckBox:disabled, QLineEdit:disabled, QComboBox:disabled { color: #6c736c; }
QPushButton:focus, QComboBox:focus, QLineEdit:focus, QSpinBox:focus, QListWidget:focus { border-color: #32794e; }
QToolTip { background-color: #ffffff; color: #252924; border: 1px solid #b0b9ae; padding: 4px; }
QTableWidget { border: 1px solid #d7ddd5; background-color: white; alternate-background-color: #f6f7f5; gridline-color: #dce1da; }
QHeaderView::section { background-color: #eef1ec; color: #3a443b; padding: 7px; border: 0; font-weight: 600; }
QTableCornerButton::section { background-color: #eef1ec; border: 0; }
QTableWidget::item:selected, QListWidget::item:selected, QMenu::item:selected { background-color: #d8ebde; color: #18291e; }
QListWidget::item { padding: 2px; }
QProgressBar { background-color: #f6f7f5; color: #233526; border: 1px solid #bfc8bd; border-radius: 4px; text-align: center; min-height: 18px; }
QProgressBar::chunk { background-color: #c6dfcc; }
QSlider:horizontal { min-height: 18px; }
QSlider::groove:horizontal { height: 5px; border-radius: 2px; background-color: #d6dcd4; }
QSlider::sub-page:horizontal { background-color: #5e876a; border-radius: 2px; }
QSlider::handle:horizontal { background-color: #326646; border: 1px solid #284d34; width: 13px; margin: -5px 0; border-radius: 7px; }
QSlider::handle:horizontal:focus { border: 2px solid #172b1f; }
QSlider::handle:horizontal:disabled { background-color: #b4bcb3; border-color: #a8b1a8; }
QScrollBar:vertical { background: #f5f6f3; width: 11px; margin: 0; }
QScrollBar:horizontal { background: #f5f6f3; height: 11px; margin: 0; }
QScrollBar::handle { background: #b2bbb1; border-radius: 4px; min-height: 22px; min-width: 22px; }
QScrollBar::handle:hover { background: #889687; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }
QSplitter::handle { background-color: #e8ebe6; }
QGraphicsView#monitor { border: 1px solid #d4d9d2; }
'''


def use_light_appearance(application):
    if application.property('cppLightAppearance'):
        return
    application.styleHints().setColorScheme(Qt.ColorScheme.Light)
    application.setStyle('Fusion')
    palette = application.style().standardPalette()
    roles = QPalette.ColorRole
    colors = {
        roles.Window: '#ffffff', roles.Base: '#ffffff', roles.WindowText: '#252924',
        roles.Text: '#222722', roles.Button: '#ffffff', roles.ButtonText: '#293229',
        roles.AlternateBase: '#f6f7f5', roles.ToolTipBase: '#ffffff', roles.ToolTipText: '#252924',
        roles.Highlight: '#d8ebde', roles.HighlightedText: '#18291e', roles.Accent: '#326646',
        roles.Link: '#205b3e', roles.LinkVisited: '#674578', roles.PlaceholderText: '#606a60',
        roles.Light: '#ffffff', roles.Midlight: '#f4f5f3', roles.Mid: '#b9c2b9',
        roles.Dark: '#8b988d', roles.Shadow: '#646d65', roles.BrightText: '#ffffff',
    }
    for role, color in colors.items():
        palette.setColor(role, QColor(color))
    for role in (roles.Text, roles.WindowText, roles.ButtonText):
        palette.setColor(QPalette.Disabled, role, QColor('#6c736c'))
    application.setPalette(palette)
    application.setStyleSheet(STYLESHEET)
    application.setProperty('cppLightAppearance', True)
