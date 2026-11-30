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
of exact conic mirrors. A pair through flow lines integrated in any field
is `analysis.flowline_pair.FlowLinePair`.
"""
from .base import FlowLineMirrors
from .cec import CEC
from .cpc import CPC
from .trumpet import Trumpet

__all__ = ["CEC", "CPC", "FlowLineMirrors", "Trumpet"]
