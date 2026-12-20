"""Dock panel built entirely in code (no .ui / generated files)."""

import datetime
import os
import traceback

from qgis.PyQt.QtCore import Qt, QVariant
from qgis.PyQt.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QDockWidget, QDoubleSpinBox,
    QFileDialog, QFormLayout, QGroupBox, QHBoxLayout, QLabel, QLineEdit,
    QMessageBox, QProgressBar, QPushButton, QSpinBox, QTextEdit, QVBoxLayout,
    QWidget,
)
from qgis.core import QgsField, QgsProject, QgsWkbTypes

from . import csv_handler, gauss_core


def enum_value(cls, nested, name):
    """Prefer Qt6/QGIS scoped enums, fall back to QGIS 3.28 flat enum names."""
    try:
        return getattr(getattr(cls, nested), name)
    except AttributeError:
        return getattr(cls, name)


class GaussDockWidget(QDockWidget):
    """CGCS2000 Gauss Converter dockable panel."""

    def __init__(self, iface, parent=None):
        super().__init__("CGCS2000 Gauss Converter", parent)
        self.iface = iface
        self.setObjectName("CGCS2000GaussConverterDock")
        self.setAllowedAreas(Qt.DockWidgetArea.RightDockWidgetArea
                             | Qt.DockWidgetArea.LeftDockWidgetArea)
        self.setWidget(self._build_ui())
        self._refresh_layers()
        self._on_zone_mode_changed()

    # ------------------------------------------------------------------ UI
    def _build_ui(self):
        root = QWidget(self)
        layout = QVBoxLayout(root)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(6)

        settings = QGroupBox("Zone settings", root)
        form = QFormLayout(settings)
        self.zone_mode = QComboBox(settings)
        self.zone_mode.addItems(["3-degree auto", "6-degree auto", "Manual"])
        self.zone_mode.currentIndexChanged.connect(self._on_zone_mode_changed)
        form.addRow(QLabel("Mode"), self.zone_mode)
        self.manual_family = QComboBox(settings)
        self.manual_family.addItems(["3-degree family", "6-degree family"])
        form.addRow(QLabel("Manual family"), self.manual_family)
        self.zone_spin = QSpinBox(settings)
        self.zone_spin.setRange(1, 60)
        self.zone_spin.setValue(39)
        form.addRow(QLabel("Zone No."), self.zone_spin)
        self.cm_spin = QDoubleSpinBox(settings)
        self.cm_spin.setRange(-180.0, 180.0)
        self.cm_spin.setDecimals(6)
        self.cm_spin.setValue(117.0)
        form.addRow(QLabel("Central meridian"), self.cm_spin)
        self.prefix_check = QCheckBox("Add zone prefix to Y", settings)
        form.addRow(self.prefix_check)
        layout.addWidget(settings)

        files = QGroupBox("Batch CSV conversion", root)
        fform = QFormLayout(files)
        self.input_edit = QLineEdit(files)
        self.output_edit = QLineEdit(files)
        self.report_edit = QLineEdit(files)
        self.input_mode = QComboBox(files)
        self.input_mode.addItems(["Auto detect", "BLH input", "XYH input"])
        browse_row = QHBoxLayout()
        self.browse_input = QPushButton("Input CSV...", files)
        self.browse_output = QPushButton("Result CSV...", files)
        self.browse_report = QPushButton("Report CSV...", files)
        self.browse_input.clicked.connect(lambda: self._browse("input"))
        self.browse_output.clicked.connect(lambda: self._browse("output"))
        self.browse_report.clicked.connect(lambda: self._browse("report"))
        browse_row.addWidget(self.browse_input)
        browse_row.addWidget(self.browse_output)
        browse_row.addWidget(self.browse_report)
        fform.addRow(QLabel("Input"), self.input_edit)
        fform.addRow(QLabel("Output"), self.output_edit)
        fform.addRow(QLabel("Report"), self.report_edit)
        fform.addRow(QLabel("Columns"), self.input_mode)
        fform.addRow(browse_row)
        self.convert_button = QPushButton("Convert CSV", files)
        self.convert_button.clicked.connect(self.convert_csv)
        fform.addRow(self.convert_button)
        layout.addWidget(files)

        vector = QGroupBox("Vector point layer", root)
        vform = QFormLayout(vector)
        self.layer_combo = QComboBox(vector)
        vform.addRow(QLabel("Point layer"), self.layer_combo)
        self.refresh_button = QPushButton("Refresh layers", vector)
        self.refresh_button.clicked.connect(self._refresh_layers)
        vform.addRow(self.refresh_button)
        self.vector_button = QPushButton("Add gauss_x / gauss_y / gauss_zone", vector)
        self.vector_button.clicked.connect(self.convert_vector)
        vform.addRow(self.vector_button)
        layout.addWidget(vector)

        self.progress = QProgressBar(root)
        self.progress.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.progress.setValue(0)
        layout.addWidget(self.progress)
        self.log = QTextEdit(root)
        self.log.setReadOnly(True)
        self.log.setMinimumHeight(160)
        layout.addWidget(self.log)
        self.clear_button = QPushButton("Clear log", root)
        self.clear_button.clicked.connect(self.log.clear)
        layout.addWidget(self.clear_button)
        self._log("Ready. QGIS %s" % self._qgis_version())
        return root

    def _qgis_version(self):
        try:
            from qgis.core import Qgis
            return Qgis.QGIS_VERSION
        except Exception:
            return "3.x"

    # --------------------------------------------------------------- helpers
    def _log(self, message):
        stamp = datetime.datetime.now().strftime("%H:%M:%S")
        self.log.append("[%s] %s" % (stamp, message))
        self.log.ensureCursorVisible()
        QApplication.processEvents()

    def _on_zone_mode_changed(self):
        manual = self.zone_mode.currentText() == "Manual"
        self.manual_family.setEnabled(manual)
        self.zone_spin.setEnabled(manual)
        self.cm_spin.setEnabled(manual)

    def _zone_kwargs(self):
        text = self.zone_mode.currentText()
        if text.startswith("3-degree"):
            return {"zone_type": "3"}
        if text.startswith("6-degree"):
            return {"zone_type": "6"}
        family = "3" if self.manual_family.currentIndex() == 0 else "6"
        # Central meridian takes precedence over zone number when edited.
        if self.cm_spin.value() != 117.0:
            return {"zone_type": family,
                    "manual_central_meridian": self.cm_spin.value()}
        return {"zone_type": family, "manual_zone": self.zone_spin.value()}

    def _zone_label(self):
        if self.zone_mode.currentText() == "Manual":
            return "manual-%s" % ("3" if self.manual_family.currentIndex() == 0 else "6")
        return self.zone_mode.currentText()

    def _browse(self, role):
        if role == "input":
            path, _ = QFileDialog.getOpenFileName(
                self, "Select point CSV/TXT", "", "CSV/TXT (*.csv *.txt);;All files (*.*)")
            if path:
                self.input_edit.setText(path)
        else:
            path, _ = QFileDialog.getSaveFileName(
                self, "Save result CSV" if role == "output" else "Save report CSV",
                "", "CSV (*.csv);;All files (*.*)")
            if path:
                (self.output_edit if role == "output" else self.report_edit).setText(path)

    def _refresh_layers(self):
        self.layer_combo.clear()
        point_geometry = enum_value(QgsWkbTypes, "GeometryType", "PointGeometry")
        for layer in QgsProject.instance().mapLayers().values():
            try:
                is_point = layer.geometryType() == point_geometry
            except Exception as exc:
                # Some providers do not expose geometryType(); log and skip
                # that layer explicitly instead of silently continuing.
                self._log("Skipping layer '%s': %s" % (layer.name(), exc))
                is_point = False
            if is_point:
                self.layer_combo.addItem(layer.name(), layer.id())
        if self.layer_combo.count() == 0:
            self.layer_combo.addItem("(no point layer found)", "")

    def _error(self, exc):
        self._log("ERROR: %s" % exc)
        self._log(traceback.format_exc(limit=3))
        QMessageBox.critical(self, "CGCS2000 Gauss Converter",
                             str(exc), QMessageBox.StandardButton.Ok)

    # ---------------------------------------------------------- CSV batch
    def convert_csv(self):
        try:
            input_path = self.input_edit.text().strip()
            output_path = self.output_edit.text().strip()
            report_path = self.report_edit.text().strip()
            if not input_path or not output_path:
                raise ValueError("Input CSV and output CSV paths are required")
            forced = {"Auto detect": None, "BLH input": "BLH",
                      "XYH input": "XYH"}[self.input_mode.currentText()]
            meta, points = csv_handler.parse_points(input_path, forced_mode=forced)
            self._log("Input: %s | encoding=%s delimiter=%s mode=%s" %
                      (os.path.basename(input_path), meta["encoding"],
                       meta["delimiter"], meta["mode"]))
            for warning in meta["warnings"]:
                self._log("Warning: %s" % warning)

            zone_kwargs = self._zone_kwargs()
            prefix = self.prefix_check.isChecked()
            rows, residuals = [], []
            total = len(points)
            self.progress.setRange(0, total)
            for index, point in enumerate(points, 1):
                if meta["mode"] == "BLH":
                    calc = gauss_core.roundtrip_residual(
                        point["b"], point["l"], add_zone_prefix=prefix, **zone_kwargs)
                    rows.append({
                        "point_name": point["name"], "input_mode": "BLH",
                        "B_deg": point["b"], "L_deg": point["l"], "H": point["h"] or "",
                        "zone_type": self._zone_label(),
                        "central_meridian": calc["central_meridian"],
                        "X_out": "%.4f" % calc["X"], "Y_out": "%.4f" % calc["Y"],
                        "zone": calc["zone"],
                        "delta_B_arcsec": calc["delta_B_arcsec"],
                        "delta_L_arcsec": calc["delta_L_arcsec"],
                        "delta_X_mm": calc["delta_X_mm"],
                        "delta_Y_mm": calc["delta_Y_mm"],
                    })
                    residuals.append(rows[-1])
                else:
                    inv = gauss_core.inverse(point["x"], point["y"],
                                             has_zone_prefix=prefix, **zone_kwargs)
                    fwd = gauss_core.forward(inv["B"], inv["L"],
                                             add_zone_prefix=prefix, **zone_kwargs)
                    inv2 = gauss_core.inverse(fwd["X"], fwd["Y"],
                                              has_zone_prefix=prefix, **zone_kwargs)
                    rows.append({
                        "point_name": point["name"], "input_mode": "XYH",
                        "B_deg": "%.9f" % inv["B"], "L_deg": "%.9f" % inv["L"],
                        "H": point["h"] or "", "zone_type": self._zone_label(),
                        "central_meridian": inv["central_meridian"],
                        "X_out": "%.4f" % fwd["X"], "Y_out": "%.4f" % fwd["Y"],
                        "zone": inv["zone"],
                        "delta_B_arcsec": abs(inv["B"] - inv2["B"]) * 3600.0,
                        "delta_L_arcsec": abs(inv["L"] - inv2["L"]) * 3600.0,
                        "delta_X_mm": abs(point["x"] - fwd["X"]) * 1000.0,
                        "delta_Y_mm": abs(point["y"] - fwd["Y"]) * 1000.0,
                    })
                    residuals.append(rows[-1])
                if index % 10 == 0 or index == total:
                    self.progress.setValue(index)
                    QApplication.processEvents()

            csv_handler.write_results(output_path, rows)
            if report_path:
                cm = rows[0]["central_meridian"]
                csv_handler.write_report(report_path, residuals,
                                         gauss_core.residual_summary(residuals),
                                         self._zone_label(), cm)
            summary = gauss_core.residual_summary(residuals)
            self._log("Converted %d points -> %s" % (total, output_path))
            for key, unit in (("delta_B_arcsec", "arcsec"), ("delta_L_arcsec", "arcsec"),
                              ("delta_X_mm", "mm"), ("delta_Y_mm", "mm")):
                stat = summary[key]
                self._log("%s: max=%.9g %s mean=%.9g %s rms=%.9g %s" %
                          (key, stat["max"], unit, stat["mean"], unit, stat["rms"], unit))
            self.progress.setValue(total)
            QMessageBox.information(self, "CGCS2000 Gauss Converter",
                                    "Converted %d points." % total,
                                    QMessageBox.StandardButton.Ok)
        except Exception as exc:
            self._error(exc)

    # ------------------------------------------------------ vector layer
    def convert_vector(self):
        try:
            layer_id = self.layer_combo.currentData()
            if not layer_id:
                raise ValueError("No point layer selected")
            layer = QgsProject.instance().mapLayer(layer_id)
            if layer is None:
                raise ValueError("Selected layer is no longer available")
            if layer.geometryType() != enum_value(QgsWkbTypes, "GeometryType", "PointGeometry"):
                raise ValueError("Selected layer is not a point layer")

            zone_kwargs = self._zone_kwargs()
            prefix = self.prefix_check.isChecked()
            provider = layer.dataProvider()
            names = {field.name(): field for field in layer.fields()}
            to_add = []
            for name, qtype in (("gauss_x", enum_value(QVariant, "Type", "Double")),
                                ("gauss_y", enum_value(QVariant, "Type", "Double")),
                                ("gauss_zone", enum_value(QVariant, "Type", "Double"))):
                if name not in names:
                    to_add.append(QgsField(name, qtype))
            if to_add:
                provider.addAttributes(to_add)
                layer.updateFields()

            x_idx = layer.fields().indexFromName("gauss_x")
            y_idx = layer.fields().indexFromName("gauss_y")
            z_idx = layer.fields().indexFromName("gauss_zone")
            features = list(layer.getFeatures())
            self.progress.setRange(0, len(features))
            count = 0
            for index, feature in enumerate(features, 1):
                point = feature.geometry().asPoint()
                result = gauss_core.forward(point.y(), point.x(),
                                            add_zone_prefix=prefix, **zone_kwargs)
                provider.changeAttributeValues(
                    feature.id(),
                    {x_idx: result["X"], y_idx: result["Y"],
                     z_idx: float(result["zone"])})
                count += 1
                if index % 50 == 0 or index == len(features):
                    self.progress.setValue(index)
                    QApplication.processEvents()
            layer.updateExtents()
            layer.triggerRepaint()
            self._log("Vector layer updated: %d features in '%s'" % (count, layer.name()))
            QMessageBox.information(self, "CGCS2000 Gauss Converter",
                                    "%d features updated." % count,
                                    QMessageBox.StandardButton.Ok)
        except Exception as exc:
            self._error(exc)
