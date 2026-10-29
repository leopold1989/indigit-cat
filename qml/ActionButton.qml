import QtQuick
import QtQuick.Controls.Basic

Button {
    id: control
    property bool primary: false
    property bool motionEnabled: true
    property string helpText: text
    implicitHeight: Math.max(40, label.implicitHeight + 18)
    implicitWidth: label.implicitWidth + 24
    padding: 8
    hoverEnabled: true
    focusPolicy: Qt.StrongFocus
    Accessible.name: text
    Accessible.description: helpText
    ToolTip.visible: hovered && helpText.length > 0
    ToolTip.text: helpText
    ToolTip.delay: 600
    scale: down ? 0.97 : 1
    Behavior on scale {
        NumberAnimation { duration: control.motionEnabled ? (control.down ? 90 : 120) : 0; easing.type: Easing.OutCubic }
    }
    contentItem: Text {
        id: label
        text: control.text
        font.pointSize: uiTheme.bodyPointSize
        font.weight: control.primary ? Font.DemiBold : Font.Normal
        color: !control.enabled ? uiTheme.disabledText : control.primary ? uiTheme.accentText : uiTheme.text
        horizontalAlignment: Text.AlignHCenter
        verticalAlignment: Text.AlignVCenter
        wrapMode: Text.Wrap
    }
    background: Rectangle {
        radius: 7
        color: !control.enabled ? uiTheme.disabledBackground : control.primary ? (control.down ? uiTheme.accent : control.hovered ? uiTheme.accentHover : uiTheme.accent) : control.down ? uiTheme.buttonPressed : control.hovered ? uiTheme.buttonHover : uiTheme.buttonBackground
        border.width: control.activeFocus ? 2 : 1
        border.color: control.activeFocus ? uiTheme.focus : !control.enabled ? uiTheme.disabledBorder : control.primary ? uiTheme.accent : uiTheme.buttonBorder
        Behavior on color { ColorAnimation { duration: control.motionEnabled ? 160 : 0 } }
    }
}
