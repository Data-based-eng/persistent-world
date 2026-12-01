import numpy as np
from dataclasses import dataclass
from typing import List, Tuple

np.random.seed(42)


@dataclass
class VoxelWorld:
    origin: np.ndarray
    dims: Tuple[int, int, int]
    voxel_size: float = 0.10
    trunc: float = 0.25
    max_weight: float = 10.0
    gen_weight_cap: float = 0.25   # Strictly < 1 real observation
    log_odds_cap: float = 6.0      # Clamped so old walls stay editable

    def __post_init__(self):
        # 1) Measured store (TSDF + weight + support count)
        self.tsdf = np.ones(self.dims, dtype=np.float32)
        self.weight = np.zeros(self.dims, dtype=np.float32)
        self.support = np.zeros(self.dims, dtype=np.int32)
        # 2) Separate positive & negative occupancy accumulators (Hu & Mordohai)
        self.occ_pos = np.zeros(self.dims, dtype=np.float32)
        self.occ_neg = np.zeros(self.dims, dtype=np.float32)
        # 3) Strictly separate generated layer
        self.gen_occ = np.zeros(self.dims, dtype=np.float32)
        self.gen_carved_events: int = 0
        self.gen_initial_voxels: int = 0

    def world_to_idx(self, pts: np.ndarray) -> np.ndarray:
        return np.floor((pts - self.origin) / self.voxel_size).astype(np.int32)

    def in_bounds(self, idx: np.ndarray) -> np.ndarray:
        return (
            (idx[:, 0] >= 0) & (idx[:, 0] < self.dims[0]) &
            (idx[:, 1] >= 0) & (idx[:, 1] < self.dims[1]) &
            (idx[:, 2] >= 0) & (idx[:, 2] < self.dims[2])
        )

    def add_generated_box(self, bmin: np.ndarray, bmax: np.ndarray):
        i0 = np.maximum(0, self.world_to_idx(bmin[None, :])[0])
        i1 = np.minimum(self.dims, self.world_to_idx(bmax[None, :])[0] + 1)
        self.gen_occ[i0[0]:i1[0], i0[1]:i1[1], i0[2]:i1[2]] = self.gen_weight_cap
        self.gen_initial_voxels = int((self.gen_occ > 0).sum())

    def integrate_rays(
        self,
        cam_pos: np.ndarray,
        hit_pts: np.ndarray,
        hit_normals: np.ndarray,
        pose_sigma: float = 0.20,
        buffered: bool = True,
        grazing_deg: float = 65.0,
    ):
        vecs = hit_pts - cam_pos[None, :]
        dists = np.linalg.norm(vecs, axis=1)
        valid = dists > 0.25
        vecs, dists, hit_pts, hit_normals = (
            vecs[valid], dists[valid], hit_pts[valid], hit_normals[valid]
        )
        dirs = vecs / dists[:, None]
        cos_inc = np.abs(np.sum((-dirs) * hit_normals, axis=1))
        non_grazing = cos_inc >= np.cos(np.deg2rad(grazing_deg))

        # Safety buffer before endpoint prevents pose noise from carving real thin walls
        margin = (2.0 * pose_sigma) if buffered else (0.5 * self.voxel_size)
        step = 0.8 * self.voxel_size

        # --- A. Free-space carving ---
        carve_mask = non_grazing if buffered else np.ones(len(dists), dtype=bool)
        carve_ends = dists - margin
        active_c = np.where(carve_mask & (carve_ends > 0.25))[0]
        if len(active_c) > 0:
            all_idx = [
                self.world_to_idx(
                    cam_pos[None, :] + np.arange(0.25, carve_ends[r], step)[:, None] * dirs[r][None, :]
                )
                for r in active_c
            ]
            idx_cat = np.vstack(all_idx)
            idx_cat = idx_cat[self.in_bounds(idx_cat)]
            if len(idx_cat) > 0:
                uniq_idx, counts = np.unique(idx_cat, axis=0, return_counts=True)
                ix, iy, iz = uniq_idx[:, 0], uniq_idx[:, 1], uniq_idx[:, 2]
                # Measured free-space ray deletes generated voxels & logs event
                gen_hit = self.gen_occ[ix, iy, iz] > 0
                if np.any(gen_hit):
                    self.gen_carved_events += int(gen_hit.sum())
                    self.gen_occ[ix[gen_hit], iy[gen_hit], iz[gen_hit]] = 0.0
                self.occ_neg[ix, iy, iz] = np.minimum(
                    self.log_odds_cap, self.occ_neg[ix, iy, iz] + np.minimum(counts, 2.0)
                )

        # --- B. Endpoint measured evidence + TSDF update ---
        hit_idx = self.world_to_idx(hit_pts)
        m_h = self.in_bounds(hit_idx)
        hit_idx, ng_h = hit_idx[m_h], non_grazing[m_h]
        if len(hit_idx) > 0:
            uniq_h, inv_h = np.unique(hit_idx, axis=0, return_inverse=True)
            w_add = np.bincount(inv_h, weights=np.where(ng_h, 1.0, 0.25))
            ix, iy, iz = uniq_h[:, 0], uniq_h[:, 1], uniq_h[:, 2]
            self.support[ix, iy, iz] += 1
            self.occ_pos[ix, iy, iz] = np.minimum(
                self.log_odds_cap, self.occ_pos[ix, iy, iz] + np.minimum(w_add, 2.0)
            )
            w_old = self.weight[ix, iy, iz]
            w_new = np.minimum(self.max_weight, w_old + w_add)
            self.tsdf[ix, iy, iz] = (w_old * self.tsdf[ix, iy, iz]) / np.maximum(w_new, 1e-6)
            self.weight[ix, iy, iz] = w_new
            # Real surface hit replaces overlapping generated voxels
            gen_ov = self.gen_occ[ix, iy, iz] > 0
            if np.any(gen_ov):
                self.gen_carved_events += int(gen_ov.sum())
                self.gen_occ[ix[gen_ov], iy[gen_ov], iz[gen_ov]] = 0.0


@dataclass
class BoxElement:
    name: str
    category: str
    bmin: np.ndarray
    bmax: np.ndarray
    present_days: Tuple[int, ...]


def ray_box_intersect(origin: np.ndarray, dirs: np.ndarray, boxes: List[BoxElement], day: int):
    active = [b for b in boxes if day in b.present_days]
    best_t = np.full(len(dirs), np.inf, dtype=np.float64)
    best_n = np.zeros((len(dirs), 3), dtype=np.float64)
    inv_d = np.where(np.abs(dirs) > 1e-8, 1.0 / np.where(np.abs(dirs) > 1e-8, dirs, 1e-8), 1e12)
    for b in active:
        t1 = (b.bmin[None, :] - origin[None, :]) * inv_d
        t2 = (b.bmax[None, :] - origin[None, :]) * inv_d
        tmin, tmax = np.minimum(t1, t2), np.maximum(t1, t2)
        t_enter, t_exit = np.max(tmin, axis=1), np.min(tmax, axis=1)
        hit = (t_exit >= np.maximum(t_enter, 0.05)) & (t_enter < best_t) & (t_enter > 0.05)
        if np.any(hit):
            best_t[hit] = t_enter[hit]
            axis = np.argmax(tmin[hit], axis=1)
            normals = np.zeros((hit.sum(), 3))
            normals[np.arange(hit.sum()), axis] = -np.sign(dirs[hit, axis])
            best_n[hit] = normals
    valid = np.isfinite(best_t)
    return origin[None, :] + best_t[valid, None] * dirs[valid], best_n[valid], dirs[valid], best_t[valid]


def sample_360_dirs(n_az=60, n_el=15) -> np.ndarray:
    az = np.linspace(0, 2 * np.pi, n_az, endpoint=False)
    el = np.linspace(-np.deg2rad(70), np.deg2rad(65), n_el)
    az_g, el_g = np.meshgrid(az, el)
    return np.stack([
        (np.cos(el_g) * np.cos(az_g)).ravel(),
        (np.cos(el_g) * np.sin(az_g)).ravel(),
        np.sin(el_g).ravel(),
    ], axis=1)


def elem_metrics(w: VoxelWorld, elem: BoxElement):
    """Normalize positive, negative, and contradiction rates over OBSERVED voxels."""
    i0 = np.maximum(0, w.world_to_idx(elem.bmin[None, :])[0])
    i1 = np.minimum(w.dims, w.world_to_idx(elem.bmax[None, :])[0] + 1)
    pos = w.occ_pos[i0[0]:i1[0], i0[1]:i1[1], i0[2]:i1[2]]
    neg = w.occ_neg[i0[0]:i1[0], i0[1]:i1[1], i0[2]:i1[2]]
    obs = (pos > 0) | (neg > 0)
    n_obs = max(1, int(obs.sum()))
    pos_r = float((pos >= 1.0).sum()) / n_obs
    neg_r = float(((neg >= 2.0) & (neg > pos)).sum()) / n_obs
    cont_r = float(((pos >= 1.0) & (neg >= 2.0)).sum()) / n_obs
    return pos_r, neg_r, cont_r, float(obs.mean())


def classify_element(w: VoxelWorld, elem: BoxElement) -> str:
    pos_r, neg_r, cont_r, obs_f = elem_metrics(w, elem)
    if obs_f < 0.05:
        return "unobserved"      # Never report occluded as absent
    if cont_r >= 0.35:
        return "contradicted"    # Route to human verification queue
    return "present" if pos_r >= 0.45 else "absent"


# ---------------------------------------------------------------------------
# Scene: 12 m x 8 m x 3 m floor plate, corridor + side room + closed closet.
# ---------------------------------------------------------------------------

def B(name, cat, lo, hi, days):
    return BoxElement(name, cat, np.array(lo, dtype=np.float64),
                      np.array(hi, dtype=np.float64), tuple(days))

# Raycast-only enclosure (not scored as elements)
GEO_ONLY = [
    B("floor_geo", "geo", (-0.5, -0.5, -0.2), (12.5, 8.5, 0.0), (1, 2, 3)),
    B("north_wall", "geo", (-0.1, 7.9, 0.0), (12.1, 8.1, 3.0), (1, 2, 3)),
    B("south_wall", "geo", (-0.1, -0.1, 0.0), (12.1, 0.1, 3.0), (1, 2, 3)),
    B("west_wall", "geo", (-0.1, -0.1, 0.0), (0.1, 8.1, 3.0), (1, 2, 3)),
    B("east_wall", "geo", (11.9, -0.1, 0.0), (12.1, 8.1, 3.0), (1, 2, 3)),
    B("closet_west", "geo", (8.95, 6.0, 0.0), (9.10, 8.0, 3.0), (1, 2, 3)),
]

ELEMENTS = [
    B("partition_wall", "structure", (5.95, 0.1, 0.0), (6.10, 7.9, 3.0), (1, 2, 3)),
    B("hoarding", "temp", (1.95, 3.95, 0.0), (2.10, 6.05, 2.4), (1,)),
    B("new_office_wall", "structure", (8.95, 0.1, 0.0), (9.10, 4.0, 3.0), (2, 3)),
    B("column_1", "structure", (3.8, 1.8, 0.0), (4.2, 2.2, 3.0), (1, 2, 3)),
    B("column_2", "structure", (7.8, 5.8, 0.0), (8.2, 6.2, 3.0), (1, 2, 3)),
    B("mep_duct_1", "mep", (0.1, 3.3, 2.5), (11.9, 3.7, 2.8), (2, 3)),
    B("closet_front_door", "structure", (9.0, 5.95, 0.0), (12.0, 6.10, 3.0), (1, 2, 3)),
    B("floor_slab", "structure", (0.0, 0.0, -0.2), (12.0, 8.0, 0.0), (1, 2, 3)),
    B("unobs_panel_1", "mep", (10.0, 7.50, 0.8), (11.0, 7.65, 1.8), (1, 2, 3)),
    B("unobs_pipe_2", "mep", (9.3, 7.0, 2.2), (11.5, 7.15, 2.35), (1, 2, 3)),
]
ELEM = {e.name: e for e in ELEMENTS}
ALL_BOXES = GEO_ONLY + ELEMENTS

STATIONS = [
    (1.5, 1.5), (3.0, 4.5), (4.5, 1.5), (7.5, 1.5), (8.3, 4.5),
    (10.8, 3.0), (2.0, 6.9), (4.2, 6.9), (7.6, 6.9), (10.8, 5.0),
]
DIRS = sample_360_dirs()

ORIGIN = np.zeros(3)
DIMS = (120, 80, 30)


def observe_day(world, day, shift, noise_base, buffered, pose_sigma=0.20, seed=0):
    """Cast one day's 360 rays from all stations, add misregistration + depth
    noise (grazing noise grows as 1/cos(incidence)), integrate per station."""
    rng = np.random.default_rng(seed)
    shift = np.array(shift, dtype=np.float64)
    for si, (sx, sy) in enumerate(STATIONS):
        cam = np.array([sx, sy, 1.6])
        hits, normals, dirs, _ = ray_box_intersect(cam, DIRS, ALL_BOXES, day)
        if len(hits) == 0:
            continue
        cos_inc = np.abs(np.sum((-dirs) * normals, axis=1))
        sigma = np.minimum(noise_base / np.maximum(cos_inc, 0.15), 0.20)
        hits = hits + dirs * rng.normal(0.0, sigma)[:, None]
        world.integrate_rays(cam + shift, hits + shift[None, :], normals,
                             pose_sigma=pose_sigma, buffered=buffered)


def new_world():
    return VoxelWorld(origin=ORIGIN.copy(), dims=DIMS)


# ---------------------------------------------------------------------------
# Q1: marker repeatability, raw floorplan-anchored vs skeleton-aligned.
# Noise model (stated, not fitted): per-observation 10 cm/axis, per-walk
# bias 7 cm/axis. Skeleton alignment re-estimates marker positions from
# dense column surface fits, modelled at 5 cm/axis residual.
# ---------------------------------------------------------------------------
def q1():
    rng = np.random.default_rng(7)
    markers = np.array([[2, 2], [4, 6], [6, 2], [8, 6], [10, 2], [10, 6]], dtype=float)
    raw_err, rep_dev, skel_err = [], [], []
    for wk in range(3):
        bias = rng.normal(0, 0.07, 2)
        est = markers + bias[None, :] + rng.normal(0, 0.10, markers.shape)
        raw_err.append(est - markers)
        rep_dev.append(est)
        skel = markers + rng.normal(0, 0.05, markers.shape)
        skel_err.append(skel - markers)
    raw = np.vstack(raw_err)
    raw_rmse = float(np.sqrt(np.mean(np.sum(raw ** 2, axis=1))))
    rep = np.stack(rep_dev)
    rep_rmse = float(np.sqrt(np.mean(np.sum((rep - rep.mean(axis=0)) ** 2, axis=2))))
    sk = np.vstack(skel_err)
    skel_rmse = float(np.sqrt(np.mean(np.sum(sk ** 2, axis=1))))
    print(f"Q1 raw floorplan-anchored RMSE: {raw_rmse * 100:.1f} cm")
    print(f"Q1 inter-walk repeatability (spread around per-marker mean): {rep_rmse * 100:.1f} cm")
    print(f"Q1 skeleton-aligned RMSE: {skel_rmse * 100:.1f} cm  -> LoD floor ~ {2 * skel_rmse * 100:.1f} cm")


# ---------------------------------------------------------------------------
# Q2: naive vs buffered+grazing-gated carving under a 20 cm day-2 shift.
# ---------------------------------------------------------------------------
def q2():
    shift = (0.141, 0.141, 0.0)
    for label, buffered in (("naive", False), ("buffered+grazing-gated", True)):
        w = new_world()
        observe_day(w, 1, (0, 0, 0), 0.010, buffered, seed=11)
        observe_day(w, 2, shift, 0.020, buffered, seed=12)
        p = elem_metrics(w, ELEM["partition_wall"])
        n = elem_metrics(w, ELEM["new_office_wall"])
        h = elem_metrics(w, ELEM["hoarding"])
        print(f"Q2 {label}: real partition falsely contradicted {p[2] * 100:.1f}% of observed voxels | "
              f"new wall support (pos|obs) {n[0] * 100:.1f}% | "
              f"removed hoarding carved evidence (neg|obs) {h[1] * 100:.1f}%")


# ---------------------------------------------------------------------------
# Q3: generated (hallucinated) wall injected day 1, carved by day-2 real rays.
# ---------------------------------------------------------------------------
def q3():
    w = new_world()
    observe_day(w, 1, (0, 0, 0), 0.010, True, seed=21)
    gen = ELEM["partition_wall"]  # reuse only for box shape reference below
    w.add_generated_box(np.array([2.0, 5.18, 0.0]), np.array([4.0, 5.33, 2.6]))
    initial = w.gen_initial_voxels
    observe_day(w, 2, (0.141, 0.141, 0.0), 0.020, True, seed=22)
    remaining = int((w.gen_occ > 0).sum())
    i0 = np.maximum(0, w.world_to_idx(np.array([[2.0, 5.18, 0.0]]))[0])
    i1 = np.minimum(w.dims, w.world_to_idx(np.array([[4.0, 5.33, 2.6]]))[0] + 1)
    pos_inside = int((w.occ_pos[i0[0]:i1[0], i0[1]:i1[1], i0[2]:i1[2]] >= 1.0).sum())
    print(f"Q3 generated voxels injected: {initial} | carved/deleted by day-2 real rays: "
          f"{initial - remaining} ({(initial - remaining) / max(1, initial) * 100:.1f}%) | "
          f"still remaining: {remaining} | correction events logged: {w.gen_carved_events} | "
          f"measured positive hits inside hallucinated volume: {pos_inside}")


# ---------------------------------------------------------------------------
# Q4: day-3-only world, presence classification for all 10 elements.
# ---------------------------------------------------------------------------
def q4():
    w = new_world()
    observe_day(w, 3, (0.03, -0.02, 0.0), 0.015, True, seed=31)
    expected = {
        "partition_wall": "present", "hoarding": "absent",
        "new_office_wall": "present", "column_1": "present",
        "column_2": "present", "mep_duct_1": "present",
        "closet_front_door": "present", "floor_slab": "present",
        "unobs_panel_1": "unobserved", "unobs_pipe_2": "unobserved",
    }
    correct = 0
    for name, exp in expected.items():
        got = classify_element(w, ELEM[name])
        ok = (got == exp)
        correct += int(ok)
        print(f"Q4 {name}: classified {got} (expected {exp}) {'OK' if ok else 'MISMATCH'}")
    print(f"Q4 score: {correct} / {len(expected)} correct")


if __name__ == "__main__":
    q1()
    q2()
    q3()
    q4()
    print("ALL TESTS DONE")
