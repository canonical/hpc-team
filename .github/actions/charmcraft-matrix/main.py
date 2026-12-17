# Copyright 2026 Canonical Ltd.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

# /// script
# requires-python = ">=3.11"
# dependencies = [
#     "craft-platforms~=0.12.0",
#     "pyyaml",
# ]
# ///

"""Build a GitHub Actions matrix from Charmcraft build plans."""

import argparse
import json
import os
from pathlib import Path

import craft_platforms
import yaml

DEFAULT_RUNNERS = '{"amd64":"ubuntu-26.04","arm64":"ubuntu-26.04-arm"}'


def runners_mapping(value: str) -> dict[str, str]:
    """Parse the runner labels JSON mapping.

    Args:
        value: JSON object mapping architecture names to runner labels.

    Returns:
        The parsed architecture to runner label mapping.

    Raises:
        argparse.ArgumentTypeError: If the value is not a JSON object.
    """
    try:
        runners = json.loads(value)
    except json.JSONDecodeError as error:
        raise argparse.ArgumentTypeError(f"Invalid runners JSON: {error}") from None
    if not isinstance(runners, dict) or not runners:
        raise argparse.ArgumentTypeError("Runners must be a non-empty JSON object")
    for architecture, runner in runners.items():
        if not isinstance(runner, str) or not runner:
            raise argparse.ArgumentTypeError(
                f"Runner for {architecture} must be a non-empty string"
            )
    return runners


def charmcraft_files(patterns: list[str]) -> list[Path]:
    """Expand glob patterns into unique Charmcraft project files.

    Args:
        patterns: Glob patterns relative to the working directory.

    Returns:
        Sorted, deduplicated project file paths.

    Raises:
        ValueError: If no project files match the patterns.
    """
    # `Path.cwd().glob()` returns absolute paths, so relativize the matches
    # to keep the matrix entries independent of the runner workspace path.
    cwd = Path.cwd()
    files: set[Path] = set()
    for pattern in patterns:
        files.update(
            match.relative_to(cwd) for match in cwd.glob(pattern) if match.is_file()
        )
    if not files:
        raise ValueError(f"No Charmcraft project files matched: {patterns}")
    return sorted(files)


def matrix_entries(path: Path, runners: dict[str, str]) -> list[dict[str, str]]:
    """Build matrix entries for one Charmcraft project.

    Args:
        path: Path to the Charmcraft project file.
        runners: Mapping of architecture names to GitHub runner labels.

    Returns:
        One include entry per build architecture, in build-plan order.

    Raises:
        ValueError: If the project defines no platforms, no charm name, or
            declares an architecture with no configured runner.
        craft_platforms.CraftPlatformsError: If the platforms are otherwise
            invalid (for example, no base can be determined).
    """
    project = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(project, dict) or not project.get("platforms"):
        raise ValueError(f"No Charmcraft platforms found in {path}")

    charm = project.get("name")
    if not charm:
        raise ValueError(f"No charm name found in {path}")

    architectures: list[str] = []
    for build_info in craft_platforms.get_build_plan(
        "charmcraft", project_data=project
    ):
        if build_info.build_on not in architectures:
            architectures.append(build_info.build_on)

    entries: list[dict[str, str]] = []
    for architecture in architectures:
        runner = runners.get(architecture)
        if runner is None:
            raise ValueError(f"No runner configured for {architecture}")
        entries.append(
            {
                "charm": charm,
                "charm-path": str(path.parent),
                "architecture": architecture,
                "runner": runner,
            }
        )
    return entries


def build_matrix(
    patterns: list[str], runners: dict[str, str]
) -> dict[str, list[dict[str, str]]]:
    """Build a GitHub Actions matrix object from Charmcraft build plans.

    Args:
        patterns: Glob patterns for Charmcraft project files.
        runners: Mapping of architecture names to GitHub runner labels.

    Returns:
        Matrix object with one include entry per charm and architecture,
        sorted by charm name and then architecture.
    """
    entries: list[dict[str, str]] = []
    for path in charmcraft_files(patterns):
        entries.extend(matrix_entries(path, runners))
    entries.sort(key=lambda entry: (entry["charm"], entry["architecture"]))
    return {"include": entries}


def parse_args() -> argparse.Namespace:
    """Parse the command-line arguments.

    Returns:
        The parsed command-line arguments.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--runners",
        default=DEFAULT_RUNNERS,
        type=runners_mapping,
        help="JSON object mapping architecture names to GitHub runner labels.",
    )
    parser.add_argument(
        "paths",
        nargs="+",
        help="Glob patterns for Charmcraft project files.",
    )
    return parser.parse_args()


def main() -> None:
    """Write the matrix object to the GitHub action output."""
    args = parse_args()
    encoded = json.dumps(build_matrix(list(args.paths), args.runners))
    github_output = os.environ.get("GITHUB_OUTPUT")
    if github_output is not None:
        with Path(github_output).open("a", encoding="utf-8") as output:
            output.write(f"matrix={encoded}\n")
    print(encoded)


if __name__ == "__main__":
    main()
