# Copyright (c) 2026 ReductStore
#
# Permission is hereby granted, free of charge, to any person obtaining a copy
# of this software and associated documentation files (the "Software"), to deal
# in the Software without restriction, including without limitation the rights
# to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
# copies of the Software, and to permit persons to whom the Software is
# furnished to do so, subject to the following conditions:
#
# The above copyright notice and this permission notice shall be included in
# all copies or substantial portions of the Software.
#
# THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
# IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
# FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL
# THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
# LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
# OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN
# THE SOFTWARE.

"""Exercise the installed package without source-tree imports or build targets."""

import os
from pathlib import Path
import subprocess
import sys
import tempfile
import textwrap
import unittest


class InstallationTest(unittest.TestCase):
    """Check CLI entry points, plugin loading, and the public CMake export."""

    def test_installed_package(self):
        """Build an external installed consumer and run Python checks from /tmp."""
        with tempfile.TemporaryDirectory(prefix='reductstore-consumer-', dir='/tmp') as temp:
            directory = Path(temp)
            # Keep ROS setup's installed Python paths, but never add a source override.
            environment = os.environ.copy()
            self.run_command([
                sys.executable, '-c', textwrap.dedent("""\
                    from pathlib import Path
                    from ament_index_python.packages import get_package_prefix
                    import rosbag2_py
                    import rosbag2_storage_reductstore_cli

                    prefix = Path(get_package_prefix('rosbag2_storage_reductstore')).resolve()
                    module = Path(rosbag2_storage_reductstore_cli.__file__).resolve()
                    assert prefix in module.parents, (prefix, module)
                    assert 'reductstore' in rosbag2_py.get_registered_readers()
                    assert 'reductstore' in rosbag2_py.get_registered_writers()
                """),
            ], directory, environment)
            for command in ([], ['record'], ['play']):
                self.run_command(
                    ['ros2', 'reductstore', *command, '--help'], directory, environment)

            (directory / 'CMakeLists.txt').write_text(textwrap.dedent("""\
                cmake_minimum_required(VERSION 3.16)
                project(reductstore_consumer LANGUAGES CXX)
                find_package(rosbag2_storage_reductstore REQUIRED)
                add_executable(installed_probe probe.cpp)
                target_link_libraries(installed_probe PRIVATE
                  rosbag2_storage_reductstore::rosbag2_storage_reductstore)
                install(TARGETS installed_probe RUNTIME DESTINATION bin)
            """), encoding='utf-8')
            (directory / 'probe.cpp').write_text(textwrap.dedent("""\
                #include <pluginlib/class_loader.hpp>
                #include <rosbag2_storage_reductstore/reductstore_storage.hpp>
                #include <string>

                int main()
                {
                  // Public headers, C++ standard, and SDK dependencies must be exported.
                  rosbag2_storage_reductstore::ReductStoreStorage direct;
                  if (direct.get_storage_identifier() != "reductstore") {
                    return 1;
                  }
                  pluginlib::ClassLoader<
                    rosbag2_storage::storage_interfaces::ReadWriteInterface> loader(
                    "rosbag2_storage", "rosbag2_storage::storage_interfaces::ReadWriteInterface");
                  auto plugin = loader.createUniqueInstance("reductstore");
                  return plugin->get_storage_identifier() == "reductstore" ? 0 : 2;
                }
            """), encoding='utf-8')
            build = directory / 'build'
            prefix = directory / 'install'
            self.run_command([
                'cmake', '-S', str(directory), '-B', str(build),
                f'-DCMAKE_INSTALL_PREFIX={prefix}',
            ], directory, environment)
            self.run_command(['cmake', '--build', str(build), '--parallel', '2'],
                             directory, environment)
            self.run_command(['cmake', '--install', str(build)], directory, environment)
            self.run_command([str(prefix / 'bin' / 'installed_probe')], directory, environment)

    def run_command(self, command, directory, environment):
        """Report complete subprocess diagnostics when an installation check fails."""
        result = subprocess.run(
            command, cwd=directory, env=environment, stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, text=True, timeout=180, check=False)
        self.assertEqual(result.returncode, 0, f'{command!r}\n{result.stdout}')


if __name__ == '__main__':
    unittest.main()
