// Copyright 2022, Foxglove Technologies. All rights reserved.
//
// Licensed under the Apache License, Version 2.0 (the "License");
// you may not use this file except in compliance with the License.
// You may obtain a copy of the License at
//
//     http://www.apache.org/licenses/LICENSE-2.0
//
// Unless required by applicable law or agreed to in writing, software
// distributed under the License is distributed on an "AS IS" BASIS,
// WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
// See the License for the specific language governing permissions and
// limitations under the License.

// Vendored from ros2/rosbag2 commit f4873d0c75e08e0114496cb8dec080afe009ffc9:
// rosbag2_storage_mcap/include/rosbag2_storage_mcap/message_definition_cache.hpp
// Modified for private use: namespace/header guard, includes, and removal of exports.
// The full upstream license is shipped in LICENSE.apache2.

#ifndef COMPAT__MESSAGE_DEFINITION_CACHE_HPP_
#define COMPAT__MESSAGE_DEFINITION_CACHE_HPP_

#include <exception>
#include <set>
#include <string>
#include <unordered_map>
#include <utility>

namespace rosbag2_storage_reductstore::detail
{
enum struct Format
{
  IDL,
  MSG,
  UNKNOWN,
};

struct MessageSpec
{
  MessageSpec(Format format, std::string text, const std::string & package_context);
  const std::set<std::string> dependencies;
  const std::string text;
  Format format;
};

struct DefinitionIdentifier
{
  Format format;
  std::string package_resource_name;

  bool operator==(const DefinitionIdentifier & di) const
  {
    return (format == di.format) && (package_resource_name == di.package_resource_name);
  }
};

class DefinitionNotFoundError : public std::exception
{
private:
  std::string name_;

public:
  explicit DefinitionNotFoundError(std::string name)
  : name_(std::move(name))
  {
  }

  const char * what() const noexcept override
  {
    return name_.c_str();
  }
};

class MessageDefinitionCache final
{
public:
  /**
   * Concatenate the message definition with its dependencies into a self-contained schema.
   * The format is different for MSG and IDL definitions, and is described fully here:
   * [MSG](https://mcap.dev/specification/appendix.html#ros2msg-data-format)
   * [IDL](https://mcap.dev/specification/appendix.html#ros2idl-data-format)
   * Throws DefinitionNotFoundError if one or more definition files are missing for the given
   * package resource name.
   */
  std::pair<Format, std::string> get_full_text(const std::string & package_resource_name);

private:
  struct DefinitionIdentifierHash
  {
    std::size_t operator()(const DefinitionIdentifier & di) const
    {
      std::size_t h1 = std::hash<Format>()(di.format);
      std::size_t h2 = std::hash<std::string>()(di.package_resource_name);
      return h1 ^ h2;
    }
  };
  /**
   * Load and parse the message file referenced by the given datatype, or return it from
   * msg_specs_by_datatype
   */
  const MessageSpec & load_message_spec(const DefinitionIdentifier & definition_identifier);

  std::unordered_map<DefinitionIdentifier, MessageSpec, DefinitionIdentifierHash>
  msg_specs_by_definition_identifier_;
};

std::set<std::string> parse_dependencies(
  Format format, const std::string & text,
  const std::string & package_context);

}  // namespace rosbag2_storage_reductstore::detail

#endif  // COMPAT__MESSAGE_DEFINITION_CACHE_HPP_
