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
    box = B("b", "geo", (1.0, 1.0, 0.0), (2.0, 2.0, 2.0), (1,))
    origin = np.array([0.0, 1.5, 1.0])
    dirs = np.array([[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [-1.0, 0.0, 0.0]])
    hits, normals, d, t = ray_box_intersect(origin, dirs, [box], 1)
    # Only +x ray should hit, normal -x, non-zero
    assert len(hits) == 1
    assert np.allclose(hits[0], [1.0, 1.5, 1.0])
    assert np.allclose(normals[0], [-1.0, 0.0, 0.0])
    assert np.linalg.norm(normals[0]) == 1.0

def test_ray_box_parallel_outside_slab_miss():
    box = B("b", "geo", (1.0, 1.0, 0.0), (2.0, 2.0, 2.0), (1,))
    origin = np.array([0.0, 5.0, 1.0])  # parallel in x, outside y slab
    dirs = np.array([[1.0, 0.0, 0.0]])
    hits, normals, d, t = ray_box_intersect(origin, dirs, [box], 1)
    assert len(hits) == 0

def test_ray_box_parallel_on_boundary():
    box = B("b", "geo", (1.0, 1.0, 0.0), (2.0, 2.0, 2.0), (1,))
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
    i0, i1 = w.box_bounds(elem.bmin, elem.bmax)
    sl = (slice(i0[0], i1[0]), slice(i0[1], i1[1]), slice(i0[2], i1[2]))
    # Fill interior with strong negative evidence, shell with positive
    w.occ_neg[sl] = 6.0
    # Shell: set pos on outer shell only - reconstruct shell mask by edges
    pos = np.zeros_like(w.occ_pos[sl])
    # Use elem_metrics logic: after setting interior neg only and shell pos, pos_r should be 1
    # Set whole box pos then clear interior neg overlap check: simpler set shell voxels pos via indices
    arr_pos = w.occ_pos[sl]
    arr_neg = w.occ_neg[sl]
    # interior indices 1:-1 in x/y, 1:-1 in z
    # Shell pos
    w.occ_pos[i0[0], i0[1]:i1[1], i0[2]:i1[2]] = 2.0
    w.occ_neg[i0[0], i0[1]:i1[1], i0[2]:i1[2]] = 0.0
    w.occ_pos[i1[0]-1, i0[1]:i1[1], i0[2]:i1[2]] = 2.0
    w.occ_neg[i1[0]-1, i0[1]:i1[1], i0[2]:i1[2]] = 0.0
    w.occ_pos[i0[0]:i1[0], i0[1], i0[2]:i1[2]] = 2.0
    w.occ_neg[i0[0]:i1[0], i0[1], i0[2]:i1[2]] = 0.0
    w.occ_pos[i0[0]:i1[0], i1[1]-1, i0[2]:i1[2]] = 2.0
    w.occ_neg[i0[0]:i1[0], i1[1]-1, i0[2]:i1[2]] = 0.0
    w.occ_pos[i0[0]:i1[0], i0[1]:i1[1], i0[2]] = 2.0
    w.occ_neg[i0[0]:i1[0], i0[1]:i1[1], i0[2]] = 0.0
    w.occ_pos[i0[0]:i1[0], i0[1]:i1[1], i1[2]-1] = 2.0
    w.occ_neg[i0[0]:i1[0], i0[1]:i1[1], i1[2]-1] = 0.0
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
