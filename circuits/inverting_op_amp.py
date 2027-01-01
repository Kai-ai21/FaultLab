"""Circuit 5: an inverting op-amp amplifier. Two resistors set how much bigger the wave gets.

                      +------[RF 100k]------+
                      |                     |
    VIN --[R1 10k]----+--- MINUS --|-\\      |
                                   |U1 >----+--- OUT
                          GND -----|+/      |
                                         [RL 10k]
    U1 is powered from VCC (+12 V)          |
    and VEE (-12 V)                        GND

VIN is a 1 kHz wave, 0.25 V from its middle to its top.

An op-amp makes a huge copy of the voltage between its two inputs, about 200,000 times bigger.
RF feeds the output back to the - input. So the output moves until both inputs are almost equal.
The + input is at 0 V, so MINUS also stays at about 0 V. This is called a virtual ground.

The current through R1 is then VIN / 10k. None of it goes into the op-amp, so it all flows
through RF: OUT = -VIN x RF / R1 = -10 x VIN. The minus sign means the wave is upside down.
At OUT the wave is 2.5 V from its middle to its top.

The output cannot go past the supplies. This op-amp stops 1 V before them, at 11 V and -11 V.
"""

from circuits.model import GROUND, Circuit, Part

INVERTING_OP_AMP = Circuit(
    name="Inverting op-amp amplifier",
    parts=(
        Part("V1", "VCC", GROUND, 12.0),
        Part("V2", "VEE", GROUND, -12.0),
        Part("V3", "VIN", GROUND, 0.25, frequency=1_000.0),
        Part("R1", "VIN", "MINUS", 10_000.0),
        Part("RF", "MINUS", "OUT", 100_000.0),
        Part(
            "U1", GROUND, "MINUS", output="OUT", plus_supply="VCC", minus_supply="VEE"
        ),
        Part("RL", "OUT", GROUND, 10_000.0),
    ),
    test_points=("VCC", "VEE", "VIN", "MINUS", "OUT"),
)
