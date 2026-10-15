#pragma once

#include <QString>

namespace vehicle::desktop {
// Presentation only. Native spin-box subcontrols retain arrows and key handling.
inline QString theme() {
    return QStringLiteral(R"qss(
QWidget { background: #0c1214; color: #e6eeeb; }
QLabel { background: transparent; }
QLabel#brand { font-size: 22px; font-weight: 700; padding: 6px 0; }
QLabel#validationBadge { background: #30291e; color: #f2c47d; border: 1px solid #665337;
  border-radius: 5px; padding: 7px 12px; font-weight: 600; }
QLabel#warning { background: #29251d; color: #f2c47d; border: 1px solid #574a34;
  border-radius: 5px; padding: 8px 10px; }
QLabel#frozen { color: #c4d4cf; padding: 2px 4px; }
QLabel#notice { color: #ffd49a; background: #252019; border-radius: 4px; padding: 6px 10px; }
QLabel#detail, QLabel#statusLine { color: #a8bbb5; padding: 5px; }
QLabel#forceReadout { background: #172125; border: 1px solid #28373b; border-radius: 5px; padding: 10px; }
QLabel#metricValue { color: #73e0c3; font-size: 25px; font-weight: 600; padding: 4px; }
QGroupBox { background: #11191c; border: 1px solid #28373b; border-radius: 7px;
  margin-top: 13px; padding: 16px 10px 10px; }
QGroupBox::title { subcontrol-origin: margin; left: 12px; color: #b2c8bf; padding: 0 5px; }
QPushButton { background: #1b292c; border: 1px solid #3d5353; border-radius: 5px;
  padding: 9px 12px; color: #e6eeeb; }
QPushButton:hover { background: #273b3c; border-color: #73e0c3; }
QPushButton:pressed { background: #334b48; }
QPushButton#primaryAction { background: #73e0c3; color: #0c211b; border-color: #73e0c3; font-weight: 700; }
QPushButton#primaryAction:hover { background: #95ecd5; }
QPushButton:disabled, QPushButton#primaryAction:disabled { background: #172023; color: #8b9b97; border-color: #2b3738; }
QComboBox, QDoubleSpinBox, QTextEdit { background: #172125; border: 1px solid #405453;
  border-radius: 4px; padding: 6px; selection-background-color: #73e0c3; selection-color: #0c211b; }
QComboBox { padding-right: 24px; }
QDoubleSpinBox { padding-right: 20px; }
QComboBox:disabled, QDoubleSpinBox:disabled { background: #141c1e; color: #94a39f; border-color: #2d3a3c; }
QComboBox QAbstractItemView { background: #172125; color: #e6eeeb; selection-background-color: #2e5047; }
QPushButton:focus, QComboBox:focus, QDoubleSpinBox:focus, QTextEdit:focus,
QCheckBox:focus, QTabBar::tab:focus { border: 1px solid #9aefdb; }
QTabWidget::pane { border: 0; padding-top: 10px; }
QTabBar::tab { background: #172125; color: #b2c2bc; padding: 9px 12px; border-bottom: 2px solid #28373b; }
QTabBar::tab:selected { color: #73e0c3; background: #20312f; border-bottom-color: #73e0c3; }
QTabBar::tab:hover { background: #263833; }
QTabBar::tab:disabled { color: #94a39f; border-bottom-color: #36433f; }
QScrollArea { border: 0; }
QSplitter::handle { background: #172125; }
QSplitter::handle:hover { background: #3a6860; }
QScrollBar:vertical { background: #11191c; width: 12px; margin: 0; }
QScrollBar:horizontal { background: #11191c; height: 12px; margin: 0; }
QScrollBar::handle { background: #49605b; border-radius: 5px; min-height: 28px; min-width: 28px; }
QScrollBar::handle:hover { background: #73a997; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }
QCheckBox { spacing: 7px; padding: 3px; }
QToolTip { background: #23352f; color: #e6eeeb; border: 1px solid #73e0c3; padding: 7px; }
QDialog, QMessageBox { background: #11191c; }
)qss");
}
} // namespace vehicle::desktop
