// Copyright (c) 2026 ReductStore
//
// Permission is hereby granted, free of charge, to any person obtaining a copy
// of this software and associated documentation files (the "Software"), to deal
// in the Software without restriction, including without limitation the rights
// to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
// copies of the Software, and to permit persons to whom the Software is
// furnished to do so, subject to the following conditions:
//
// The above copyright notice and this permission notice shall be included in
// all copies or substantial portions of the Software.
//
// THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
// IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
// FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL
// THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
// LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
// OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN
// THE SOFTWARE.

#include <gtest/gtest.h>

#include <filesystem>
#include <fstream>
#include <stdexcept>

#include "rosbag2_storage_reductstore/reductstore_storage.hpp"

namespace
{

rosbag2_storage::StorageOptions valid_options()
{
  const auto config_path = std::filesystem::temp_directory_path() /
    "reductstore_storage_open_test.yaml";
  std::ofstream stream(config_path);
  stream << "url: http://localhost:8383\n";
  stream.close();

  rosbag2_storage::StorageOptions options;
  options.uri = "/tmp/my_bag/my_bag_0";
  options.storage_config_uri = config_path.string();
  return options;
}

TEST(Storage, ReportsScaffoldIdentity)
{
  rosbag2_storage_reductstore::ReductStoreStorage storage;
  EXPECT_EQ(storage.get_storage_identifier(), "reductstore");
  EXPECT_EQ(storage.get_relative_file_path(), "");
  EXPECT_EQ(storage.get_bagfile_size(), 0U);
  EXPECT_EQ(storage.get_minimum_split_file_size(), 0U);
}

TEST(Storage, RejectsUnsupportedOpenModesBeforeBackendUse)
{
  rosbag2_storage_reductstore::ReductStoreStorage storage;
  auto options = valid_options();

  options.max_bagfile_size = 1;
  EXPECT_THROW(storage.open(options), std::runtime_error);
  options.max_bagfile_size = 0;
  options.max_bagfile_duration = 1;
  EXPECT_THROW(storage.open(options), std::runtime_error);
  options.max_bagfile_duration = 0;
  options.snapshot_mode = true;
  EXPECT_THROW(storage.open(options), std::runtime_error);
  options.snapshot_mode = false;
  EXPECT_THROW(storage.open(options, rosbag2_storage::storage_interfaces::IOFlag::APPEND),
      std::runtime_error);
}

TEST(Storage, FailsExplicitlyAfterValidOpenValidation)
{
  rosbag2_storage_reductstore::ReductStoreStorage storage;
  EXPECT_THROW(storage.open(valid_options()), std::runtime_error);
}

#if !ROSBAG2_STORAGE_REDUCTSTORE_LEGACY_API
TEST(Storage, RejectsPathsInExplicitBucketNamesBeforeBackendUse)
{
  rosbag2_storage_reductstore::ReductStoreStorage storage;
  auto options = valid_options();
  options.uri = "0_transport-generated-name";
  options.custom_data["reductstore.bucket"] = "../requested-bucket";

  try {
    storage.open(options);
    FAIL() << "Expected the explicit bucket path to be rejected";
  } catch (const std::runtime_error & error) {
    EXPECT_STREQ("ReductStore explicit bucket name must not contain a path", error.what());
  }
}

TEST(Storage, SupportsOnlyAscendingReceivedTimestampReadOrder)
{
  rosbag2_storage_reductstore::ReductStoreStorage storage;
  EXPECT_TRUE(storage.set_read_order({rosbag2_storage::ReadOrder::ReceivedTimestamp, false}));
  EXPECT_THROW(
    storage.set_read_order({rosbag2_storage::ReadOrder::ReceivedTimestamp, true}),
    std::runtime_error);
  EXPECT_THROW(
    storage.set_read_order({rosbag2_storage::ReadOrder::PublishedTimestamp, false}),
    std::runtime_error);
  EXPECT_THROW(
    storage.set_read_order({rosbag2_storage::ReadOrder::File, false}), std::runtime_error);
}
#endif

TEST(Storage, StoresAndResetsReadFilter)
{
  rosbag2_storage_reductstore::ReductStoreStorage storage;
  rosbag2_storage::StorageFilter filter;
  filter.topics = {"/chatter"};
#if !ROSBAG2_STORAGE_REDUCTSTORE_LEGACY_API
  filter.regex = "/chat.*";
#endif
  EXPECT_NO_THROW(storage.set_filter(filter));
  EXPECT_NO_THROW(storage.reset_filter());
}

TEST(Storage, HandlesEmptyReadStateWithoutBackend)
{
  rosbag2_storage_reductstore::ReductStoreStorage storage;
  EXPECT_FALSE(storage.has_next());
  EXPECT_THROW(storage.read_next(), std::runtime_error);
#if !ROSBAG2_STORAGE_REDUCTSTORE_LEGACY_API
  std::vector<rosbag2_storage::MessageDefinition> definitions;
  EXPECT_NO_THROW(storage.get_all_message_definitions(definitions));
  EXPECT_TRUE(definitions.empty());
#endif
}

TEST(Storage, ResultReturningWritesRejectUnopenedStorage)
{
  rosbag2_storage_reductstore::ReductStoreStorage storage;
  EXPECT_THROW(storage.write_message(nullptr), std::runtime_error);
  EXPECT_THROW(storage.write_messages({}), std::runtime_error);
}

}  // namespace
