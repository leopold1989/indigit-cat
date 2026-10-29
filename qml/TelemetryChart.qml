import QtQuick

Item {
    id: chart
    property var history: []
    readonly property var samples: history.filter(function(v) { return typeof v === "number" && isFinite(v) })
    readonly property real lowerBound: samples.length ? Math.min(0, Math.min.apply(null, samples)) : NaN
    readonly property real upperBound: samples.length ? Math.max(lowerBound + 1, Math.max.apply(null, samples)) : NaN
    implicitHeight: 156
    Accessible.role: Accessible.Graphic
    Accessible.name: "速度趋势，仅界面历史，非科学记录"
    Rectangle { anchors.fill: parent; radius: 9; color: uiTheme.inputBackground; border.color: uiTheme.border }
    Text {
        anchors.left: parent.left; anchors.top: parent.top; anchors.margins: 12
        visible: chart.samples.length > 0
        text: "最新 " + (chart.samples.length ? chart.samples[chart.samples.length - 1].toFixed(1) : "缺失") + " km/h"
        color: uiTheme.text; font.pointSize: uiTheme.captionPointSize
    }
    Text {
        anchors.right: parent.right; anchors.bottom: parent.bottom; anchors.margins: 12
        visible: chart.samples.length > 0
        text: "纵轴 " + chart.lowerBound.toFixed(1) + " – " + chart.upperBound.toFixed(1) + " km/h"
        color: uiTheme.secondaryText; font.pointSize: uiTheme.captionPointSize
    }
    Canvas {
        id: plot
        anchors.fill: parent; anchors.margins: 12; anchors.topMargin: 40; anchors.bottomMargin: 36
        onWidthChanged: requestPaint()
        onHeightChanged: requestPaint()
        onPaint: {
            const ctx = getContext("2d")
            ctx.reset()
            const values = chart.samples
            if (values.length === 0) return
            const low = chart.lowerBound
            const high = chart.upperBound
            ctx.strokeStyle = uiTheme.chartGrid; ctx.lineWidth = 1
            for (let row = 0; row < 3; ++row) {
                const y = row * height / 2
                ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(width, y); ctx.stroke()
            }
            ctx.strokeStyle = uiTheme.chartSpeed; ctx.lineWidth = 2
            ctx.beginPath()
            for (let i = 0; i < values.length; ++i) {
                const x = values.length === 1 ? width / 2 : i * width / (values.length - 1)
                const y = height - (values[i] - low) * height / (high - low)
                if (i === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y)
            }
            ctx.stroke()
            if (values.length === 1) { ctx.beginPath(); ctx.arc(width / 2, height - (values[0] - low) * height / (high - low), 3, 0, 2 * Math.PI); ctx.fillStyle = uiTheme.chartSpeed; ctx.fill() }
        }
    }
    onSamplesChanged: plot.requestPaint()
    Text { anchors.centerIn: parent; visible: chart.samples.length === 0; text: "暂无速度历史"; color: uiTheme.secondaryText; font.pointSize: uiTheme.bodyPointSize }
}
