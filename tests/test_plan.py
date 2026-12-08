import pytest

from plan_to_dxf import PlanError, from_dict

from .helpers import box_walls


def plan_with(*openings, **extra):
    return {"walls": box_walls(120, 96), "openings": list(openings), **extra}


@pytest.mark.parametrize(
    ("data", "message"),
    [
        ({"walls": []}, "no walls"),
        (plan_with(units="yd"), "units"),
        (plan_with({"id": "d", "wall": "nope", "offset": 10, "width": 10}), "no wall"),
        (plan_with({"id": "d", "wall": "x0", "offset": 110, "width": 30}), "spans"),
        (
            plan_with(
                {"id": "a", "wall": "x0", "offset": 40, "width": 30},
                {"id": "b", "wall": "x0", "offset": 60, "width": 30},
            ),
            "overlap",
        ),
        (
            plan_with(
                {
                    "id": "w",
                    "wall": "x0",
                    "type": "window",
                    "offset": 60,
                    "width": 50,
                    "units": [24, 24],
                }
            ),
            "add up",
        ),
        (plan_with({"id": "d", "wall": "x0", "offset": 60, "width": 30, "hinge": "top"}), "hinge"),
        (
            plan_with(
                {
                    "id": "w",
                    "wall": "x0",
                    "type": "window",
                    "offset": 60,
                    "width": 30,
                    "sidelights": [{"side": "left", "width": 10}],
                }
            ),
            "sidelights",
        ),
        ({"walls": box_walls(10, 10) + box_walls(10, 10)}, "duplicate wall"),
    ],
)
def test_bad_plans_are_rejected(data, message):
    with pytest.raises(PlanError, match=message):
        from_dict(data)


def test_sidelights_count_towards_the_rough_opening():
    plan = from_dict(
        plan_with(
            {
                "id": "d",
                "wall": "x0",
                "offset": 60,
                "width": 36,
                "sidelights": [{"side": "left", "width": 12}, {"side": "right", "width": 12}],
            }
        )
    )
    assert plan.openings[0].total_width == 60


def test_window_width_defaults_to_the_sum_of_its_units():
    plan = from_dict(
        plan_with(
            {"id": "w", "wall": "x0", "type": "window", "offset": 60, "units": [{"width": 30}, 30]}
        )
    )
    assert plan.openings[0].width == 60
