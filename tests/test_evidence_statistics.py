"""Numerical evidence is a frame-local data summary, never an object-state label."""
import numpy as np
import pytest
from pyrualean.evidence import region_statistics


def test_statistics_preserve_units_and_record_extreme_witness():
    world=np.array([[[1,2,3],[3,4,5]],[[5,6,7],[7,8,9]]],dtype=float)
    r=region_statistics(world,[0,2],[0,2],[3,3,5])
    assert r["axis_quantiles_xyz_m"]["p50"]==[4,5,6]
    assert r["axis_min_max_xyz_m"]==[[1,2,3],[7,8,9]]
    assert r["surface_median_minus_eef_xyz_m"]==[1,2,1]
    assert r["max_z_sample"]=={"pixel_rc":[1,1],"xyz_m":[7,8,9]}
    assert r["valid_pixels"]==r["region_pixels"]==4


def test_invalid_depth_and_clipping_are_explicit():
    world=np.array([[[0,0,0],[1,2,3]],[[np.nan,4,5],[5,6,7]]])
    r=region_statistics(world,[-4,2],[0,9],[1,1,1])
    assert r["clipped"] and r["pixel_rows"]==[0,2] and r["pixel_cols"]==[0,2]
    assert r["valid_pixels"]==2 and r["region_pixels"]==4
    assert r["axis_quantiles_xyz_m"]["p50"]==[3,4,5]


def test_occluding_surface_is_not_silently_filtered_or_called_object_height():
    world=np.array([[[1,2,3],[1,2,100]]],dtype=float)
    r=region_statistics(world,[0,1],[0,2],[1,2,4])
    assert r["max_z_sample"]["xyz_m"][2]==100
    assert "occluders" in r["meaning"] and "not an object centre" in r["meaning"]
    assert "object_height" not in r and "contact_xyz" not in r


@pytest.mark.parametrize("rows,cols",[(None,[0,1]),([1,1],[0,1]),([0,1],[5,8]),([False,1],[0,1])])
def test_malformed_or_empty_regions_do_not_produce_evidence(rows,cols):
    with pytest.raises(ValueError):region_statistics(np.ones((2,2,3)),rows,cols,[0,0,0])


def test_missing_depth_or_eef_is_not_filled_with_guessed_values():
    with pytest.raises(ValueError):region_statistics(np.zeros((2,2,3)),[0,2],[0,2],[0,0,0])
    with pytest.raises(ValueError):region_statistics(np.ones((2,2,3)),[0,2],[0,2],[np.nan,0,0])


def test_half_precision_maps_are_promoted_before_decimal_rounding():
    world=np.array([[[0.1,0.2,0.9004],[0.1,0.2,0.9595]]],dtype=np.float16)
    r=region_statistics(world,[0,1],[0,2],[0,0,0])
    assert r["axis_min_max_xyz_m"][0][2]==0.9004
    assert r["axis_min_max_xyz_m"][1][2]==0.9595
    assert r["max_z_sample"]["xyz_m"][2]==0.9595


def test_filtered_plane_uses_analytic_geometry_and_preserves_pixel_provenance():
    y, x = np.mgrid[0:6, 0:7].astype(float)
    x /= 10; y /= 10
    world = np.stack([x, y, 1 + 0.5*x - 0.25*y], axis=2).astype(np.float16)
    rgb = np.full(world.shape, 10, dtype=np.uint8)
    rgb[1:5, 2:6] = [180, 140, 100]
    result = region_statistics(world, [-2, 6], [0, 7], [0, 0, 1], rgb=rgb,
                               filters={"rgb_min": [150, 100, 50], "rgb_max": [200, 160, 120]}, fit_plane=True)
    plane = result["plane_fit"]
    expected = np.array([-0.5, 0.25, 1]); expected /= np.linalg.norm(expected)
    np.testing.assert_allclose(plane["normal_xyz"], expected, atol=0.002)
    assert abs(plane["offset_m"] + 1/np.linalg.norm([-0.5, 0.25, 1])) < 0.002
    assert plane["rmse_m"] < 0.001
    assert result["valid_pixels"] == 16 and result["valid_pixels_before_filter"] == 42
    assert result["selected_pixel_rows"] == [1, 5] and result["selected_pixel_cols"] == [2, 6]
    assert result["clipped"] and result["pixel_rows"] == [0, 6]
    assert result["max_z_sample"]["pixel_rc"] == [1, 5]
    assert result["unfiltered_max_z_sample"]["pixel_rc"] == [0, 6]
    assert result["unfiltered_axis_min_max_xyz_m"][1][2] > result["axis_min_max_xyz_m"][1][2]


def test_plane_fit_handles_vertical_surfaces_and_reports_degenerate_selection():
    y, z = np.mgrid[0:4, 1:5].astype(float)
    world = np.stack([np.full_like(y, 0.2), y, z], axis=2)
    plane = region_statistics(world, [0, 4], [0, 4], [0, 0, 0], fit_plane=True)["plane_fit"]
    np.testing.assert_allclose(plane["normal_xyz"], [1, 0, 0], atol=1e-6)
    assert plane["offset_m"] == -0.2 and plane["rmse_m"] == 0
    result = region_statistics(np.ones((2, 2, 3)), [0, 2], [0, 2], [0, 0, 0], fit_plane=True)
    assert "unavailable" in result["plane_fit"] and result["valid_pixels"] == 4


def test_mixed_samples_show_residuals_without_certifying_a_contact_plane():
    y, x = np.mgrid[0:6, 0:6].astype(float)
    world = np.stack([x/10, y/10, 1 + ((x+y) % 2)], axis=2)
    result = region_statistics(world, [0, 6], [0, 6], [0, 0, 0], fit_plane=True)
    assert result["plane_fit"]["rmse_m"] > 0.1
    assert "contact_xyz" not in result and "safe" not in result["plane_fit"]


@pytest.mark.parametrize("filters", [{"unknown": 1}, {"z_range": None}, {"z_range": [2, 1]},
    {"rgb_min": [0, 0, 256]}, {"rgb_min": [200, 0, 0], "rgb_max": [100, 255, 255]}])
def test_invalid_filters_fail_instead_of_silently_changing_the_selection(filters):
    with pytest.raises(ValueError):
        region_statistics(np.ones((2, 2, 3)), [0, 2], [0, 2], [0, 0, 0],
                          rgb=np.zeros((2, 2, 3)), filters=filters)


def test_empty_filter_and_mismatched_rgb_do_not_return_misleading_geometry():
    world = np.ones((2, 2, 3))
    with pytest.raises(ValueError):
        region_statistics(world, [0, 2], [0, 2], [0, 0, 0], filters={"z_range": [2, 3]})
    with pytest.raises(ValueError):
        region_statistics(world, [0, 2], [0, 2], [0, 0, 0],
                          rgb=np.zeros((3, 3, 3)), filters={"rgb_min": [0, 0, 0]})


def test_half_precision_filter_bounds_compare_in_full_precision():
    world = np.array([[[.1, .2, 1.0009765625], [.1, .2, 1.001953125]]], dtype=np.float16)
    result = region_statistics(world, [0, 1], [0, 2], [0, 0, 0], filters={"z_range": [1.001, 1.01]})
    assert result["valid_pixels"] == 1 and result["valid_pixels_before_filter"] == 2
    assert result["max_z_sample"]["pixel_rc"] == [0, 1]
    assert result["unfiltered_axis_min_max_xyz_m"][0][2] == 1.001
    assert result["unfiltered_max_z_sample"]["pixel_rc"] == [0, 1]



def test_mask_statistics_filter_only_selected_visible_samples():
    import numpy as np
    from pyrualean.evidence import region_statistics
    world=np.ones((3,4,3))*9
    world[0,1]=[.1,.2,.5];world[2,3]=[.3,.4,.8]
    mask=np.zeros((3,4),bool);mask[0,1]=mask[2,3]=True
    r=region_statistics(world,[0,3],[0,4],[0,0,1],mask=mask,filters={"z_range":[.4,.6]})
    assert r["valid_pixels_before_filter"]==2 and r["valid_pixels"]==1
    assert r["unfiltered_axis_min_max_xyz_m"]==[[.1,.2,.5],[.3,.4,.8]]
    assert r["axis_min_max_xyz_m"]==[[.1,.2,.5],[.1,.2,.5]]
    assert r["selection_kind"]=="segmentation_mask"


def test_lowest_witness_is_one_real_point_not_independent_axis_minima():
    world=np.array([[[.8, .1, .4], [.2, .9, .3]], [[.5, .4, .7], [.7, .8, .6]]])
    result=region_statistics(world,[0,2],[0,2],[0,0,1])
    assert result["axis_min_max_xyz_m"][0] == [.2,.1,.3]
    assert result["min_z_sample"] == {"pixel_rc":[0,1], "xyz_m":[.2,.9,.3]}
    masked=region_statistics(world,[0,2],[0,2],[0,0,1],mask=np.array([[True,False],[True,False]]))
    assert masked["min_z_sample"] == {"pixel_rc":[0,0], "xyz_m":[.8,.1,.4]}
