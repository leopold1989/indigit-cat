import QtQuick
import QtQuick.Controls.Basic

Button {
    id: control
    property bool primary: false
    property bool motionEnabled: true
    property string helpText: text
    implicitHeight: Math.max(36, label.implicitHeight + 16)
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
        font.family: "Microsoft YaHei UI"
        font.pixelSize: 14
        font.weight: control.primary ? Font.DemiBold : Font.Normal
        color: !control.enabled ? "#9DBBCA" : control.primary ? "#0A141C" : "#EAF6FC"
        horizontalAlignment: Text.AlignHCenter
        verticalAlignment: Text.AlignVCenter
        wrapMode: Text.Wrap
    }
    background: Rectangle {
        radius: 9
        color: !control.enabled ? "#192B37" : control.primary ? (control.down ? "#9CECF4" : "#72E0EC") : control.down ? "#345363" : control.hovered ? "#294452" : "#203540"
        border.width: control.visualFocus ? 2 : 1
        border.color: control.visualFocus ? "#72E0EC" : "#4D6B78"
        Behavior on color { ColorAnimation { duration: control.motionEnabled ? 160 : 0 } }
    }
}
