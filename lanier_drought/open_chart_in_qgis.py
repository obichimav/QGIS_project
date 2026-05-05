"""Open the interactive Plotly chart as a docked panel inside QGIS."""
from pathlib import Path
from qgis.PyQt.QtCore import Qt, QUrl
from qgis.PyQt.QtWidgets import QDockWidget

HTML = Path("/Users/cobi/PycharmProjects/QGIS_project/lanier_drought/outputs/lanier_chart_interactive.html")

# Remove existing dock if already open
for dock in iface.mainWindow().findChildren(QDockWidget, "LanierDroughtChart"):
    dock.close()
    dock.deleteLater()

# Try QWebEngineView first (Qt5 WebEngine — available in QGIS 3.x)
try:
    from qgis.PyQt.QtWebEngineWidgets import QWebEngineView
    view = QWebEngineView()
    view.setUrl(QUrl.fromLocalFile(str(HTML)))
    engine = "WebEngine"
except ImportError:
    from qgis.PyQt.QtWebKitWidgets import QWebView
    view = QWebView()
    view.load(QUrl.fromLocalFile(str(HTML)))
    engine = "WebKit"

view.setMinimumSize(600, 320)

dock = QDockWidget("Lake Lanier — Drought Memory Chart", iface.mainWindow())
dock.setObjectName("LanierDroughtChart")
dock.setWidget(view)
dock.setFloating(False)

iface.mainWindow().addDockWidget(Qt.BottomDockWidgetArea, dock)
dock.show()
dock.raise_()

print(f"Chart panel opened ({engine}). Drag it to resize or undock.")
print(f"HTML: {HTML}")
