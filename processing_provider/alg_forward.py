"""Processing algorithm: B,L (degrees) -> CGCS2000 Gauss X,Y (metres)."""

from qgis.PyQt.QtCore import QVariant
from qgis.core import (
    QgsFeature, QgsField, QgsFields, QgsProcessingAlgorithm,
    QgsProcessingException, QgsProcessingParameterBoolean,
    QgsProcessingParameterEnum, QgsProcessingParameterFeatureSink,
    QgsProcessingParameterField, QgsProcessingParameterNumber,
    QgsProcessingParameterVectorLayer, QgsWkbTypes,
)

from .. import gauss_core


def enum_value(cls, nested, name):
    """Prefer Qt6/QGIS scoped enums, fall back to QGIS 3.28 flat enum names."""
    try:
        return getattr(getattr(cls, nested), name)
    except AttributeError:
        return getattr(cls, name)


ZONE_MODES = ["3-degree auto", "6-degree auto", "Manual"]
ZONE_FAMILIES = ["3-degree family", "6-degree family"]


def zone_settings(mode_index, family_index, zone, central_meridian):
    if mode_index == 0:
        return {"zone_type": "3"}
    if mode_index == 1:
        return {"zone_type": "6"}
    family = "3" if family_index == 0 else "6"
    if central_meridian:
        return {"zone_type": family, "manual_central_meridian": central_meridian}
    if zone:
        return {"zone_type": family, "manual_zone": int(zone)}
    raise QgsProcessingException("Manual mode needs a zone number or central meridian")


class GaussForwardAlgorithm(QgsProcessingAlgorithm):
    INPUT = "INPUT"
    B_FIELD = "B_FIELD"
    L_FIELD = "L_FIELD"
    ZONE_MODE = "ZONE_MODE"
    ZONE_FAMILY = "ZONE_FAMILY"
    ZONE = "ZONE"
    CENTRAL_MERIDIAN = "CENTRAL_MERIDIAN"
    PREFIX = "PREFIX"
    OUTPUT = "OUTPUT"

    def flags(self):
        return (super().flags()
                | enum_value(QgsProcessingAlgorithm, "Flag", "FlagNoThreading"))

    def createInstance(self):
        return GaussForwardAlgorithm()

    def name(self):
        return "cgcs2000_forward"

    def displayName(self):
        return "CGCS2000 Forward (B,L to X,Y)"

    def group(self):
        return "CGCS2000"

    def groupId(self):
        return "cgcs2000"

    def shortHelpString(self):
        return ("Converts geodetic B/L (decimal degrees) on CGCS2000 to Gauss-Kruger "
                "X/Y (metres). Adds gauss_x, gauss_y and gauss_zone fields.")

    def initAlgorithm(self, config=None):
        self.addParameter(QgsProcessingParameterVectorLayer(
            self.INPUT, "Input point layer"))
        self.addParameter(QgsProcessingParameterField(
            self.B_FIELD, "Latitude field (B)", parentLayerParameterName=self.INPUT,
            optional=True))
        self.addParameter(QgsProcessingParameterField(
            self.L_FIELD, "Longitude field (L)", parentLayerParameterName=self.INPUT,
            optional=True))
        self.addParameter(QgsProcessingParameterEnum(
            self.ZONE_MODE, "Zone mode", options=ZONE_MODES, defaultValue=0))
        self.addParameter(QgsProcessingParameterEnum(
            self.ZONE_FAMILY, "Zone family (manual mode)",
            options=ZONE_FAMILIES, defaultValue=0))
        self.addParameter(QgsProcessingParameterNumber(
            self.ZONE, "Manual zone number",
            type=enum_value(QgsProcessingParameterNumber, "Type", "Integer"),
            defaultValue=0, optional=True))
        self.addParameter(QgsProcessingParameterNumber(
            self.CENTRAL_MERIDIAN, "Manual central meridian (deg)",
            type=enum_value(QgsProcessingParameterNumber, "Type", "Double"),
            defaultValue=0.0, optional=True))
        self.addParameter(QgsProcessingParameterBoolean(
            self.PREFIX, "Add zone prefix to Y", defaultValue=False))
        self.addParameter(QgsProcessingParameterFeatureSink(self.OUTPUT, "Output layer"))

    def processAlgorithm(self, parameters, context, feedback):
        source = self.parameterAsVectorLayer(parameters, self.INPUT, context)
        if source is None:
            raise QgsProcessingException("Invalid input layer")
        if source.geometryType() != enum_value(QgsWkbTypes, "GeometryType", "PointGeometry"):
            raise QgsProcessingException("Input layer must be a point layer")

        b_name = self.parameterAsString(parameters, self.B_FIELD, context)
        l_name = self.parameterAsString(parameters, self.L_FIELD, context)
        in_fields = source.fields()
        b_index = in_fields.indexFromName(b_name) if b_name else -1
        l_index = in_fields.indexFromName(l_name) if l_name else -1

        kwargs = zone_settings(
            self.parameterAsEnum(parameters, self.ZONE_MODE, context),
            self.parameterAsEnum(parameters, self.ZONE_FAMILY, context),
            self.parameterAsInt(parameters, self.ZONE, context),
            self.parameterAsDouble(parameters, self.CENTRAL_MERIDIAN, context))
        prefix = self.parameterAsBoolean(parameters, self.PREFIX, context)

        out_fields = QgsFields()
        for field in in_fields:
            out_fields.append(field)
        out_fields.append(QgsField("gauss_x", enum_value(QVariant, "Type", "Double")))
        out_fields.append(QgsField("gauss_y", enum_value(QVariant, "Type", "Double")))
        out_fields.append(QgsField("gauss_zone", enum_value(QVariant, "Type", "Double")))

        sink, dest_id = self.parameterAsSink(
            parameters, self.OUTPUT, context, out_fields,
            enum_value(QgsWkbTypes, "Type", "Point"), source.crs())
        if sink is None:
            raise QgsProcessingException("Could not create output sink")

        total = source.featureCount()
        for index, feature in enumerate(source.getFeatures()):
            if feedback.isCanceled():
                break
            if b_index >= 0 and l_index >= 0:
                b = float(feature.attributes()[b_index])
                l = float(feature.attributes()[l_index])
            else:
                point = feature.geometry().asPoint()
                b, l = point.y(), point.x()
            result = gauss_core.forward(b, l, add_zone_prefix=prefix, **kwargs)
            attrs = list(feature.attributes())
            attrs.extend([result["X"], result["Y"], float(result["zone"])])
            out_feature = QgsFeature(out_fields)
            out_feature.setGeometry(feature.geometry())
            out_feature.setAttributes(attrs)
            sink.addFeature(out_feature)
            if total and index % 100 == 0:
                feedback.setProgress(int(100.0 * index / total))
        feedback.setProgress(100)
        return {self.OUTPUT: dest_id}
