"""Every fault the server can choose for circuit 2."""

from faults.model import Fault, FaultType

RC_LOW_PASS_FAULTS = (
    Fault("C1", FaultType.OPEN),
    Fault("C1", FaultType.SHORT),
    Fault("R1", FaultType.WRONG_VALUE, factor=2),
    Fault("R1", FaultType.WRONG_VALUE, factor=0.5),
    Fault("C1", FaultType.WRONG_VALUE, factor=2),
    Fault("C1", FaultType.WRONG_VALUE, factor=0.5),
)
