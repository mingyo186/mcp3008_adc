# Copyright 2025 The mcp3008_adc Authors
#
# Use of this source code is governed by an MIT-style
# license that can be found in the LICENSE file or at
# https://opensource.org/licenses/MIT.
"""Launch file for mcp3008_adc package."""

import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


def generate_launch_description():
    """Generate launch description for MCP3008 ADC node."""
    pkg_dir = get_package_share_directory('mcp3008_adc')
    default_params = os.path.join(pkg_dir, 'config', 'mcp3008_params.yaml')

    return LaunchDescription([
        # ── Launch arguments (override on CLI) ────────
        DeclareLaunchArgument(
            'params_file',
            default_value=default_params,
            description='Full path to the parameter YAML file',
        ),

        # ── MCP3008 ADC Node ─────────────────────────
        Node(
            package='mcp3008_adc',
            executable='mcp3008_node.py',
            name='mcp3008_adc_node',
            output='screen',
            parameters=[LaunchConfiguration('params_file')],
        ),
    ])
