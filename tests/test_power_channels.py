"""Finding the main and the second power device of a recorded ride."""

import pytest

from smart_trainer.core.power_channels import PEDALS_MAIN, TRAINER_MAIN, power_channels


def _row(power, pedals, trainer):
    return {"power": power, "pedal_power": pedals, "trainer_power": trainer}


@pytest.mark.parametrize(
    ("rows", "expected"),
    [
        ([_row(200, 201, 215), _row(210, 209, 190)], PEDALS_MAIN),
        ([_row(200, 180, 199), _row(210, 230, 211)], TRAINER_MAIN),
        # pedals dropped out for a few seconds: the ride still used them most of the time
        ([_row(200, 200, 220)] * 5 + [_row(220, 200, 220)] * 2, PEDALS_MAIN),
        ([_row(200, 200, 200)], PEDALS_MAIN),  # a tie goes to the pedals, the default source
        ([_row(200, None, 200), _row(200, 200, None)], None),  # never both at once
        ([_row(None, 200, 210)], None),
        ([], None),
    ],
)
def test_main_device_is_the_one_the_power_follows(rows, expected):
    assert power_channels(rows) == expected


def test_description_says_which_device_is_which():
    assert PEDALS_MAIN.description == "Power: pedals · Power2: trainer"
    assert TRAINER_MAIN.description == "Power: trainer · Power2: pedals"
