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

#include <chrono>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <iterator>
#include <optional>
#include <string>

#include <ament_index_cpp/get_package_share_directory.hpp>

#include "compat/message_definition_cache.hpp"

namespace
{

using rosbag2_storage_reductstore::detail::DefinitionNotFoundError;
using rosbag2_storage_reductstore::detail::Format;
using rosbag2_storage_reductstore::detail::MessageDefinitionCache;

class MessageDefinitionCacheTest : public testing::Test
{
protected:
  void SetUp() override
  {
    prefix_ = std::filesystem::temp_directory_path() /
      ("reductstore_definitions_" + std::to_string(
        std::chrono::steady_clock::now().time_since_epoch().count()));
    const auto index = prefix_ / "share/ament_index/resource_index/packages";
    std::filesystem::create_directories(index);
    std::ofstream(index / "compat_test_msgs").close();
    std::filesystem::create_directories(prefix_ / "share/compat_test_msgs/msg");
    if (const auto * value = std::getenv("AMENT_PREFIX_PATH")) {
      previous_prefix_ = value;
    }
    const auto path = prefix_.string() + (previous_prefix_ ? ":" + *previous_prefix_ : "");
    ASSERT_EQ(setenv("AMENT_PREFIX_PATH", path.c_str(), 1), 0);
  }

  void TearDown() override
  {
    if (previous_prefix_) {
      setenv("AMENT_PREFIX_PATH", previous_prefix_->c_str(), 1);
    } else {
      unsetenv("AMENT_PREFIX_PATH");
    }
    std::filesystem::remove_all(prefix_);
  }

  void write_definition(const std::string & name, const std::string & text)
  {
    std::ofstream(prefix_ / "share/compat_test_msgs/msg" / name) << text;
  }

  std::filesystem::path prefix_;
  std::optional<std::string> previous_prefix_;
};

TEST_F(MessageDefinitionCacheTest, ResolvesInstalledStringWithoutChangingItsSchema)
{
  std::ifstream file(
    ament_index_cpp::get_package_share_directory("std_msgs") + "/msg/String.msg");
  ASSERT_TRUE(file.good());
  const std::string expected{std::istreambuf_iterator<char>(file), {}};
  MessageDefinitionCache source;
  const auto [format, definition] = source.get_full_text("std_msgs/msg/String");
  EXPECT_EQ(format, Format::MSG);
  EXPECT_EQ(definition, expected);
  EXPECT_NE(definition.find("string data"), std::string::npos);
}

TEST_F(MessageDefinitionCacheTest, IncludesInstalledNestedDefinitions)
{
  MessageDefinitionCache source;
  const auto [format, definition] = source.get_full_text("std_msgs/msg/MultiArrayLayout");
  EXPECT_EQ(format, Format::MSG);
  EXPECT_NE(definition.find("MSG: std_msgs/MultiArrayDimension\n"), std::string::npos);
  EXPECT_NE(definition.find("string label"), std::string::npos);
}

TEST_F(MessageDefinitionCacheTest, ResolvesTransitiveDependenciesOnce)
{
  write_definition("Root.msg", "Child child\nLeaf leaf\n");
  write_definition("Child.msg", "Leaf nested\n");
  write_definition("Leaf.msg", "string data\n");
  MessageDefinitionCache source;
  const auto [format, definition] = source.get_full_text("compat_test_msgs/Root");
  EXPECT_EQ(format, Format::MSG);
  EXPECT_NE(definition.find("MSG: compat_test_msgs/Child\n"), std::string::npos);
  const auto leaf = definition.find("MSG: compat_test_msgs/Leaf\n");
  ASSERT_NE(leaf, std::string::npos);
  EXPECT_EQ(definition.find("MSG: compat_test_msgs/Leaf\n", leaf + 1), std::string::npos);
  EXPECT_NE(definition.find("string data\n"), std::string::npos);
}

TEST_F(MessageDefinitionCacheTest, TerminatesCyclicDependencies)
{
  write_definition("First.msg", "Second second\n");
  write_definition("Second.msg", "First first\n");
  MessageDefinitionCache source;
  const auto [format, definition] = source.get_full_text("compat_test_msgs/First");
  EXPECT_EQ(format, Format::MSG);
  const auto first = definition.find("MSG: compat_test_msgs/First\n");
  const auto second = definition.find("MSG: compat_test_msgs/Second\n");
  ASSERT_NE(first, std::string::npos);
  ASSERT_NE(second, std::string::npos);
  EXPECT_EQ(definition.find("MSG: compat_test_msgs/First\n", first + 1), std::string::npos);
  EXPECT_EQ(definition.find("MSG: compat_test_msgs/Second\n", second + 1), std::string::npos);
}

TEST_F(MessageDefinitionCacheTest, FallsBackToCompleteIdlDefinitions)
{
  write_definition("Root.idl", "#include \"compat_test_msgs/msg/Leaf.idl\"\n");
  write_definition("Leaf.idl", "module compat_test_msgs { module msg { struct Leaf {}; }; };\n");
  MessageDefinitionCache source;
  const auto [format, definition] = source.get_full_text("compat_test_msgs/msg/Root");
  EXPECT_EQ(format, Format::IDL);
  EXPECT_NE(definition.find("IDL: compat_test_msgs/msg/Root\n"), std::string::npos);
  EXPECT_NE(definition.find("IDL: compat_test_msgs/msg/Leaf\n"), std::string::npos);
  EXPECT_NE(definition.find("struct Leaf"), std::string::npos);
}

TEST_F(MessageDefinitionCacheTest, FailsForMissingTypesAndDependencies)
{
  MessageDefinitionCache source;
  EXPECT_THROW(source.get_full_text("compat_test_msgs/Missing"), DefinitionNotFoundError);
  write_definition("Root.msg", "Missing missing\n");
  EXPECT_THROW(source.get_full_text("compat_test_msgs/Root"), DefinitionNotFoundError);
}

TEST_F(MessageDefinitionCacheTest, MarksMalformedTypeNamesUnknown)
{
  MessageDefinitionCache source;
  const auto [format, definition] = source.get_full_text("not_a_package_or_type");
  EXPECT_EQ(format, Format::UNKNOWN);
  EXPECT_TRUE(definition.empty());
}

}  // namespace
