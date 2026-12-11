"""Opt-in, required-before-ACK receiver for isolated business profiles.

Legacy connector behavior is unchanged unless its profile requires this service.
The receiver handles admission and persistence and prevents generic chat dispatch.
"""

from typing import Protocol, runtime_checkable

from agentcore.channels import InboundMessage, ObservedMessage

DURABLE_INGRESS = "durable-ingress"


@runtime_checkable
class DurableIngress(Protocol):
    async def accept(self, message: InboundMessage | ObservedMessage) -> dict[str, object]: ...
