"""Configuration management for Pinner."""

import os
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv
from pydantic import BaseModel, Field


class Config(BaseModel):
    """Application configuration."""

    # Device settings
    device_name: str = Field(default="PinGun", description="Name of the pin gun device")
    service_uuid: str = Field(
        default="0000180f-0000-1000-8000-00805f9b34fb",
        description="Bluetooth service UUID",
    )
    characteristic_uuid: str = Field(
        default="00002a19-0000-1000-8000-00805f9b34fb",
        description="Bluetooth characteristic UUID for notifications",
    )

    # Scan settings
    scan_timeout: float = Field(default=10.0, description="Scan timeout in seconds")
    auto_reconnect: bool = Field(default=True, description="Auto reconnect on disconnect")
    reconnect_delay: float = Field(default=5.0, description="Delay between reconnect attempts")
    max_reconnect_attempts: int = Field(default=10, description="Max reconnect attempts")

    # Logging
    log_level: str = Field(default="INFO", description="Logging level")
    log_file: Optional[str] = Field(default=None, description="Log file path")

    @classmethod
    def from_env(cls, env_file: Optional[Path] = None) -> "Config":
        """Load configuration from environment variables."""
        if env_file and env_file.exists():
            load_dotenv(env_file)
        else:
            load_dotenv()

        return cls(
            device_name=os.getenv("PIN_GUN_DEVICE_NAME", "PinGun"),
            service_uuid=os.getenv(
                "PIN_GUN_SERVICE_UUID", "0000180f-0000-1000-8000-00805f9b34fb"
            ),
            scan_timeout=float(os.getenv("SCAN_TIMEOUT", "10.0")),
            auto_reconnect=os.getenv("AUTO_RECONNECT", "true").lower() == "true",
            reconnect_delay=float(os.getenv("RECONNECT_DELAY", "5.0")),
            log_level=os.getenv("LOG_LEVEL", "INFO"),
            log_file=os.getenv("LOG_FILE"),
        )
