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
    implicitHeight: Math.max(40, label.implicitHeight + 16)
    hoverEnabled: true
    focusPolicy: Qt.StrongFocus
    Accessible.name: text
    Accessible.description: helpText
    ToolTip.visible: hovered
    ToolTip.text: helpText
    ToolTip.delay: 600
    background: Rectangle { radius: 6; color: control.hovered ? uiTheme.buttonBackground : "transparent"; border.color: control.activeFocus ? uiTheme.focus : "transparent"; border.width: 2 }
    contentItem: Item {
        Text { id: label; width: parent.width - 56; anchors.verticalCenter: parent.verticalCenter; text: control.text; color: control.enabled ? uiTheme.text : uiTheme.disabledText; font.pointSize: uiTheme.bodyPointSize; wrapMode: Text.Wrap }
        Rectangle {
            width: 38; height: 22; radius: 11; anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter
            color: !control.enabled ? uiTheme.disabledBackground : control.checked ? uiTheme.accent : uiTheme.inputBorder
            Behavior on color { ColorAnimation { duration: control.motionEnabled ? 160 : 0 } }
            Rectangle {
                width: 16; height: 16; radius: 8; y: 3; x: control.checked ? 19 : 3; color: !control.enabled ? uiTheme.disabledText : control.checked ? uiTheme.accentText : uiTheme.text
                Behavior on x { NumberAnimation { duration: control.motionEnabled ? 180 : 0; easing.type: Easing.OutCubic } }
            }
        }
    }
}
