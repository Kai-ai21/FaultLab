"""Every fault the server can choose for circuit 4."""

from faults.model import Fault, FaultType

COMMON_EMITTER_FAULTS = (
    Fault("R1", FaultType.OPEN),
    Fault("R2", FaultType.OPEN),
    Fault("CE", FaultType.OPEN),
    Fault("Q1", FaultType.OPEN),
)
