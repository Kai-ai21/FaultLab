"""Circuit 3: a bridge rectifier with a smoothing capacitor. It turns AC into almost steady DC.

V1 is the wave from a transformer: 50 Hz, 12 V from its middle to its top. It sits between
AC1 and AC2, and neither end is ground. A diode only lets current flow along its arrow.

           D1                 D2
    AC1 --->|---+--- OUT ---+---|<--- AC2
                |           |
             [C1 100u]   [RL 1k]
                |           |
    AC1 ---|<---+--- GND ---+--->|--- AC2
           D3                 D4

When AC1 is the high end, current goes AC1, D1, OUT, RL, GND, D4, AC2.
When AC2 is the high end, current goes AC2, D2, OUT, RL, GND, D3, AC1.
Both ways it crosses RL from OUT to GND, so OUT is always positive.

Two diodes are always in the path and each drops about 0.73 V, so OUT peaks at
12 - 2 x 0.73 = 10.5 V. Between peaks C1 feeds RL and OUT sags a little. This wobble is the
ripple: about 0.9 V here, 100 times a second.
"""

from circuits.model import GROUND, Circuit, Part

BRIDGE_RECTIFIER = Circuit(
    name="Bridge rectifier with smoothing capacitor",
    parts=(
        Part("V1", "AC1", "AC2", 12.0, frequency=50.0),
        Part("D1", "AC1", "OUT"),
        Part("D2", "AC2", "OUT"),
        Part("D3", GROUND, "AC1"),
        Part("D4", GROUND, "AC2"),
        Part("C1", "OUT", GROUND, 100e-6),
        Part("RL", "OUT", GROUND, 1_000.0),
    ),
    test_points=("AC1", "AC2", "OUT"),
)
