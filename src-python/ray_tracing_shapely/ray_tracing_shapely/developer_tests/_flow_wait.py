"""
Python-specific module: waiting for a flow's run to end, for tests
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
wait_ended -- wait through a run's flags until it stops following a job
===============================================================================
``ObservableFlow.wait`` returns early when a job goes over its budget or falls
behind it, and the job goes on. On a slow or shared machine a job of a few
seconds' budget is flagged behind before it reports its first progress, so a
test that waits once and then asserts the run ended fails while the run is
still going. A test that means "wait for the run to end" calls this instead.
===============================================================================
"""

from __future__ import annotations

import time
from typing import Any, Dict


def wait_ended(flow: Any, timeout_s: float, poll_s: float = 0.5) -> Dict[str, Any]:
    """Wait on ``flow`` until it is no longer following a job, or ``timeout_s`` passes.

    Each flag (``over_budget``, ``behind``) stops a wait once; the next wait goes
    on. Returns the last wait's answer, with ``attention`` holding every flag seen.
    """
    deadline = time.time() + timeout_s
    seen: list = []
    while True:
        out = flow.wait(max(0.0, deadline - time.time()), poll_s=poll_s)
        seen += [a for a in out["attention"] if a not in seen]
        if not out["waiting"] or time.time() >= deadline:
            return {**out, "attention": seen}
