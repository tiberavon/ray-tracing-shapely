"""
Python-specific package: freeform
Copyright 2026 ray-tracing-shapely authors and contributors

Licensed under the Apache License, Version 2.0 (the "License");
you may not use this file except in compliance with the License.
You may obtain a copy of the License at

    http://www.apache.org/licenses/LICENSE-2.0

Unless required by applicable law or agreed to in writing, software
distributed under the License is distributed on an "AS IS" BASIS,
WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
See the License for the specific language governing permissions and
limitations under the License.

Free-form surfaces for 3D designs: surfaces with no symmetry, described in
the library and handed to a 3D engine as plain data.

Modules:
- bspline: `BSplineSurface`, a height field z = S(x, y) as a tensor-product
  B-spline over a rectangle (C-FREEFORM-01); `basis`, the B-spline basis and
  its derivatives.
- separable: `fit_section` (a 2D design's section as a B-spline graph),
  `separable_surface` (z = f_x(x) + f_y(y), exactly), `SeparableKohlerArray`
  (a Köhler plate with both faces separable, from a periodic 2D lens:
  C-K3D-01).
- kohler_pair: `SeparableKohlerPair`, the periodic pair of lenslet plates in 3D,
  one shifted or turned, traced in NumPy (C-K3D-06).
- shell3d: `ShellDome`, the shell mixer in 3D: a dome of Köhler cells, its NumPy
  trace (C-KOH-08).
- fit: `fit_height_field`, a B-spline height field fitted to points and
  normals together (uniform knots, or `creased_knots` with a fold).
- export: `nurbs_net`, a face as a NURBS control net, exactly (Greville
  abscissae, the knots on [0, 1]); `creases`, its folds and jumps
  (C-FREEFORM-02).
- solid: `measure_plate`, a plate's volume and cooling wall measured in 3D
  (for the estimate of a free-form part, `generators.Free`).
- xr_kohler: `design_xr_kohler`, the XR Köhler concentrator of Chaves §12.3
  (four offset-paraboloid mirror sectors, four Cartesian-oval refractive
  sectors), its reference trace and `spot_report` (C-K3D-02).
"""

from .bspline import BSplineSurface, basis, creased_knots
from .export import NurbsNet, creases, greville, nurbs_net
from .fit import HeightFieldFit, fit_height_field
from .kohler_pair import PairTrace, SeparableKohlerPair
from .separable import SectionFit, SeparableKohlerArray, fit_section, separable_surface
from .shell3d import DomeTrace, ShellDome
from .solid import PlateMeasure, measure_plate
from .xr_kohler import XRKohler, XRTrace, design_xr_kohler, spot_report

__all__ = ["BSplineSurface", "DomeTrace", "HeightFieldFit", "NurbsNet", "PairTrace", "PlateMeasure", "SectionFit", "SeparableKohlerArray",
           "SeparableKohlerPair", "ShellDome", "XRKohler", "XRTrace", "basis", "creased_knots", "creases", "design_xr_kohler", "fit_height_field",
           "fit_section", "greville", "measure_plate", "nurbs_net", "separable_surface", "spot_report"]
