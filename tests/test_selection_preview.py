"""Pixel witnesses must show the same selected points as the numerical calculation."""
import io
import numpy as np
import pytest
from PIL import Image
from pyrualean.evidence import region_statistics
from pyrualean.selection_preview import selection_pixels, evidence_montage


def test_pixel_witness_uses_mask_depth_and_rgb_filters_with_exact_count():
    world = np.tile([1., 2., .85], (4, 4, 1)); world[3, 3, 2] = 1.1
    rgb = np.tile(np.array([10, 20, 30], dtype=np.uint8), (4, 4, 1))
    mask = np.zeros((4, 4), dtype=bool)
    for row, col in [(0, 1), (2, 2), (3, 3)]:
        mask[row, col] = True; rgb[row, col] = [180, 20, 30]
    filters = {"z_range": [.8, 1.0], "rgb_min": [100, 0, 0]}
    stats = region_statistics(world, [0, 4], [0, 4], [0, 0, 0], rgb=rgb, filters=filters, mask=mask)
    record = {"sample_id": "r1", "camera": "agentview", "step": 7, **stats}
    crop, selected = selection_pixels(rgb, world, record, mask)
    assert selected.nonzero()[0].tolist() == [0, 2]
    assert selected.nonzero()[1].tolist() == [1, 2]
    assert np.array_equal(crop, rgb) and record["valid_pixels"] == 2
    png = evidence_montage([record], lambda row: (rgb, world, mask))
    assert Image.open(io.BytesIO(png)).size == (400, 250)
    with pytest.raises(ValueError, match="count differs"):
        selection_pixels(rgb, world, {**record, "valid_pixels": 3}, mask)
    with pytest.raises(ValueError, match="align"):
        selection_pixels(rgb, world, record, np.ones((2, 2), bool))
