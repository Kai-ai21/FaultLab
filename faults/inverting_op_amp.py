"""Every fault the server can choose for circuit 5."""

from faults.model import Fault, FaultType

INVERTING_OP_AMP_FAULTS = (
    Fault("RF", FaultType.OPEN),
    Fault("RF", FaultType.WRONG_VALUE, factor=2),
    Fault("RF", FaultType.WRONG_VALUE, factor=0.5),
    Fault("R1", FaultType.WRONG_VALUE, factor=2),
    Fault("R1", FaultType.WRONG_VALUE, factor=0.5),
    Fault("V1", FaultType.MISSING),
    Fault("V2", FaultType.MISSING),
)
