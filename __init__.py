"""QGIS plugin entry point. Keep this module intentionally minimal."""


def classFactory(iface):  # noqa: N802 - QGIS requires this exact name
    from .main_plugin import MainPlugin
    return MainPlugin(iface)
