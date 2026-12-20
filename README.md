# CGCS2000 Gauss Converter

A QGIS plugin for CGCS2000 Gauss-Kruger coordinate conversion, designed for Chinese
surveying students and RTK field crews. It provides automatic 3-degree / 6-degree
zone detection, forward and inverse computation, batch CSV point conversion,
in-place vector point layer conversion, round-trip residual statistics and two
Processing Toolbox algorithms.

## Ellipsoid and conventions

- Ellipsoid: CGCS2000, `a = 6378137.0`, `f = 1 / 298.257222101`
- `e² = f(2-f)`, `e'² = e²/(1-e²)`
- Forward: geodetic `(B, L)` in decimal degrees to plane `(X, Y)` in metres
- Inverse: plane `(X, Y)` in metres to geodetic `(B, L)` in decimal degrees
- `Y` always includes the 500000 m false easting. Zone-prefix output is optional
  (off by default); when enabled `Y = zone * 1000000 + 500000 + y`.
- 3-degree zone: `zone = round(L / 3)`, `L0 = zone * 3`
- 6-degree zone: `zone = round(L / 6)`, `L0 = zone * 6 - 3`
- Manual zone number or central meridian overrides automatic detection.
- Meridian arc uses the full 8th-order series; forward/inverse use 6th-order
  terms in the longitude/latitude offset, implemented with pure Python `math`.
  NumPy is not required.

## Features

- Forward and inverse Gauss-Kruger conversion with auto or manual zone setting
- Batch CSV / TXT import with Chinese encoding detection (UTF-8, GBK, GB18030)
  and automatic comma / tab / semicolon / whitespace delimiter detection
- Field mapping for `point_name, B, L, H` input or `point_name, X, Y, H` input
- Result CSV with original coordinates, converted coordinates and per-point
  forward-inverse-forward residuals
- Residual CSV report with maximum, mean and RMS of `delta_B`, `delta_L`,
  `delta_X` and `delta_Y`
- Vector point layer batch conversion: adds `gauss_x`, `gauss_y`, `gauss_zone`
  attributes in place (shapefile / GeoPackage)
- Docked panel with progress bar, log output and error capture
- Processing algorithms: `CGCS2000 Forward (B,L to X,Y)` and
  `CGCS2000 Inverse (X,Y to B,L)`

## Installation

1. Copy the whole `cgcs2000_gauss_converter` folder into your QGIS Python
   plugin directory, e.g.
   - Windows: `%APPDATA%\QGIS\QGIS3\profiles\default\python\plugins\`
   - Linux: `~/.local/share/QGIS/QGIS3/profiles/default/python/plugins/`
   - macOS: `~/Library/Application Support/QGIS/QGIS3/profiles/default/python/plugins/`
2. In QGIS open **Plugins → Manage and Install Plugins → Installed**, enable
   **CGCS2000 Gauss Converter**.
3. The dock panel opens automatically; the two algorithms also appear in the
   Processing Toolbox under the `CGCS2000` group.

No third-party Python packages are needed. QGIS 3.28–3.99 is supported.

## Usage

### Dock panel

1. Choose **3-degree** or **6-degree** zone mode, or tick **Manual** to enter a
   zone number / central meridian.
2. Select an input CSV/TXT (UTF-8 or GBK). Column names may be Chinese or
   English; headerless files are accepted.
3. Select the output CSV and residual report CSV.
4. Click **Convert**. The log shows detected encoding, delimiter, field mapping,
   skipped rows and the residual summary.

Input example (`points_blh.csv`):

```text
point_name,B,L,H
P01,39.904200,116.407400,44.0
P02,31.230400,121.473700,4.5
P03,43.825600,87.616800,836.0
P04,45.750000,126.630000,128.0
P05,29.652000,91.172000,3650.0
```

Output columns: `point_name, input_mode, B_deg, L_deg, H, zone_type,
central_meridian, X_out, Y_out, zone, delta_B_arcsec, delta_L_arcsec,
delta_X_mm, delta_Y_mm`.

Residual report columns: `point_name, delta_B_arcsec, delta_L_arcsec,
delta_X_mm, delta_Y_mm, zone_type, central_meridian` followed by `MAX`, `MEAN`
and `RMS` rows.

### Vector layer conversion

Select a point layer in the layer combo and click **Convert vector layer**.
The fields `gauss_x`, `gauss_y` and `gauss_zone` are added and populated in
place. Start an editing session first if required by your data source.

### Processing algorithms

- **CGCS2000 Forward (B,L to X,Y)**: input point layer, B and L field names,
  zone mode, optional manual zone / central meridian, zone-prefix flag;
  produces a new point layer with `gauss_x`, `gauss_y`, `gauss_zone`.
- **CGCS2000 Inverse (X,Y to B,L)**: input point layer, X and Y field names,
  zone settings; produces a new point layer with `gauss_B`, `gauss_L`,
  `gauss_zone`.

## Accuracy / thesis testing

Recommended validation: for each test point run forward → inverse → forward and
compare. Expected thresholds for CGCS2000 with the series implemented here:

- Plane residual `delta_X`, `delta_Y` < 0.001 m (1 mm)
- Angular residual `delta_B`, `delta_L` < 0.0001 arcsecond

Test points should cover at least two points per zone family (3-degree and
6-degree), low/mid/high latitude, and both east/west offsets from the central
meridian. Report max, mean and RMS separately for B, L, X and Y.

## License

MIT. See the `LICENSE` file.
