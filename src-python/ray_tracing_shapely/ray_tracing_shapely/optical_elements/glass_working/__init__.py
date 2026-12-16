"""
Python-specific package: glass_working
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

===============================================================================
The steps that work a glass into a part (stream 43)
===============================================================================
A designed glass is drawn as the optics want it; a real part is sawn, ground,
polished, chamfered and milled. Each step here takes a glass and gives the
glass the step leaves, its new faces labelled and finished, kept as a recipe
(the glass it was made from and the steps), so a scene file and a block hold
it and rebuild it.

- `milling`: a groove milled into a flat face (`MilledGlass`, `groove_profile`).
===============================================================================
"""
from .milling import GrooveError, MilledGlass, groove_profile

__all__ = ["GrooveError", "MilledGlass", "groove_profile"]
