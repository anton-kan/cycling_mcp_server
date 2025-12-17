#!/usr/bin/env python

"""
A class for connecting to Tacx Neo smart cycling trainer over Bluetooth Low Energy (BLE).
Allows scanning for BLE devices to find a trainer, establishing a connection and receiving the following data (refreshed every second):
1. Current pedaling power in watts
2. Current speed in km/h
3. Distance traveled since the initiation of the class in meters
"""

import asyncio
from bleak import BleakScanner, BleakClient

__author__ = "Anton Kan"
__copyright__ = "Copyright 2025, Anton Kan"
__credits__ = []
__license__ = "MIT"
__version__ = "0.1.0"
__maintainer__ = "Anton Kan"
__email__ = "anton.y.kahn@gmail.com"
__status__ = "Prototype"

class TacxConnector:

    # Standard Bluetooth SIG UUIDs for services (see https://www.bluetooth.com/wp-content/uploads/Files/Specification/HTML/Assigned_Numbers/out/en/Assigned_Numbers.pdf)
    CYCLING_POWER_MEASUREMENT = "00002a63-0000-1000-8000-00805f9b34fb"
    CYCLING_SPEED_AND_CADENCE_MEASUREMENT = "00002A5B-0000-1000-8000-00805f9b34fb"
    WHEEL_CIRCUMFERENCE = 2127 # Wheel circumference in mm. I just hard-coded the value for my bike (700 x 28C wheel size) for now
    MAX_SAME_EVENTS = 3 # Maximum number of identical events received in a row to consider the bike stopped

    # Possible trainer device names
    DEVICE_NAMES = ["tacx", "neo"]

    current_power = 0 # Current power in watts
    distance = 0 # Distance traveled in meters
    current_speed = 0 # Current speed in km/h

    _total_revs = -1
    _last_event = -1
    _same_events_received = 0
    _trainer = None

    def parse_cycling_power_measurement(self, data: bytearray) -> dict:
        """
        Bluetooth SIG Cycling Power Measurement (0x2A63):
        - Flags: uint16 (little-endian) at bytes 0..1
        - Instantaneous Power: sint16 at bytes 2..3 (watts)
        """
        if len(data) < 4:
            return {"raw": bytes(data)}

        flags = int.from_bytes(data[0:2], byteorder="little", signed=False)
        power = int.from_bytes(data[2:4], byteorder="little", signed=True)
        return {"flags": flags, "power_watts": power, "raw": bytes(data)}
    
    def parse_cycling_speed_and_cadence_measurement(self, data: bytearray) -> dict:
        """
        Bluetooth SIG Cycling Speed and Cadence Measurement (0x2A5B):
        - Flags: uint8 at byte 0
        - Cumulative Wheel Revolutions: uint32 at bytes 1..4
        - Last Wheel Event Time: uint16 at bytes 5..6
        - Cumulative Crank Revolutions: uint16 at bytes 7..8 - ignored for now
        - Last Crank Event Time: uint16 at bytes 9..10 - ignored for now
        See https://www.bluetooth.com/wp-content/uploads/Files/Specification/HTML/CSCS_v1.0/out/en/index-en.html
        """
        if len(data) < 7:
            return {"raw": bytes(data)}

        flags = int.from_bytes(data[0:1], byteorder="little", signed=False)
        wheel_revs = int.from_bytes(data[1:5], byteorder="little", signed=False)
        last_wheel_event_time = int.from_bytes(data[5:7], byteorder="little", signed=False)
        return {"flags": flags, "wheel_revs": wheel_revs, "last_wheel_event_time": last_wheel_event_time, "raw": bytes(data)}

    def on_power(self, _char, data: bytearray):
        """
        Event handler for power measurement event.
        Stores current power in watts in the self.current_power field
        
        :param _char: Description
        :param data: Data received from Bluetooth as a byte array
        :type data: bytearray
        """
        msg = self.parse_cycling_power_measurement(data)
        self.current_power = msg.get('power_watts')
        print(f"Power: {self.current_power} W")

    def on_speed_and_cadence(self, _char, data: bytearray):
        """
        Event handler for speed and cadence measurement event.
        Stores distance traveled in meters in the self.distance field
        and current speed in km/h in the self.current_speed field
        
        :param _char: Description
        :param data: Data received from Bluetooth as a byte array
        :type data: bytearray
        """        
        msg = self.parse_cycling_speed_and_cadence_measurement(data)
        new_total_revs = msg.get('wheel_revs')
        new_last_event = msg.get('last_wheel_event_time')
        print(f"Wheel revs: {new_total_revs}")
        if self._total_revs > -1:
            distance_delta = (new_total_revs - self._total_revs) * self.WHEEL_CIRCUMFERENCE / 1000
            self.distance += distance_delta
            if self._last_event > -1:
                time_delta = (new_last_event - self._last_event) * (1 / 1024) # The events are measured in 1/1024s intervals
                if time_delta > 0:
                    self.current_speed = distance_delta / time_delta / 1000 * 3600
                    self._same_events_received = 0
                else:
                    self._same_events_received += 1
                if self._same_events_received >= self.MAX_SAME_EVENTS:
                    self.current_speed = 0

        self._total_revs = new_total_revs
        self._last_event = new_last_event
        print(f"Total distance: {self.distance} m")
        print(f"Current speed: {self.current_speed} km/h")
        print(f"Last wheen event time: {new_last_event}")

    async def find_trainer(self):
        """
        Scans all BLE devices for something with a name from the DEVICE_NAMES array.
        If found, assigns a reference to the trainer device to the self.trainer field.
        If not found, throws a SystemExit exception
        """
        print("Scanning for BLE devices...")
        devices = await BleakScanner.discover(timeout=8.0)

        candidates = [
            d for d in devices
                if any(name in (d.name or "").lower() for name in self.DEVICE_NAMES)
        ]

        for d in devices:
            if d in candidates:
                print(f"  * {d.name}  [{d.address}] (candidate)")
            else:
                print(f"    {d.name}  [{d.address}]")

        if not candidates:
            raise SystemExit("No Tacx/NEO-like BLE device found. (Make sure the trainer is awake/pedaling.)")

        self._trainer = candidates[0]

    async def connect_and_subscribe(self):
        """
        Connects to the Tacx Neo smart trainer over BLE and subscribes to the Cycling Power and Cycling Cadence and Speed events
        """
        print(f"\nConnecting to: {self._trainer.name} [{self._trainer.address}]")

        async with BleakClient(self._trainer.address) as client:
            print("\nStarting notifications for Cycling Power Measurement...")
            await client.start_notify(self.CYCLING_POWER_MEASUREMENT, self.on_power)

            print("\nStarting notifications for Cycling Cadence and Speed Measurement...")
            await client.start_notify(self.CYCLING_SPEED_AND_CADENCE_MEASUREMENT, self.on_speed_and_cadence)

            print("Listening... (Ctrl+C to stop)")
            while True:
                await asyncio.sleep(1)
       
    async def main(self):
        """
        The class can be run as a standalone application
        """
        await self.find_trainer()
        await self.connect_and_subscribe()

if __name__ == "__main__":
    asyncio.run(TacxConnector().main())