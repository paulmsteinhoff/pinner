#!/usr/bin/env python3
"""Pinner - Bluetooth Pin Gun Monitor CLI Application."""

import asyncio
import logging
import signal
import sys
from pathlib import Path
from typing import Optional

import click
from rich.console import Console
from rich.live import Live
from rich.panel import Panel
from rich.table import Table

from pinner import Config, PinGunMonitor
from pinner.models import BluetoothDevice, DeviceState, PinEvent, PinEventType

console = Console()


def setup_logging(level: str, log_file: Optional[str] = None) -> None:
    """Configure logging."""
    handlers = [logging.StreamHandler()]
    if log_file:
        handlers.append(logging.FileHandler(log_file))

    logging.basicConfig(
        level=getattr(logging, level.upper()),
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        handlers=handlers,
    )


def create_status_table(monitor: PinGunMonitor) -> Table:
    """Create a status table for display."""
    table = Table(title="Pin Gun Monitor Status")

    table.add_column("Property", style="cyan")
    table.add_column("Value", style="green")

    # Device info
    device_name = monitor.device.name if monitor.device else "N/A"
    device_addr = monitor.device.address if monitor.device else "N/A"

    table.add_row("Device Name", device_name)
    table.add_row("Device Address", device_addr)
    table.add_row("State", monitor.state.value)

    # Stats
    if monitor.stats:
        table.add_row("Duration", f"{monitor.stats.duration_seconds:.1f}s")
        table.add_row("Total Events", str(monitor.stats.total_events))
        table.add_row("Pins Fired", str(monitor.stats.pins_fired))
        table.add_row("Trigger Presses", str(monitor.stats.trigger_presses))
        table.add_row("Errors", str(monitor.stats.errors))
        if monitor.stats.last_event:
            table.add_row("Last Event", str(monitor.stats.last_event))

    return table


@click.group()
@click.version_option(version="0.1.0", prog_name="pinner")
def cli() -> None:
    """Pinner - Bluetooth Pin Gun Monitor.

    A CLI application for monitoring Bluetooth-enabled pin guns.
    """
    pass


@cli.command()
@click.option(
    "--timeout",
    "-t",
    default=10.0,
    help="Scan timeout in seconds",
)
@click.option(
    "--filter",
    "-f",
    "filter_name",
    default=None,
    help="Filter devices by name",
)
def scan(timeout: float, filter_name: Optional[str]) -> None:
    """Scan for Bluetooth devices."""
    config = Config(scan_timeout=timeout)
    monitor = PinGunMonitor(config)

    async def do_scan() -> None:
        console.print(f"[cyan]Scanning for Bluetooth devices ({timeout}s)...[/cyan]")

        if filter_name:
            devices = await monitor.scanner.scan(filter_name=filter_name)
        else:
            devices = await monitor.scanner.scan()

        if devices:
            table = Table(title="Discovered Devices")
            table.add_column("Name", style="cyan")
            table.add_column("Address", style="green")
            table.add_column("RSSI", style="yellow")

            for device in sorted(devices, key=lambda d: d.rssi, reverse=True):
                table.add_row(
                    device.name or "[Unknown]",
                    device.address,
                    str(device.rssi),
                )

            console.print(table)
        else:
            console.print("[yellow]No devices found[/yellow]")

    asyncio.run(do_scan())


@cli.command()
@click.option(
    "--device",
    "-d",
    "device_name",
    default=None,
    help="Device name to connect to",
)
@click.option(
    "--address",
    "-a",
    "device_address",
    default=None,
    help="Device Bluetooth address",
)
@click.option(
    "--auto-reconnect/--no-auto-reconnect",
    default=True,
    help="Auto reconnect on disconnect",
)
@click.option(
    "--log-level",
    default="INFO",
    type=click.Choice(["DEBUG", "INFO", "WARNING", "ERROR"]),
    help="Logging level",
)
@click.option(
    "--log-file",
    default=None,
    help="Log file path",
)
@click.option(
    "--env-file",
    default=None,
    type=click.Path(exists=True),
    help="Path to .env configuration file",
)
def monitor(
    device_name: Optional[str],
    device_address: Optional[str],
    auto_reconnect: bool,
    log_level: str,
    log_file: Optional[str],
    env_file: Optional[str],
) -> None:
    """Monitor a pin gun device for events."""
    # Load configuration
    config = Config.from_env(Path(env_file) if env_file else None)

    # Override with CLI options
    if device_name:
        config.device_name = device_name
    config.auto_reconnect = auto_reconnect
    config.log_level = log_level
    if log_file:
        config.log_file = log_file

    setup_logging(config.log_level, config.log_file)

    pin_monitor = PinGunMonitor(config)

    # Event handlers
    def on_event(event: PinEvent) -> None:
        style = "green"
        if event.event_type == PinEventType.PIN_FIRED:
            style = "bold green"
        elif event.event_type == PinEventType.ERROR:
            style = "bold red"
        elif event.event_type == PinEventType.BATTERY_LOW:
            style = "yellow"

        console.print(f"[{style}]{event}[/{style}]")

    def on_state_change(state: DeviceState) -> None:
        color = {
            DeviceState.DISCONNECTED: "red",
            DeviceState.CONNECTING: "yellow",
            DeviceState.CONNECTED: "cyan",
            DeviceState.MONITORING: "green",
            DeviceState.ERROR: "bold red",
        }.get(state, "white")
        console.print(f"[{color}]State: {state.value}[/{color}]")

    def on_connected(device: BluetoothDevice) -> None:
        console.print(
            Panel(
                f"[green]Connected to {device}[/green]",
                title="Connection Established",
            )
        )

    def on_disconnected() -> None:
        console.print("[red]Device disconnected[/red]")

    pin_monitor.on_event(on_event)
    pin_monitor.on_state_change(on_state_change)
    pin_monitor.on_connected(on_connected)
    pin_monitor.on_disconnected(on_disconnected)

    async def run_monitor() -> None:
        # Handle shutdown gracefully
        loop = asyncio.get_event_loop()
        stop_event = asyncio.Event()

        def shutdown_handler() -> None:
            console.print("\n[yellow]Shutting down...[/yellow]")
            stop_event.set()

        for sig in (signal.SIGINT, signal.SIGTERM):
            loop.add_signal_handler(sig, shutdown_handler)

        console.print(
            Panel(
                f"[cyan]Pinner - Pin Gun Monitor v0.1.0[/cyan]\n\n"
                f"Device: {config.device_name}\n"
                f"Auto-reconnect: {config.auto_reconnect}\n"
                f"Press Ctrl+C to stop",
                title="Starting Monitor",
            )
        )

        try:
            if device_address:
                # Connect directly to address
                if await pin_monitor.connect(device_address):
                    await pin_monitor.start_monitoring()
                    await stop_event.wait()
                else:
                    console.print("[red]Failed to connect to device[/red]")
            else:
                # Scan and connect
                task = asyncio.create_task(pin_monitor.run())
                await asyncio.gather(
                    task,
                    stop_event.wait(),
                    return_when=asyncio.FIRST_COMPLETED,
                )
        finally:
            await pin_monitor.stop_monitoring()
            await pin_monitor.disconnect()

            if pin_monitor.stats:
                console.print("\n[cyan]Session Statistics:[/cyan]")
                console.print(create_status_table(pin_monitor))

    asyncio.run(run_monitor())


@cli.command()
@click.option(
    "--address",
    "-a",
    "device_address",
    required=True,
    help="Device Bluetooth address",
)
def info(device_address: str) -> None:
    """Get information about a connected device."""
    config = Config()
    pin_monitor = PinGunMonitor(config)

    async def get_info() -> None:
        console.print(f"[cyan]Connecting to {device_address}...[/cyan]")

        if await pin_monitor.connect(device_address):
            # Get device info
            device_info = await pin_monitor.get_device_info()
            battery = await pin_monitor.read_battery_level()

            table = Table(title="Device Information")
            table.add_column("Property", style="cyan")
            table.add_column("Value", style="green")

            if pin_monitor.device:
                table.add_row("Name", pin_monitor.device.name or "Unknown")
                table.add_row("Address", pin_monitor.device.address)

            for key, value in device_info.items():
                table.add_row(key.title(), value)

            if battery is not None:
                table.add_row("Battery", f"{battery}%")

            console.print(table)
            await pin_monitor.disconnect()
        else:
            console.print("[red]Failed to connect to device[/red]")

    asyncio.run(get_info())


@cli.command()
def version() -> None:
    """Show version information."""
    console.print("[cyan]Pinner - Bluetooth Pin Gun Monitor[/cyan]")
    console.print("Version: 0.1.0")
    console.print("Python: " + sys.version.split()[0])


if __name__ == "__main__":
    cli()
