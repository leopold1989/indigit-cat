#pragma once

#include <QColor>
#include <QString>
#include <QVariantMap>

namespace vehicle::desktop {
// Presentation only. All palette/size choices are assumed display constants.
// Scientific scalar colors live separately in vehicle/scientific_colormap.hpp.
struct Rgb {
    int red, green, blue;
    QColor color() const { return QColor(red, green, blue); }
};
namespace tokens {
inline constexpr Rgb background{16, 20, 27};
inline constexpr Rgb text{237, 242, 248};
inline constexpr Rgb badgeBackground{48, 41, 30};
inline constexpr Rgb warningText{242, 196, 125};
inline constexpr Rgb badgeBorder{102, 83, 55};
inline constexpr Rgb warningBackground{41, 37, 29};
inline constexpr Rgb warningBorder{87, 74, 52};
inline constexpr Rgb secondaryText{199, 211, 226};
inline constexpr Rgb noticeText{255, 212, 154};
inline constexpr Rgb noticeBackground{37, 32, 25};
inline constexpr Rgb mutedText{167, 183, 201};
inline constexpr Rgb inputBackground{16, 25, 35};
inline constexpr Rgb border{52, 67, 86};
inline constexpr Rgb accent{101, 220, 203};
inline constexpr Rgb panelBackground{22, 29, 39};
inline constexpr Rgb cardBackground{29, 39, 52};
inline constexpr Rgb groupTitle{199, 211, 226};
inline constexpr Rgb buttonBackground{34, 47, 63};
inline constexpr Rgb buttonBorder{115, 137, 163};
inline constexpr Rgb buttonHover{43, 61, 79};
inline constexpr Rgb buttonPressed{53, 75, 93};
inline constexpr Rgb accentText{19, 34, 38};
inline constexpr Rgb accentHover{151, 235, 222};
inline constexpr Rgb disabledBackground{26, 35, 47};
inline constexpr Rgb disabledText{156, 173, 193};
inline constexpr Rgb disabledBorder{52, 67, 86};
inline constexpr Rgb inputBorder{94, 112, 136};
inline constexpr Rgb disabledInputBackground{26, 35, 47};
inline constexpr Rgb disabledInputText{156, 173, 193};
inline constexpr Rgb disabledInputBorder{52, 67, 86};
inline constexpr Rgb selectionBackground{43, 75, 79};
inline constexpr Rgb focus{151, 235, 222};
inline constexpr Rgb tabText{199, 211, 226};
inline constexpr Rgb selectedTab{31, 57, 61};
inline constexpr Rgb tabHover{43, 61, 79};
inline constexpr Rgb disabledTabBorder{52, 67, 86};
inline constexpr Rgb splitterHover{61, 103, 109};
inline constexpr Rgb scrollHandle{94, 112, 136};
inline constexpr Rgb scrollHover{133, 153, 177};
inline constexpr Rgb tooltipBackground{34, 47, 63};
inline constexpr Rgb chartA{93, 213, 239};
inline constexpr Rgb chartB{255, 193, 91};
inline constexpr Rgb chartSpeed{115, 224, 195};
inline constexpr Rgb chartFrontTemperature{99, 171, 255};
inline constexpr Rgb chartRearTemperature{255, 190, 101};
inline constexpr Rgb chartEngineTemperature{255, 113, 139};
inline constexpr Rgb chartGrid{40, 60, 78};
inline constexpr Rgb chartSecondaryAxis{194, 166, 159};
inline constexpr Rgb hudBackground{22, 29, 39};
inline constexpr Rgb hudText{237, 242, 248};
inline constexpr Rgb hudWarning{242, 196, 125};
// Model Studio's optional working lamp changes only the display background.
inline constexpr Rgb studioLightBackground{212, 219, 224};
inline constexpr Rgb studioLightText{33, 51, 67};
inline constexpr Rgb studioLightSurface{208, 220, 229};
inline constexpr qreal chartLineWidth = 2.2;
inline constexpr int hudMargin = 12;
inline constexpr qreal bodyPointSize = 11;
inline constexpr qreal captionPointSize = 11;
inline constexpr qreal headingPointSize = 13.5;
inline constexpr qreal metricPointSize = 25.5;
} // namespace tokens

inline QVariantMap qmlTheme() {
    using namespace tokens;
    return {{"background", background.color().name()},
            {"panelBackground", panelBackground.color().name()},
            {"cardBackground", cardBackground.color().name()},
            {"inputBackground", inputBackground.color().name()},
            {"border", border.color().name()},
            {"inputBorder", inputBorder.color().name()},
            {"text", text.color().name()},
            {"secondaryText", secondaryText.color().name()},
            {"mutedText", mutedText.color().name()},
            {"accent", accent.color().name()},
            {"accentText", accentText.color().name()},
            {"accentHover", accentHover.color().name()},
            {"buttonBackground", buttonBackground.color().name()},
            {"buttonBorder", buttonBorder.color().name()},
            {"buttonHover", buttonHover.color().name()},
            {"buttonPressed", buttonPressed.color().name()},
            {"disabledBackground", disabledBackground.color().name()},
            {"disabledText", disabledText.color().name()},
            {"disabledBorder", disabledBorder.color().name()},
            {"selectionBackground", selectionBackground.color().name()},
            {"focus", focus.color().name()},
            {"warningText", warningText.color().name()},
            {"warningBackground", warningBackground.color().name()},
            {"warningBorder", warningBorder.color().name()},
            {"chartSpeed", chartSpeed.color().name()},
            {"chartGrid", chartGrid.color().name()},
            {"bodyPointSize", bodyPointSize},
            {"captionPointSize", captionPointSize},
            {"headingPointSize", headingPointSize},
            {"metricPointSize", metricPointSize}};
}

// Native spin-box subcontrols retain arrows and key handling.
inline QString theme(qreal bodyPointSize = tokens::bodyPointSize, qreal captionPointSize = tokens::captionPointSize) {
    QString sheet = QStringLiteral(R"qss(
QWidget { background: @background@; color: @text@; font-size: @bodyPointSize@pt; }
QLabel { background: transparent; }
QWidget#workspaceHeader { background: @panelBackground@; border: 1px solid @border@; border-radius: 10px; }
QLabel#brand { font-size: 16pt; font-weight: 700; padding: 0; }
QLabel#brandCaption { font-size: @captionPointSize@pt; color: @mutedText@; }
QWidget#modelNotice { background: @panelBackground@; border: 1px solid @border@; border-radius: 8px; }
QWidget#sidePanelHost { background: @panelBackground@; border-radius: 10px; }
QLabel#validationBadge { background: @badgeBackground@; color: @warningText@; border: 1px solid @badgeBorder@;
  border-radius: 6px; padding: 7px 10px; font-size: @captionPointSize@pt; font-weight: 700; }
QLabel#warning { background: @warningBackground@; color: @warningText@; border: 1px solid @warningBorder@;
  border-radius: 5px; padding: 8px 10px; }
QLabel#validationSummary { color: @warningText@; font-size: @captionPointSize@pt; padding: 2px 4px; }
QPushButton#validationDetails { padding: 4px 12px; }
QPushButton#workbenchKeyboardHelp { padding: 4px 12px; }
QPushButton[cameraControl="true"] { padding: 6px 8px; font-size: @captionPointSize@pt; }
QLabel#frozen { color: @secondaryText@; padding: 2px 4px; }
QLabel#notice { color: @noticeText@; background: @noticeBackground@; border-radius: 4px; padding: 6px 10px; }
QLabel#detail, QLabel#statusLine { color: @mutedText@; font-size: @captionPointSize@pt; padding: 6px; }
QLabel#statusLine { border-top: 1px solid @border@; }
QLabel#forceReadout { background: @inputBackground@; border: 1px solid @border@; border-radius: 5px; padding: 10px; }
QLabel#metricValue { color: @accent@; font-size: 17pt; font-weight: 700; padding: 4px; }
QLabel#pairTitle { font-size: 14pt; font-weight: 700; padding: 2px; }
QLabel#pairMetric { color: @text@; font-size: 11pt; font-weight: 700; padding: 2px; }
QGroupBox[comparisonSide="A"] { border-color: @chartA@; margin-top: 8px; padding: 5px 4px 4px; }
QGroupBox[comparisonSide="B"] { border-color: @chartB@; margin-top: 8px; padding: 5px 4px 4px; }
QGroupBox { background: @panelBackground@; border: 1px solid @border@; border-radius: 10px;
  margin-top: 15px; padding: 16px 12px 12px; }
QGroupBox::title { subcontrol-origin: margin; left: 12px; color: @groupTitle@; padding: 0 6px; font-weight: 700; }
QGroupBox#sceneStage { background: @panelBackground@; border-color: @border@; }
QPushButton { background: @buttonBackground@; border: 1px solid @buttonBorder@; border-radius: 7px;
  padding: 8px 12px; color: @text@; }
QPushButton:hover { background: @buttonHover@; border-color: @accent@; }
QPushButton:pressed { background: @buttonPressed@; }
QPushButton:checked { background: @selectedTab@; border-color: @accent@; color: @accentHover@; }
QPushButton#primaryAction { background: @accent@; color: @accentText@; border-color: @accent@; font-weight: 700; }
QPushButton#primaryAction:hover { background: @accentHover@; }
QPushButton:disabled, QPushButton#primaryAction:disabled { background: @disabledBackground@; color: @disabledText@; border-color: @disabledBorder@; }
QComboBox, QDoubleSpinBox, QTextEdit, QLineEdit { background: @inputBackground@; border: 1px solid @inputBorder@;
  border-radius: 6px; padding: 7px; selection-background-color: @accent@; selection-color: @accentText@; }
QComboBox { padding-right: 24px; }
QLineEdit { placeholder-text-color: @mutedText@; }
QDoubleSpinBox { padding-right: 20px; }
QComboBox:disabled, QDoubleSpinBox:disabled { background: @disabledInputBackground@; color: @disabledInputText@; border-color: @disabledInputBorder@; }
QComboBox QAbstractItemView { background: @inputBackground@; color: @text@; selection-background-color: @selectionBackground@; }
QPushButton:focus, QComboBox:focus, QDoubleSpinBox:focus, QTextEdit:focus, QLineEdit:focus,
QCheckBox:focus, QTabBar::tab:focus { border: 1px solid @focus@; }
QTabWidget::pane { border: 0; padding-top: 8px; }
QTabBar::tab { background: @panelBackground@; color: @tabText@; padding: 10px 13px; border-bottom: 2px solid @border@; }
QTabWidget#pairedTabs QTabBar::tab { padding: 6px 13px; }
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
QLabel#inspectionHeading { color: @mutedText@; font-weight: 700; padding: 4px 0 2px; }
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
    sheet.replace(QStringLiteral("@bodyPointSize@"), QString::number(bodyPointSize));
    sheet.replace(QStringLiteral("@captionPointSize@"), QString::number(captionPointSize));
    sheet.replace(QStringLiteral("@chartA@"), tokens::chartA.color().name());
    sheet.replace(QStringLiteral("@chartB@"), tokens::chartB.color().name());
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
