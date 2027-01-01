"""Circuit 4: a common-emitter amplifier. One transistor makes a tiny wave much bigger.

    VCC (12 V) ---+--------------+
                  |              |
              [R1 47k]       [RC 4.7k]
                  |              |
                  |              +--- COLLECTOR ---[ C2 1u ]---+--- OUT
                  |              |                             |
    VIN --[C1 1u]-+--- BASE ---- Q1                        [RL 10k]
                  |              |                             |
                  |              +--- EMITTER ---+            GND
                  |              |               |
              [R2 10k]        [RE 1k]        [CE 100u]
                  |              |               |
    GND ----------+--------------+---------------+

VIN is a 1 kHz wave, 5 mV from its middle to its top.

Steady voltages (the bias) keep Q1 switched on, ready for the wave:
R1 and R2 are a divider, so BASE is about 12 V x 10k / 57k = 2.1 V.
EMITTER is about 0.65 V lower, near 1.4 V, so about 1.4 mA flows through RE.
Almost the same current flows through RC, so COLLECTOR is about 12 V - 4.7k x 1.4 mA = 5.6 V.

The wave: a small change at BASE makes a small change in that current, and RC turns it into a
big change at COLLECTOR. CE is the bypass capacitor. It lets the wave skip RE, which would
otherwise hold the gain down to about 3. With CE, ngspice gives about 150.
C1 and C2 pass the wave but block the steady voltages.
"""

from circuits.model import GROUND, Circuit, Part

COMMON_EMITTER = Circuit(
    name="Common-emitter transistor amplifier",
    parts=(
        Part("V1", "VCC", GROUND, 12.0),
        Part("V2", "VIN", GROUND, 0.005, frequency=1_000.0),
        Part("C1", "VIN", "BASE", 1e-6),
        Part("R1", "VCC", "BASE", 47_000.0),
        Part("R2", "BASE", GROUND, 10_000.0),
        Part("RC", "VCC", "COLLECTOR", 4_700.0),
        Part("Q1", "COLLECTOR", "EMITTER", base="BASE"),
        Part("RE", "EMITTER", GROUND, 1_000.0),
        Part("CE", "EMITTER", GROUND, 100e-6),
        Part("C2", "COLLECTOR", "OUT", 1e-6),
        Part("RL", "OUT", GROUND, 10_000.0),
    ),
    test_points=("VCC", "VIN", "BASE", "COLLECTOR", "EMITTER", "OUT"),
)
