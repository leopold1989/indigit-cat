import QtQuick
import QtQuick.Controls.Basic

CheckBox {
    id: control
    property bool motionEnabled: true
    property string helpText: text
    signal toggleRequested(bool nextChecked)
    checkable: true
    indicator: null
    // The bridge owns the checked state. Clicking requests, rather than predicts, it.
    nextCheckState: function() { return control.checkState }
    onClicked: control.toggleRequested(!control.checked)
    implicitHeight: Math.max(36, label.implicitHeight + 12)
    hoverEnabled: true
    focusPolicy: Qt.StrongFocus
    Accessible.name: text
    Accessible.description: helpText
    ToolTip.visible: hovered
    ToolTip.text: helpText
    ToolTip.delay: 600
    background: Rectangle { radius: 6; color: control.hovered ? "#203540" : "transparent"; border.color: control.visualFocus ? "#72E0EC" : "transparent"; border.width: 2 }
    contentItem: Item {
        Text { id: label; width: parent.width - 56; anchors.verticalCenter: parent.verticalCenter; text: control.text; color: "#EAF6FC"; font.family: "Microsoft YaHei UI"; font.pixelSize: 14; wrapMode: Text.Wrap }
        Rectangle {
            width: 38; height: 22; radius: 11; anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter
            color: control.checked ? "#72E0EC" : "#345363"
            opacity: control.enabled ? 1 : 0.5
            Behavior on color { ColorAnimation { duration: control.motionEnabled ? 160 : 0 } }
            Rectangle {
                width: 16; height: 16; radius: 8; y: 3; x: control.checked ? 19 : 3; color: control.checked ? "#0A141C" : "#EAF6FC"
                Behavior on x { NumberAnimation { duration: control.motionEnabled ? 180 : 0; easing.type: Easing.OutCubic } }
            }
        }
    }
}
