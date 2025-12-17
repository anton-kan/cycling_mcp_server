#!/usr/bin/env python

"""
An MCP server allowing an LLM to get to know your cycling stats for a Tacx Neo smart trainer connected over Bluetooth Low Energy (BLE)
The LLM will know:
1. Current pedaling power in watts
2. Current speed in km/h
3. Distance traveled since the initiation of the class in meters

The server runs in streamable HTTP mode on localhost (http://127.0.0.1) on port 8000
"""

import asyncio
from mcp.server.fastmcp import FastMCP
from tacx_connector import TacxConnector

__author__ = "Anton Kan"
__copyright__ = "Copyright 2025, Anton Kan"
__credits__ = []
__license__ = "MIT"
__version__ = "0.1.0"
__maintainer__ = "Anton Kan"
__email__ = "anton.y.kahn@gmail.com"
__status__ = "Prototype"

mcp = FastMCP("cycling-mcp-server")
tacx_connector = TacxConnector()

@mcp.tool()
def ping() -> str:
    """Health check."""
    return "pong"

@mcp.tool()
def get_current_power() -> int:
    """Get current pedaling power in watts."""
    power = tacx_connector.current_power 
    print(f"Received request for pedaling power from the LLM, returning {power}")
    return power

@mcp.tool()
def get_distance() -> float:
    """Get distance traveled in meters since the server started."""
    distance = tacx_connector.distance
    print(f"Received request for distance from the LLM, returning {distance}")
    return distance

@mcp.tool()
def get_current_speed() -> float:
    """Get current speed in km/h."""
    speed = tacx_connector.current_speed
    print(f"Received request for speed from the LLM, returning {speed}")
    return speed

async def main():
    """
    Connects to the trainer over Bluetooth and starts the MCP server
    """
    await tacx_connector.find_trainer()
    await asyncio.gather(
        tacx_connector.connect_and_subscribe(),
        mcp.run_streamable_http_async() # Need to call this explicitly instead of just mcp.run(), because mcp.run() is synchronous
    )

if __name__ == "__main__":
    asyncio.run(main())