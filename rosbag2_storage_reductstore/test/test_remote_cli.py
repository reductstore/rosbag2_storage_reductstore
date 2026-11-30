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

"""Regression coverage for remote ReductStore recording and playback."""

import argparse
import configparser
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock
from unittest.mock import patch
import urllib.error
import urllib.request
import uuid

sys.path.insert(0, str(Path(__file__).parents[1] / 'python'))

from rosbag2_storage_reductstore_cli.options import build_storage_options  # noqa: E402
import rosbag2_storage_reductstore_cli.play as play_module  # noqa: E402
from rosbag2_storage_reductstore_cli.play import PlayVerb  # noqa: E402
import rosbag2_storage_reductstore_cli.record as record_module  # noqa: E402
from rosbag2_storage_reductstore_cli.record import RecordVerb  # noqa: E402


class StorageOptions:
    """Capture storage options passed to the factory."""

    def __init__(self, **kwargs):
        """Store keyword arguments as option attributes."""
        self.__dict__.update(kwargs)


class ModernStorageOptions(StorageOptions):
    """Capture options from bindings that support explicit custom data."""

    def __init__(self, **kwargs):
        """Provide the modern custom-data field alongside captured options."""
        super().__init__(**kwargs)
        self.custom_data = {}


class LegacyRecorderStub:
    """Expose only the constructor and blocking method available on Humble."""

    def __init__(self, log_level):
        """Capture the requested logging level."""
        self.log_level = log_level

    def record(self, storage, record_options, node_name):
        """Represent the blocking recording entry point for autospecced mocks."""


class LegacyPlayerStub:
    """Expose only the constructor and blocking method available on Humble."""

    def __init__(self, log_level):
        """Capture the requested logging level."""
        self.log_level = log_level

    def play(self, storage, options):
        """Represent the blocking playback entry point for autospecced mocks."""


class RemoteStorageCliTest(unittest.TestCase):
    """Exercise remote recording and playback CLI behavior."""

    @staticmethod
    def write_config(directory):
        """Write a ReductStore connection config into a directory."""
        config_path = Path(directory) / 'reductstore.yaml'
        config = f"url: {os.environ['REDUCTSTORE_URL']}\n"
        if api_token := os.environ.get('REDUCTSTORE_API_TOKEN'):
            config += f'api_token: {api_token}\n'
        config_path.write_text(config, encoding='utf-8')
        return config_path

    @staticmethod
    def delete_bucket(bucket):
        """Delete a test bucket on the ReductStore server."""
        request = urllib.request.Request(
            f"{os.environ['REDUCTSTORE_URL']}/api/v1/b/{bucket}",
            method='DELETE',
        )
        if api_token := os.environ.get('REDUCTSTORE_API_TOKEN'):
            request.add_header('Authorization', f'Bearer {api_token}')
        try:
            urllib.request.urlopen(request).close()
        except urllib.error.HTTPError as error:
            if error.code != 404:
                raise

    @staticmethod
    def bucket_exists(bucket):
        """Return whether a test bucket exists on the ReductStore server."""
        request = urllib.request.Request(
            f"{os.environ['REDUCTSTORE_URL']}/api/v1/b/{bucket}",
            method='HEAD',
        )
        if api_token := os.environ.get('REDUCTSTORE_API_TOKEN'):
            request.add_header('Authorization', f'Bearer {api_token}')
        try:
            urllib.request.urlopen(request).close()
            return True
        except urllib.error.HTTPError as error:
            if error.code == 404:
                return False
            raise

    @staticmethod
    def record_parser():
        """Build the remote recorder parser."""
        parser = argparse.ArgumentParser()
        RecordVerb().add_arguments(parser, 'ros2 reductstore record')
        return parser

    @staticmethod
    def play_parser():
        """Build the remote player parser."""
        parser = argparse.ArgumentParser()
        PlayVerb().add_arguments(parser, 'ros2 reductstore play')
        return parser

    def wait_for(self, condition, description):
        """Wait for an asynchronous condition before timing out."""
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            if condition():
                return
            time.sleep(0.1)
        self.fail(f'Timed out waiting for {description}.')

    def test_passes_remote_bucket_directly_to_reductstore_storage(self):
        """Pass the bucket directly to ReductStore storage."""
        options = build_storage_options(
            'remote-only-bucket',
            '/tmp/reductstore.yaml',
            StorageOptions,
        )

        self.assertEqual('remote-only-bucket', options.uri)
        self.assertEqual('reductstore', options.storage_id)
        self.assertEqual('/tmp/reductstore.yaml', options.storage_config_uri)

    def test_registers_the_reductstore_command_verbs(self):
        """Expose the ReductStore command with record and play verbs."""
        config = configparser.ConfigParser()
        config.read(Path(__file__).parents[1] / 'setup.cfg')
        entry_points = config['options.entry_points']

        self.assertIn(
            'reductstore = rosbag2_storage_reductstore_cli.command:ReductStoreCommand',
            entry_points['ros2cli.command'],
        )
        self.assertIn(
            'play = rosbag2_storage_reductstore_cli.play:PlayVerb',
            entry_points['rosbag2_storage_reductstore_cli.verb'],
        )
        self.assertIn(
            'record = rosbag2_storage_reductstore_cli.record:RecordVerb',
            entry_points['rosbag2_storage_reductstore_cli.verb'],
        )

    def test_record_help_excludes_unsupported_options(self):
        """Do not expose unsupported local recorder options."""
        result = subprocess.run(
            ['ros2', 'reductstore', 'record', '--help'],
            capture_output=True,
            text=True,
        )

        self.assertEqual(0, result.returncode, result.stdout + result.stderr)
        for option in (
            '--output',
            '--storage ',
            '--compression-',
            '--max-bag-size',
            '--max-bag-duration',
            '--snapshot-mode',
            '--storage-preset-profile',
        ):
            self.assertNotIn(option, result.stdout)

    def test_play_help_excludes_unsupported_service_filters(self):
        """Do not expose service filtering until remote playback supports it."""
        self.assertNotIn('--services', self.play_parser().format_help())

    def test_record_parser_rejects_unsafe_bucket_name(self):
        """Reject a bucket name that can escape the temporary workspace."""
        with self.assertRaises(SystemExit) as error:
            self.record_parser().parse_args(['../outside', '--topics', '/chatter'])

        self.assertEqual(2, error.exception.code)

    def test_record_parser_rejects_compression_options(self):
        """Reject compression until remote playback supports it."""
        with self.assertRaises(SystemExit) as error:
            self.record_parser().parse_args(
                ['bucket', '--topics', '/chatter', '--compression-mode', 'message']
            )

        self.assertEqual(2, error.exception.code)

    def test_records_with_legacy_transport_and_option_names(self):
        """Map Humble topic selection and exclusions to its blocking recorder."""
        options = SimpleNamespace(all=False)

        with tempfile.NamedTemporaryFile() as config:
            args = self.record_parser().parse_args([
                'bucket', '--storage-config-file', config.name, '--all-topics',
                '--exclude-topics', '/exact', '--exclude-regex', '/ignored.*',
            ])
            with patch.object(record_module, 'Recorder', LegacyRecorderStub), \
                    patch.object(LegacyRecorderStub, 'record', autospec=True) as recorded, \
                    patch.object(record_module, 'RecordOptions', return_value=options), \
                    patch.object(record_module, 'StorageOptions', StorageOptions):
                self.assertIsNone(RecordVerb().main(args=args))
            args.storage_config_file.close()

        recorded.assert_called_once()
        recorder, storage, actual, node_name = recorded.call_args.args
        self.assertEqual('info', recorder.log_level)
        self.assertEqual('bucket', Path(storage.uri).name)
        self.assertFalse(Path(storage.uri).exists())
        self.assertNotIn('custom_data', vars(storage))
        self.assertEqual('rosbag2_reductstore_recorder', node_name)
        self.assertTrue(actual.all)
        self.assertRegex('/exact', actual.exclude)
        self.assertRegex('/ignored_topic', actual.exclude)
        self.assertIsNone(re.search(actual.exclude, '/exact_suffix'))
        self.assertNotIn('all_topics', vars(actual))

    def test_rejects_unavailable_legacy_record_options(self):
        """Do not silently ignore filters and controls missing from Humble."""
        for arguments in (
            ['--all-services'], ['--services', '/service'],
            ['--topic-types', 'std_msgs/msg/String'],
            ['--all', '--exclude-topic-types', 'std_msgs/msg/String'],
            ['--all', '--exclude-services', '/service'],
            ['--all', '--disable-keyboard-controls'],
        ):
            with self.subTest(arguments=arguments), tempfile.NamedTemporaryFile() as config:
                args = self.record_parser().parse_args([
                    'bucket', '--storage-config-file', config.name, *arguments,
                ])
                with patch.object(record_module, 'RecordOptions',
                                  return_value=SimpleNamespace(all=False)):
                    self.assertIn('not supported by this rosbag2 version',
                                  RecordVerb().main(args=args))
                args.storage_config_file.close()

    def test_preserves_stateful_recording_lifecycle(self):
        """Keep Jazzy's configured constructor and explicit spin lifecycle."""
        recorder = Mock()
        recorder.record.side_effect = record_module.termination_requested.set
        options = SimpleNamespace(all_topics=False)
        with tempfile.NamedTemporaryFile() as config:
            args = self.record_parser().parse_args([
                '0_requested-bucket', '--storage-config-file', config.name,
                '--topics', '/chatter',
            ])
            with patch.object(record_module, 'Recorder', return_value=recorder) as factory, \
                    patch.object(record_module, 'RecordOptions', return_value=options), \
                    patch.object(record_module, 'StorageOptions', ModernStorageOptions), \
                    patch.object(record_module.rosbag_api,
                                 'convert_service_to_service_event_topic',
                                 side_effect=lambda services: services, create=True):
                self.assertIsNone(RecordVerb().main(args=args))
            args.storage_config_file.close()
        self.assertEqual(options, factory.call_args.args[1])
        self.assertEqual({'reductstore.bucket': '0_requested-bucket'},
                         factory.call_args.args[0].custom_data)
        self.assertEqual(['/chatter'], options.topics)
        recorder.start_spin.assert_called_once_with()
        recorder.record.assert_called_once_with()
        recorder.stop.assert_called_once_with()
        recorder.stop_spin.assert_called_once_with()
        self.assertFalse(record_module.termination_requested.is_set())

    def test_plays_with_legacy_blocking_transport(self):
        """Pass one storage configuration to Humble's blocking player."""
        with tempfile.NamedTemporaryFile() as config:
            args = self.play_parser().parse_args([
                'bucket', '--storage-config-file', config.name, '--topics', '/chatter',
            ])
            with patch.object(play_module, 'Player', LegacyPlayerStub), \
                    patch.object(LegacyPlayerStub, 'play', autospec=True) as played, \
                    patch.object(play_module, 'StorageOptions', StorageOptions):
                self.assertIsNone(PlayVerb().main(args=args))
            args.storage_config_file.close()
        played.assert_called_once()
        player, storage, options = played.call_args.args
        self.assertEqual('info', player.log_level)
        self.assertEqual('bucket', storage.uri)
        self.assertEqual(['/chatter'], options.topics_to_filter)

    def test_waits_with_available_stateful_playback_api(self):
        """Support stateful bindings with and without the exclusive wait method."""
        for exclusive in (False, True):
            with self.subTest(exclusive=exclusive), tempfile.NamedTemporaryFile() as config:
                methods = ['start_spin', 'play', 'stop', 'stop_spin',
                           'wait_for_playback_to_finish']
                if exclusive:
                    methods.append('wait_for_playback_to_finish_exclusively')
                player = Mock(spec=methods)
                wait = (player.wait_for_playback_to_finish_exclusively if exclusive
                        else player.wait_for_playback_to_finish)
                wait.return_value = True
                args = self.play_parser().parse_args([
                    'bucket', '--storage-config-file', config.name,
                ])
                with patch.object(play_module, 'Player', return_value=player), \
                        patch.object(play_module, 'StorageOptions', StorageOptions):
                    self.assertIsNone(PlayVerb().main(args=args))
                args.storage_config_file.close()
                wait.assert_called_once_with(0.1)
                player.start_spin.assert_called_once_with()
                player.stop.assert_called_once_with()
                player.stop_spin.assert_called_once_with()

    @unittest.skipUnless(
        os.environ.get('REDUCTSTORE_URL'),
        'REDUCTSTORE_URL is required for remote playback integration coverage.',
    )
    def test_rejects_a_missing_remote_bucket_without_creating_it(self):
        """Fail playback when a remote bucket does not exist."""
        with tempfile.TemporaryDirectory() as directory:
            config_path = self.write_config(directory)
            bucket = f'remote-only-{uuid.uuid4().hex}'
            try:
                result = subprocess.run(
                    [
                        'ros2',
                        'reductstore',
                        'play',
                        bucket,
                        '--storage-config-file',
                        str(config_path),
                    ],
                    capture_output=True,
                    cwd=directory,
                    text=True,
                )

                self.assertNotEqual(0, result.returncode, result.stdout + result.stderr)
                self.assertFalse(self.bucket_exists(bucket))
                self.assertFalse((Path(directory) / bucket).exists())
            finally:
                self.delete_bucket(bucket)

    @unittest.skipUnless(
        os.environ.get('REDUCTSTORE_URL'),
        'REDUCTSTORE_URL is required for remote recording integration coverage.',
    )
    def test_rejects_recording_to_an_existing_remote_bucket(self):
        """Fail a second recording attempt before it can mix remote data."""
        bucket = f'remote-existing-{uuid.uuid4().hex}'
        with tempfile.TemporaryDirectory() as directory:
            config_path = self.write_config(directory)
            recorder = None
            duplicate = None
            try:
                recorder = subprocess.Popen(
                    [
                        'ros2',
                        'reductstore',
                        'record',
                        bucket,
                        '--storage-config-file',
                        str(config_path),
                        '--topics',
                        '/chatter',
                    ],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    cwd=directory,
                    text=True,
                )
                self.wait_for(
                    lambda: self.bucket_exists(bucket),
                    'the first remote recorder to create its bucket',
                )
                recorder.send_signal(signal.SIGINT)
                output, _ = recorder.communicate(timeout=30)
                self.assertEqual(0, recorder.returncode, output)

                duplicate = subprocess.Popen(
                    [
                        'ros2',
                        'reductstore',
                        'record',
                        bucket,
                        '--storage-config-file',
                        str(config_path),
                        '--topics',
                        '/chatter',
                    ],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    cwd=directory,
                    text=True,
                )
                self.wait_for(
                    lambda: duplicate.poll() is not None,
                    'the duplicate remote recorder to reject the existing bucket',
                )
                output, _ = duplicate.communicate(timeout=30)
                self.assertNotEqual(0, duplicate.returncode, output)
            finally:
                if recorder and recorder.poll() is None:
                    recorder.send_signal(signal.SIGINT)
                    recorder.communicate(timeout=30)
                if duplicate and duplicate.poll() is None:
                    duplicate.send_signal(signal.SIGINT)
                    duplicate.communicate(timeout=30)
                self.delete_bucket(bucket)

    @unittest.skipUnless(
        os.environ.get('REDUCTSTORE_URL'),
        'REDUCTSTORE_URL is required for remote recording integration coverage.',
    )
    def test_records_to_a_timestamped_bucket_when_omitted(self):
        """Record to a timestamped remote bucket when no bucket is supplied."""
        import rclpy
        from rclpy.qos import qos_profile_sensor_data
        from std_msgs.msg import String

        bucket = None
        with tempfile.TemporaryDirectory() as directory:
            config_path = self.write_config(directory)
            rclpy.init()
            node = rclpy.create_node('remote_default_record_test')
            publisher = node.create_publisher(String, '/chatter', qos_profile_sensor_data)
            spin_thread = threading.Thread(target=rclpy.spin, args=(node,), daemon=True)
            spin_thread.start()
            recorder = subprocess.Popen(
                [
                    'ros2',
                    'reductstore',
                    'record',
                    '--storage-config-file',
                    str(config_path),
                    '--topics',
                    '/chatter',
                ],
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                cwd=directory,
                text=True,
            )
            try:
                def recorder_subscribed():
                    if recorder.poll() is not None:
                        self.fail(recorder.communicate()[0])
                    return node.count_subscribers('/chatter') > 0

                self.wait_for(recorder_subscribed, 'the default remote recorder subscription')
                publisher.publish(String(data='hello-reductstore'))
                recorder.send_signal(signal.SIGINT)
                output, _ = recorder.communicate(timeout=30)
                self.assertEqual(0, recorder.returncode, output)
                bucket_pattern = (
                    r"bucket='(rosbag2_\d{4}_\d{2}_\d{2}-\d{2}_\d{2}_\d{2})'"
                )
                match = re.search(bucket_pattern, output)
                self.assertIsNotNone(match, output)
                bucket = match.group(1)
                self.assertFalse((Path(directory) / bucket).exists())
            finally:
                if recorder.poll() is None:
                    recorder.send_signal(signal.SIGINT)
                    recorder.communicate(timeout=30)
                node.destroy_node()
                rclpy.shutdown()
                if bucket:
                    self.delete_bucket(bucket)

    @unittest.skipUnless(
        os.environ.get('REDUCTSTORE_URL'),
        'REDUCTSTORE_URL is required for remote playback integration coverage.',
    )
    def test_records_and_plays_to_a_remapped_topic_without_a_local_directory(self):
        """Record and replay messages through a remote bucket without local output."""
        import rclpy
        from rclpy.qos import qos_profile_sensor_data
        from std_msgs.msg import String

        bucket = f'0_remote-record-{uuid.uuid4().hex}'
        with tempfile.TemporaryDirectory() as directory:
            config_path = self.write_config(directory)
            rclpy.init()
            node = rclpy.create_node('remote_record_test')
            received = []
            publisher = node.create_publisher(String, '/chatter', qos_profile_sensor_data)
            spin_thread = threading.Thread(target=rclpy.spin, args=(node,), daemon=True)
            spin_thread.start()
            recorder = subprocess.Popen(
                [
                    'ros2',
                    'reductstore',
                    'record',
                    bucket,
                    '--storage-config-file',
                    str(config_path),
                    '--topics',
                    '/chatter',
                ],
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                cwd=directory,
                text=True,
            )
            player = None
            try:
                def recorder_subscribed():
                    if recorder.poll() is not None:
                        self.fail(recorder.communicate()[0])
                    return node.count_subscribers('/chatter') > 0

                self.wait_for(recorder_subscribed, 'the remote recorder subscription')
                for _ in range(20):
                    publisher.publish(String(data='hello-reductstore'))
                    time.sleep(0.1)
                recorder.send_signal(signal.SIGINT)
                output, _ = recorder.communicate(timeout=30)
                self.assertEqual(0, recorder.returncode, output)
                self.assertFalse((Path(directory) / bucket).exists())
                node.create_subscription(
                    String,
                    '/replayed_chatter',
                    lambda message: received.append(message.data),
                    qos_profile_sensor_data,
                )
                player = subprocess.Popen(
                    [
                        'ros2',
                        'reductstore',
                        'play',
                        bucket,
                        '--storage-config-file',
                        str(config_path),
                        '--remap',
                        '/chatter:=/replayed_chatter',
                    ],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    cwd=directory,
                    text=True,
                )

                def replayed_message():
                    if 'hello-reductstore' in received:
                        return True
                    if player.poll() is None:
                        return False
                    self.fail(player.communicate()[0])

                self.wait_for(replayed_message, 'a replayed remapped message')
                output, _ = player.communicate(timeout=30)
                self.assertEqual(0, player.returncode, output)
            finally:
                if recorder.poll() is None:
                    recorder.send_signal(signal.SIGINT)
                    recorder.communicate(timeout=30)
                if player and player.poll() is None:
                    player.send_signal(signal.SIGINT)
                    player.communicate(timeout=30)
                node.destroy_node()
                rclpy.shutdown()
                self.delete_bucket(bucket)

    @unittest.skipUnless(
        os.environ.get('REDUCTSTORE_URL'),
        'REDUCTSTORE_URL is required for remote playback integration coverage.',
    )
    def test_plays_only_the_selected_topics(self):
        """Replay only the topics passed to --topics and exclude the rest."""
        import rclpy
        from rclpy.qos import qos_profile_sensor_data
        from std_msgs.msg import String

        bucket = f'remote-filter-{uuid.uuid4().hex}'
        with tempfile.TemporaryDirectory() as directory:
            config_path = self.write_config(directory)
            rclpy.init()
            node = rclpy.create_node('remote_filter_test')
            chatter_pub = node.create_publisher(String, '/chatter', qos_profile_sensor_data)
            other_pub = node.create_publisher(String, '/other', qos_profile_sensor_data)
            spin_thread = threading.Thread(target=rclpy.spin, args=(node,), daemon=True)
            spin_thread.start()
            recorder = subprocess.Popen(
                [
                    'ros2',
                    'reductstore',
                    'record',
                    bucket,
                    '--storage-config-file',
                    str(config_path),
                    '--topics',
                    '/chatter',
                    '/other',
                ],
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                cwd=directory,
                text=True,
            )
            player = None
            try:
                def recorder_subscribed():
                    if recorder.poll() is not None:
                        self.fail(recorder.communicate()[0])
                    return (node.count_subscribers('/chatter') > 0 and
                            node.count_subscribers('/other') > 0)

                self.wait_for(recorder_subscribed, 'the remote recorder subscriptions')
                for _ in range(20):
                    chatter_pub.publish(String(data='chatter-msg'))
                    other_pub.publish(String(data='other-msg'))
                    time.sleep(0.1)
                recorder.send_signal(signal.SIGINT)
                output, _ = recorder.communicate(timeout=30)
                self.assertEqual(0, recorder.returncode, output)

                received_chatter = []
                received_other = []
                node.create_subscription(
                    String,
                    '/chatter',
                    lambda message: received_chatter.append(message.data),
                    qos_profile_sensor_data,
                )
                node.create_subscription(
                    String,
                    '/other',
                    lambda message: received_other.append(message.data),
                    qos_profile_sensor_data,
                )
                player = subprocess.Popen(
                    [
                        'ros2',
                        'reductstore',
                        'play',
                        bucket,
                        '--storage-config-file',
                        str(config_path),
                        '--topics',
                        '/chatter',
                    ],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    cwd=directory,
                    text=True,
                )

                def replayed_chatter():
                    if 'chatter-msg' in received_chatter:
                        return True
                    if player.poll() is None:
                        return False
                    self.fail(player.communicate()[0])

                self.wait_for(replayed_chatter, 'a replayed /chatter message')
                output, _ = player.communicate(timeout=30)
                self.assertEqual(0, player.returncode, output)
                self.assertEqual([], received_other)
            finally:
                if recorder.poll() is None:
                    recorder.send_signal(signal.SIGINT)
                    recorder.communicate(timeout=30)
                if player and player.poll() is None:
                    player.send_signal(signal.SIGINT)
                    player.communicate(timeout=30)
                node.destroy_node()
                rclpy.shutdown()
                self.delete_bucket(bucket)

    @unittest.skipUnless(
        os.environ.get('REDUCTSTORE_URL'),
        'REDUCTSTORE_URL is required for remote batching integration coverage.',
    )
    def test_records_and_replays_all_messages_across_backend_batches(self):
        """Record and replay ordered messages split across backend batches."""
        import rclpy
        from rclpy.qos import QoSProfile
        from std_msgs.msg import String

        bucket = f'remote-batch-{uuid.uuid4().hex}'
        expected = [f'batch-{index}' for index in range(13)]
        with tempfile.TemporaryDirectory() as directory:
            config_path = self.write_config(directory)
            with config_path.open('a', encoding='utf-8') as config:
                config.write('max_records_per_batch: 5\n')
            rclpy.init()
            node = rclpy.create_node('remote_batch_test')
            qos = QoSProfile(depth=100)
            publisher = node.create_publisher(String, '/chatter', qos)
            spin_thread = threading.Thread(target=rclpy.spin, args=(node,), daemon=True)
            spin_thread.start()
            recorder = subprocess.Popen(
                [
                    'ros2',
                    'reductstore',
                    'record',
                    bucket,
                    '--storage-config-file',
                    str(config_path),
                    '--max-cache-size',
                    '1048576',
                    '--topics',
                    '/chatter',
                ],
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                cwd=directory,
                text=True,
            )
            player = None
            received = []
            try:
                def recorder_subscribed():
                    if recorder.poll() is not None:
                        self.fail(recorder.communicate()[0])
                    return node.count_subscribers('/chatter') > 0

                self.wait_for(recorder_subscribed, 'the batched remote recorder subscription')
                for message in expected:
                    publisher.publish(String(data=message))
                    time.sleep(0.05)
                recorder.send_signal(signal.SIGINT)
                output, _ = recorder.communicate(timeout=30)
                self.assertEqual(0, recorder.returncode, output)

                def received_expected_sequence():
                    return any(
                        received[index:index + len(expected)] == expected
                        for index in range(len(received) - len(expected) + 1)
                    )

                node.create_subscription(
                    String,
                    '/replayed_chatter',
                    lambda message: received.append(message.data),
                    qos,
                )
                player = subprocess.Popen(
                    [
                        'ros2',
                        'reductstore',
                        'play',
                        bucket,
                        '--storage-config-file',
                        str(config_path),
                        '--remap',
                        '/chatter:=/replayed_chatter',
                        '--loop',
                    ],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    cwd=directory,
                    text=True,
                )

                def replay_complete():
                    if received_expected_sequence():
                        return True
                    if player.poll() is None:
                        return False
                    self.fail(player.communicate()[0])

                self.wait_for(replay_complete, 'all messages from the batched remote recording')
                player.send_signal(signal.SIGINT)
                output, _ = player.communicate(timeout=30)
                self.assertEqual(0, player.returncode, output)
                self.assertTrue(received_expected_sequence())
            finally:
                if recorder.poll() is None:
                    recorder.send_signal(signal.SIGINT)
                    recorder.communicate(timeout=30)
                if player and player.poll() is None:
                    player.send_signal(signal.SIGINT)
                    player.communicate(timeout=30)
                node.destroy_node()
                rclpy.shutdown()
                self.delete_bucket(bucket)

    def test_record_fails_without_a_local_directory_when_unreachable(self):
        """Fail recording cleanly when the ReductStore server is unreachable."""
        with tempfile.TemporaryDirectory() as directory:
            config_path = Path(directory) / 'reductstore.yaml'
            config_path.write_text('url: http://127.0.0.1:1\n', encoding='utf-8')
            bucket = f'remote-unreachable-{uuid.uuid4().hex}'
            result = subprocess.run(
                [
                    'ros2',
                    'reductstore',
                    'record',
                    bucket,
                    '--storage-config-file',
                    str(config_path),
                    '--topics',
                    '/chatter',
                ],
                capture_output=True,
                cwd=directory,
                text=True,
                timeout=30,
            )

            self.assertNotEqual(0, result.returncode, result.stdout + result.stderr)
            self.assertFalse((Path(directory) / bucket).exists())

    def test_play_fails_when_the_remote_server_is_unreachable(self):
        """Fail playback cleanly when the ReductStore server is unreachable."""
        with tempfile.TemporaryDirectory() as directory:
            config_path = Path(directory) / 'reductstore.yaml'
            config_path.write_text('url: http://127.0.0.1:1\n', encoding='utf-8')
            bucket = f'remote-unreachable-{uuid.uuid4().hex}'
            result = subprocess.run(
                [
                    'ros2',
                    'reductstore',
                    'play',
                    bucket,
                    '--storage-config-file',
                    str(config_path),
                ],
                capture_output=True,
                cwd=directory,
                text=True,
                timeout=30,
            )

            self.assertNotEqual(0, result.returncode, result.stdout + result.stderr)
            self.assertFalse((Path(directory) / bucket).exists())


if __name__ == '__main__':
    unittest.main()
