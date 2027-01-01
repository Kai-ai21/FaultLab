"""Circuit 2: an RC low-pass filter. Slow waves pass, fast waves are made smaller.

    VIN (1 V, 1.6 kHz wave) ---[ R1 1k ]---+--- OUT
                                           |
                                       [C1 100n]
                                           |
    GND -----------------------------------+

The cutoff frequency is 1 / (2 x pi x R1 x C1) = 1.59 kHz. There, OUT is 0.707 of VIN.
The input is set close to the cutoff on purpose: that is where a wrong R1 or C1
changes OUT the most.
"""

from circuits.model import GROUND, Circuit, Part

RC_LOW_PASS = Circuit(
    name="RC low-pass filter",
    parts=(
        Part("V1", "VIN", GROUND, 1.0, frequency=1_600.0),
        Part("R1", "VIN", "OUT", 1_000.0),
        Part("C1", "OUT", GROUND, 100e-9),
    ),
    test_points=("VIN", "OUT"),
)
