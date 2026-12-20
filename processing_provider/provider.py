"""QgsProcessingProvider exposing forward and inverse CGCS2000 algorithms."""

import os

from qgis.PyQt.QtGui import QIcon
from qgis.core import QgsProcessingProvider

from .alg_forward import GaussForwardAlgorithm
from .alg_inverse import GaussInverseAlgorithm


class GaussProcessingProvider(QgsProcessingProvider):
    def __init__(self):
        super().__init__()

    def loadAlgorithms(self):
        self.addAlgorithm(GaussForwardAlgorithm())
        self.addAlgorithm(GaussInverseAlgorithm())

    def id(self):
        return "cgcs2000gauss"

    def name(self):
        return "CGCS2000"

    def longName(self):
        return "CGCS2000 Gauss Converter"

    def icon(self):
        icon_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "icon.png")
        return QIcon(icon_path)
