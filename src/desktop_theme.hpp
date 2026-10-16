#pragma once

#include <QString>

namespace vehicle::desktop {
// Presentation only. Native spin-box subcontrols retain arrows and key handling.
inline QString theme() {
    return QStringLiteral(R"qss(
QWidget { background: #0b1118; color: #e7edf4; }
QLabel { background: transparent; }
QLabel#brand { font-size: 22px; font-weight: 700; padding: 6px 0; }
QLabel#validationBadge { background: #30291e; color: #f2c47d; border: 1px solid #665337;
  border-radius: 5px; padding: 7px 12px; font-weight: 600; }
QLabel#warning { background: #29251d; color: #f2c47d; border: 1px solid #574a34;
  border-radius: 5px; padding: 8px 10px; }
QLabel#frozen { color: #c5d5e4; padding: 2px 4px; }
QLabel#notice { color: #ffd49a; background: #252019; border-radius: 4px; padding: 6px 10px; }
QLabel#detail, QLabel#statusLine { color: #9fb5c9; padding: 5px; }
QLabel#forceReadout { background: #14212d; border: 1px solid #283c4e; border-radius: 5px; padding: 10px; }
QLabel#metricValue { color: #64c9f5; font-size: 23px; font-weight: 600; padding: 4px; }
QGroupBox { background: #0f1923; border: 1px solid #283c4e; border-radius: 7px;
  margin-top: 13px; padding: 13px 10px 8px; }
QGroupBox::title { subcontrol-origin: margin; left: 12px; color: #b5c9dc; padding: 0 5px; }
QPushButton { background: #192a39; border: 1px solid #3b5268; border-radius: 5px;
  padding: 9px 12px; color: #e7edf4; }
QPushButton:hover { background: #243d51; border-color: #64c9f5; }
QPushButton:pressed { background: #2c4c65; }
QPushButton#primaryAction { background: #64c9f5; color: #091e2c; border-color: #64c9f5; font-weight: 700; }
QPushButton#primaryAction:hover { background: #9de0ff; }
QPushButton:disabled, QPushButton#primaryAction:disabled { background: #14202b; color: #91a3b5; border-color: #2c3c4a; }
QComboBox, QDoubleSpinBox, QTextEdit { background: #14212d; border: 1px solid #3e566e;
  border-radius: 4px; padding: 6px; selection-background-color: #64c9f5; selection-color: #091e2c; }
QComboBox { padding-right: 24px; }
QDoubleSpinBox { padding-right: 20px; }
QComboBox:disabled, QDoubleSpinBox:disabled { background: #121d28; color: #94a7bb; border-color: #2c3e50; }
QComboBox QAbstractItemView { background: #14212d; color: #e7edf4; selection-background-color: #294f6d; }
QPushButton:focus, QComboBox:focus, QDoubleSpinBox:focus, QTextEdit:focus,
QCheckBox:focus, QTabBar::tab:focus { border: 1px solid #a3e5ff; }
QTabWidget::pane { border: 0; padding-top: 10px; }
QTabBar::tab { background: #14212d; color: #b4c5d7; padding: 9px 12px; border-bottom: 2px solid #283c4e; }
QTabBar::tab:selected { color: #64c9f5; background: #1b3449; border-bottom-color: #64c9f5; }
QTabBar::tab:hover { background: #243e54; }
QTabBar::tab:disabled { color: #94a7bb; border-bottom-color: #354c60; }
QScrollArea { border: 0; }
QSplitter::handle { background: #14212d; }
QSplitter::handle:hover { background: #3d7193; }
QScrollBar:vertical { background: #0f1923; width: 12px; margin: 0; }
QScrollBar:horizontal { background: #0f1923; height: 12px; margin: 0; }
QScrollBar::handle { background: #47627c; border-radius: 5px; min-height: 28px; min-width: 28px; }
QScrollBar::handle:hover { background: #6a9cc3; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }
QCheckBox { spacing: 7px; padding: 3px; }
QToolTip { background: #1b344a; color: #e7edf4; border: 1px solid #64c9f5; padding: 7px; }
QDialog, QMessageBox { background: #0f1923; }
)qss");
}
} // namespace vehicle::desktop
