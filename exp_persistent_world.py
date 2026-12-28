import warnings

import numpy as np
from dataclasses import dataclass
from typing import List, Tuple

# Resource caps (external audit MEDIUM): bounds on allocation and work
# per call, in place before any live depth feed is wired in.
MAX_VOXELS = 10_000_000          # 6 float32 arrays -> about 240 MB at the cap
MAX_DIM_PER_AXIS = 1024
MAX_RAYS_PER_CALL = 100_000
MAX_SAMPLE_DIRECTIONS = 100_000
MAX_RAY_RANGE_M = 50.0           # maximum range considered for any ray
MAX_CARVE_STEPS_PER_RAY = 2000
MAX_TSDF_OFFSETS = 128
MAX_TSDF_SAMPLES = 2_000_000    # cap on rays x TSDF offsets per call
MAX_BOXES = 10_000
MAX_CARVE_ROWS_TOTAL = 1_000_000   # aggregate cap on carve sample rows per call
MAX_RAY_BOX_PAIRS = 5_000_000      # cap on rays x boxes per intersection call
NAN_IDX_SENTINEL = -2147483648     # int32 minimum: world_to_idx result for NaN


def _arange_count(start, stop, step):
    """Number of values np.arange(start, stop, step) would produce,
    computed arithmetically so a count can be capped before allocating."""
    if step <= 0:
        raise ValueError("step must be > 0")
    if stop <= start:
        return 0
    # Round 3: an extreme ratio overflows float or int conversion.
    # Report it as ValueError, consistent with the other validation,
    # never as OverflowError.
    # errstate: numpy-scalar inputs would otherwise emit an overflow
    # RuntimeWarning on the way to the ValueError below.
    with np.errstate(over="ignore", invalid="ignore", divide="ignore"):
        ratio = (stop - start) / step
    if not np.isfinite(ratio) or ratio > 9.0e18:
        raise ValueError(f"arange count for ({start}, {stop}, {step}) exceeds the representable range")
    return int(np.ceil(ratio))


def _count_capped(start, stop, step, cap):
    """Count of arange values, truncated at cap, computed without
    allocating and without overflow: an infinite or huge ratio
    simply returns the cap."""
    if step <= 0:
        raise ValueError("step must be > 0")
    if stop <= start:
        return 0
    with np.errstate(over="ignore", invalid="ignore", divide="ignore"):
        ratio = (stop - start) / step
    if not np.isfinite(ratio) or ratio > cap:
        return int(cap)
    return min(int(np.ceil(ratio)), int(cap))


def _validate_scalar(name, value, lo, hi):
    # Round 7 (audit L2 priors): a bool is not a number here, and a
    # non-numeric value raises ValueError, never TypeError. A complex
    # value fails float() with TypeError and is reported the same way.
    if isinstance(value, bool):
        raise ValueError(f"{name} must be a real number in [{lo}, {hi}], got {value!r}")
    try:
        v = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{name} must be a real number in [{lo}, {hi}], got {value!r}")
    if not np.isfinite(v) or not (lo <= v <= hi):
        raise ValueError(f"{name} must be finite and in [{lo}, {hi}], got {value}")
    return v


def _float_array(name, value):
    # Round 7 (audit L2 priors): complex input raises ValueError
    # instead of emitting a ComplexWarning and silently discarding
    # the imaginary part during the float cast.
    if np.iscomplexobj(np.asarray(value)):
        raise ValueError(f"{name} must be real-valued, not complex")
    return np.asarray(value, dtype=np.float64)


def _finite_rows(arr):
    return np.isfinite(arr).all(axis=1)


@dataclass
class VoxelWorld:
    origin: np.ndarray
    dims: Tuple[int, int, int]
    voxel_size: float = 0.10
    max_weight: float = 10.0
    gen_weight_cap: float = 0.25   # Strictly < 1 real observation; used as the injected gen_occ value in add_generated_box
    log_odds_cap: float = 6.0      # Clamped so old walls stay editable; used to cap occ_pos/occ_neg in integrate_rays
    tsdf_trunc: float = 0.30       # Truncation distance in metres for TSDF fusion; tsdf values are stored normalised by it in [-1, 1]

    def __post_init__(self):
        # Shape and configuration validation (external audit LOW).
        origin = _float_array("origin", self.origin)
        if origin.shape != (3,) or not np.isfinite(origin).all():
            raise ValueError("origin must be a finite array of shape (3,)")
        self.origin = origin
        try:
            n_dims = len(self.dims)
        except TypeError:
            raise ValueError("dims must be a sequence of exactly 3 entries")
        if n_dims != 3:
            raise ValueError("dims must have exactly 3 entries")
        dims = []
        for d in self.dims:
            # Round 7 (audit L2 priors): bool, infinite, complex and
            # non-numeric dims entries are ValueError, never a pass,
            # an OverflowError or a TypeError.
            if isinstance(d, bool) or isinstance(d, (str, bytes, complex)):
                raise ValueError(f"dims entries must be positive integers, got {self.dims}")
            try:
                di = int(d)
            except (TypeError, ValueError, OverflowError):
                raise ValueError(f"dims entries must be positive integers, got {self.dims}")
            if di != d or di <= 0:
                raise ValueError(f"dims entries must be positive integers, got {self.dims}")
            if di > MAX_DIM_PER_AXIS:
                raise ValueError(f"dims entry {d} exceeds per-axis cap {MAX_DIM_PER_AXIS}")
            dims.append(di)
        self.dims = tuple(dims)
        total = 1
        for _d in self.dims:
            total *= int(_d)
        if total > MAX_VOXELS:
            raise ValueError(f"voxel grid of {total} voxels exceeds cap {MAX_VOXELS}")
        for name, value in (("voxel_size", self.voxel_size), ("max_weight", self.max_weight),
                            ("log_odds_cap", self.log_odds_cap), ("tsdf_trunc", self.tsdf_trunc)):
            _validate_scalar(name, value, 0.0, 1e12)
            if float(value) <= 0:
                raise ValueError(f"{name} must be finite and > 0, got {value}")
        _validate_scalar("gen_weight_cap", self.gen_weight_cap, 0.0, 1.0)
        if not (0.0 < float(self.gen_weight_cap) < 1.0):
            raise ValueError(f"gen_weight_cap must be finite and in (0, 1), got {self.gen_weight_cap}")
        self.tsdf = np.ones(self.dims, dtype=np.float32)
        self.tsdf_weight = np.zeros(self.dims, dtype=np.float32)
        self.weight = np.zeros(self.dims, dtype=np.float32)
        self.occ_pos = np.zeros(self.dims, dtype=np.float32)
        self.occ_neg = np.zeros(self.dims, dtype=np.float32)
        self.gen_occ = np.zeros(self.dims, dtype=np.float32)
        self.gen_carved_events: int = 0
        self.gen_initial_voxels: int = 0
        self.last_carve_rows: int = 0
        self.last_carve_truncated: bool = False
        self.last_integrate_status: str = "not_called"

    def world_to_idx(self, pts: np.ndarray) -> np.ndarray:
        # Round 2: compute in float, then clip to the int32 range before
        # casting, so large coordinates saturate instead of overflowing
        # int32 (which raised overflow warnings and wrapped). Positive
        # and negative infinity saturate per axis to the corresponding
        # extreme; NaN is handled separately below.
        pts_arr = _float_array("pts", pts)
        # Round 5: shape is validated, so a single 1-D point is a
        # defined ValueError, not an AxisError from the axis
        # reductions below.
        if pts_arr.ndim != 2 or pts_arr.shape[1] != 3:
            raise ValueError(f"pts must have shape (N, 3), got {pts_arr.shape}")
        # errstate: extreme coordinates overflow the division to
        # infinity, which the saturation below then handles; the
        # overflow RuntimeWarning is not part of the behaviour.
        with np.errstate(over="ignore", invalid="ignore", divide="ignore"):
            raw = np.floor((pts_arr - self.origin) / self.voxel_size)
        lo, hi = np.iinfo(np.int32).min, np.iinfo(np.int32).max
        raw = np.nan_to_num(raw, nan=0.0, posinf=float(hi), neginf=float(lo))
        idx = np.clip(raw, lo, hi).astype(np.int32)
        # Round 3, narrowed in round 4: a NaN coordinate must not map
        # to in-bounds index 0. Any point with a NaN coordinate gets
        # the sentinel on every axis, which in_bounds always rejects.
        # The mask is NaN only: positive and negative infinity keep
        # the per-axis saturation above and are NOT sentinel rows.
        nan_rows = np.isnan(pts_arr).any(axis=1)
        if np.any(nan_rows):
            idx[nan_rows, :] = NAN_IDX_SENTINEL
        return idx

    def box_bounds(self, bmin: np.ndarray, bmax: np.ndarray):
        """Half-open voxel bounds [i0, i1) covering [bmin, bmax].

        Finding 1: i0 = floor((bmin-origin)/voxel + 1e-9),
        i1 = ceil((bmax-origin)/voxel - 1e-9), i1 at least i0+1,
        both clipped to dims. The epsilon guards IEEE-754 cases
        such as 0.3/0.1 = 2.9999999999999996.
        """
        bmin = np.asarray(bmin, dtype=np.float64)
        bmax = np.asarray(bmax, dtype=np.float64)
        if bmin.shape != (3,) or bmax.shape != (3,) or not np.isfinite(bmin).all() or not np.isfinite(bmax).all():
            raise ValueError("box bounds must be finite arrays of shape (3,)")
        if np.any(bmax < bmin):
            raise ValueError(f"inverted box: bmin {bmin} above bmax {bmax}")
        # Round 3: clip in the float domain, per axis to [-1, dim + 1],
        # before any integer cast, so extreme coordinates or a tiny
        # voxel size (ratios up to infinity) have defined behaviour
        # with no overflow warning: the result is the same clipped
        # bounds the integer clip below would produce for finite cases.
        dims_f = np.array(self.dims, dtype=np.float64)
        with np.errstate(over="ignore", invalid="ignore", divide="ignore"):
            raw0 = np.floor((bmin - self.origin) / self.voxel_size + 1e-9)
            raw1 = np.ceil((bmax - self.origin) / self.voxel_size - 1e-9)
        raw0 = np.clip(np.nan_to_num(raw0, nan=0.0, posinf=1.0e18, neginf=-1.0e18), -1.0, dims_f + 1.0)
        raw1 = np.clip(np.nan_to_num(raw1, nan=0.0, posinf=1.0e18, neginf=-1.0e18), -1.0, dims_f + 1.0)
        i0 = raw0.astype(np.int64)
        i1 = raw1.astype(np.int64)
        i1 = np.maximum(i1, i0 + 1)
        i0 = np.clip(i0, 0, np.array(self.dims, dtype=np.int64))
        i1 = np.clip(i1, 0, np.array(self.dims, dtype=np.int64))
        # Edge case (audit M1): clipping can collapse a range to empty when
        # a box's surface face sits exactly on the lower grid boundary
        # (floor_slab: -0.2..0.0 with origin z=0; its top-face hits land in
        # voxel layer 0). Rescue ONLY that case: the axis collapsed, the
        # box's max face lies exactly on the clipped boundary index, and
        # that index is inside the grid. A box lying entirely below the
        # grid (max face below the boundary) or entirely above it stays
        # empty, as it should.
        collapsed = i1 <= i0
        if np.any(collapsed):
            dims_arr = np.array(self.dims, dtype=np.int64)
            with np.errstate(over="ignore", invalid="ignore", divide="ignore"):
                face = (bmax - self.origin) / self.voxel_size
            face = np.clip(np.nan_to_num(face, nan=0.0, posinf=1.0e18, neginf=-1.0e18), -1.0, np.array(self.dims, dtype=np.float64) + 1.0)
            rescue = collapsed & (np.abs(face - i0) <= 1e-6) & (i0 < dims_arr)
            i1 = np.where(rescue, np.minimum(dims_arr, i0 + 1), i1)
        return i0, i1

    def box_slice(self, bmin: np.ndarray, bmax: np.ndarray):
        """(i0, i1, slice tuple) for a box; the one place slices are built."""
        i0, i1 = self.box_bounds(bmin, bmax)
        sl = (slice(int(i0[0]), int(i1[0])), slice(int(i0[1]), int(i1[1])),
              slice(int(i0[2]), int(i1[2])))
        return i0, i1, sl

    def _fuse_tsdf(self, idx: np.ndarray, sdf_norm: np.ndarray):
        """Weighted TSDF fusion (audit H1). Each observation is a signed
        distance normalised to [-1, 1]; per call, a voxel's observations
        are averaged and fused with weight min(count, 2), the same
        per-visit increment cap as occ_pos."""
        if len(idx) == 0:
            return
        uniq, inv = np.unique(idx, axis=0, return_inverse=True)
        counts = np.bincount(inv).astype(np.float64)
        sdf_mean = np.bincount(inv, weights=sdf_norm) / counts
        w_inc = np.minimum(counts, 2.0)
        ix, iy, iz = uniq[:, 0], uniq[:, 1], uniq[:, 2]
        w_old = self.tsdf_weight[ix, iy, iz].astype(np.float64)
        self.tsdf[ix, iy, iz] = (
            (w_old * self.tsdf[ix, iy, iz] + w_inc * sdf_mean) / (w_old + w_inc)
        ).astype(np.float32)
        self.tsdf_weight[ix, iy, iz] = np.minimum(self.max_weight, w_old + w_inc)

    def in_bounds(self, idx: np.ndarray) -> np.ndarray:
        if len(idx) == 0:
            return np.zeros((0,), dtype=bool)
        return (
            (idx[:, 0] >= 0) & (idx[:, 0] < self.dims[0]) &
            (idx[:, 1] >= 0) & (idx[:, 1] < self.dims[1]) &
            (idx[:, 2] >= 0) & (idx[:, 2] < self.dims[2])
        )

    def add_generated_box(self, bmin: np.ndarray, bmax: np.ndarray):
        """Inject generated geometry only into voxels with no measured
        evidence (finding 4, Lesson 1): skip voxels where occ_pos > 0
        or weight > 0. Count only actually injected voxels."""
        i0, i1, sl = self.box_slice(bmin, bmax)
        measured = (self.occ_pos[sl] > 0) | (self.weight[sl] > 0)
        # Audit L3: count only voxels newly injected by this call (not
        # measured and not already generated), and accumulate the total.
        target = (~measured) & (self.gen_occ[sl] <= 0)
        count = int(target.sum())
        region = self.gen_occ[sl]
        region[target] = self.gen_weight_cap
        self.gen_occ[sl] = region
        self.gen_initial_voxels += count
        return count

    def integrate_rays(
        self,
        cam_pos: np.ndarray,
        hit_pts: np.ndarray,
        hit_normals: np.ndarray,
        pose_sigma: float = 0.20,
        buffered: bool = True,
        grazing_deg: float = 65.0,
        depth_sigmas: np.ndarray = None,
    ):
        """Integrate one batch of depth rays into the voxel world.

        cam_pos is the camera position, shape (3,). hit_pts and
        hit_normals are the per-ray endpoints and unit surface
        normals, both shape (N, 3); normals must be unit length.
        pose_sigma and grazing_deg bound the pose uncertainty and
        the grazing angle; depth_sigmas, when given, holds one
        per-ray depth standard deviation in [0, 10]. Rays are
        capped (count, range, aggregate carve and TSDF budgets) and
        non-finite rays are dropped. The outcome of the most recent
        call is recorded in last_integrate_status (one of
        not_called, started, empty_input, no_finite_rays,
        no_valid_rays, completed, error) with last_carve_rows and
        last_carve_truncated describing the carve work; invalid
        input raises ValueError and records "error".
        """
        # Round 6: the public entry point owns the status on raising
        # paths. The implementation records its own outcome on every
        # return path; any exception it raises is recorded here as
        # "error" before it propagates, so the status never sits at
        # "started" after a failed call.
        self.last_carve_rows = 0
        self.last_carve_truncated = False
        self.last_integrate_status = "started"
        try:
            self._integrate_rays_impl(cam_pos, hit_pts, hit_normals, pose_sigma, buffered, grazing_deg, depth_sigmas)
        except BaseException:
            # Round 7: BaseException paths (KeyboardInterrupt,
            # SystemExit) record "error" too, not only Exception.
            self.last_integrate_status = "error"
            raise

    def _integrate_rays_impl(
        self,
        cam_pos: np.ndarray,
        hit_pts: np.ndarray,
        hit_normals: np.ndarray,
        pose_sigma: float = 0.20,
        buffered: bool = True,
        grazing_deg: float = 65.0,
        depth_sigmas: np.ndarray = None,
    ):
        # Round 5: the recorded state describes the most recent call
        # on every exit path. It is reset here, at entry, before any
        # return or raise, so an early-return or raising call never
        # leaves the previous call's carve state behind.
        self.last_carve_rows = 0
        self.last_carve_truncated = False
        self.last_integrate_status = "started"
        # Round 6: camera and scalar validation runs BEFORE the
        # empty and all-nonfinite skip paths, so a skipped call has
        # still had its camera, pose_sigma and grazing_deg checked;
        # a bad value raises instead of being silently skipped.
        cam_pos = _float_array("cam_pos", cam_pos)
        if cam_pos.shape != (3,) or not np.isfinite(cam_pos).all():
            raise ValueError("cam_pos must be a finite array of shape (3,)")
        pose_sigma = _validate_scalar("pose_sigma", pose_sigma, 0.0, 10.0)
        grazing_deg = _validate_scalar("grazing_deg", grazing_deg, 0.0, 90.0)
        # Finding 5: early return on empty input. Round 5: the skip
        # is recorded in last_integrate_status, not silent.
        if hit_pts is None:
            # Round 7: a None hit array still validates depth_sigmas
            # (against zero rays) instead of skipping the check.
            if depth_sigmas is not None:
                try:
                    n_sig_none = len(depth_sigmas)
                except TypeError:
                    raise ValueError("depth_sigmas must be a sized sequence with one value per ray, not a scalar or generator")
                if n_sig_none != 0:
                    raise ValueError(f"depth_sigmas length {n_sig_none} does not match ray count 0")
            self.last_integrate_status = "empty_input"
            return
        try:
            n_hit = len(hit_pts)
        except TypeError:
            raise ValueError("hit_pts must be a sized sequence of (3,) points, not a scalar or generator")
        if n_hit == 0:
            if depth_sigmas is not None:
                try:
                    n_sig0 = len(depth_sigmas)
                except TypeError:
                    raise ValueError("depth_sigmas must be a sized sequence with one value per ray, not a scalar or generator")
                if n_sig0 != 0:
                    raise ValueError(f"depth_sigmas length {n_sig0} does not match ray count 0")
            self.last_integrate_status = "empty_input"
            return
        # Round 3: the ray count cap is checked on the raw input
        # length BEFORE any array conversion, so an oversized input
        # is rejected without allocating its converted form first.
        if n_hit > MAX_RAYS_PER_CALL:
            raise ValueError(f"ray count {n_hit} exceeds cap {MAX_RAYS_PER_CALL}")
        if hit_normals is not None:
            try:
                n_norm = len(hit_normals)
            except TypeError:
                raise ValueError("hit_normals must be a sized sequence of (3,) normals, not a scalar or generator")
            if n_norm != n_hit:
                raise ValueError("hit_pts and hit_normals must have the same length")
        hit_pts = _float_array("hit_pts", hit_pts)
        hit_normals = _float_array("hit_normals", hit_normals)
        if hit_pts.ndim != 2 or hit_pts.shape[1] != 3 or hit_normals.shape != hit_pts.shape:
            raise ValueError("hit_pts and hit_normals must both have shape (N, 3)")
        if len(hit_pts) > MAX_RAYS_PER_CALL:
            raise ValueError(f"ray count {len(hit_pts)} exceeds cap {MAX_RAYS_PER_CALL}")
        # Round 6: depth_sigmas is validated against the RAW ray
        # count here, before the all-nonfinite skip below, so a
        # skipped call has still had its depth input checked.
        # (Round 4: raw length before conversion; round 5: scalar or
        # generator is a defined ValueError, not a TypeError.)
        if depth_sigmas is not None:
            try:
                n_sig = len(depth_sigmas)
            except TypeError:
                raise ValueError("depth_sigmas must be a sized sequence with one value per ray, not a scalar or generator")
            if n_sig != len(hit_pts):
                raise ValueError(f"depth_sigmas length {n_sig} does not match ray count {len(hit_pts)}")
            depth_sigmas = _float_array("depth_sigmas", depth_sigmas)
            if depth_sigmas.shape != (len(hit_pts),) or not np.isfinite(depth_sigmas).all():
                raise ValueError("depth_sigmas must be finite with one value per ray")
            if np.any(depth_sigmas < 0.0) or np.any(depth_sigmas > 10.0):
                raise ValueError("depth_sigmas values must be in [0, 10]")
        finite = _finite_rows(hit_pts) & _finite_rows(hit_normals)
        if not np.any(finite):
            # Round 5: an all-nonfinite call is a recorded skip,
            # not a silent one.
            self.last_integrate_status = "no_finite_rays"
            return
        hit_pts, hit_normals = hit_pts[finite], hit_normals[finite]
        if depth_sigmas is not None:
            depth_sigmas = depth_sigmas[finite]
        # Round 7 (audit L2 priors): normals must be unit length.
        # A zero or non-unit normal silently skews the grazing
        # test, so it is a defined ValueError here.
        with np.errstate(over="ignore", invalid="ignore"):
            _norm_len = np.linalg.norm(hit_normals, axis=1)
        if np.any(np.abs(_norm_len - 1.0) > 1e-6):
            raise ValueError("hit_normals must be unit length (within 1e-6) for every finite ray")
        # Round 6/7: an extreme finite hit can overflow the
        # subtraction itself (hit at 1e308, camera at -1e308) as
        # well as the norm; both run under errstate, and the
        # resulting infinite distance is excluded by the valid
        # filter below. The overflow RuntimeWarning is not part of
        # the behaviour.
        with np.errstate(over="ignore", invalid="ignore"):
            vecs = hit_pts - cam_pos[None, :]
            dists = np.linalg.norm(vecs, axis=1)
        # Known prototype limitation (audit L5, stated in RESULTS.md):
        # hits within 0.25 m of the camera are discarded entirely,
        # endpoint included.
        valid = (dists > 0.25) & (dists <= MAX_RAY_RANGE_M) & np.isfinite(dists)
        if not np.any(valid):
            self.last_integrate_status = "no_valid_rays"
            return
        vecs, dists, hit_pts, hit_normals = (
            vecs[valid], dists[valid], hit_pts[valid], hit_normals[valid]
        )
        if depth_sigmas is not None:
            depth_sigmas = np.asarray(depth_sigmas)[valid]
        else:
            depth_sigmas = np.full(len(dists), 0.02)
        if len(dists) == 0:
            self.last_integrate_status = "no_valid_rays"
            return
        dirs = vecs / dists[:, None]
        # NOTE (finding 8): hit_normals here are ground-truth box normals
        # from the simulator (oracle normals). A real 360 depth system
        # must estimate normals from noisy depth. This is a known
        # prototype simplification, documented in RESULTS.md.
        cos_inc = np.abs(np.sum((-dirs) * hit_normals, axis=1))
        non_grazing = cos_inc >= np.cos(np.deg2rad(grazing_deg))

        # --- TSDF fusion (audit H1) ---
        # Sample every valid ray's segment within tsdf_trunc of its
        # endpoint, on both sides of the surface, plus the endpoint
        # itself (signed distance 0). The signed distance of a sample at
        # offset o from the endpoint is -o, normalised by tsdf_trunc.
        step_tsdf = 0.8 * self.voxel_size
        # Round 2: count the offsets arithmetically and cap the count
        # and the rays x offsets product BEFORE allocating any array.
        # Before this fix, a tiny voxel_size made arange allocate the
        # full uncapped array first (about 500 GB for voxel_size 1e-9
        # on a 50 m ray in the auditor's example).
        n_offs = _arange_count(-self.tsdf_trunc, self.tsdf_trunc, step_tsdf) + 1
        if n_offs > MAX_TSDF_OFFSETS:
            raise ValueError(f"TSDF offset count {n_offs} exceeds cap {MAX_TSDF_OFFSETS}; voxel_size {self.voxel_size} is too small for tsdf_trunc {self.tsdf_trunc}")
        if len(dists) * n_offs > MAX_TSDF_SAMPLES:
            raise ValueError(f"rays x TSDF offsets product {len(dists) * n_offs} exceeds cap {MAX_TSDF_SAMPLES}")
        offs = np.append(np.arange(-self.tsdf_trunc, self.tsdf_trunc, step_tsdf), 0.0)
        t_all = dists[:, None] + offs[None, :]
        pts_all = cam_pos[None, None, :] + t_all[:, :, None] * dirs[:, None, :]
        idx_all = self.world_to_idx(pts_all.reshape(-1, 3))
        sdf_all = np.tile(np.clip(-offs / self.tsdf_trunc, -1.0, 1.0), len(dists))
        keep = (t_all >= 0.0).reshape(-1) & self.in_bounds(idx_all)
        if np.any(keep):
            self._fuse_tsdf(idx_all[keep], sdf_all[keep])

        # Finding 8: per-ray margin combining pose and range noise in quadrature
        if buffered:
            margins = 2.0 * np.hypot(pose_sigma, depth_sigmas) + 0.5 * self.voxel_size
        else:
            margins = np.full(len(dists), 0.5 * self.voxel_size)
        step = 0.8 * self.voxel_size

        # --- A. Free-space carving ---
        # Known prototype limitation (audit L5, stated in RESULTS.md):
        # carving point-samples the ray at 0.8 voxel steps, so a ray
        # clipping a voxel corner with a shorter chord can skip it.
        # Carve truncation semantics (round 4): rays are processed in
        # input order against the aggregate budget. When the budget
        # runs out, the current ray is carved only up to the remaining
        # budget and later rays are not carved at all in this call;
        # the result therefore depends on ray order when the budget
        # binds. Truncation is not silent: last_carve_truncated is set
        # and a UserWarning is issued.
        carve_budget = MAX_CARVE_ROWS_TOTAL
        carve_warned = False
        carve_mask = non_grazing if buffered else np.ones(len(dists), dtype=bool)
        carve_ends = dists - margins
        active_c = np.where(carve_mask & (carve_ends > 0.25))[0]
        if len(active_c) > 0:
            per_ray_unique = []
            for r in active_c:
                # Round 2: count steps arithmetically, cap the count,
                # then allocate only the capped range. The previous
                # code allocated the full arange and sliced it after.
                # Round 3: aggregate budget across all rays in this
                # call. Per-ray caps alone allowed 100k rays x 2000
                # steps = 200M rows (about 2.4 GB); the total is now
                # capped and later rays are skipped once it is spent.
                full_steps = _count_capped(0.25, float(carve_ends[r]), step, MAX_CARVE_STEPS_PER_RAY)
                if full_steps <= 0:
                    continue
                if carve_budget <= 0:
                    self.last_carve_truncated = True
                    if not carve_warned:
                        warnings.warn("carve truncated: aggregate row budget MAX_CARVE_ROWS_TOTAL exhausted; remaining rays in this call are not carved (rays are processed in input order)", UserWarning, stacklevel=2)
                        carve_warned = True
                    break
                n_steps = min(full_steps, carve_budget)
                if n_steps < full_steps:
                    self.last_carve_truncated = True
                    if not carve_warned:
                        warnings.warn("carve truncated: aggregate row budget MAX_CARVE_ROWS_TOTAL reached; this ray is carved only up to the remaining budget and later rays are not carved (rays are processed in input order)", UserWarning, stacklevel=2)
                        carve_warned = True
                carve_budget -= n_steps
                self.last_carve_rows += n_steps
                pts = cam_pos[None, :] + (0.25 + step * np.arange(n_steps))[:, None] * dirs[r][None, :]
                if len(pts) == 0:
                    continue
                idx_r = self.world_to_idx(pts)
                if len(idx_r) == 0:
                    continue
                # Finding 7: deduplicate indices per ray, so one ray
                # cannot count the same voxel twice, while distinct
                # rays hitting the same voxel still each count.
                idx_r = np.unique(idx_r, axis=0)
                per_ray_unique.append(idx_r)
            if len(per_ray_unique) > 0:
                idx_cat = np.vstack(per_ray_unique)
                idx_cat = idx_cat[self.in_bounds(idx_cat)]
                if len(idx_cat) > 0:
                    uniq_idx, counts = np.unique(idx_cat, axis=0, return_counts=True)
                    ix, iy, iz = uniq_idx[:, 0], uniq_idx[:, 1], uniq_idx[:, 2]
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
            # Audit L4: occ_pos and weight take the SAME per-visit
            # increment, capped at 2.0, so the two evidence stores mean
            # the same thing per visit. (TSDF fusion lives in _fuse_tsdf,
            # fed by the ray-segment samples above; audit H1.)
            w_inc = np.minimum(w_add, 2.0)
            self.occ_pos[ix, iy, iz] = np.minimum(
                self.log_odds_cap, self.occ_pos[ix, iy, iz] + w_inc
            )
            w_old = self.weight[ix, iy, iz]
            self.weight[ix, iy, iz] = np.minimum(self.max_weight, w_old + w_inc)
            gen_ov = self.gen_occ[ix, iy, iz] > 0
            if np.any(gen_ov):
                self.gen_carved_events += int(gen_ov.sum())
                self.gen_occ[ix[gen_ov], iy[gen_ov], iz[gen_ov]] = 0.0
        # Round 6: "completed" is recorded only here, at the actual
        # end of the call, after the endpoint section has run.
        self.last_integrate_status = "completed"


@dataclass
class BoxElement:
    name: str
    bmin: np.ndarray
    bmax: np.ndarray
    present_days: Tuple[int, ...]

    def __post_init__(self):
        if not isinstance(self.name, str) or not self.name:
            raise ValueError("BoxElement name must be a non-empty string")
        bmin = _float_array("bmin", self.bmin)
        bmax = _float_array("bmax", self.bmax)
        if bmin.shape != (3,) or bmax.shape != (3,) or not np.isfinite(bmin).all() or not np.isfinite(bmax).all():
            raise ValueError("BoxElement bounds must be finite arrays of shape (3,)")
        if np.any(bmax < bmin):
            raise ValueError(f"inverted BoxElement box: {self.name}")
        self.bmin, self.bmax = bmin, bmax


def ray_box_intersect(origin: np.ndarray, dirs: np.ndarray, boxes: List[BoxElement], day: int):
    """Finding 3: normalized dirs, parallel axes handled with inf,
    explicit miss outside the slab on a parallel axis, normals from
    non-parallel axes only.
    Audit L1: there is no minimum-range cutoff. A ray entering a box
    any positive distance away hits its entry face, and a ray starting
    inside a box hits its exit face (with the exit face's normal)."""
    # Round 3: count caps and the rays x boxes product cap are checked
    # on the raw input lengths BEFORE any array conversion, so an
    # oversized input is rejected without allocating its converted
    # form, and the intersection loops' total work is bounded.
    try:
        n_boxes, n_dirs = len(boxes), len(dirs)
    except TypeError:
        raise ValueError("boxes and dirs must be sized sequences, not scalars or generators")
    if n_boxes > MAX_BOXES:
        raise ValueError(f"box count {n_boxes} exceeds cap {MAX_BOXES}")
    if n_dirs > MAX_RAYS_PER_CALL:
        raise ValueError(f"ray count {n_dirs} exceeds cap {MAX_RAYS_PER_CALL}")
    if n_dirs * n_boxes > MAX_RAY_BOX_PAIRS:
        raise ValueError(f"rays x boxes product {n_dirs * n_boxes} exceeds cap {MAX_RAY_BOX_PAIRS}")
    active = [b for b in boxes if day in b.present_days]
    dirs = np.asarray(dirs, dtype=np.float64)
    if dirs.ndim != 2 or dirs.shape[1] != 3:
        raise ValueError("dirs must have shape (N, 3)")
    origin_arr = np.asarray(origin, dtype=np.float64)
    if origin_arr.shape != (3,) or not np.isfinite(origin_arr).all():
        raise ValueError("origin must be a finite array of shape (3,)")
    finite = _finite_rows(dirs)
    if not np.any(finite):
        return np.zeros((0, 3)), np.zeros((0, 3)), np.zeros((0, 3)), np.zeros((0,))
    dirs = dirs[finite]
    norms = np.linalg.norm(dirs, axis=1, keepdims=True)
    norms = np.where(norms == 0, 1.0, norms)
    dirs = dirs / norms
    origin = np.asarray(origin, dtype=np.float64)
    best_t = np.full(len(dirs), np.inf, dtype=np.float64)
    best_n = np.zeros((len(dirs), 3), dtype=np.float64)
    eps = 1e-9
    parallel = np.abs(dirs) <= 1e-12
    with np.errstate(divide="ignore", invalid="ignore"):
        inv_d = np.where(parallel, 0.0, 1.0 / np.where(parallel, 1.0, dirs))
        for b in active:
            # Parallel axis: origin outside slab -> miss for that ray
            outside = np.any(parallel & ((origin[None, :] < b.bmin[None, :]) | (origin[None, :] > b.bmax[None, :])), axis=1)
            t1 = (b.bmin[None, :] - origin[None, :]) * inv_d
            t2 = (b.bmax[None, :] - origin[None, :]) * inv_d
            # For parallel axes set -inf/+inf
            t1 = np.where(parallel, -np.inf, t1)
            t2 = np.where(parallel, np.inf, t2)
            tmin, tmax = np.minimum(t1, t2), np.maximum(t1, t2)
            t_enter, t_exit = np.max(tmin, axis=1), np.min(tmax, axis=1)
            enter_ok = (~outside) & (t_exit >= t_enter) & (t_enter > eps)
            inside_ok = (~outside) & (t_enter <= eps) & (t_exit > eps)
            cand = np.where(enter_ok, t_enter, np.where(inside_ok, t_exit, np.inf))
            hit = cand < best_t
            if np.any(hit):
                best_t[hit] = cand[hit]
                # Entry hit: normal from the entry axis (argmax of tmin,
                # never a parallel axis, whose tmin is -inf), facing
                # against the ray. Inside hit: normal from the exit axis
                # (argmin of tmax), facing along the ray.
                is_inside = inside_ok[hit]
                axis = np.where(is_inside,
                                  np.argmin(tmax[hit], axis=1),
                                  np.argmax(tmin[hit], axis=1))
                normals = np.zeros((int(hit.sum()), 3))
                hit_dirs = dirs[hit]
                rows = np.arange(int(hit.sum()))
                signs = np.where(is_inside,
                                 np.sign(hit_dirs[rows, axis]),
                                 -np.sign(hit_dirs[rows, axis]))
                normals[rows, axis] = signs
                best_n[hit] = normals
    valid = np.isfinite(best_t)
    return origin[None, :] + best_t[valid, None] * dirs[valid], best_n[valid], dirs[valid], best_t[valid]


def sample_360_dirs(n_az=120, n_el=45) -> np.ndarray:
    """Finding 9: uniform solid-angle sampling (uniform in sin(el))
    within the elevation band, denser defaults."""
    if int(n_az) != n_az or int(n_el) != n_el or int(n_az) <= 0 or int(n_el) <= 0:
        raise ValueError("n_az and n_el must be positive integers")
    if int(n_az) * int(n_el) > MAX_SAMPLE_DIRECTIONS:
        raise ValueError(f"sample direction count {int(n_az) * int(n_el)} exceeds cap {MAX_SAMPLE_DIRECTIONS}")
    az = np.linspace(0, 2 * np.pi, n_az, endpoint=False)
    el_min, el_max = -np.deg2rad(70), np.deg2rad(65)
    sin_el = np.linspace(np.sin(el_min), np.sin(el_max), n_el)
    el = np.arcsin(np.clip(sin_el, -1.0, 1.0))
    az_g, el_g = np.meshgrid(az, el)
    return np.stack([
        (np.cos(el_g) * np.cos(az_g)).ravel(),
        (np.cos(el_g) * np.sin(az_g)).ravel(),
        np.sin(el_g).ravel(),
    ], axis=1)


def elem_metrics(w: VoxelWorld, elem: BoxElement):
    """Finding 4: surface-shell scoring only. Interior voxels are
    excluded entirely. obs uses the same thresholds as the ratios
    (pos >= 1.0, neg >= 2.0). Audit M4: cont_r uses the same
    neg > pos condition as neg_r, so a voxel counts as contradicted
    only when negative evidence actually beats positive evidence."""
    i0, i1, sl = w.box_slice(elem.bmin, elem.bmax)
    pos_full = w.occ_pos[sl]
    neg_full = w.occ_neg[sl]
    shape = pos_full.shape
    if any(s == 0 for s in shape):
        return 0.0, 0.0, 0.0, 0.0
    # Shell mask: any coordinate on the outer boundary
    shell = np.zeros(shape, dtype=bool)
    shell[0, :, :] = True; shell[-1, :, :] = True
    shell[:, 0, :] = True; shell[:, -1, :] = True
    shell[:, :, 0] = True; shell[:, :, -1] = True
    pos = pos_full[shell]
    neg = neg_full[shell]
    obs = (pos >= 1.0) | (neg >= 2.0)
    n_obs = int(obs.sum())
    n_shell = int(shell.sum())
    if n_obs == 0:
        return 0.0, 0.0, 0.0, 0.0
    pos_r = float((pos >= 1.0).sum()) / n_obs
    neg_r = float(((neg >= 2.0) & (neg > pos)).sum()) / n_obs
    cont_r = float(((pos >= 1.0) & (neg >= 2.0) & (neg > pos)).sum()) / n_obs
    obs_f = float(n_obs) / max(1, n_shell)
    return pos_r, neg_r, cont_r, obs_f


def classify_element(w: VoxelWorld, elem: BoxElement) -> str:
    pos_r, neg_r, cont_r, obs_f = elem_metrics(w, elem)
    if obs_f < 0.05:
        return "unobserved"
    if cont_r >= 0.35:
        return "contradicted"
    return "present" if pos_r >= 0.45 else "absent"


def B(name, lo, hi, days):
    return BoxElement(name, np.array(lo, dtype=np.float64),
                      np.array(hi, dtype=np.float64), tuple(days))

GEO_ONLY = [
    B("floor_geo", (-0.5, -0.5, -0.2), (12.5, 8.5, 0.0), (1, 2, 3)),
    B("north_wall", (-0.1, 7.9, 0.0), (12.1, 8.1, 3.0), (1, 2, 3)),
    B("south_wall", (-0.1, -0.1, 0.0), (12.1, 0.1, 3.0), (1, 2, 3)),
    B("west_wall", (-0.1, -0.1, 0.0), (0.1, 8.1, 3.0), (1, 2, 3)),
    B("east_wall", (11.9, -0.1, 0.0), (12.1, 8.1, 3.0), (1, 2, 3)),
    B("closet_west", (8.95, 6.0, 0.0), (9.10, 8.0, 3.0), (1, 2, 3)),
]

ELEMENTS = [
    B("partition_wall", (5.95, 0.1, 0.0), (6.10, 7.9, 3.0), (1, 2, 3)),
    B("hoarding", (1.95, 3.95, 0.0), (2.10, 6.05, 2.4), (1,)),
    B("new_office_wall", (8.95, 0.1, 0.0), (9.10, 4.0, 3.0), (2, 3)),
    B("column_1", (3.8, 1.8, 0.0), (4.2, 2.2, 3.0), (1, 2, 3)),
    B("column_2", (7.8, 5.8, 0.0), (8.2, 6.2, 3.0), (1, 2, 3)),
    B("mep_duct_1", (0.1, 3.3, 2.5), (11.9, 3.7, 2.8), (2, 3)),
    B("closet_front_door", (9.0, 5.95, 0.0), (12.0, 6.10, 3.0), (1, 2, 3)),
    B("floor_slab", (0.0, 0.0, -0.2), (12.0, 8.0, 0.0), (1, 2, 3)),
    B("unobs_panel_1", (10.0, 7.50, 0.8), (11.0, 7.65, 1.8), (1, 2, 3)),
    B("unobs_pipe_2", (9.3, 7.0, 2.2), (11.5, 7.15, 2.35), (1, 2, 3)),
]
ELEM = {e.name: e for e in ELEMENTS}
ALL_BOXES = GEO_ONLY + ELEMENTS

# Finding 10: single source of truth for the hallucinated wall in Q3
HALLUCINATED_WALL = B("hallucinated_wall", (2.0, 5.18, 0.0), (4.0, 5.33, 2.6), ())

STATIONS = [
    (1.5, 1.5), (3.0, 4.5), (4.5, 1.5), (7.5, 1.5), (8.3, 4.5),
    (10.8, 3.0), (2.0, 6.9), (4.2, 6.9), (7.6, 6.9), (10.8, 5.0),
]
DIRS = sample_360_dirs()

ORIGIN = np.zeros(3)
DIMS = (120, 80, 30)


def observe_day(world, day, shift, noise_base, buffered, pose_sigma=0.20, seed=0, yaw_deg=0.0):
    rng = np.random.default_rng(seed)
    shift = np.array(shift, dtype=np.float64)
    centre = np.array([6.0, 4.0, 0.0])
    yaw = np.deg2rad(yaw_deg)
    cos_y, sin_y = np.cos(yaw), np.sin(yaw)
    for sx, sy in STATIONS:
        cam = np.array([sx, sy, 1.6])
        hits, normals, dirs, best_t = ray_box_intersect(cam, DIRS, ALL_BOXES, day)
        if len(hits) == 0:
            continue
        cos_inc = np.abs(np.sum((-dirs) * normals, axis=1))
        sigma = np.minimum(noise_base / np.maximum(cos_inc, 0.15), 0.20)
        # Finding 6: noise on scalar range, clamped to >= 0.05 m
        noisy_t = np.maximum(0.05, best_t + rng.normal(0.0, sigma))
        hits = cam[None, :] + dirs * noisy_t[:, None]
        cam_use = cam.copy()
        if yaw_deg != 0.0:
            # Rotate hits and camera around scene centre in XY (finding 8 rotational case)
            for arr in (hits,):
                xy = arr[:, :2] - centre[:2]
                arr[:, 0] = centre[0] + cos_y * xy[:, 0] - sin_y * xy[:, 1]
                arr[:, 1] = centre[1] + sin_y * xy[:, 0] + cos_y * xy[:, 1]
            xy = cam_use[:2] - centre[:2]
            cam_use = cam_use.copy()
            cam_use[0] = centre[0] + cos_y * xy[0] - sin_y * xy[1]
            cam_use[1] = centre[1] + sin_y * xy[0] + cos_y * xy[1]
            # Normals rotate too
            nxy = normals[:, :2].copy()
            normals = normals.copy()
            normals[:, 0] = cos_y * nxy[:, 0] - sin_y * nxy[:, 1]
            normals[:, 1] = sin_y * nxy[:, 0] + cos_y * nxy[:, 1]
        world.integrate_rays(cam_use + shift, hits + shift[None, :], normals,
                             pose_sigma=pose_sigma, buffered=buffered, depth_sigmas=sigma)


def new_world():
    return VoxelWorld(origin=ORIGIN.copy(), dims=DIMS)


def q1(n_trials=500):
    """Finding 2: Bessel correction (ddof=1) and many Monte Carlo trials.
    Skeleton number is a stated synthetic post-alignment residual model
    (5 cm/axis), not a fitted alignment."""
    if int(n_trials) != n_trials or int(n_trials) <= 0 or int(n_trials) > 10000:
        raise ValueError("n_trials must be a positive integer no greater than 10000")
    markers = np.array([[2, 2], [4, 6], [6, 2], [8, 6], [10, 2], [10, 6]], dtype=float)
    raw_sq, rep_sq_unbiased, skel_sq = [], [], []
    rng_master = np.random.default_rng(7)
    for trial in range(n_trials):
        rng = np.random.default_rng(rng_master.integers(0, 2**31 - 1))
        raw_err, rep_dev, skel_err = [], [], []
        for wk in range(3):
            bias = rng.normal(0, 0.07, 2)
            est = markers + bias[None, :] + rng.normal(0, 0.10, markers.shape)
            raw_err.append(est - markers)
            rep_dev.append(est)
            skel = markers + rng.normal(0, 0.05, markers.shape)
            skel_err.append(skel - markers)
        raw = np.vstack(raw_err)
        raw_sq.append(np.sum(raw ** 2, axis=1))
        rep = np.stack(rep_dev)  # walks x markers x 2
        dev = rep - rep.mean(axis=0)
        # Unbiased: sum of squared deviations divided by (walks-1) per marker
        # Squared distance per walk-marker, summed, divided by ((W-1)*M) gives
        # an unbiased estimate of expected squared distance scaled accordingly:
        # E[sum_w dev^2] per marker = (W-1)/W * W * var_dist where var_dist is
        # per-walk squared-distance expectation, so unbiased RMSE^2 =
        # sum(dev^2) / ((W-1)*M)
        rep_sq_unbiased.append(np.sum(dev ** 2) / ((3 - 1) * len(markers)))
        sk = np.vstack(skel_err)
        skel_sq.append(np.sum(sk ** 2, axis=1))
    raw_rmse = float(np.sqrt(np.mean(np.concatenate(raw_sq))))
    rep_rmse = float(np.sqrt(np.mean(rep_sq_unbiased)))
    skel_rmse = float(np.sqrt(np.mean(np.concatenate(skel_sq))))
    print(f"Q1 raw floorplan-anchored RMSE: {raw_rmse * 100:.1f} cm")
    print(f"Q1 inter-walk repeatability (spread around per-marker mean, Bessel-corrected, {n_trials} trials): {rep_rmse * 100:.1f} cm")
    print(f"Q1 skeleton-aligned RMSE (stated synthetic post-alignment residual model, 5 cm/axis, not a fitted alignment): {skel_rmse * 100:.1f} cm  -> LoD floor ~ {2 * skel_rmse * 100:.1f} cm")


def _report_q2(label, w):
    p = elem_metrics(w, ELEM["partition_wall"])
    n = elem_metrics(w, ELEM["new_office_wall"])
    h = elem_metrics(w, ELEM["hoarding"])
    print(f"Q2 {label}: real partition falsely contradicted {p[2] * 100:.1f}% of observed voxels | "
          f"new wall support (pos|obs) {n[0] * 100:.1f}% | "
          f"removed hoarding carved evidence (neg|obs) {h[1] * 100:.1f}%")


def q2():
    shift = (0.141, 0.141, 0.0)
    for label, buffered in (("naive", False), ("buffered+grazing-gated", True)):
        w = new_world()
        observe_day(w, 1, (0, 0, 0), 0.010, buffered, seed=11)
        observe_day(w, 2, shift, 0.020, buffered, seed=12)
        _report_q2(label, w)
    # Finding 8: rotational-error case (1.5 degree yaw on day 2, buffered)
    w = new_world()
    observe_day(w, 1, (0, 0, 0), 0.010, True, seed=11)
    observe_day(w, 2, shift, 0.020, True, seed=12, yaw_deg=1.5)
    _report_q2("rotational (1.5 deg yaw, buffered+grazing-gated)", w)


def q3():
    w = new_world()
    observe_day(w, 1, (0, 0, 0), 0.010, True, seed=21)
    # Snapshot pre-existing measured evidence inside the hallucinated
    # volume (Lesson 1 audit exclusion), with its composition so the
    # excluded count is auditable (audit M3): at/above the 1.0 threshold,
    # sub-threshold positive (0 < occ_pos < 1.0), and weight-only
    # (weight > 0 with occ_pos == 0; expected 0, because the endpoint
    # update always writes occ_pos and weight together).
    i0_pre, i1_pre, sl_pre = w.box_slice(HALLUCINATED_WALL.bmin, HALLUCINATED_WALL.bmax)
    pre_pos_mask = (w.occ_pos[sl_pre] >= 1.0).copy()
    pre_sub_mask = ((w.occ_pos[sl_pre] > 0) & (w.occ_pos[sl_pre] < 1.0)).copy()
    pre_wonly_mask = ((w.weight[sl_pre] > 0) & (w.occ_pos[sl_pre] <= 0)).copy()
    w.add_generated_box(HALLUCINATED_WALL.bmin, HALLUCINATED_WALL.bmax)
    initial = w.gen_initial_voxels
    observe_day(w, 2, (0.141, 0.141, 0.0), 0.020, True, seed=22)
    # Audit L3: remaining is counted inside the hallucinated volume,
    # not grid-wide, so the accounting holds with other injections.
    remaining = int((w.gen_occ[sl_pre] > 0).sum())
    pos_now = (w.occ_pos[sl_pre] >= 1.0)
    # Exclude pre-existing day-1 measurements from the contamination count
    pos_inside = int((pos_now & ~pre_pos_mask).sum())
    pos_pre = int(pre_pos_mask.sum())
    print(f"Q3 generated voxels injected: {initial} | carved/deleted by day-2 real rays: "
          f"{initial - remaining} ({(initial - remaining) / max(1, initial) * 100:.1f}%) | "
          f"still remaining: {remaining} | generated voxels cleared (correction events): {w.gen_carved_events} | "
          f"measured positive hits inside hallucinated volume (excluding pre-existing day-1 measurements): {pos_inside} | "
          f"pre-existing day-1 positive voxels inside volume (excluded from injection and from audit): {pos_pre} | "
          f"excluded at injection: {pos_pre + int(pre_sub_mask.sum()) + int(pre_wonly_mask.sum())} "
          f"({pos_pre} at/above threshold, {int(pre_sub_mask.sum())} sub-threshold positive, {int(pre_wonly_mask.sum())} weight-only)")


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
