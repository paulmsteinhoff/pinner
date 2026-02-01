"""Bluetooth device scanner for Pinner."""

import asyncio
import logging
from typing import Callable, Optional

from bleak import BleakScanner
from bleak.backends.device import BLEDevice
from bleak.backends.scanner import AdvertisementData

from .models import BluetoothDevice

logger = logging.getLogger(__name__)


class BluetoothScanner:
    """Scans for Bluetooth Low Energy devices."""

    def __init__(self, timeout: float = 10.0):
        """Initialize the scanner.

        Args:
            timeout: Scan timeout in seconds.
        """
        self.timeout = timeout
        self._scanner: Optional[BleakScanner] = None
        self._discovered_devices: dict[str, BluetoothDevice] = {}
        self._on_device_found: Optional[Callable[[BluetoothDevice], None]] = None

    def _detection_callback(
        self, device: BLEDevice, advertisement_data: AdvertisementData
    ) -> None:
        """Handle device detection during scanning."""
        bt_device = BluetoothDevice(
            address=device.address,
            name=device.name or advertisement_data.local_name,
            rssi=advertisement_data.rssi or 0,
            metadata={
                "manufacturer_data": dict(advertisement_data.manufacturer_data),
                "service_uuids": list(advertisement_data.service_uuids),
                "service_data": {
                    str(k): v.hex() for k, v in advertisement_data.service_data.items()
                },
            },
        )

        if device.address not in self._discovered_devices:
            self._discovered_devices[device.address] = bt_device
            logger.info(f"Discovered device: {bt_device}")

            if self._on_device_found:
                self._on_device_found(bt_device)
        else:
            # Update RSSI
            self._discovered_devices[device.address].rssi = bt_device.rssi

    async def scan(
        self,
        filter_name: Optional[str] = None,
        on_device_found: Optional[Callable[[BluetoothDevice], None]] = None,
    ) -> list[BluetoothDevice]:
        """Scan for Bluetooth devices.

        Args:
            filter_name: Optional name filter for devices.
            on_device_found: Callback when a device is discovered.

        Returns:
            List of discovered devices.
        """
        self._discovered_devices.clear()
        self._on_device_found = on_device_found

        logger.info(f"Starting Bluetooth scan (timeout: {self.timeout}s)...")

        self._scanner = BleakScanner(detection_callback=self._detection_callback)

        await self._scanner.start()
        await asyncio.sleep(self.timeout)
        await self._scanner.stop()

        devices = list(self._discovered_devices.values())

        if filter_name:
            devices = [
                d for d in devices if d.name and filter_name.lower() in d.name.lower()
            ]

        logger.info(f"Scan complete. Found {len(devices)} device(s)")
        return devices

    async def find_device(
        self, name: str, timeout: Optional[float] = None
    ) -> Optional[BluetoothDevice]:
        """Find a specific device by name.

        Args:
            name: Device name to search for.
            timeout: Optional timeout override.

        Returns:
            The found device or None.
        """
        original_timeout = self.timeout
        if timeout:
            self.timeout = timeout

        try:
            devices = await self.scan(filter_name=name)
            return devices[0] if devices else None
        finally:
            self.timeout = original_timeout

    async def find_device_by_address(
        self, address: str, timeout: Optional[float] = None
    ) -> Optional[BluetoothDevice]:
        """Find a specific device by Bluetooth address.

        Args:
            address: Bluetooth address to search for.
            timeout: Optional timeout override.

        Returns:
            The found device or None.
        """
        original_timeout = self.timeout
        if timeout:
            self.timeout = timeout

        try:
            await self.scan()
            return self._discovered_devices.get(address)
        finally:
            self.timeout = original_timeout
