"""
Python-specific package: flow-line designs -- mirrors placed along the flow lines of a Lambertian source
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

The Winston-Welford designs in closed form (Chaves, Introduction to
Nonimaging Optics, Ch. 2-5): the CPC, the trumpet and the CEC, each a pair
of exact conic mirrors; the CMEC and the CMPC onto a tubular receiver (an
involute and a macrofocal conic each side); the angle rotator; the two-stage
concentrators of Ch. 6 (a parabolic primary with a CEC, a trumpet or a TERC); the stepped flow-line
concentrator of Ch. 7 (small CPCs over one tilted parabola); the edge-ray
luminaires of Ch. 8 (a flat source, far or near edge, and a tubular one). A pair
through flow lines integrated in any field is
`analysis.flowline_pair.FlowLinePair`.
"""
from .angle_rotator import AngleRotator
from .base import FlowLineMirrors
from .cec import CEC
from .cpc import CPC
from .macrofocal import CMEC, CMPC
from .trumpet import Trumpet
from .luminaire import EdgeRayLuminaire, TubularLuminaire
from .stepped import SteppedFlowLine
from .two_stage import TERC, CECSecondary, TrumpetSecondary

__all__ = ["AngleRotator", "CEC", "CECSecondary", "CMEC", "CMPC", "CPC", "EdgeRayLuminaire", "FlowLineMirrors",
           "SteppedFlowLine", "TERC", "Trumpet", "TrumpetSecondary", "TubularLuminaire"]
