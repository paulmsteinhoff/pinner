"""Data models for Pinner."""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Optional


class DeviceState(Enum):
    """Pin gun device state."""

    DISCONNECTED = "disconnected"
    CONNECTING = "connecting"
    CONNECTED = "connected"
    MONITORING = "monitoring"
    ERROR = "error"


class PinEventType(Enum):
    """Types of pin gun events."""

    TRIGGER_PRESSED = "trigger_pressed"
    TRIGGER_RELEASED = "trigger_released"
    PIN_FIRED = "pin_fired"
    BATTERY_LOW = "battery_low"
    ERROR = "error"
    UNKNOWN = "unknown"


@dataclass
class BluetoothDevice:
    """Represents a discovered Bluetooth device."""

    address: str
    name: Optional[str]
    rssi: int = 0
    metadata: dict[str, Any] = field(default_factory=dict)

    def __str__(self) -> str:
        return f"{self.name or 'Unknown'} ({self.address}) RSSI: {self.rssi}"


@dataclass
class PinEvent:
    """Represents an event from the pin gun."""

    event_type: PinEventType
    timestamp: datetime
    raw_data: bytes
    value: Optional[int] = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def __str__(self) -> str:
        return f"[{self.timestamp.isoformat()}] {self.event_type.value}: {self.value}"


@dataclass
class MonitorStats:
    """Statistics for monitoring session."""

    start_time: datetime
    total_events: int = 0
    pins_fired: int = 0
    trigger_presses: int = 0
    errors: int = 0
    last_event: Optional[PinEvent] = None

    @property
    def duration_seconds(self) -> float:
        """Get monitoring duration in seconds."""
        return (datetime.now() - self.start_time).total_seconds()

    def record_event(self, event: PinEvent) -> None:
        """Record an event in statistics."""
        self.total_events += 1
        self.last_event = event

        if event.event_type == PinEventType.PIN_FIRED:
            self.pins_fired += 1
        elif event.event_type == PinEventType.TRIGGER_PRESSED:
            self.trigger_presses += 1
        elif event.event_type == PinEventType.ERROR:
            self.errors += 1
