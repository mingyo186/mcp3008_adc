# Copyright 2025 The mcp3008_adc Authors
#
# Use of this source code is governed by an MIT-style
# license that can be found in the LICENSE file or at
# https://opensource.org/licenses/MIT.
"""MCP3008 SPI Driver - 10-bit 8-channel ADC (Microchip)."""

import random


class FakeMCP3008Driver:
    """Fake driver that generates random voltage data without SPI hardware."""

    def __init__(self, **kwargs):
        """Initialize fake driver (no-op)."""

    def read_channel(self, channel: int) -> float:
        """Return voltage in Volts for the given single-ended channel."""
        base = {
            0: 1.65, 1: 2.50, 2: 0.80, 3: 3.30,
            4: 1.20, 5: 2.00, 6: 0.50, 7: 2.80,
        }
        return base.get(channel, 1.0) + random.gauss(0.0, 0.01)

    def close(self):
        """Close fake driver (no-op)."""


class MCP3008Driver:
    """Low-level SPI driver for Microchip MCP3008 10-bit 8-channel ADC."""

    def __init__(self, spi_bus: int = 0, spi_device: int = 0,
                 spi_speed: int = 1000000, vref: float = 3.3):
        """Initialize MCP3008 driver over SPI."""
        import spidev

        self.spi = spidev.SpiDev()
        self.spi.open(spi_bus, spi_device)
        self.spi.max_speed_hz = spi_speed
        self.spi.mode = 0
        self._vref = vref

    def read_channel(self, channel: int) -> float:
        """Read single-ended channel and return voltage in Volts."""
        if channel < 0 or channel > 7:
            raise ValueError(f'Channel must be 0-7, got {channel}')

        # MCP3008 SPI protocol:
        #   Byte 0: 0x01 (start bit)
        #   Byte 1: (SGL=1 | D2,D1,D0) << 4  (single-ended + channel)
        #   Byte 2: 0x00 (don't care)
        cmd = [0x01, (0x80 | (channel << 4)) & 0xFF, 0x00]
        result = self.spi.xfer2(cmd)

        # 10-bit result in last 10 bits of byte[1] and byte[2]
        raw = ((result[1] & 0x03) << 8) | result[2]

        return raw * self._vref / 1023.0

    def close(self):
        """Close the SPI connection."""
        self.spi.close()
