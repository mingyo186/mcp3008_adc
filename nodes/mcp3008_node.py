#!/usr/bin/env python3
# Copyright 2025 The mcp3008_adc Authors
#
# Use of this source code is governed by an MIT-style
# license that can be found in the LICENSE file or at
# https://opensource.org/licenses/MIT.
"""ROS2 node that reads MCP3008 over SPI and publishes std_msgs/Float32 per channel."""

import time

from mcp3008_adc.mcp3008_driver import FakeMCP3008Driver
from mcp3008_adc.mcp3008_driver import MCP3008Driver
from rcl_interfaces.msg import SetParametersResult
import rclpy
from rclpy.node import Node
from std_msgs.msg import Float32
from std_srvs.srv import Trigger


class MCP3008AdcNode(Node):
    """ROS2 node for MCP3008 10-bit 8-channel ADC sensor."""

    def __init__(self):
        """Initialize MCP3008 ADC node."""
        super().__init__('mcp3008_adc_node')

        # ── Declare parameters ────────────────────────────────────
        self.declare_parameter('fake_mode', True)
        self.declare_parameter('spi_bus', 0)
        self.declare_parameter('spi_device', 0)
        self.declare_parameter('spi_speed', 1000000)
        self.declare_parameter('vref', 3.3)
        self.declare_parameter('publish_rate', 10.0)
        self.declare_parameter('active_channels', [0, 1, 2, 3, 4, 5, 6, 7])

        # ── Read parameters ───────────────────────────────────────
        self.fake_mode = self.get_parameter('fake_mode').value
        self.spi_bus = self.get_parameter('spi_bus').value
        self.spi_device = self.get_parameter('spi_device').value
        self.spi_speed = self.get_parameter('spi_speed').value
        self.vref = self.get_parameter('vref').value
        rate = self.get_parameter('publish_rate').value
        self.channels = list(self.get_parameter('active_channels').value)

        # ── Voltage offset bias per channel (set by calibration) ──
        self.channel_bias = {ch: 0.0 for ch in range(8)}

        # ── Initialise driver ─────────────────────────────────────
        self._init_driver()

        # ── Publishers (one per active channel) ───────────────────
        self.pubs = {}
        for ch in self.channels:
            topic = f'adc/channel{ch}'
            self.pubs[ch] = self.create_publisher(Float32, topic, 10)

        self.timer = self.create_timer(1.0 / rate, self._timer_cb)
        ch_str = ', '.join(str(c) for c in self.channels)
        self.get_logger().info(
            f'Publishing std_msgs/Float32 on adc/channel[{ch_str}] '
            f'@ {rate} Hz')

        # ── Services ──────────────────────────────────────────────
        self.create_service(Trigger, 'adc/calibrate', self._calibrate_cb)
        self.create_service(Trigger, 'adc/reset', self._reset_cb)
        self.get_logger().info('Services: "adc/calibrate", "adc/reset"')

        # ── Parameter change callback ─────────────────────────────
        self.add_on_set_parameters_callback(self._on_param_change)

    # ── Driver init helper ───────────────────────────────────────
    def _init_driver(self):
        """Initialize the MCP3008 driver based on fake_mode setting."""
        if self.fake_mode:
            self.driver = FakeMCP3008Driver()
            self.get_logger().info(
                'FAKE MODE enabled — generating random ADC voltage data')
        else:
            try:
                self.driver = MCP3008Driver(
                    spi_bus=self.spi_bus,
                    spi_device=self.spi_device,
                    spi_speed=self.spi_speed,
                    vref=self.vref)
                self.get_logger().info(
                    f'MCP3008 initialised  SPI{self.spi_bus}.{self.spi_device}  '
                    f'Vref={self.vref}V')
            except Exception as e:
                self.get_logger().fatal(f'Failed to open MCP3008: {e}')
                raise

    # ── Timer callback ───────────────────────────────────────────
    def _timer_cb(self):
        """Read all active channels and publish voltage values."""
        for ch in self.channels:
            try:
                voltage = self.driver.read_channel(ch)
            except Exception as e:
                self.get_logger().warn(
                    f'SPI read error (ch{ch}): {e}',
                    throttle_duration_sec=2.0)
                continue

            voltage -= self.channel_bias.get(ch, 0.0)

            msg = Float32()
            msg.data = voltage
            self.pubs[ch].publish(msg)

    # ── Service: /adc/calibrate ──────────────────────────────────
    def _calibrate_cb(self, request, response):
        """Handle calibrate service request."""
        if self.fake_mode:
            response.success = True
            response.message = 'Calibration complete (fake)'
            self.get_logger().info('Calibration requested in fake mode — skipped')
            return response

        self.get_logger().info(
            'Calibrating ADC — collecting data for 2 seconds...')
        samples = {ch: [] for ch in self.channels}
        end_time = time.monotonic() + 2.0
        while time.monotonic() < end_time:
            for ch in self.channels:
                try:
                    v = self.driver.read_channel(ch)
                    samples[ch].append(v)
                except Exception:
                    pass
            time.sleep(0.05)

        total = 0
        for ch in self.channels:
            if samples[ch]:
                self.channel_bias[ch] = sum(samples[ch]) / len(samples[ch])
                total += len(samples[ch])

        response.success = True
        bias_str = ', '.join(
            f'ch{ch}={self.channel_bias[ch]:.4f}V' for ch in self.channels)
        response.message = (
            f'Calibration complete — {total} samples, bias=[{bias_str}]')
        self.get_logger().info(response.message)
        return response

    # ── Service: /adc/reset ──────────────────────────────────────
    def _reset_cb(self, request, response):
        """Handle reset service request."""
        self.channel_bias = {ch: 0.0 for ch in range(8)}
        self.driver.close()
        self._init_driver()

        response.success = True
        response.message = 'Sensor reset complete'
        self.get_logger().info(response.message)
        return response

    # ── Runtime parameter change ─────────────────────────────────
    def _on_param_change(self, params):
        """Handle runtime parameter changes for publish_rate."""
        for param in params:
            if param.name == 'publish_rate':
                new_rate = param.value
                if new_rate <= 0.0:
                    return SetParametersResult(
                        successful=False,
                        reason='publish_rate must be > 0')
                self.timer.cancel()
                self.timer = self.create_timer(1.0 / new_rate, self._timer_cb)
                self.get_logger().info(f'publish_rate changed to {new_rate} Hz')
        return SetParametersResult(successful=True)


def main(args=None):
    """Entry point for the MCP3008 ADC node."""
    rclpy.init(args=args)
    node = MCP3008AdcNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.driver.close()
        node.destroy_node()
        try:
            rclpy.shutdown()
        except Exception:
            pass


if __name__ == '__main__':
    main()
