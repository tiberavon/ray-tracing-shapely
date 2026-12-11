"""
Python-specific module: sensors package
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

Python translation Copyright 2026 ray-tracing-shapely authors and contributors

Licensed under the Apache License, Version 2.0 (the "License");
you may not use this file except in compliance with the License.
You may obtain a copy of the License at

    http://www.apache.org/licenses/LICENSE-2.0

===============================================================================
SENSORS SUB-MODULE
===============================================================================
Physical linear detector models built on top of the core Detector and Blocker
scene objects.
===============================================================================
"""

from .linear_sensor import LinearSensor
from .photodetector import Photodetector
from .round_detector import RoundDetector

__all__ = ['LinearSensor', 'Photodetector', 'RoundDetector']
