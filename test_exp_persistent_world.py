import re

import numpy as np
from exp_persistent_world import VoxelWorld, BoxElement, ray_box_intersect, B, ORIGIN, DIMS, new_world

def test_box_bounds_boundary_exact():
    w = new_world()
    i0, i1 = w.box_bounds(np.array([2.0, 5.18, 0.0]), np.array([4.0, 5.33, 2.6]))
    counts = i1 - i0
    assert counts.tolist() == [20, 3, 26], counts
    assert int(np.prod(counts)) == 1560

def test_box_bounds_no_bleed_on_grid_boundary():
    w = new_world()
    i0, i1 = w.box_bounds(np.array([0.0, 0.0, 0.0]), np.array([1.0, 1.0, 1.0]))
    assert (i1 - i0).tolist() == [10, 10, 10]
    # 0.3 is the IEEE fragile case
    i0, i1 = w.box_bounds(np.array([0.0, 0.0, 0.0]), np.array([0.3, 0.3, 0.3]))
    assert (i1 - i0).tolist() == [3, 3, 3]

def test_ray_box_parallel_axis_aligned_hit():
    box = B("b", (1.0, 1.0, 0.0), (2.0, 2.0, 2.0), (1,))
    origin = np.array([0.0, 1.5, 1.0])
    dirs = np.array([[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [-1.0, 0.0, 0.0]])
    hits, normals, d, t = ray_box_intersect(origin, dirs, [box], 1)
    # Only +x ray should hit, normal -x, non-zero
    assert len(hits) == 1
    assert np.allclose(hits[0], [1.0, 1.5, 1.0])
    assert np.allclose(normals[0], [-1.0, 0.0, 0.0])
    assert np.linalg.norm(normals[0]) == 1.0

def test_ray_box_parallel_outside_slab_miss():
    box = B("b", (1.0, 1.0, 0.0), (2.0, 2.0, 2.0), (1,))
    origin = np.array([0.0, 5.0, 1.0])  # parallel in x, outside y slab
    dirs = np.array([[1.0, 0.0, 0.0]])
    hits, normals, d, t = ray_box_intersect(origin, dirs, [box], 1)
    assert len(hits) == 0

def test_ray_box_parallel_on_boundary():
    box = B("b", (1.0, 1.0, 0.0), (2.0, 2.0, 2.0), (1,))
    origin = np.array([0.0, 1.0, 1.0])  # exactly on y boundary plane
    dirs = np.array([[1.0, 0.0, 0.0]])
    hits, normals, d, t = ray_box_intersect(origin, dirs, [box], 1)
    assert len(hits) == 1
    assert np.allclose(normals[0], [-1.0, 0.0, 0.0])

def test_add_generated_box_injection_exclusion():
    w = new_world()
    bmin = np.array([2.0, 2.0, 0.0]); bmax = np.array([3.0, 3.0, 1.0])
    i0, i1 = w.box_bounds(bmin, bmax)
    # Plant measured evidence in one voxel inside
    vx, vy, vz = int(i0[0]), int(i0[1]), int(i0[2])
    w.occ_pos[vx, vy, vz] = 1.0
    w.weight[vx+1, vy, vz] = 1.0
    count = w.add_generated_box(bmin, bmax)
    total = int(np.prod(i1 - i0))
    assert count == total - 2
    assert w.gen_initial_voxels == total - 2
    assert w.gen_occ[vx, vy, vz] == 0.0
    assert w.gen_occ[vx+1, vy, vz] == 0.0
    assert w.gen_occ[vx+2, vy, vz] > 0

def test_elem_metrics_surface_shell_scoring():
    from exp_persistent_world import elem_metrics, ELEM
    w = new_world()
    elem = ELEM["column_1"]  # 0.4 x 0.4 x 3.0 -> 4x4x30 voxels, interior 2x2x28
    i0, i1, sl = w.box_slice(elem.bmin, elem.bmax)
    # Fill the whole box with strong negative evidence, then set the
    # six outer faces to positive with no negative: the shell.
    w.occ_neg[sl] = 6.0
    faces = [
        (int(i0[0]), slice(int(i0[1]), int(i1[1])), slice(int(i0[2]), int(i1[2]))),
        (int(i1[0]) - 1, slice(int(i0[1]), int(i1[1])), slice(int(i0[2]), int(i1[2]))),
        (slice(int(i0[0]), int(i1[0])), int(i0[1]), slice(int(i0[2]), int(i1[2]))),
        (slice(int(i0[0]), int(i1[0])), int(i1[1]) - 1, slice(int(i0[2]), int(i1[2]))),
        (slice(int(i0[0]), int(i1[0])), slice(int(i0[1]), int(i1[1])), int(i0[2])),
        (slice(int(i0[0]), int(i1[0])), slice(int(i0[1]), int(i1[1])), int(i1[2]) - 1),
    ]
    for face in faces:
        w.occ_pos[face] = 2.0
        w.occ_neg[face] = 0.0
    pos_r, neg_r, cont_r, obs_f = elem_metrics(w, elem)
    # Interior neg (6.0) must be ignored: neg_r and cont_r should be 0, pos_r 1
    assert pos_r == 1.0, (pos_r, neg_r, cont_r, obs_f)
    assert neg_r == 0.0
    assert cont_r == 0.0

def test_elem_metrics_obs_thresholds():
    from exp_persistent_world import elem_metrics, ELEM
    w = new_world()
    elem = ELEM["column_2"]
    i0, i1 = w.box_bounds(elem.bmin, elem.bmax)
    # A grazing-only voxel: pos 0.25 (<1), neg 0.25 (<2) should NOT count as observed
    w.occ_pos[i0[0], i0[1], i0[2]] = 0.25
    w.occ_neg[i0[0], i0[1], i0[2]] = 0.25
    pos_r, neg_r, cont_r, obs_f = elem_metrics(w, elem)
    assert obs_f == 0.0

# --- Audit fix tests (H1, M1, M4, L1, L3, L4, L5) ---

import pytest
from exp_persistent_world import elem_metrics, classify_element, ELEM

def test_box_bounds_floor_face_on_lower_boundary():
    # The intended M1 rescue: a box whose top face sits exactly on the
    # lower grid boundary (floor_slab, z -0.2..0.0, origin z=0) maps to
    # the single boundary layer 0 on that axis.
    w = new_world()
    i0, i1 = w.box_bounds(np.array([0.0, 0.0, -0.2]), np.array([12.0, 8.0, 0.0]))
    assert (int(i0[2]), int(i1[2])) == (0, 1)
    assert (i1 - i0).tolist() == [120, 80, 1]

def test_box_bounds_below_grid_stays_empty():
    # M1 sibling case: a box entirely below the grid (max face NOT on
    # the boundary) must not invent layer 0.
    w = new_world()
    i0, i1 = w.box_bounds(np.array([2.0, 2.0, -0.5]), np.array([3.0, 3.0, -0.2]))
    assert int(i1[2]) <= int(i0[2])
    elem = B("below", (2.0, 2.0, -0.5), (3.0, 3.0, -0.2), (1,))
    assert elem_metrics(w, elem) == (0.0, 0.0, 0.0, 0.0)
    assert w.add_generated_box(elem.bmin, elem.bmax) == 0
    assert int((w.gen_occ > 0).sum()) == 0

def test_box_bounds_above_grid_stays_empty():
    w = new_world()
    i0, i1 = w.box_bounds(np.array([2.0, 2.0, 3.2]), np.array([3.0, 3.0, 3.6]))
    assert int(i1[2]) <= int(i0[2])

def test_box_bounds_inverted_raises():
    w = new_world()
    with pytest.raises(ValueError):
        w.box_bounds(np.array([3.0, 0.0, 0.0]), np.array([2.0, 1.0, 1.0]))

def test_ray_box_inside_origin_hits_exit_face():
    box = B("b", (1.0, 1.0, 0.0), (2.0, 2.0, 2.0), (1,))
    origin = np.array([1.5, 1.5, 1.0])  # inside the box
    hits, normals, d, t = ray_box_intersect(origin, np.array([[1.0, 0.0, 0.0]]), [box], 1)
    assert len(hits) == 1
    assert np.allclose(hits[0], [2.0, 1.5, 1.0])
    assert np.allclose(normals[0], [1.0, 0.0, 0.0])

def test_ray_box_near_face_under_5cm_hits():
    box = B("b", (1.0, 1.0, 0.0), (2.0, 2.0, 2.0), (1,))
    origin = np.array([0.98, 1.5, 1.0])  # entry face 0.02 m away
    hits, normals, d, t = ray_box_intersect(origin, np.array([[1.0, 0.0, 0.0]]), [box], 1)
    assert len(hits) == 1
    assert np.allclose(hits[0], [1.0, 1.5, 1.0])
    assert np.allclose(normals[0], [-1.0, 0.0, 0.0])

def test_ray_box_nearest_of_two_and_day_filter():
    near = B("near", (1.0, 1.0, 0.0), (2.0, 2.0, 2.0), (2,))
    far = B("far", (3.0, 1.0, 0.0), (4.0, 2.0, 2.0), (1, 2))
    origin = np.array([0.0, 1.5, 1.0])
    dirs = np.array([[1.0, 0.0, 0.0]])
    hits, normals, d, t = ray_box_intersect(origin, dirs, [near, far], 1)
    assert len(hits) == 1 and np.allclose(hits[0], [3.0, 1.5, 1.0])  # near absent day 1
    hits, normals, d, t = ray_box_intersect(origin, dirs, [near, far], 2)
    assert len(hits) == 1 and np.allclose(hits[0], [1.0, 1.5, 1.0])  # near wins day 2

def _one_ray_world(hit_pt, cam=(0.0, 1.5, 1.5)):
    w = new_world()
    cam = np.array(cam)
    hits = np.array([hit_pt], dtype=np.float64)
    normals = np.array([[-1.0, 0.0, 0.0]])
    return w, cam, hits, normals

def test_tsdf_fusion_surface_and_free_space():
    # H1: a hit at x=2.0 must give the surface voxel a near-zero signed
    # distance, a voxel in front of it a positive value in (0, 1), a
    # voxel behind it a negative value, and leave distant voxels at
    # the unobserved 1.0 with zero TSDF weight.
    w, cam, hits, normals = _one_ray_world((2.0, 1.5, 1.5))
    w.integrate_rays(cam, hits, normals, buffered=False)
    surf = tuple(w.world_to_idx(np.array([[2.0, 1.5, 1.5]]))[0])
    front = tuple(w.world_to_idx(np.array([[1.85, 1.5, 1.5]]))[0])
    behind = tuple(w.world_to_idx(np.array([[2.25, 1.5, 1.5]]))[0])
    assert w.tsdf_weight[surf] > 0
    assert -0.75 < float(w.tsdf[surf]) < 0.25
    assert 0.0 < float(w.tsdf[front]) < 1.0
    assert float(w.tsdf[behind]) < 0.0
    assert float(w.tsdf[0, 0, 0]) == 1.0 and float(w.tsdf_weight[0, 0, 0]) == 0.0

def test_endpoint_weight_capped_like_occ_pos():
    # L4: 20 rays landing in one voxel in a single call move both
    # occ_pos and weight by at most 2.0.
    w = new_world()
    cam = np.array([0.0, 1.5, 1.5])
    hits = np.tile(np.array([[2.0, 1.5, 1.5]]), (20, 1))
    normals = np.tile(np.array([[-1.0, 0.0, 0.0]]), (20, 1))
    w.integrate_rays(cam, hits, normals, buffered=False)
    v = tuple(w.world_to_idx(np.array([[2.0, 1.5, 1.5]]))[0])
    assert float(w.occ_pos[v]) == 2.0
    assert float(w.weight[v]) == 2.0

def test_integrate_empty_and_close_hit_are_noops():
    # L5 pinned behaviour: empty input and hits within 0.25 m change
    # nothing (documented prototype limitation).
    w = new_world()
    cam = np.array([0.0, 1.5, 1.5])
    w.integrate_rays(cam, np.zeros((0, 3)), np.zeros((0, 3)))
    w.integrate_rays(cam, np.array([[0.2, 1.5, 1.5]]), np.array([[-1.0, 0.0, 0.0]]), buffered=False)
    assert int((w.occ_pos > 0).sum()) == 0
    assert int((w.occ_neg > 0).sum()) == 0

def test_carving_clears_generated_voxels():
    # One ray carves only the voxels it passes through: the box is
    # 5 x 10 x 10 voxels, the ray crosses 5 of them (x at y=1.5, z=1.5).
    w = new_world()
    n = w.add_generated_box(np.array([1.0, 1.0, 1.0]), np.array([1.5, 2.0, 2.0]))
    assert n == 500
    cam = np.array([0.0, 1.5, 1.5])
    hits = np.array([[3.0, 1.5, 1.5]])
    normals = np.array([[-1.0, 0.0, 0.0]])
    w.integrate_rays(cam, hits, normals, buffered=False)
    assert w.gen_carved_events == 5
    assert int((w.gen_occ > 0).sum()) == n - 5
    on_ray = tuple(w.world_to_idx(np.array([[1.2, 1.5, 1.5]]))[0])
    off_ray = tuple(w.world_to_idx(np.array([[1.2, 1.1, 1.1]]))[0])
    assert float(w.gen_occ[on_ray]) == 0.0
    assert float(w.gen_occ[off_ray]) > 0

def test_add_generated_box_second_call_counts_only_new():
    # L3: re-injecting the same box injects nothing new and the
    # accumulated total does not double-count.
    w = new_world()
    bmin = np.array([2.0, 2.0, 0.0]); bmax = np.array([3.0, 3.0, 1.0])
    first = w.add_generated_box(bmin, bmax)
    second = w.add_generated_box(bmin, bmax)
    assert first > 0 and second == 0
    assert w.gen_initial_voxels == first

def test_cont_r_requires_negative_to_beat_positive():
    # M4: shell voxels with pos 6 / neg 2 are observed and positive,
    # not contradicted; with pos 2 / neg 6 they are contradicted.
    w = new_world()
    elem = ELEM["column_1"]
    i0, i1, sl = w.box_slice(elem.bmin, elem.bmax)
    w.occ_pos[sl] = 6.0; w.occ_neg[sl] = 2.0
    pos_r, neg_r, cont_r, obs_f = elem_metrics(w, elem)
    assert cont_r == 0.0 and neg_r == 0.0 and pos_r == 1.0
    w.occ_pos[sl] = 2.0; w.occ_neg[sl] = 6.0
    pos_r, neg_r, cont_r, obs_f = elem_metrics(w, elem)
    assert cont_r == 1.0 and neg_r == 1.0

def test_classify_element_states():
    elem = ELEM["column_1"]
    w = new_world()
    assert classify_element(w, elem) == "unobserved"
    i0, i1, sl = w.box_slice(elem.bmin, elem.bmax)
    w.occ_pos[sl] = 2.0
    assert classify_element(w, elem) == "present"
    w2 = new_world()
    w2.occ_neg[sl] = 6.0
    assert classify_element(w2, elem) == "absent"
    w3 = new_world()
    w3.occ_pos[sl] = 2.0; w3.occ_neg[sl] = 6.0
    assert classify_element(w3, elem) == "contradicted"

# --- End-to-end results regression (audit M2) ---
# Runs the full experiment exactly as run1.log was produced and pins
# every headline line, so a code change that moves a published number
# fails the suite instead of drifting silently. Takes about 10 s.

def test_q1_to_q4_end_to_end_regression(capsys):
    from exp_persistent_world import q1, q2, q3, q4
    q1(); q2(); q3(); q4()
    out = capsys.readouterr().out
    assert "Q1 raw floorplan-anchored RMSE: 17.2 cm" in out
    assert "Q1 inter-walk repeatability (spread around per-marker mean, Bessel-corrected, 500 trials): 17.2 cm" in out
    assert "Q1 skeleton-aligned RMSE (stated synthetic post-alignment residual model, 5 cm/axis, not a fitted alignment): 7.2 cm  -> LoD floor ~ 14.3 cm" in out
    assert "Q2 naive: real partition falsely contradicted 31.8% of observed voxels | new wall support (pos|obs) 36.9% | removed hoarding carved evidence (neg|obs) 91.9%" in out
    assert "Q2 buffered+grazing-gated: real partition falsely contradicted 0.0% of observed voxels | new wall support (pos|obs) 48.8% | removed hoarding carved evidence (neg|obs) 84.8%" in out
    assert "Q2 rotational (1.5 deg yaw, buffered+grazing-gated): real partition falsely contradicted 0.0% of observed voxels | new wall support (pos|obs) 18.0% | removed hoarding carved evidence (neg|obs) 82.6%" in out
    assert "Q3 generated voxels injected: 1418 | carved/deleted by day-2 real rays: 1170 (82.5%) | still remaining: 248 | generated voxels cleared (correction events): 1170" in out
    assert "excluded at injection: 142 (140 at/above threshold, 2 sub-threshold positive, 0 weight-only)" in out
    assert "Q4 score: 10 / 10 correct" in out
    assert "MISMATCH" not in out


# --- External audit tests: caps, validation, finite filter ---

def test_voxel_world_rejects_oversized_grid():
    with pytest.raises(ValueError):
        VoxelWorld(origin=np.zeros(3), dims=(2000, 2000, 2000))

def test_voxel_world_rejects_zero_voxel_size():
    with pytest.raises(ValueError):
        VoxelWorld(origin=np.zeros(3), dims=(10, 10, 10), voxel_size=0.0)

def test_voxel_world_rejects_nonfinite_origin():
    with pytest.raises(ValueError):
        VoxelWorld(origin=np.array([0.0, np.nan, 0.0]), dims=(10, 10, 10))

def test_integrate_rays_filters_nonfinite_hits():
    w = new_world()
    cam = np.array([0.0, 1.5, 1.5])
    hits = np.array([[2.0, 1.5, 1.5], [np.inf, 1.5, 1.5], [np.nan, 1.5, 1.5]])
    normals = np.tile(np.array([[-1.0, 0.0, 0.0]]), (3, 1))
    w.integrate_rays(cam, hits, normals, buffered=False)
    v = tuple(w.world_to_idx(np.array([[2.0, 1.5, 1.5]]))[0])
    assert float(w.occ_pos[v]) > 0
    assert np.isfinite(w.occ_pos).all() and np.isfinite(w.tsdf).all()

def test_integrate_rays_rejects_too_many_rays():
    from exp_persistent_world import MAX_RAYS_PER_CALL
    w = new_world()
    cam = np.array([0.0, 1.5, 1.5])
    hits = np.tile(np.array([[2.0, 1.5, 1.5]]), (MAX_RAYS_PER_CALL + 1, 1))
    normals = np.tile(np.array([[-1.0, 0.0, 0.0]]), (MAX_RAYS_PER_CALL + 1, 1))
    with pytest.raises(ValueError):
        w.integrate_rays(cam, hits, normals, buffered=False)

def test_integrate_rays_ignores_beyond_max_range():
    from exp_persistent_world import MAX_RAY_RANGE_M
    w = new_world()
    cam = np.array([0.0, 1.5, 1.5])
    hits = np.array([[cam[0] + MAX_RAY_RANGE_M + 10.0, 1.5, 1.5]])
    normals = np.array([[-1.0, 0.0, 0.0]])
    w.integrate_rays(cam, hits, normals, buffered=False)
    assert int((w.occ_pos > 0).sum()) == 0

def test_sample_360_dirs_rejects_oversized_count():
    from exp_persistent_world import sample_360_dirs
    with pytest.raises(ValueError):
        sample_360_dirs(n_az=1000, n_el=1000)

def test_ray_box_intersect_filters_nonfinite_dirs():
    box = B("b", (1.0, 1.0, 0.0), (2.0, 2.0, 2.0), (1,))
    origin = np.array([0.0, 1.5, 1.0])
    dirs = np.array([[1.0, 0.0, 0.0], [np.nan, 0.0, 0.0]])
    hits, normals, d, t = ray_box_intersect(origin, dirs, [box], 1)
    assert len(hits) == 1

def test_box_element_rejects_inverted_and_nonfinite():
    with pytest.raises(ValueError):
        B("bad", (2.0, 0.0, 0.0), (1.0, 1.0, 1.0), (1,))
    with pytest.raises(ValueError):
        B("bad2", (0.0, 0.0, np.inf), (1.0, 1.0, 1.0), (1,))


# --- External audit round 2 tests ---

def test_tsdf_offsets_huge_allocation_regression():
    # Regression for the round 2 residual: voxel_size 1e-9 with the
    # default truncation distance would, before this fix, allocate an
    # offsets array of about 750 million entries in the TSDF path and
    # a carve array of tens of billions of steps (the auditor's
    # example totals about 500 GB). Now the offset count is computed
    # arithmetically and capped before any allocation, so the call
    # raises immediately.
    from exp_persistent_world import VoxelWorld
    w = VoxelWorld(origin=np.zeros(3), dims=(10, 10, 10), voxel_size=1e-9)
    cam = np.array([0.0, 1.5, 1.5])
    hits = np.array([[2.0, 1.5, 1.5]])
    normals = np.array([[-1.0, 0.0, 0.0]])
    with pytest.raises(ValueError):
        w.integrate_rays(cam, hits, normals, buffered=False)

def test_carve_steps_capped_without_huge_allocation():
    # A 50 m ray at a small (but TSDF-valid) voxel size must complete
    # by truncating carving at the step cap, not by allocating the
    # full step array first.
    from exp_persistent_world import VoxelWorld, MAX_CARVE_STEPS_PER_RAY
    w = VoxelWorld(origin=np.zeros(3), dims=(100, 10, 10), voxel_size=0.01, tsdf_trunc=0.05)
    cam = np.array([0.0, 0.05, 0.05])
    hits = np.array([[40.0, 0.05, 0.05]])
    normals = np.array([[-1.0, 0.0, 0.0]])
    w.integrate_rays(cam, hits, normals, buffered=False)
    assert int((w.occ_neg > 0).sum()) <= MAX_CARVE_STEPS_PER_RAY
    assert int((w.occ_neg > 0).sum()) > 0

def test_world_to_idx_large_coordinates_no_overflow():
    import warnings
    w = new_world()
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        idx = w.world_to_idx(np.array([[1e12, -1e12, 0.05]]))
    assert idx.dtype == np.int32
    assert int(idx[0, 0]) == np.iinfo(np.int32).max
    assert int(idx[0, 1]) == np.iinfo(np.int32).min

def test_integrate_rays_validates_pose_grazing_depth():
    w, cam, hits, normals = _one_ray_world((2.0, 1.5, 1.5))
    with pytest.raises(ValueError):
        w.integrate_rays(cam, hits, normals, pose_sigma=float("nan"))
    with pytest.raises(ValueError):
        w.integrate_rays(cam, hits, normals, pose_sigma=-1.0)
    with pytest.raises(ValueError):
        w.integrate_rays(cam, hits, normals, grazing_deg=120.0)
    with pytest.raises(ValueError):
        w.integrate_rays(cam, hits, normals, depth_sigmas=np.array([-0.5]))
    with pytest.raises(ValueError):
        w.integrate_rays(cam, hits, normals, depth_sigmas=np.array([float("inf")]))

def test_ray_box_intersect_rejects_too_many_boxes():
    from exp_persistent_world import MAX_BOXES
    box = B("b", (1.0, 1.0, 0.0), (2.0, 2.0, 2.0), (1,))
    with pytest.raises(ValueError):
        ray_box_intersect(np.array([0.0, 1.5, 1.0]), np.array([[1.0, 0.0, 0.0]]), [box] * (MAX_BOXES + 1), 1)


# --- External audit round 3 tests ---

def test_world_to_idx_nan_maps_to_sentinel_not_zero():
    from exp_persistent_world import NAN_IDX_SENTINEL
    w = new_world()
    idx = w.world_to_idx(np.array([[float("nan"), 1.5, 1.5], [2.0, 1.5, 1.5]]))
    assert idx[0].tolist() == [NAN_IDX_SENTINEL] * 3
    assert not bool(w.in_bounds(idx[:1])[0])
    assert bool(w.in_bounds(idx[1:])[0])
    # Round 4: the sentinel mask is NaN only. Positive and negative
    # infinity saturate per axis and keep their other axes: a
    # negative-infinity row is [int32 min, 15, 15] here, not the
    # sentinel on every axis, and a positive-infinity row saturates
    # to int32 max on that axis. Both remain out of bounds.
    idx_inf = w.world_to_idx(np.array([[float("-inf"), 1.5, 1.5], [float("inf"), 1.5, 1.5]]))
    assert idx_inf[0].tolist() == [np.iinfo(np.int32).min, 15, 15]
    assert idx_inf[1].tolist() == [np.iinfo(np.int32).max, 15, 15]
    assert not bool(w.in_bounds(idx_inf).any())

def test_arange_count_extreme_ratio_is_value_error_not_overflow():
    from exp_persistent_world import _arange_count
    with pytest.raises(ValueError):
        _arange_count(0.0, 1.0, 1e-320)
    with pytest.raises(ValueError):
        _arange_count(0.0, 1.0, 0.0)
    # through the public path: a subnormal voxel size must surface
    # ValueError from the TSDF count check, not OverflowError
    from exp_persistent_world import VoxelWorld
    w = VoxelWorld(origin=np.zeros(3), dims=(10, 10, 10), voxel_size=5e-324)
    with pytest.raises(ValueError):
        w.integrate_rays(np.array([0.0, 1.5, 1.5]), np.array([[2.0, 1.5, 1.5]]),
                         np.array([[-1.0, 0.0, 0.0]]), buffered=False)

def test_aggregate_carve_cap_bounds_total_rows(monkeypatch):
    # Round 4 strengthening: this test can fail on rows. The budget
    # is patched down to 1500 rows. Two distinct long rays need
    # 1094 rows each, so the first ray is carved in full, the
    # second only up to the remaining 406 rows (about 3.3 m), and
    # last_carve_rows reports exactly the budget. Without the
    # aggregate cap the second ray would be carved to its end and
    # last_carve_rows would exceed the budget.
    import exp_persistent_world as mod
    from exp_persistent_world import VoxelWorld
    monkeypatch.setattr(mod, "MAX_CARVE_ROWS_TOTAL", 1500)
    w = VoxelWorld(origin=np.zeros(3), dims=(1000, 40, 40), voxel_size=0.01, tsdf_trunc=0.05)
    cam = np.array([0.0, 0.05, 0.05])
    hits = np.array([[9.0, 0.05, 0.05], [9.0, 0.25, 0.05]])
    normals = np.array([[-1.0, 0.0, 0.0], [-1.0, 0.0, 0.0]])
    with pytest.warns(UserWarning, match="carve truncated"):
        w.integrate_rays(cam, hits, normals, buffered=False)
    assert w.last_carve_truncated is True
    assert w.last_carve_rows == 1500
    # first ray carved to its far end; second ray carved near the
    # camera but NOT at its far end (voxel x index 800)
    assert w.occ_neg[800, 5, 5] > 0
    assert w.occ_neg[200, 9, 5] > 0
    assert w.occ_neg[800, 25, 5] == 0

def test_ray_box_pairs_cap_and_pre_conversion_count_cap():
    from exp_persistent_world import MAX_BOXES, MAX_RAYS_PER_CALL
    box = B("b", (1.0, 1.0, 0.0), (2.0, 2.0, 2.0), (1,))
    # rays x boxes product cap: 600 x 10,000 = 6,000,000 > 5,000,000
    with pytest.raises(ValueError):
        ray_box_intersect(np.array([0.0, 1.5, 1.0]), np.tile(np.array([[1.0, 0.0, 0.0]]), (600, 1)), [box] * MAX_BOXES, 1)
    # count cap applies to a raw list input before conversion: rows
    # that are not numeric at all still get the count ValueError,
    # not a conversion error
    with pytest.raises(ValueError):
        ray_box_intersect(np.array([0.0, 1.5, 1.0]), [["x"]] * (MAX_RAYS_PER_CALL + 1), [box], 1)

def test_integrate_rays_count_cap_before_conversion():
    from exp_persistent_world import MAX_RAYS_PER_CALL
    w = new_world()
    with pytest.raises(ValueError):
        w.integrate_rays(np.array([0.0, 1.5, 1.5]), [["x"]] * (MAX_RAYS_PER_CALL + 1),
                         [["y"]] * (MAX_RAYS_PER_CALL + 1), buffered=False)

def test_box_bounds_extremes_are_defined_without_warnings():
    import warnings
    w = new_world()
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        i0, i1 = w.box_bounds(np.array([-1e308, -1e308, -1e308]), np.array([1e308, 1e308, 1e308]))
        assert i0.tolist() == [0, 0, 0] and i1.tolist() == list(w.dims)
        i0, i1 = w.box_bounds(np.array([1e308, 1e308, 1e308]), np.array([1.5e308, 1.5e308, 1.5e308]))
        assert all(int(a) <= int(b) for a, b in zip(i0, i1))
        assert all(0 <= int(v) <= d for v, d in zip(i1, w.dims))

_PIN_RE = re.compile(r"([A-Za-z0-9_.-]+)\s*(?:\[([A-Za-z0-9_,.\s-]+)\])?\s*===?\s*((?:\d+!)?[A-Za-z0-9_.+-]+)")

def _strip_comment(line):
    # Remove a trailing comment (# outside any quoted string), so a
    # pin mentioned in a comment is not treated as a real pin.
    in_single = in_double = False
    for i, ch in enumerate(line):
        if ch == "'" and not in_double:
            in_single = not in_single
        elif ch == '"' and not in_single:
            in_double = not in_double
        elif ch == "#" and not in_single and not in_double:
            return line[:i]
    return line

def _pins_from_text(text):
    # Round 7: accepts epoch versions ("pkg==1!2.0"), the arbitrary
    # equality operator ("pkg===2.0"), and spaced extras spellings
    # ("pytest [dev] == 9.2.0"); ignores pins inside comments.
    # Normalizes every spelling to the plain "name==version" form.
    out = set()
    for line in text.splitlines():
        for name, _extras, version in _PIN_RE.findall(_strip_comment(line)):
            out.add(f"{name}=={version}")
    return out

def test_pin_parser_spaced_and_extras_spellings():
    assert _pins_from_text("numpy == 2.5.5") == {"numpy==2.5.5"}
    assert _pins_from_text("pytest[dev,test]==9.2.0") == {"pytest==9.2.0"}
    assert _pins_from_text("pytest [dev, test] == 9.2.0") == {"pytest==9.2.0"}
    assert _pins_from_text('requires = ["setuptools==80.9.0", "wheel == 0.45.1"]') == {"setuptools==80.9.0", "wheel==0.45.1"}
    # round 7: epoch versions are kept whole, === is an equality pin,
    # and pins inside comments do not count
    assert _pins_from_text("pkg==1!2.0") == {"pkg==1!2.0"}
    assert _pins_from_text("pkg===2.0") == {"pkg==2.0"}
    assert _pins_from_text("# numpy==1.0.0\nnumpy==2.5.5  # the real pin") == {"numpy==2.5.5"}

def test_requirements_hash_waiver_recorded():
    # Round 5: the test is tied to the actual pin files. Every
    # name==version pin found in requirements.txt and pyproject.toml
    # must be named in the waiver; if a pin changes and the waiver
    # is not updated, this test fails.
    import pathlib, re
    repo = pathlib.Path(__file__).parent
    waiver = repo / "docs" / "REQUIREMENTS_HASH_WAIVER.md"
    if not waiver.exists():
        waiver = pathlib.Path("docs/REQUIREMENTS_HASH_WAIVER.md")
        repo = pathlib.Path(".")
    text = waiver.read_text()
    assert "waived" in text
    pins = set()
    for fname in ("requirements.txt", "pyproject.toml"):
        pins |= _pins_from_text((repo / fname).read_text())
    assert pins, "expected at least one pin in the pin files"
    for pin in sorted(pins):
        assert pin in text, f"pin {pin} from the pin files is not named in the waiver"
    # round 7: the tie runs in both directions. A pin named in the
    # waiver that is not in the pin files (a stale waiver entry)
    # fails the test as well; the two sets must be exactly equal.
    waiver_pins = _pins_from_text(text)
    assert waiver_pins == pins, f"waiver pins {sorted(waiver_pins)} do not match pin-file pins {sorted(pins)}"


# --- External audit round 4 tests ---

def test_depth_sigmas_length_checked_before_conversion():
    # Two non-numeric objects as depth_sigmas for a one-ray call:
    # conversion would fail with a non-ValueError, but the length
    # check runs first on the raw input and raises ValueError.
    w, cam, hits, normals = _one_ray_world((2.0, 1.5, 1.5))
    with pytest.raises(ValueError, match="depth_sigmas length"):
        w.integrate_rays(cam, hits, normals, depth_sigmas=[object(), object()])

def test_carve_no_truncation_records_clean_state():
    w, cam, hits, normals = _one_ray_world((2.0, 1.5, 1.5))
    w.integrate_rays(cam, hits, normals, buffered=False)
    assert w.last_carve_truncated is False
    assert 0 < w.last_carve_rows <= 2000


# --- External audit round 5 tests ---

def new_world_big():
    from exp_persistent_world import VoxelWorld
    return VoxelWorld(origin=np.zeros(3), dims=(1000, 40, 40), voxel_size=0.01, tsdf_trunc=0.05)

def test_carve_state_reset_on_early_return_and_raise(monkeypatch):
    import exp_persistent_world as mod
    monkeypatch.setattr(mod, "MAX_CARVE_ROWS_TOTAL", 1500)
    w = new_world_big()
    cam = np.array([0.0, 0.05, 0.05])
    hits = np.array([[9.0, 0.05, 0.05], [9.0, 0.25, 0.05]])
    normals = np.array([[-1.0, 0.0, 0.0], [-1.0, 0.0, 0.0]])
    with pytest.warns(UserWarning):
        w.integrate_rays(cam, hits, normals, buffered=False)
    assert w.last_carve_truncated is True and w.last_carve_rows == 1500
    # an empty call must not leave the stale truncated state behind
    w.integrate_rays(cam, np.zeros((0, 3)), np.zeros((0, 3)), buffered=False)
    assert w.last_carve_truncated is False and w.last_carve_rows == 0
    assert w.last_integrate_status == "empty_input"
    # a raising call also resets the state at entry
    with pytest.raises(ValueError):
        w.integrate_rays(cam, hits, normals, pose_sigma=float("nan"))
    assert w.last_carve_truncated is False and w.last_carve_rows == 0

def test_single_carve_warning_when_partial_then_exhausted(monkeypatch):
    import warnings as _w
    import exp_persistent_world as mod
    monkeypatch.setattr(mod, "MAX_CARVE_ROWS_TOTAL", 1500)
    w = new_world_big()
    cam = np.array([0.0, 0.05, 0.05])
    # three rays: first full (1094), second partial (406, warns),
    # third would hit the exhausted budget (must not warn again)
    hits = np.array([[9.0, 0.05, 0.05], [9.0, 0.25, 0.05], [9.0, 0.45, 0.05]])
    normals = np.array([[-1.0, 0.0, 0.0]] * 3)
    with _w.catch_warnings(record=True) as rec:
        _w.simplefilter("always")
        w.integrate_rays(cam, hits, normals, buffered=False)
    carve_warns = [r for r in rec if "carve truncated" in str(r.message)]
    assert len(carve_warns) == 1
    assert w.last_carve_truncated is True and w.last_carve_rows == 1500

def test_depth_scalar_and_generator_inputs_are_value_errors():
    w, cam, hits, normals = _one_ray_world((2.0, 1.5, 1.5))
    with pytest.raises(ValueError, match="depth_sigmas"):
        w.integrate_rays(cam, hits, normals, depth_sigmas=0.02)
    with pytest.raises(ValueError, match="depth_sigmas"):
        w.integrate_rays(cam, hits, normals, depth_sigmas=(x for x in (0.02,)))
    with pytest.raises(ValueError, match="hit_pts"):
        w.integrate_rays(cam, (x for x in hits), normals)
    # all-nonfinite hits: recorded skip, not silent
    w.integrate_rays(cam, np.array([[np.nan, 1.5, 1.5]]), normals, buffered=False)
    assert w.last_integrate_status == "no_finite_rays"
    # a completed call records its status
    w.integrate_rays(cam, hits, normals, buffered=False)
    assert w.last_integrate_status == "completed"

def test_extreme_inputs_no_overflow_warnings_and_1d_shape():
    import warnings as _w
    w = new_world()
    with _w.catch_warnings():
        _w.simplefilter("error")
        idx = w.world_to_idx(np.array([[1e308, -1e308, 0.05]]))
        assert int(idx[0, 0]) == np.iinfo(np.int32).max
        from exp_persistent_world import _arange_count
        with pytest.raises(ValueError):
            _arange_count(np.float64(0.0), np.float64(1.0), np.float64(1e-320))
    with pytest.raises(ValueError, match="shape"):
        w.world_to_idx(np.array([1.0, 1.5, 1.5]))


# --- External audit round 6 tests ---

def test_status_error_on_raising_paths():
    w, cam, hits, normals = _one_ray_world((2.0, 1.5, 1.5))
    with pytest.raises(ValueError):
        w.integrate_rays(cam, hits, normals, pose_sigma=float("nan"))
    assert w.last_integrate_status == "error"
    # a raise deep in the call (TSDF cap) also records error
    from exp_persistent_world import VoxelWorld
    tiny = VoxelWorld(origin=np.zeros(3), dims=(30, 30, 30), voxel_size=1e-6, tsdf_trunc=0.3)
    with pytest.raises(ValueError):
        tiny.integrate_rays(cam, hits, normals, buffered=False)
    assert tiny.last_integrate_status == "error"

def test_skip_paths_still_validate():
    w, cam, hits, normals = _one_ray_world((2.0, 1.5, 1.5))
    empty_h = np.zeros((0, 3)); empty_n = np.zeros((0, 3))
    # empty input with a bad camera raises instead of skipping
    with pytest.raises(ValueError, match="cam_pos"):
        w.integrate_rays(np.array([np.nan, 0.0, 0.0]), empty_h, empty_n)
    assert w.last_integrate_status == "error"
    # empty input with a mismatched depth_sigmas raises
    with pytest.raises(ValueError, match="depth_sigmas"):
        w.integrate_rays(cam, empty_h, empty_n, depth_sigmas=np.array([0.02, 0.02]))
    # all-nonfinite hits with an out-of-range depth value raises
    # instead of reaching the no_finite_rays skip
    with pytest.raises(ValueError, match="depth_sigmas"):
        w.integrate_rays(cam, np.array([[np.nan, 1.5, 1.5]]), normals, depth_sigmas=np.array([99.0]))
    # and a clean all-nonfinite call still records its skip
    w.integrate_rays(cam, np.array([[np.nan, 1.5, 1.5]]), normals, depth_sigmas=np.array([0.02]), buffered=False)
    assert w.last_integrate_status == "no_finite_rays"

def test_extreme_finite_hit_no_norm_warning():
    import warnings as _w
    w, cam, hits, normals = _one_ray_world((2.0, 1.5, 1.5))
    far = np.array([[1e308, 1.5, 1.5]])
    with _w.catch_warnings():
        _w.simplefilter("error")
        w.integrate_rays(cam, far, normals, buffered=False)
    # the infinite distance is excluded by the validity filter
    assert w.last_integrate_status == "no_valid_rays"


# --- External audit round 7 tests ---

def test_l2_scalar_and_dims_priors():
    w, cam, hits, normals = _one_ray_world((2.0, 1.5, 1.5))
    # non-numeric scalar: ValueError, not TypeError
    with pytest.raises(ValueError, match="pose_sigma"):
        w.integrate_rays(cam, hits, normals, pose_sigma="high")
    # a bool is not accepted as a number
    with pytest.raises(ValueError, match="pose_sigma"):
        w.integrate_rays(cam, hits, normals, pose_sigma=True)
    with pytest.raises(ValueError, match="grazing_deg"):
        w.integrate_rays(cam, hits, normals, grazing_deg=None)
    # complex camera: ValueError, not a ComplexWarning cast
    import warnings as _w
    with _w.catch_warnings():
        _w.simplefilter("error")
        with pytest.raises(ValueError, match="cam_pos"):
            w.integrate_rays(np.array([1.5 + 1j, 1.5, 1.5]), hits, normals)
    # bool / infinite dims: ValueError, not a pass or OverflowError
    from exp_persistent_world import VoxelWorld
    with pytest.raises(ValueError, match="dims"):
        VoxelWorld(origin=np.zeros(3), dims=(True, 30, 30), voxel_size=0.1)
    with pytest.raises(ValueError, match="dims"):
        VoxelWorld(origin=np.zeros(3), dims=(float("inf"), 30, 30), voxel_size=0.1)

def test_l2_non_unit_normals_rejected():
    w, cam, hits, normals = _one_ray_world((2.0, 1.5, 1.5))
    with pytest.raises(ValueError, match="unit length"):
        w.integrate_rays(cam, hits, np.array([[0.0, 0.0, 0.0]]), buffered=False)
    with pytest.raises(ValueError, match="unit length"):
        w.integrate_rays(cam, hits, np.array([[-2.0, 0.0, 0.0]]), buffered=False)
    assert w.last_integrate_status == "error"

def test_none_hits_still_validates_depth():
    w, cam, hits, normals = _one_ray_world((2.0, 1.5, 1.5))
    with pytest.raises(ValueError, match="depth_sigmas"):
        w.integrate_rays(cam, None, None, depth_sigmas=np.array([0.02]))
    with pytest.raises(ValueError, match="depth_sigmas"):
        w.integrate_rays(cam, None, None, depth_sigmas=0.02)
    w.integrate_rays(cam, None, None)
    assert w.last_integrate_status == "empty_input"

def test_vecs_subtraction_overflow_no_warning():
    import warnings as _w
    w, cam, hits, normals = _one_ray_world((2.0, 1.5, 1.5))
    cam_far = np.array([-1e308, 1.5, 1.5])
    hit_far = np.array([[1e308, 1.5, 1.5]])
    with _w.catch_warnings():
        _w.simplefilter("error")
        w.integrate_rays(cam_far, hit_far, normals, buffered=False)
    assert w.last_integrate_status == "no_valid_rays"

def test_baseexception_records_error_status(monkeypatch):
    import exp_persistent_world as mod
    w, cam, hits, normals = _one_ray_world((2.0, 1.5, 1.5))
    def boom(*a, **k):
        raise KeyboardInterrupt()
    monkeypatch.setattr(mod.VoxelWorld, "_integrate_rays_impl", boom)
    with pytest.raises(KeyboardInterrupt):
        w.integrate_rays(cam, hits, normals)
    assert w.last_integrate_status == "error"

def test_integrate_rays_docstring_present():
    from exp_persistent_world import VoxelWorld
    doc = VoxelWorld.integrate_rays.__doc__
    assert doc and "last_integrate_status" in doc and "unit" in doc
