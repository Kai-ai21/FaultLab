"""Circuit 1: a voltage divider with a load.

    VIN (12 V) ---[ R1 1k ]---+--- OUT
                              |
                         +----+----+
                         |         |
                      [R2 2k]  [RL 10k]
                         |         |
    GND -----------------+---------+

R2 and RL are in parallel: 2k || 10k = 1.667k.
OUT = 12 V x 1.667k / (1k + 1.667k) = 7.5 V.
"""

from circuits.model import GROUND, Circuit, Part

VOLTAGE_DIVIDER = Circuit(
    name="Voltage divider with load",
    parts=(
        Part("V1", "VIN", GROUND, 12.0),
        Part("R1", "VIN", "OUT", 1_000.0),
        Part("R2", "OUT", GROUND, 2_000.0),
        Part("RL", "OUT", GROUND, 10_000.0),
    ),
    test_points=("VIN", "OUT"),
)
