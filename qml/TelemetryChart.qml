import QtQuick

Item {
    id: chart
    property var history: []
    readonly property var samples: history.filter(function(v) { return typeof v === "number" && isFinite(v) })
    implicitHeight: 130
    Accessible.role: Accessible.Graphic
    Accessible.name: "速度趋势，仅界面历史，非科学记录"
    Rectangle { anchors.fill: parent; radius: 9; color: "#0C1922"; border.color: "#334D6B78" }
    Canvas {
        id: plot
        anchors.fill: parent; anchors.margins: 12
        onWidthChanged: requestPaint()
        onHeightChanged: requestPaint()
        onPaint: {
            const ctx = getContext("2d")
            ctx.reset()
            const values = chart.samples
            if (values.length === 0) return
            const low = Math.min(0, Math.min.apply(null, values))
            const high = Math.max(low + 1, Math.max.apply(null, values))
            ctx.strokeStyle = "#345363"; ctx.lineWidth = 1
            for (let row = 0; row < 3; ++row) {
                const y = row * height / 2
                ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(width, y); ctx.stroke()
            }
            ctx.strokeStyle = "#72E0EC"; ctx.lineWidth = 2
            ctx.beginPath()
            for (let i = 0; i < values.length; ++i) {
                const x = values.length === 1 ? width / 2 : i * width / (values.length - 1)
                const y = height - (values[i] - low) * height / (high - low)
                if (i === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y)
            }
            ctx.stroke()
            if (values.length === 1) { ctx.beginPath(); ctx.arc(width / 2, height - (values[0] - low) * height / (high - low), 3, 0, 2 * Math.PI); ctx.fillStyle = "#72E0EC"; ctx.fill() }
        }
    }
    onSamplesChanged: plot.requestPaint()
    Text { anchors.centerIn: parent; visible: chart.samples.length === 0; text: "暂无速度历史"; color: "#9DBBCA"; font.pixelSize: 14 }
}
