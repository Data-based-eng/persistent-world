"""Physics step: settle and stability bake for world objects.

A fused persistent world holds box-shaped elements (a partition, a crate, a
cabinet) at measured positions. This module checks that those elements are
physically plausible: each object is given a material preset from
physika-adapter, dropped a short distance onto a floor in headless Blender
through the adapter's Blender route, and baked with the Physika engine. The
report measures, per object, how far it moved sideways, how far it fell, and
whether its final height matches the resting height for its size. An object
that ends far from where the world placed it, or floating or sunk relative
to its resting height, is reported unstable.

    python physics_settle.py -o physics-out --frames 48

Outputs in the output folder: rigid.baked.blend, rigid_report.json, and
settle_result.json (per-object start and final positions, displacement,
stability, and measured seconds).

Requires the physics extra (Python 3.10 to 3.13) and a Blender profile with
the Physika extension installed.
"""
import argparse
import json
import math
import sys
import time
from dataclasses import dataclass
from pathlib import Path

MAX_OBJECTS = 64
MAX_FRAMES = 480
# An object counts as stable when it stays within this distance, in metres,
# of its placed sideways position and of its resting height.
STABLE_TOLERANCE_M = 0.05


@dataclass(frozen=True)
class WorldObject:
    """One box-shaped world element: size and centre in metres, material
    preset name from physika-adapter (concrete, brick, glass, wood, steel,
    cloth)."""

    name: str
    size: tuple
    location: tuple
    material: str = "concrete"

    def __post_init__(self):
        if not isinstance(self.name, str) or not self.name:
            raise ValueError("WorldObject name must be a non-empty string")
        for field in ("size", "location"):
            values = getattr(self, field)
            if len(values) != 3 or not all(
                isinstance(v, (int, float)) and not isinstance(v, bool)
                and math.isfinite(v) for v in values
            ):
                raise ValueError(f"{self.name}: {field} must be 3 finite numbers")
        if any(v <= 0 for v in self.size):
            raise ValueError(f"{self.name}: size entries must be positive")

    @property
    def volume_m3(self) -> float:
        return float(self.size[0] * self.size[1] * self.size[2])

    @property
    def resting_z(self) -> float:
        """Centre height when the box rests flat on the floor (z = 0)."""
        return self.size[2] / 2.0


def default_world_objects(drop_m: float = 0.05) -> list:
    """A small fused-world scene: four elements resting just above the
    floor, so the bake measures a short settle rather than a fall."""
    specs = [
        ("ConcreteBlock", (1.0, 0.5, 0.5), -1.4, "concrete"),
        ("WoodCrate", (0.6, 0.6, 0.6), -0.2, "wood"),
        ("BrickStack", (0.8, 0.4, 0.4), 0.9, "brick"),
        ("SteelCabinet", (0.5, 0.5, 1.0), 1.9, "steel"),
    ]
    return [
        WorldObject(name, size, (x, 0.0, size[2] / 2.0 + drop_m), material)
        for name, size, x, material in specs
    ]


def settle_world_objects(objects=None, output="physics-out", frames: int = 48) -> dict:
    """Bake the settle of world objects and measure stability.

    Returns a report dict with per-object measurements, the stable count,
    the largest sideways displacement in metres, and measured seconds.
    """
    from physika_adapter import blender, preset

    if objects is None:
        objects = default_world_objects()
    objects = list(objects)
    if not objects:
        raise ValueError("at least one world object is required")
    if len(objects) > MAX_OBJECTS:
        raise ValueError(f"object count {len(objects)} exceeds cap {MAX_OBJECTS}")
    names = [obj.name for obj in objects]
    if len(set(names)) != len(names):
        raise ValueError(f"object names must be unique, got {names}")
    if not isinstance(frames, int) or isinstance(frames, bool) \
            or not 1 <= frames <= MAX_FRAMES:
        raise ValueError(f"frames must be an integer in [1, {MAX_FRAMES}]")

    bake_objects = []
    presets = {}
    for obj in objects:
        p = preset(obj.material)  # raises ValueError on an unknown preset
        presets[obj.name] = p
        bake_objects.append({
            "kind": "box",
            "name": obj.name,
            "size": tuple(obj.size),
            "location": tuple(obj.location),
            "mass": p.mass_for_volume(obj.volume_m3),
        })

    out = Path(output)
    out.mkdir(parents=True, exist_ok=True)
    start = time.perf_counter()
    report = blender.bake_rigid(bake_objects, out, frames=frames)
    final_locations = report["final_locations"]

    measured = {}
    for obj in objects:
        final = final_locations[obj.name]
        sideways = math.hypot(final[0] - obj.location[0],
                              final[1] - obj.location[1])
        height_error = abs(final[2] - obj.resting_z)
        p = presets[obj.name]
        measured[obj.name] = {
            "material": obj.material,
            "density_kg_m3": p.density,
            "friction": p.friction,
            "mass_kg": round(p.mass_for_volume(obj.volume_m3), 3),
            "size_m": [float(v) for v in obj.size],
            "start_location": [float(v) for v in obj.location],
            "final_location": [float(v) for v in final],
            "resting_z_m": obj.resting_z,
            "sideways_displacement_m": round(sideways, 4),
            "drop_m": round(obj.location[2] - final[2], 4),
            "height_error_m": round(height_error, 4),
            "stable": sideways <= STABLE_TOLERANCE_M
                      and height_error <= STABLE_TOLERANCE_M,
        }

    stable_count = sum(1 for m in measured.values() if m["stable"])
    result = {
        "route": report.get("route", "blender-rigid"),
        "frames": frames,
        "objects": measured,
        "stable_count": stable_count,
        "object_count": len(objects),
        "all_stable": stable_count == len(objects),
        "max_sideways_displacement_m": max(
            m["sideways_displacement_m"] for m in measured.values()),
        "blend": report["blend"],
        "seconds": time.perf_counter() - start,
    }
    (out / "settle_result.json").write_text(json.dumps(result, indent=1))
    return result


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("-o", "--output", default="physics-out")
    ap.add_argument("--frames", type=int, default=48)
    args = ap.parse_args(argv)
    print(json.dumps(settle_world_objects(output=args.output,
                                          frames=args.frames), indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
