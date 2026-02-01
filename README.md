# Pinner - Bluetooth Pin Gun Monitor

A Python CLI application for monitoring Bluetooth-enabled pin gun devices.

## Features

- Scan for Bluetooth Low Energy (BLE) devices
- Connect to and monitor pin gun devices
- Real-time event notifications (trigger press, pin fired, etc.)
- Auto-reconnect on disconnection
- Session statistics tracking
- Rich CLI interface with colored output

## Requirements

- Python 3.9+
- Bluetooth adapter with BLE support
- Linux, macOS, or Windows

## Installation

1. Clone the repository:
```bash
git clone https://github.com/paulmsteinhoff/pinner.git
cd pinner
```

2. Create a virtual environment:
```bash
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
```

3. Install dependencies:
```bash
pip install -r requirements.txt
```

4. (Optional) Install as a package:
```bash
pip install -e .
```

## Configuration

Copy the example environment file and customize as needed:

```bash
cp .env.example .env
```

Configuration options:
- `PIN_GUN_DEVICE_NAME`: Name filter for pin gun device (default: "PinGun")
- `PIN_GUN_SERVICE_UUID`: Bluetooth service UUID
- `SCAN_TIMEOUT`: Device scan timeout in seconds (default: 10)
- `AUTO_RECONNECT`: Enable auto-reconnect (default: true)
- `RECONNECT_DELAY`: Delay between reconnect attempts (default: 5s)
- `LOG_LEVEL`: Logging level (DEBUG, INFO, WARNING, ERROR)
- `LOG_FILE`: Optional log file path

## Usage

### Scan for Devices

```bash
python main.py scan
python main.py scan --timeout 20
python main.py scan --filter "PinGun"
```

### Monitor Pin Gun

```bash
# Auto-discover and connect
python main.py monitor

# Connect to specific device by name
python main.py monitor --device "MyPinGun"

# Connect to specific device by address
python main.py monitor --address "AA:BB:CC:DD:EE:FF"

# With custom options
python main.py monitor --log-level DEBUG --log-file pinner.log
```

### Get Device Info

```bash
python main.py info --address "AA:BB:CC:DD:EE:FF"
```

## Pin Gun Protocol

The monitor expects the following notification format from the pin gun:

| Byte | Description |
|------|-------------|
| 0    | Event type  |
| 1-2  | Value (little-endian) |

Event types:
- `0x01`: Trigger pressed
- `0x02`: Trigger released
- `0x03`: Pin fired
- `0x10`: Battery low
- `0xFF`: Error

Customize the protocol parsing in `pinner/monitor.py` `_parse_notification()` method.

## API Usage

```python
import asyncio
from pinner import Config, PinGunMonitor
from pinner.models import PinEvent

async def main():
    config = Config(device_name="MyPinGun")
    monitor = PinGunMonitor(config)

    # Register event callback
    def on_event(event: PinEvent):
        print(f"Event: {event}")

    monitor.on_event(on_event)

    # Scan and connect
    devices = await monitor.scan_for_devices()
    if devices:
        await monitor.connect(devices[0].address)
        await monitor.start_monitoring()

        # Monitor for 60 seconds
        await asyncio.sleep(60)

        await monitor.stop_monitoring()
        await monitor.disconnect()

asyncio.run(main())
```

## Project Structure

```
pinner/
├── pinner/
│   ├── __init__.py      # Package exports
│   ├── config.py        # Configuration management
│   ├── models.py        # Data models
│   ├── monitor.py       # Pin gun monitor class
│   └── scanner.py       # Bluetooth scanner
├── main.py              # CLI entry point
├── requirements.txt     # Dependencies
├── setup.py             # Package setup
├── .env.example         # Example configuration
└── README.md            # Documentation
```

## License

MIT License
