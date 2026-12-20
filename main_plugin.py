"""Plugin entry: registers the dock widget and the Processing provider."""

import os

from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtGui import QIcon
from qgis.PyQt.QtWidgets import QAction
from qgis.core import QgsApplication

from .dock_widget import GaussDockWidget
from .processing_provider import GaussProcessingProvider

PLUGIN_MENU = "&CGCS2000 Gauss Converter"


class MainPlugin:
    def __init__(self, iface):
        self.iface = iface
        self.action = None
        self.dock = None
        self.provider = None

    def initGui(self):
        icon_path = os.path.join(os.path.dirname(__file__), "icon.png")
        self.action = QAction(QIcon(icon_path), "CGCS2000 Gauss Converter",
                              self.iface.mainWindow())
        self.action.setObjectName("CGCS2000GaussConverterToggle")
        self.action.triggered.connect(self.run)
        self.iface.addPluginToMenu(PLUGIN_MENU, self.action)

        self.provider = GaussProcessingProvider()
        registry = QgsApplication.processingRegistry()
        if registry.providerById(self.provider.id()) is None:
            registry.addProvider(self.provider)

        self.dock = GaussDockWidget(self.iface, self.iface.mainWindow())
        self.iface.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self.dock)
        self.dock.show()

    def unload(self):
        registry = QgsApplication.processingRegistry()
        if self.provider is not None and registry.providerById(self.provider.id()):
            registry.removeProvider(self.provider)
        if self.action is not None:
            self.iface.removePluginMenu(PLUGIN_MENU, self.action)
            self.action.deleteLater()
        if self.dock is not None:
            self.iface.removeDockWidget(self.dock)
            self.dock.deleteLater()
        self.action = None
        self.dock = None
        self.provider = None

    def run(self):
        if self.dock is not None:
            self.dock.show()
            self.dock.raise_()
            self.dock.activateWindow()
