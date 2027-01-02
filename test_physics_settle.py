"""Integration test for the Physika settle and stability bake.

Needs the physics extra installed (pip install -e ".[physics]", Python
3.10 to 3.13) and a Blender profile with the Physika extension. Run:

    python -m pytest test_physics_settle.py -v
"""
from pathlib import Path

import pytest

pytest.importorskip(
    "physika_adapter",
    reason='physics extra not installed (pip install -e ".[physics]")',
)


def test_world_objects_settle_stably(tmp_path):
    from physics_settle import STABLE_TOLERANCE_M, settle_world_objects

    result = settle_world_objects(output=tmp_path, frames=48)

    blend = Path(result["blend"])
    assert blend.exists() and blend.stat().st_size > 0
    assert (tmp_path / "settle_result.json").exists()
    assert result["object_count"] == 4
    assert result["all_stable"], result
    assert result["stable_count"] == 4
    assert result["max_sideways_displacement_m"] <= STABLE_TOLERANCE_M
    for name, measured in result["objects"].items():
        # Each object was placed 0.05 m above its resting height, so a real
        # bake must show a measured drop of about that size, ending at the
        # resting height for its box.
        assert 0.01 < measured["drop_m"] < 0.10, (name, measured)
        assert measured["height_error_m"] <= STABLE_TOLERANCE_M, (name, measured)
        assert measured["mass_kg"] > 0, (name, measured)


def test_unknown_material_is_rejected(tmp_path):
    from physics_settle import WorldObject, settle_world_objects

    bad = [WorldObject("Mystery", (0.5, 0.5, 0.5), (0.0, 0.0, 0.3), "unobtainium")]
    with pytest.raises(ValueError):
        settle_world_objects(bad, output=tmp_path, frames=12)
