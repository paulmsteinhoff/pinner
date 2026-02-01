"""Pin Gun Monitor for Bluetooth communication."""

import asyncio
import logging
from datetime import datetime
from typing import Callable, Optional

from bleak import BleakClient
from bleak.exc import BleakError

from .config import Config
from .models import (
    BluetoothDevice,
    DeviceState,
    MonitorStats,
    PinEvent,
    PinEventType,
)
from .scanner import BluetoothScanner

logger = logging.getLogger(__name__)


class PinGunMonitor:
    """Monitors a Bluetooth-enabled pin gun device."""

    def __init__(self, config: Optional[Config] = None):
        """Initialize the pin gun monitor.

        Args:
            config: Application configuration.
        """
        self.config = config or Config()
        self.scanner = BluetoothScanner(timeout=self.config.scan_timeout)
        self._client: Optional[BleakClient] = None
        self._device: Optional[BluetoothDevice] = None
        self._state = DeviceState.DISCONNECTED
        self._stats: Optional[MonitorStats] = None
        self._running = False
        self._reconnect_task: Optional[asyncio.Task] = None

        # Callbacks
        self._on_event: Optional[Callable[[PinEvent], None]] = None
        self._on_state_change: Optional[Callable[[DeviceState], None]] = None
        self._on_connected: Optional[Callable[[BluetoothDevice], None]] = None
        self._on_disconnected: Optional[Callable[[], None]] = None

    @property
    def state(self) -> DeviceState:
        """Get current device state."""
        return self._state

    @property
    def is_connected(self) -> bool:
        """Check if connected to device."""
        return self._client is not None and self._client.is_connected

    @property
    def stats(self) -> Optional[MonitorStats]:
        """Get monitoring statistics."""
        return self._stats

    @property
    def device(self) -> Optional[BluetoothDevice]:
        """Get connected device info."""
        return self._device

    def _set_state(self, state: DeviceState) -> None:
        """Update device state and notify callback."""
        if self._state != state:
            old_state = self._state
            self._state = state
            logger.info(f"State changed: {old_state.value} -> {state.value}")
            if self._on_state_change:
                self._on_state_change(state)

    def on_event(self, callback: Callable[[PinEvent], None]) -> None:
        """Register event callback."""
        self._on_event = callback

    def on_state_change(self, callback: Callable[[DeviceState], None]) -> None:
        """Register state change callback."""
        self._on_state_change = callback

    def on_connected(self, callback: Callable[[BluetoothDevice], None]) -> None:
        """Register connected callback."""
        self._on_connected = callback

    def on_disconnected(self, callback: Callable[[], None]) -> None:
        """Register disconnected callback."""
        self._on_disconnected = callback

    def _parse_notification(self, data: bytes) -> PinEvent:
        """Parse notification data into a PinEvent.

        This method interprets the raw bytes from the pin gun.
        Customize based on your specific pin gun's protocol.
        """
        timestamp = datetime.now()

        if len(data) == 0:
            return PinEvent(
                event_type=PinEventType.UNKNOWN,
                timestamp=timestamp,
                raw_data=data,
            )

        # Common protocol interpretation:
        # Byte 0: Event type
        # Byte 1-2: Value (if applicable)
        event_byte = data[0]
        value = int.from_bytes(data[1:3], byteorder="little") if len(data) > 2 else None

        event_type = PinEventType.UNKNOWN
        if event_byte == 0x01:
            event_type = PinEventType.TRIGGER_PRESSED
        elif event_byte == 0x02:
            event_type = PinEventType.TRIGGER_RELEASED
        elif event_byte == 0x03:
            event_type = PinEventType.PIN_FIRED
        elif event_byte == 0x10:
            event_type = PinEventType.BATTERY_LOW
        elif event_byte == 0xFF:
            event_type = PinEventType.ERROR

        return PinEvent(
            event_type=event_type,
            timestamp=timestamp,
            raw_data=data,
            value=value,
            metadata={"event_byte": hex(event_byte)},
        )

    def _notification_handler(self, characteristic: int, data: bytearray) -> None:
        """Handle incoming notifications from the pin gun."""
        event = self._parse_notification(bytes(data))
        logger.debug(f"Received event: {event}")

        if self._stats:
            self._stats.record_event(event)

        if self._on_event:
            self._on_event(event)

    def _disconnected_callback(self, client: BleakClient) -> None:
        """Handle device disconnection."""
        logger.warning("Device disconnected")
        self._set_state(DeviceState.DISCONNECTED)

        if self._on_disconnected:
            self._on_disconnected()

        if self._running and self.config.auto_reconnect:
            self._reconnect_task = asyncio.create_task(self._reconnect())

    async def _reconnect(self) -> None:
        """Attempt to reconnect to the device."""
        attempts = 0
        while self._running and attempts < self.config.max_reconnect_attempts:
            attempts += 1
            logger.info(
                f"Reconnection attempt {attempts}/{self.config.max_reconnect_attempts}"
            )

            try:
                await asyncio.sleep(self.config.reconnect_delay)
                if self._device:
                    await self.connect(self._device.address)
                    if self.is_connected:
                        logger.info("Reconnected successfully")
                        await self.start_monitoring()
                        return
            except Exception as e:
                logger.error(f"Reconnection failed: {e}")

        logger.error("Max reconnection attempts reached")
        self._set_state(DeviceState.ERROR)

    async def scan_for_devices(self) -> list[BluetoothDevice]:
        """Scan for available pin gun devices."""
        return await self.scanner.scan(filter_name=self.config.device_name)

    async def connect(self, address: str) -> bool:
        """Connect to a pin gun device.

        Args:
            address: Bluetooth address of the device.

        Returns:
            True if connection successful.
        """
        self._set_state(DeviceState.CONNECTING)

        try:
            self._client = BleakClient(
                address,
                disconnected_callback=self._disconnected_callback,
            )
            await self._client.connect()

            if self._client.is_connected:
                # Find device info
                device = await self.scanner.find_device_by_address(address, timeout=5.0)
                self._device = device or BluetoothDevice(address=address, name=None)

                self._set_state(DeviceState.CONNECTED)
                logger.info(f"Connected to {self._device}")

                if self._on_connected:
                    self._on_connected(self._device)

                return True
            else:
                self._set_state(DeviceState.ERROR)
                return False

        except BleakError as e:
            logger.error(f"Connection failed: {e}")
            self._set_state(DeviceState.ERROR)
            return False

    async def disconnect(self) -> None:
        """Disconnect from the device."""
        self._running = False

        if self._reconnect_task:
            self._reconnect_task.cancel()
            self._reconnect_task = None

        if self._client:
            try:
                await self._client.disconnect()
            except BleakError as e:
                logger.error(f"Disconnect error: {e}")
            finally:
                self._client = None

        self._set_state(DeviceState.DISCONNECTED)

    async def start_monitoring(self) -> None:
        """Start monitoring the pin gun for events."""
        if not self.is_connected:
            raise RuntimeError("Not connected to device")

        self._running = True
        self._stats = MonitorStats(start_time=datetime.now())
        self._set_state(DeviceState.MONITORING)

        try:
            # Subscribe to notifications
            await self._client.start_notify(
                self.config.characteristic_uuid,
                self._notification_handler,
            )
            logger.info("Started monitoring for pin gun events")

        except BleakError as e:
            logger.error(f"Failed to start monitoring: {e}")
            self._set_state(DeviceState.ERROR)
            raise

    async def stop_monitoring(self) -> None:
        """Stop monitoring the pin gun."""
        self._running = False

        if self._client and self.is_connected:
            try:
                await self._client.stop_notify(self.config.characteristic_uuid)
                logger.info("Stopped monitoring")
            except BleakError as e:
                logger.error(f"Error stopping notifications: {e}")

        self._set_state(DeviceState.CONNECTED)

    async def run(self) -> None:
        """Main monitoring loop - scans, connects, and monitors."""
        logger.info("Starting pin gun monitor...")

        # Scan for devices
        devices = await self.scan_for_devices()

        if not devices:
            logger.warning(
                f"No pin gun device found with name '{self.config.device_name}'"
            )
            logger.info("Available devices:")
            all_devices = await self.scanner.scan()
            for device in all_devices:
                logger.info(f"  - {device}")
            return

        # Connect to first matching device
        target_device = devices[0]
        logger.info(f"Found pin gun: {target_device}")

        if await self.connect(target_device.address):
            await self.start_monitoring()

            # Keep running until stopped
            try:
                while self._running:
                    await asyncio.sleep(1)
            except asyncio.CancelledError:
                pass
            finally:
                await self.stop_monitoring()
                await self.disconnect()

    async def read_battery_level(self) -> Optional[int]:
        """Read battery level from the device.

        Returns:
            Battery percentage (0-100) or None if unavailable.
        """
        if not self.is_connected:
            return None

        try:
            # Standard battery level characteristic
            battery_uuid = "00002a19-0000-1000-8000-00805f9b34fb"
            data = await self._client.read_gatt_char(battery_uuid)
            return data[0] if data else None
        except BleakError:
            return None

    async def get_device_info(self) -> dict:
        """Get device information.

        Returns:
            Dictionary with device information.
        """
        if not self.is_connected:
            return {}

        info = {}
        try:
            # Standard device info characteristics
            characteristics = {
                "model": "00002a24-0000-1000-8000-00805f9b34fb",
                "serial": "00002a25-0000-1000-8000-00805f9b34fb",
                "firmware": "00002a26-0000-1000-8000-00805f9b34fb",
                "hardware": "00002a27-0000-1000-8000-00805f9b34fb",
                "manufacturer": "00002a29-0000-1000-8000-00805f9b34fb",
            }

            for name, uuid in characteristics.items():
                try:
                    data = await self._client.read_gatt_char(uuid)
                    info[name] = data.decode("utf-8").strip()
                except BleakError:
                    pass

        except BleakError as e:
            logger.error(f"Error reading device info: {e}")

        return info
