"""Every fault the server can choose for circuit 1."""

from faults.model import Fault, FaultType

VOLTAGE_DIVIDER_FAULTS = (
    Fault("R1", FaultType.OPEN),
    Fault("R2", FaultType.OPEN),
    Fault("R1", FaultType.WRONG_VALUE, factor=2),
    Fault("R1", FaultType.WRONG_VALUE, factor=0.5),
    Fault("R2", FaultType.WRONG_VALUE, factor=2),
    Fault("R2", FaultType.WRONG_VALUE, factor=0.5),
    Fault("RL", FaultType.SHORT),
)
