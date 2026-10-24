#pragma once

#include <QColor>
#include <QString>

namespace vehicle::desktop {
// Presentation only. All palette/size choices are assumed display constants.
// Scientific scalar colors live separately in vehicle/scientific_colormap.hpp.
struct Rgb {
    int red, green, blue;
    QColor color() const { return QColor(red, green, blue); }
};
namespace tokens {
inline constexpr Rgb background{24, 26, 30};
inline constexpr Rgb text{222, 227, 232};
inline constexpr Rgb badgeBackground{48, 41, 30};
inline constexpr Rgb warningText{242, 196, 125};
inline constexpr Rgb badgeBorder{102, 83, 55};
inline constexpr Rgb warningBackground{41, 37, 29};
inline constexpr Rgb warningBorder{87, 74, 52};
inline constexpr Rgb secondaryText{198, 205, 213};
inline constexpr Rgb noticeText{255, 212, 154};
inline constexpr Rgb noticeBackground{37, 32, 25};
inline constexpr Rgb mutedText{177, 186, 196};
inline constexpr Rgb inputBackground{34, 37, 42};
inline constexpr Rgb border{65, 71, 78};
inline constexpr Rgb accent{70, 209, 217};
inline constexpr Rgb panelBackground{29, 32, 36};
inline constexpr Rgb groupTitle{198, 205, 213};
inline constexpr Rgb buttonBackground{43, 47, 53};
inline constexpr Rgb buttonBorder{84, 92, 101};
inline constexpr Rgb buttonHover{53, 59, 66};
inline constexpr Rgb buttonPressed{62, 69, 76};
inline constexpr Rgb accentText{19, 34, 38};
inline constexpr Rgb accentHover{123, 225, 231};
inline constexpr Rgb disabledBackground{32, 35, 40};
inline constexpr Rgb disabledText{170, 179, 189};
inline constexpr Rgb disabledBorder{58, 64, 71};
inline constexpr Rgb inputBorder{84, 92, 101};
inline constexpr Rgb disabledInputBackground{30, 33, 38};
inline constexpr Rgb disabledInputText{170, 179, 189};
inline constexpr Rgb disabledInputBorder{58, 64, 71};
inline constexpr Rgb selectionBackground{43, 65, 69};
inline constexpr Rgb focus{123, 225, 231};
inline constexpr Rgb tabText{198, 205, 213};
inline constexpr Rgb selectedTab{38, 53, 57};
inline constexpr Rgb tabHover{53, 59, 66};
inline constexpr Rgb disabledTabBorder{58, 64, 71};
inline constexpr Rgb splitterHover{70, 109, 113};
inline constexpr Rgb scrollHandle{88, 98, 108};
inline constexpr Rgb scrollHover{125, 139, 151};
inline constexpr Rgb tooltipBackground{43, 47, 53};
inline constexpr Rgb chartA{93, 213, 239};
inline constexpr Rgb chartB{255, 193, 91};
inline constexpr Rgb chartSpeed{115, 224, 195};
inline constexpr Rgb chartFrontTemperature{99, 171, 255};
inline constexpr Rgb chartRearTemperature{255, 190, 101};
inline constexpr Rgb chartEngineTemperature{255, 113, 139};
inline constexpr Rgb chartGrid{40, 60, 78};
inline constexpr Rgb chartSecondaryAxis{194, 166, 159};
inline constexpr Rgb hudBackground{29, 32, 36};
inline constexpr Rgb hudText{222, 227, 232};
inline constexpr Rgb hudWarning{242, 196, 125};
inline constexpr qreal chartLineWidth = 2.2;
inline constexpr int hudMargin = 12;
} // namespace tokens

// Native spin-box subcontrols retain arrows and key handling.
inline QString theme() {
    QString sheet = QStringLiteral(R"qss(
QWidget { background: @background@; color: @text@; font-size: 11pt; }
QLabel { background: transparent; }
QLabel#brand { font-size: 16pt; font-weight: 700; padding: 6px 0; }
QLabel#validationBadge { background: @badgeBackground@; color: @warningText@; border: 1px solid @badgeBorder@;
  border-radius: 5px; padding: 7px 12px; font-weight: 600; }
QLabel#warning { background: @warningBackground@; color: @warningText@; border: 1px solid @warningBorder@;
  border-radius: 5px; padding: 8px 10px; }
QLabel#validationSummary { color: @warningText@; padding: 2px 4px; }
QPushButton#validationDetails { padding: 4px 12px; }
QPushButton[cameraControl="true"] { padding: 6px; }
QLabel#frozen { color: @secondaryText@; padding: 2px 4px; }
QLabel#notice { color: @noticeText@; background: @noticeBackground@; border-radius: 4px; padding: 6px 10px; }
QLabel#detail, QLabel#statusLine { color: @mutedText@; padding: 5px; }
QLabel#forceReadout { background: @inputBackground@; border: 1px solid @border@; border-radius: 5px; padding: 10px; }
QLabel#metricValue { color: @accent@; font-size: 17pt; font-weight: 600; padding: 4px; }
QLabel#pairTitle { font-size: 14pt; font-weight: 700; padding: 2px; }
QLabel#pairMetric { color: @text@; font-size: 11pt; font-weight: 600; padding: 2px; }
QGroupBox[comparisonSide="A"] { border-color: #5dd5ef; margin-top: 8px; padding: 5px 4px 4px; }
QGroupBox[comparisonSide="B"] { border-color: #ffc15b; margin-top: 8px; padding: 5px 4px 4px; }
QGroupBox { background: @panelBackground@; border: 1px solid @border@; border-radius: 7px;
  margin-top: 13px; padding: 13px 10px 8px; }
QGroupBox::title { subcontrol-origin: margin; left: 12px; color: @groupTitle@; padding: 0 5px; }
QPushButton { background: @buttonBackground@; border: 1px solid @buttonBorder@; border-radius: 5px;
  padding: 9px 12px; color: @text@; }
QPushButton:hover { background: @buttonHover@; border-color: @accent@; }
QPushButton:pressed { background: @buttonPressed@; }
QPushButton#primaryAction { background: @accent@; color: @accentText@; border-color: @accent@; font-weight: 700; }
QPushButton#primaryAction:hover { background: @accentHover@; }
QPushButton:disabled, QPushButton#primaryAction:disabled { background: @disabledBackground@; color: @disabledText@; border-color: @disabledBorder@; }
QComboBox, QDoubleSpinBox, QTextEdit, QLineEdit { background: @inputBackground@; border: 1px solid @inputBorder@;
  border-radius: 4px; padding: 6px; selection-background-color: @accent@; selection-color: @accentText@; }
QComboBox { padding-right: 24px; }
QLineEdit { placeholder-text-color: @mutedText@; }
QDoubleSpinBox { padding-right: 20px; }
QComboBox:disabled, QDoubleSpinBox:disabled { background: @disabledInputBackground@; color: @disabledInputText@; border-color: @disabledInputBorder@; }
QComboBox QAbstractItemView { background: @inputBackground@; color: @text@; selection-background-color: @selectionBackground@; }
QPushButton:focus, QComboBox:focus, QDoubleSpinBox:focus, QTextEdit:focus, QLineEdit:focus,
QCheckBox:focus, QTabBar::tab:focus { border: 1px solid @focus@; }
QTabWidget::pane { border: 0; padding-top: 10px; }
QTabBar::tab { background: @inputBackground@; color: @tabText@; padding: 9px 12px; border-bottom: 2px solid @border@; }
QTabBar::tab:selected { color: @accent@; background: @selectedTab@; border-bottom-color: @accent@; }
QTabBar::tab:hover { background: @tabHover@; }
QTabBar::tab:disabled { color: @disabledInputText@; border-bottom-color: @disabledTabBorder@; }
QScrollArea { border: 0; }
QSplitter::handle { background: @inputBackground@; }
QSplitter::handle:hover { background: @splitterHover@; }
QScrollBar:vertical { background: @panelBackground@; width: 12px; margin: 0; }
QScrollBar:horizontal { background: @panelBackground@; height: 12px; margin: 0; }
QScrollBar::handle { background: @scrollHandle@; border-radius: 5px; min-height: 28px; min-width: 28px; }
QScrollBar::handle:hover { background: @scrollHover@; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }
QCheckBox { background: transparent; spacing: 7px; padding: 3px; border: 1px solid transparent; }
QCheckBox:disabled { color: @disabledInputText@; }
QLabel#inspectionHeading { color: @mutedText@; font-weight: 600; padding: 4px 0 2px; }
QLabel#inspectionValue { color: @accent@; }
QSlider { background: transparent; min-height: 24px; }
QSlider::groove:horizontal { height: 4px; background: @inputBorder@; border-radius: 2px; }
QSlider::sub-page:horizontal { background: @accent@; border-radius: 2px; }
QSlider::handle:horizontal { background: @text@; border: 2px solid @accent@;
  width: 12px; margin: -6px 0; border-radius: 7px; }
QSlider::handle:horizontal:focus { border-color: @focus@; background: @accent@; }
QSlider::sub-page:horizontal:disabled { background: @disabledInputBorder@; }
QSlider::handle:horizontal:disabled { background: @disabledInputText@; border-color: @disabledInputBorder@; }
QToolTip { background: @tooltipBackground@; color: @text@; border: 1px solid @accent@; padding: 7px; }
QDialog, QMessageBox { background: @panelBackground@; }
)qss");
    // Resolve QSS once when a window installs its stylesheet, never per frame.
    sheet.replace(QStringLiteral("@background@"), tokens::background.color().name());
    sheet.replace(QStringLiteral("@text@"), tokens::text.color().name());
    sheet.replace(QStringLiteral("@badgeBackground@"), tokens::badgeBackground.color().name());
    sheet.replace(QStringLiteral("@warningText@"), tokens::warningText.color().name());
    sheet.replace(QStringLiteral("@badgeBorder@"), tokens::badgeBorder.color().name());
    sheet.replace(QStringLiteral("@warningBackground@"), tokens::warningBackground.color().name());
    sheet.replace(QStringLiteral("@warningBorder@"), tokens::warningBorder.color().name());
    sheet.replace(QStringLiteral("@secondaryText@"), tokens::secondaryText.color().name());
    sheet.replace(QStringLiteral("@noticeText@"), tokens::noticeText.color().name());
    sheet.replace(QStringLiteral("@noticeBackground@"), tokens::noticeBackground.color().name());
    sheet.replace(QStringLiteral("@mutedText@"), tokens::mutedText.color().name());
    sheet.replace(QStringLiteral("@inputBackground@"), tokens::inputBackground.color().name());
    sheet.replace(QStringLiteral("@border@"), tokens::border.color().name());
    sheet.replace(QStringLiteral("@accent@"), tokens::accent.color().name());
    sheet.replace(QStringLiteral("@panelBackground@"), tokens::panelBackground.color().name());
    sheet.replace(QStringLiteral("@groupTitle@"), tokens::groupTitle.color().name());
    sheet.replace(QStringLiteral("@buttonBackground@"), tokens::buttonBackground.color().name());
    sheet.replace(QStringLiteral("@buttonBorder@"), tokens::buttonBorder.color().name());
    sheet.replace(QStringLiteral("@buttonHover@"), tokens::buttonHover.color().name());
    sheet.replace(QStringLiteral("@buttonPressed@"), tokens::buttonPressed.color().name());
    sheet.replace(QStringLiteral("@accentText@"), tokens::accentText.color().name());
    sheet.replace(QStringLiteral("@accentHover@"), tokens::accentHover.color().name());
    sheet.replace(QStringLiteral("@disabledBackground@"), tokens::disabledBackground.color().name());
    sheet.replace(QStringLiteral("@disabledText@"), tokens::disabledText.color().name());
    sheet.replace(QStringLiteral("@disabledBorder@"), tokens::disabledBorder.color().name());
    sheet.replace(QStringLiteral("@inputBorder@"), tokens::inputBorder.color().name());
    sheet.replace(QStringLiteral("@disabledInputBackground@"), tokens::disabledInputBackground.color().name());
    sheet.replace(QStringLiteral("@disabledInputText@"), tokens::disabledInputText.color().name());
    sheet.replace(QStringLiteral("@disabledInputBorder@"), tokens::disabledInputBorder.color().name());
    sheet.replace(QStringLiteral("@selectionBackground@"), tokens::selectionBackground.color().name());
    sheet.replace(QStringLiteral("@focus@"), tokens::focus.color().name());
    sheet.replace(QStringLiteral("@tabText@"), tokens::tabText.color().name());
    sheet.replace(QStringLiteral("@selectedTab@"), tokens::selectedTab.color().name());
    sheet.replace(QStringLiteral("@tabHover@"), tokens::tabHover.color().name());
    sheet.replace(QStringLiteral("@disabledTabBorder@"), tokens::disabledTabBorder.color().name());
    sheet.replace(QStringLiteral("@splitterHover@"), tokens::splitterHover.color().name());
    sheet.replace(QStringLiteral("@scrollHandle@"), tokens::scrollHandle.color().name());
    sheet.replace(QStringLiteral("@scrollHover@"), tokens::scrollHover.color().name());
    sheet.replace(QStringLiteral("@tooltipBackground@"), tokens::tooltipBackground.color().name());
    return sheet;
}
} // namespace vehicle::desktop
