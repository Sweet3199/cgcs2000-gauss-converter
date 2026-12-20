"""Processing algorithm: CGCS2000 Gauss X,Y (metres) -> B,L (degrees)."""

from qgis.PyQt.QtCore import QVariant
from qgis.core import (
    QgsFeature, QgsField, QgsFields, QgsProcessingAlgorithm,
    QgsProcessingException, QgsProcessingParameterBoolean,
    QgsProcessingParameterEnum, QgsProcessingParameterFeatureSink,
    QgsProcessingParameterField, QgsProcessingParameterNumber,
    QgsProcessingParameterVectorLayer, QgsWkbTypes,
)

from .. import gauss_core
from .alg_forward import ZONE_FAMILIES, ZONE_MODES, enum_value, zone_settings


class GaussInverseAlgorithm(QgsProcessingAlgorithm):
    INPUT = "INPUT"
    X_FIELD = "X_FIELD"
    Y_FIELD = "Y_FIELD"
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
        return GaussInverseAlgorithm()

    def name(self):
        return "cgcs2000_inverse"

    def displayName(self):
        return "CGCS2000 Inverse (X,Y to B,L)"

    def group(self):
        return "CGCS2000"

    def groupId(self):
        return "cgcs2000"

    def shortHelpString(self):
        return ("Converts Gauss-Kruger X/Y (metres) to CGCS2000 geodetic B/L "
                "(decimal degrees). Adds gauss_B, gauss_L and gauss_zone fields.")

    def initAlgorithm(self, config=None):
        self.addParameter(QgsProcessingParameterVectorLayer(
            self.INPUT, "Input point layer"))
        self.addParameter(QgsProcessingParameterField(
            self.X_FIELD, "Gauss X field (northing)",
            parentLayerParameterName=self.INPUT, optional=True))
        self.addParameter(QgsProcessingParameterField(
            self.Y_FIELD, "Gauss Y field (easting)",
            parentLayerParameterName=self.INPUT, optional=True))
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
            self.PREFIX, "Y contains zone prefix", defaultValue=False))
        self.addParameter(QgsProcessingParameterFeatureSink(self.OUTPUT, "Output layer"))

    def processAlgorithm(self, parameters, context, feedback):
        source = self.parameterAsVectorLayer(parameters, self.INPUT, context)
        if source is None:
            raise QgsProcessingException("Invalid input layer")
        if source.geometryType() != enum_value(QgsWkbTypes, "GeometryType", "PointGeometry"):
            raise QgsProcessingException("Input layer must be a point layer")

        x_name = self.parameterAsString(parameters, self.X_FIELD, context)
        y_name = self.parameterAsString(parameters, self.Y_FIELD, context)
        in_fields = source.fields()
        x_index = in_fields.indexFromName(x_name) if x_name else -1
        y_index = in_fields.indexFromName(y_name) if y_name else -1
        if x_index < 0 or y_index < 0:
            raise QgsProcessingException("Gauss X and Y fields must be selected")

        kwargs = zone_settings(
            self.parameterAsEnum(parameters, self.ZONE_MODE, context),
            self.parameterAsEnum(parameters, self.ZONE_FAMILY, context),
            self.parameterAsInt(parameters, self.ZONE, context),
            self.parameterAsDouble(parameters, self.CENTRAL_MERIDIAN, context))
        prefix = self.parameterAsBoolean(parameters, self.PREFIX, context)

        out_fields = QgsFields()
        for field in in_fields:
            out_fields.append(field)
        out_fields.append(QgsField("gauss_B", enum_value(QVariant, "Type", "Double")))
        out_fields.append(QgsField("gauss_L", enum_value(QVariant, "Type", "Double")))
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
            attrs = list(feature.attributes())
            x = float(attrs[x_index])
            y = float(attrs[y_index])
            result = gauss_core.inverse(x, y, has_zone_prefix=prefix, **kwargs)
            attrs.extend([result["B"], result["L"], float(result["zone"] or 0)])
            out_feature = QgsFeature(out_fields)
            out_feature.setGeometry(feature.geometry())
            out_feature.setAttributes(attrs)
            sink.addFeature(out_feature)
            if total and index % 100 == 0:
                feedback.setProgress(int(100.0 * index / total))
        feedback.setProgress(100)
        return {self.OUTPUT: dest_id}
