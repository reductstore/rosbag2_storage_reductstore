# rosbag2_storage_reductstore

ROS 2 `rosbag2` storage plugin for ReductStore, with remote recording and playback commands.

## Installation

### Supported ROS Distributions

Source builds support ROS 2 Humble, Jazzy, and Lyrical. Use the same installation commands below with the distribution matching your Ubuntu release:

| ROS 2 distribution | Ubuntu | Binary release targets |
| --- | --- | --- |
| [Humble](https://docs.ros.org/en/humble/Installation.html) | 22.04 (Jammy) | amd64, arm64 |
| [Jazzy](https://docs.ros.org/en/jazzy/Installation.html) | 24.04 (Noble) | amd64, arm64 |
| [Lyrical](https://docs.ros.org/en/lyrical/Installation.html) | 26.04 (Resolute) | amd64, arm64 |

Clean source builds, installed-plugin discovery, external CMake consumers, and backend recording/playback tests have been verified on amd64 for all three distributions. The arm64 binaries remain release targets, not a claim of completed architecture-specific validation. Humble has a known upstream recorder shutdown limitation described under [Remote Recording](#remote-recording).

**The plugin is not currently available from the ROS apt repository.** The intended package name is `ros-${ROS_DISTRO}-rosbag2-storage-reductstore`; it becomes installable only after the corresponding rosdistro release entry is merged, the ROS buildfarm succeeds, and the binaries are synced to the public repository. Use the source build below in the meantime, subject to the compatibility caveats above.

### Binary Installation (After Publication)

First install ROS 2 and configure its apt repository using the installation link for your distribution in the table above. In a shell without an old source overlay loaded, select the installed distribution. The example uses Humble; use `jazzy` or `lyrical` on their matching Ubuntu releases:

```bash
export ROS_DISTRO=humble
source "/opt/ros/${ROS_DISTRO}/setup.bash"
sudo apt update
sudo apt install "ros-${ROS_DISTRO}-rosbag2-storage-reductstore"
ros2 pkg prefix rosbag2_storage_reductstore
ros2 reductstore --help
```

### Build From Source

Install ROS 2 for the matching Ubuntu version first. Start a new shell that does not source a previous workspace, then create a clean workspace. Select `humble`, `jazzy`, or `lyrical` to match your installed ROS distribution; the commands are otherwise identical:

```bash
export ROS_DISTRO=humble
source "/opt/ros/${ROS_DISTRO}/setup.bash"
sudo apt update
sudo apt install build-essential cmake pkg-config python3-rosdep python3-colcon-common-extensions python3-vcstool
# Run once per machine, if rosdep has not already been initialized:
sudo rosdep init
rosdep update
mkdir -p ~/ros2_reductstore_ws/src
git clone https://github.com/reductstore/rosbag2_storage_reductstore.git \
  ~/ros2_reductstore_ws/src/rosbag2_storage_reductstore
cd ~/ros2_reductstore_ws
rosdep install --from-paths src --ignore-src --rosdistro "${ROS_DISTRO}" -y
colcon build --packages-up-to rosbag2_storage_reductstore \
  --cmake-args -DPython3_EXECUTABLE=/usr/bin/python3
source install/setup.bash
ros2 pkg prefix rosbag2_storage_reductstore
ros2 reductstore --help
```

The repository contains both `rosbag2_storage_reductstore` and `reductcpp_vendor`; keep both in the workspace so `rosdep --ignore-src` resolves only external dependencies. The vendor package fetches and builds ReductCPP v1.21.2, independently of the ROS package release version. The backend requires ReductCPP 1.19 or later for attachment APIs. Native dependencies include `libconcurrentqueue-dev`, `libcpp-httplib-dev`, `libfmt-dev`, `libssl-dev`, and `nlohmann-json3-dev`. The vendor compatibility patches allow the pinned SDK to use the system dependencies supplied by Ubuntu 22.04, 24.04, and 26.04; rosdep installs those dependencies from the package manifests.

For an existing checkout, run the following from the repository root before building. `colcon build` does not install dependencies; `rosdep install` may prompt for your sudo password:

```bash
export ROS_DISTRO=humble # Or jazzy / lyrical, matching your installed ROS distribution.
source "/opt/ros/${ROS_DISTRO}/setup.bash"
rosdep install --from-paths reductcpp_vendor rosbag2_storage_reductstore \
  --ignore-src --rosdistro "${ROS_DISTRO}" -y
rosdep check --from-paths reductcpp_vendor rosbag2_storage_reductstore \
  --ignore-src --rosdistro "${ROS_DISTRO}"
colcon build --packages-up-to rosbag2_storage_reductstore \
  --cmake-args -DPython3_EXECUTABLE=/usr/bin/python3
```

If CMake reports that `cpp-httplib>=0.10.3` is missing, install its development package. The concurrentqueue development package is also required:

```bash
sudo apt-get install libconcurrentqueue-dev libcpp-httplib-dev
pkg-config --modversion cpp-httplib
```

Then rerun the build command above. Installing dependencies requires sudo access; a build without these development packages will continue to fail.

Do not reuse `build/` or `install/` across ROS distributions. Run the tests below before treating a source build as validated.

## Upgrading

Stop active recording and playback before upgrading. Once binaries have been published for your distribution, open a new terminal that sources only `/opt/ros/${ROS_DISTRO}/setup.bash`, not a previous source workspace, and run:

```bash
sudo apt update
sudo apt install --only-upgrade "ros-${ROS_DISTRO}-rosbag2-storage-reductstore"
ros2 pkg prefix rosbag2_storage_reductstore
ros2 reductstore --help
```

An already-sourced overlay cannot be reliably unloaded by sourcing `/opt/ros` again. Disable any automatic sourcing of the old overlay and use a new shell; otherwise it may continue to shadow the apt package. `ros2 pkg prefix` should point under `/opt/ros/${ROS_DISTRO}` for a binary installation.

For source upgrades, fetch and check out the desired upstream release tag, then repeat the rosdep installation and build in a fresh workspace using only the matching ROS underlay. Source only the newly built overlay in a new shell. When changing ROS distributions, use that distribution's matching Ubuntu platform and a separate workspace rather than upgrading an existing overlay in place.

The ReductStore server is deployed and upgraded separately. Upgrading this ROS package or its bundled client SDK does not upgrade the server. Follow the [ReductStore server upgrade instructions](https://www.reduct.store/docs) and check server/client compatibility and backup requirements before a server upgrade.

## Plugin And Configuration

The plugin identifier is `reductstore`. Configuration is a flat YAML connection file:

```yaml
url: http://localhost:8383
api_token_env: REDUCTSTORE_API_TOKEN
max_records_per_batch: 80
```

- `url` is required.
- `api_token` is optional and supplies a token directly. Do not commit plaintext credentials.
- `api_token_env` is optional and names an environment variable holding the token.
- Omitting both token fields uses anonymous access.
- Supplying both token fields, an empty URL, or a missing/empty environment variable is an error. Credential values are never included in errors.
- `max_records_per_batch` is optional, defaults to `80`, and controls the maximum number of messages sent in each write request.

The example configuration is installed as `config/reductstore.yaml.example`.

Each ReductStore bucket is one remote bag. `ros2 reductstore record` and `ros2 reductstore play` use the bucket as a remote identifier, while `--storage-config-file` is the local connection configuration.

## Data Model

ReductStore stores each serialized ROS message as a raw record in an entry named for its ROS topic. The message type definition and serialization metadata are stored as an entry-level `$schema` attachment, keeping the schema adjacent to the topic entry that owns it.

## Remote Recording

`ros2 reductstore record` records directly to a remote bucket:

```bash
ros2 reductstore record [<bucket>] \
  --storage-config-file reductstore.yaml \
  --topics /chatter
```

The command supports topic and service discovery, QoS override files, topic and service filtering, pause controls, cache sizing, simulated time, and log-level selection. Local bag options for output paths, storage selection and presets, compression, bagfile splitting, and snapshot mode are unavailable.

Available transport options depend on the ROS distribution. Humble records topics only; requests for service recording or other options absent from its transport APIs fail explicitly rather than being silently ignored.

Humble's upstream `rosbag2_py` recorder has an observed intermittent shutdown race while publishers are active: it may abort with `Bag is not open. Call open() before writing.` The plugin cannot fix the transport's executor shutdown ordering. Treat Humble recording as provisional until a corrected upstream transport passes validation; CI does not retry or suppress this failure.

Recording requires a new bucket. An existing bucket is rejected to prevent mixing experiments or overwriting messages. Bucket names must begin with an ASCII letter or digit and may otherwise contain only ASCII letters, digits, `.`, `_`, and `-`.


## Remote Playback


`ros2 reductstore play` takes a ReductStore bucket directly. The bucket is not a local path, and the connection configuration remains a local YAML file:

```bash
ros2 reductstore play <bucket> \
  --storage-config-file reductstore.yaml \
  --topics /chatter
```

The command supports playback rate, topic filtering, QoS override files, looping, remapping, start-paused mode, start offsets, acknowledgement waiting, and log-level selection. No local directory or `metadata.yaml` named after `<bucket>` is required. Playback fails if the bucket does not exist and never creates it.


Bagfile size and duration splitting, snapshot mode, and append mode are intentionally unsupported and fail during `open()`.

## Tests

Run from the source workspace after sourcing the matching ROS underlay and `install/setup.bash`. A reachable ReductStore server is needed for integration tests:

```bash
REDUCTSTORE_URL=http://127.0.0.1:8383 \
  colcon test --packages-select rosbag2_storage_reductstore
colcon test-result --verbose
```

Jazzy is the C++ formatting baseline. Humble's older Uncrustify produces incompatible formatting, so that formatter check is skipped on Humble; its other lint and functional tests remain enabled.

### Packaging Dependency Checks

The [ROS package workflow](.github/workflows/ros-package.yml) follows the same Debian dependency-validation approach as `reduct-bridge` for Humble, Jazzy, and Lyrical:

1. Generate Debian metadata with Bloom and check the expected native SDK and sibling ROS package dependencies in `debian/control`.
2. Install the generated build dependencies with `mk-build-deps`, rather than preinstalling the SDK libraries through a separate CI dependency list.
3. Build each Debian package with inherited ROS and workspace environment variables cleared, installing the vendor package before building the plugin.
4. Install the plugin's Debian package through apt and run the installed Python, CLI, plugin-discovery, and external CMake consumer checks using only `/opt/ros/<distribution>`.

The separate [source CI workflow](.github/workflows/ci.yml) retains rosdep-driven builds and backend integration tests across all three distributions. Debian packaging checks validate dependency metadata and installed artifacts; they do not replace functional tests or constitute a completed ROS buildfarm release.

## Publishing Through ROS

Publication is a maintainer operation, not part of installation. No release repository, rosdistro release, or binary publication is established by this documentation. Follow the official [first-time release guide](https://docs.ros.org/en/jazzy/How-To-Guides/Releasing/First-Time-Release.html) and [release team/repository guide](https://docs.ros.org/en/jazzy/How-To-Guides/Releasing/Release-Team-Repository.html):

1. Recheck active distributions and their current Ubuntu/architecture targets. Validate clean builds, tests, installed-package dependencies, and plugin discovery for each intended target. Resolve API and native dependency incompatibilities before submitting a release; a successful Jazzy build does not establish support elsewhere.
2. For a first ROS release, submit a `source` entry for this upstream repository to each intended distribution's `distribution.yaml` in [ros/rosdistro](https://github.com/ros/rosdistro). Wait for package-name and repository review and merge before requesting a new release repository.
3. Join or request a release team and request a separate release repository through the issue templates in [ros2-gbp/ros2-gbp-github-org](https://github.com/ros2-gbp/ros2-gbp-github-org). A `ros2-gbp`-hosted release repository is recommended for all three targets. Do not assume an existing `reductstore/...-release` repository; use the actual provisioned repository URL.
4. Install Bloom and the ROS release tools as described in the official guide. When preparing an actual release, generate and review package-local changelogs with `catkin_generate_changelog --all`, then choose a common ROS package version for both packages in this multi-package repository, separate from the pinned upstream ReductCPP SDK version. Use the standard `catkin_prepare_release` process to update versions and create the upstream release tag. This tool commits, tags, and pushes by default: run it only with release authorization and review its options and your branch protection requirements first.
5. Run Bloom once per distribution, substituting the desired target below. Configure the upstream URL as `https://github.com/reductstore/rosbag2_storage_reductstore.git`, the reviewed upstream release tag, the development branch, and the provisioned release repository when prompted. Release both packages together; the vendor package must be available to the plugin's buildfarm build.

```bash
DISTRO=jazzy
bloom-release --new-track --rosdistro "${DISTRO}" --track "${DISTRO}" rosbag2_storage_reductstore
```

Bloom-generated `tracks.yaml`, Debian packaging, and release tags belong in the separate release repository, not this source repository. For later releases on an existing track, omit `--new-track` and follow the [subsequent release guide](https://docs.ros.org/en/jazzy/How-To-Guides/Releasing/Subsequent-Releases.html).

6. Review Bloom's generated rosdistro pull request, wait for merge and successful buildfarm jobs, then wait for the public apt sync. Only then verify apt installation, upgrades, and plugin discovery on clean target systems and announce binary availability for those targets. Updating source metadata or running Bloom alone does not publish usable binaries.
