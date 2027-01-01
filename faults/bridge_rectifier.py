"""Every fault the server can choose for circuit 3."""

from faults.model import Fault, FaultType

BRIDGE_RECTIFIER_FAULTS = (
    Fault("D1", FaultType.OPEN),
    Fault("D2", FaultType.OPEN),
    Fault("D3", FaultType.OPEN),
    Fault("D4", FaultType.OPEN),
    Fault("C1", FaultType.OPEN),
    Fault("C1", FaultType.WRONG_VALUE, factor=2),
    Fault("C1", FaultType.WRONG_VALUE, factor=0.5),
)
