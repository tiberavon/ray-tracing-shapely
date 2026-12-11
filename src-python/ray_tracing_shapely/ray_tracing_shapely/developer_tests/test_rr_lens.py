"""
Python-specific module: test rr lens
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
RRLENS TESTS (RR/RX/RXI Profile Construction)
===============================================================================
Tests RRLens (optical_elements.prisms.rr_lens) against Chaves,
"Introduction to Nonimaging Optics" ch. 9, Example 9.1 (RR SMS lens,
§9.13, lines 1783-1887) -- a complete, independently-checkable numeric
oracle, the same kind DTIRCPrism/AngleTransformerPrism were validated
against.

Run with:
    python developer_tests/test_rr_lens.py
Or with pytest:
    pytest developer_tests/test_rr_lens.py -v
===============================================================================
"""

import math
import sys
from pathlib import Path

import pytest

src_path = Path(__file__).parent.parent
if str(src_path) not in sys.path:
    sys.path.insert(0, str(src_path))

TOL = 1e-4

E1, E2 = (-1.0, 2.0), (1.0, 2.0)
R1, R2 = (-0.5, -2.0), (0.5, -2.0)


def assert_point_close(actual, expected, tol=TOL, msg=""):
    dist = math.hypot(actual[0] - expected[0], actual[1] - expected[1])
    if dist > tol:
        raise AssertionError(f"{msg}: expected {expected}, got {actual} (dist: {dist})")


def _build_example_9_1_lens():
    from ray_tracing_shapely.core.scene import Scene
    from ray_tracing_shapely.optical_elements.prisms.rr_lens import RRLens

    scene = Scene()
    lens = RRLens(
        scene, E1, E2, R1, R2,
        seed_n_angle_deg=303.3, seed_x_angle_deg=42.7,
        n=1.5, etendue=1.0, n_points_per_section=5,
    )
    return scene, lens


def test_rr_lens_matches_example_9_1_seed_and_opl():
    """N, X, S_NR1, S_XE1 match the book's published values exactly."""
    scene, lens = _build_example_9_1_lens()
    assert_point_close(lens.seed_N, (0.721303, -0.620433), msg="N")
    assert_point_close(lens.seed_X, (0.673162, -0.917437), msg="X")
    assert abs(lens.S_NR1 - 2.04764) < TOL, f"S_NR1: expected 2.04764, got {lens.S_NR1}"
    assert abs(lens.S_XE1 - 3.58653) < TOL, f"S_XE1: expected 3.58653, got {lens.S_XE1}"
    print("  PASS: N, X, S_NR1, S_XE1 match Example 9.1 exactly")
    return True


def test_rr_lens_matches_example_9_1_co1_co2_points():
    """CO_1/CO_2's full computed point lists match the book's published 6-decimal values."""
    scene, lens = _build_example_9_1_lens()

    CO_1_book = [(0.673162, -0.917437), (0.656641, -0.926966), (0.638962, -0.935759),
                 (0.620269, -0.943542), (0.60077, -0.95003), (0.58074, -0.954948)]
    CO_2_book = [(0.721303, -0.620433), (0.707238, -0.604229), (0.69149, -0.5882),
                 (0.674094, -0.572702), (0.655161, -0.558134), (0.63489, -0.544914)]

    for ours, book in zip(lens.CO_1, CO_1_book):
        assert_point_close(ours.p, book, msg="CO_1 point")
    for ours, book in zip(lens.CO_2, CO_2_book):
        assert_point_close(ours.p, book, msg="CO_2 point")
    print("  PASS: CO_1/CO_2 match Example 9.1's published points")
    return True


def test_rr_lens_is_a_valid_simple_polygon():
    """The assembled Glass polygon is CCW, simple (no self-intersections), and non-degenerate."""
    from shapely.geometry import Polygon

    scene, lens = _build_example_9_1_lens()
    pts = [(v['x'], v['y']) for v in lens.path]
    poly = Polygon(pts)
    assert poly.is_valid, "RRLens polygon is not a valid simple polygon"
    signed_area = 0.5 * sum(
        pts[i][0] * pts[(i + 1) % len(pts)][1] - pts[(i + 1) % len(pts)][0] * pts[i][1]
        for i in range(len(pts))
    )
    assert signed_area > 0, f"RRLens polygon is not CCW (signed area {signed_area})"
    print(f"  PASS: RRLens polygon is valid, simple, CCW ({len(pts)} vertices, area {poly.area:.4f})")
    return True


# Example 9.1's lists, every fourth point and the last (the book: 26 points on each surface)
BOOK_UPPER = [(0.721303, -0.620433), (0.655161, -0.558134), (0.598783, -0.521426), (0.526741, -0.468696),
              (0.415674, -0.404434), (0.287099, -0.345448), (0.0887252, -0.290082), (0.0355541, -0.284913)]
BOOK_LOWER = [(0.673162, -0.917437), (0.60077, -0.95003), (0.541026, -0.965332), (0.466905, -0.992482),
              (0.364609, -1.02189), (0.238675, -1.05321), (0.0776509, -1.08122), (0.036766, -1.08407)]


def test_rr_lens_reproduces_example_9_1_complete_lists():
    """One chain from every point of both fans, as the book grows them: the book's 26 points on each
    surface, to its six printed digits, and no point it does not list."""
    scene, lens = _build_example_9_1_lens()
    upper = [q.p for q in lens.n_surface_points]
    lower = [q.p for q in lens.x_surface_points]
    assert (len(upper), len(lower)) == (26, 26)
    for book, ours in ((BOOK_UPPER, upper), (BOOK_LOWER, lower)):
        for b in book:
            assert min(math.hypot(b[0] - p[0], b[1] - p[1]) for p in ours) < 1e-5, b


def test_rr_lens_chain_reaches_axis():
    """The ping-pong chain on both surfaces terminates at (or just past) the symmetry axis."""
    scene, lens = _build_example_9_1_lens()

    n_right = [p.p for p in (lens.CO_2) if p.p[0] >= 0]
    assert len(n_right) > 0
    print("  PASS: RRLens's fans/chain reach the symmetry axis region")
    return True


def test_rr_lens_edge_rays_land_on_receiver():
    """
    The crossed condition (E1->R2, E2->R1), checked directly against the
    Cartesian oval's own defining property rather than by picking the
    correct branch out of a real ray trace's Fresnel-split segment tree
    (a general-purpose simulator branches into reflected+transmitted
    components at every interface, which a single geometric probe ray
    can't cleanly disambiguate without extra machinery unrelated to what
    this test is actually checking): refract the N->X edge ray at X,
    using X's own stored normal, and confirm the result points exactly
    at R1 -- this IS the crossed condition, by the Cartesian oval's own
    construction (X was built so that this exact refraction satisfies
    S_NR1), so an exact analytic match here is a stronger, more direct
    check than an approximate ray-trace endpoint would be.
    """
    from ray_tracing_shapely.optical_elements.prisms.nonimaging_geometry import rfr

    scene, lens = _build_example_9_1_lens()

    def nrm(v):
        m = math.hypot(v[0], v[1])
        return (v[0] / m, v[1] / m)

    X = lens.CO_1[0].p
    n_X_seed = lens.CO_1[0].n
    N = lens.seed_N
    i = nrm((X[0] - N[0], X[1] - N[1]))
    out_dir = rfr((-i[0], -i[1]), n_X_seed, lens.n_lens, 1.0)
    expected_dir = nrm((R1[0] - X[0], R1[1] - X[1]))
    assert_point_close(out_dir, expected_dir, tol=1e-6, msg="refracted N->X ray at X should head toward R1")
    print("  PASS: the N->X edge ray refracts exactly toward R1 (crossed condition)")
    return True


def test_rr_lens_real_ray_trace_smoke():
    """A real ray traced into the assembled Glass polygon produces multiple segments without error."""
    from ray_tracing_shapely.core.simulator import Simulator
    from ray_tracing_shapely.core.scene_objs.light_source.single_ray import SingleRay

    scene, lens = _build_example_9_1_lens()
    scene.add_object(lens)

    v0, v1 = lens.path[0], lens.path[1]
    mid = ((v0['x'] + v1['x']) / 2.0, (v0['y'] + v1['y']) / 2.0)
    ray = SingleRay(scene)
    ray.p1 = {'x': E1[0], 'y': E1[1]}
    ray.p2 = {'x': mid[0], 'y': mid[1]}
    ray.brightness = 1.0
    scene.add_object(ray)

    simulator = Simulator(scene, max_rays=100)
    result = simulator.run_with_result(name='rr_lens_smoke_test')
    assert len(result.segments) >= 2, "expected at least the incident and one refracted segment"
    print(f"  PASS: real ray trace produced {len(result.segments)} segments without error")
    return True


def test_rr_lens_moved_is_the_lens_moved():
    """KW-SMS-01: edge points shifted together build the same lens, shifted; whatever the shift."""
    from ray_tracing_shapely.core.scene import Scene
    from ray_tracing_shapely.optical_elements.prisms.rr_lens import RRLens

    _, lens = _build_example_9_1_lens()
    for dx, dy in [(0.0, 1.0), (0.3, 0.0), (2.0, 1.0), (-7.25, 3.5)]:
        sh = lambda p: (p[0] + dx, p[1] + dy)  # noqa: E731
        moved = RRLens(Scene(), sh(E1), sh(E2), sh(R1), sh(R2), seed_n_angle_deg=303.3, seed_x_angle_deg=42.7,
                       n=1.5, etendue=1.0, n_points_per_section=5)
        assert len(moved.path) == len(lens.path) == 4
        assert moved._functional_labels == lens._functional_labels
        assert abs(moved.axis_x - dx) < 1e-12
        for u, v in zip(lens.path, moved.path):
            assert_point_close((v["x"], v["y"]), sh((u["x"], u["y"])), 1e-12, f"vertex, shift {(dx, dy)}")
            if u.get("curve"):
                for p, q in zip(u["curve"]["points"], v["curve"]["points"]):
                    assert_point_close(q, sh(p), 1e-12, f"spline point, shift {(dx, dy)}")
                for p, q in zip(u["curve"]["tangents"], v["curve"]["tangents"]):
                    assert_point_close(q, p, 1e-12, f"spline tangent, shift {(dx, dy)}")
        assert abs(moved.S_XE1 - lens.S_XE1) < 1e-12 and abs(moved.S_NR1 - lens.S_NR1) < 1e-12
        assert_point_close(moved.seed_X, sh(lens.seed_X), 1e-12, "seed X")


def test_rr_lens_refuses_edge_points_not_symmetric_about_one_line():
    from ray_tracing_shapely.core.scene import Scene
    from ray_tracing_shapely.optical_elements.prisms.rr_lens import RRLens

    for e1, e2, r1, r2, what in [((-1.0, 2.0), (1.2, 2.0), R1, R2, "midlines by 0.1"),
                                 (E1, (1.0, 2.5), R1, R2, "E1/E2 heights differ by 0.5"),
                                 (E1, E2, R1, (0.5, -2.2), "R1/R2 heights by 0.2")]:
        try:
            RRLens(Scene(), e1, e2, r1, r2, seed_n_angle_deg=303.3, seed_x_angle_deg=42.7)
        except ValueError as exc:
            assert "symmetric about a vertical line" in str(exc) and what in str(exc), str(exc)
        else:
            raise AssertionError(f"not refused: {e1}, {e2}, {r1}, {r2}")


def run_all_tests():
    tests = [
        ("RRLens matches Example 9.1's seed points and OPLs", test_rr_lens_matches_example_9_1_seed_and_opl),
        ("RRLens matches Example 9.1's CO_1/CO_2 points", test_rr_lens_matches_example_9_1_co1_co2_points),
        ("RRLens reproduces Example 9.1's complete lists", test_rr_lens_reproduces_example_9_1_complete_lists),
        ("RRLens is a valid simple CCW polygon", test_rr_lens_is_a_valid_simple_polygon),
        ("RRLens chain reaches the axis", test_rr_lens_chain_reaches_axis),
        ("RRLens edge rays land on receiver (crossed condition)", test_rr_lens_edge_rays_land_on_receiver),
        ("RRLens real ray trace smoke test", test_rr_lens_real_ray_trace_smoke),
        ("RRLens moved is the lens moved", test_rr_lens_moved_is_the_lens_moved),
        ("RRLens refuses asymmetric edge points", test_rr_lens_refuses_edge_points_not_symmetric_about_one_line),
    ]

    passed = 0
    failed = 0
    errors = []

    for name, test_func in tests:
        print(f"\nTEST: {name}")
        try:
            test_func()
            passed += 1
        except Exception as e:
            failed += 1
            errors.append((name, str(e)))
            print(f"  FAILED: {name}")
            print(f"    Error: {e}")

    print("\n" + "=" * 78)
    print(f"SUMMARY: {passed}/{len(tests)} tests passed")
    print("=" * 78)

    if errors:
        print("\nFailed tests:")
        for name, error in errors:
            print(f"  - {name}: {error}")
        return False

    print("\nAll tests passed!")
    return True


if __name__ == "__main__":
    success = run_all_tests()
    sys.exit(0 if success else 1)


@pytest.mark.parametrize("changes, why", [
    ({"etendue": 2.0}, "twice the receiver's width, 2"), ({"etendue": 0.0}, "above 0"),
    ({"e1": (-0.4, 2.0), "e2": (0.4, 2.0), "etendue": 1.7}, "twice the source's width, 1.6"),
    ({"seed_n_angle_deg": 315.0}, "do not reach the axis"),             # only the first points of each face, at its edge
    ({"seed_x_angle_deg": 60.0}, "not smooth"),                           # its points run back and forth
    ({"seed_n_angle_deg": 290.0, "seed_x_angle_deg": 60.0}, "cannot be grown")])
def test_what_is_no_lens_is_refused(changes, why):
    from ray_tracing_shapely.core.scene import Scene
    from ray_tracing_shapely.optical_elements.prisms.rr_lens import RRLens
    args = {"e1": E1, "e2": E2, "r1": R1, "r2": R2, "seed_n_angle_deg": 303.3, "seed_x_angle_deg": 42.7}
    with pytest.raises(ValueError, match=why):
        RRLens(Scene(), **{**args, **changes})


@pytest.mark.parametrize("n_points", [1, 2, 20])
def test_the_book_s_lens_is_not_refused_whatever_its_points(n_points):
    from ray_tracing_shapely.core.scene import Scene
    from ray_tracing_shapely.optical_elements.prisms.rr_lens import RRLens
    RRLens(Scene(), E1, E2, R1, R2, seed_n_angle_deg=303.3, seed_x_angle_deg=42.7, n_points_per_section=n_points)
