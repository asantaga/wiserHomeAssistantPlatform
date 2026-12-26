"""Package Wiser with local development cards or published release assets."""

import argparse
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
from urllib.request import Request, urlopen
from zipfile import BadZipFile, ZIP_DEFLATED, ZipFile

from packaging.version import InvalidVersion, Version

from fetch_card_releases import (
    fetch_cards,
    repository_overrides,
    select_repositories,
    validate_registry,
)

ROOT = Path(__file__).resolve().parents[1]
API_PACKAGE = "aioWiserHeatAPI"
API_RELEASES_URL = "https://pypi.org/pypi/aioWiserHeatAPI/json"


def api_requirement(manifest, *, allow_prerelease=False):
    """Return the pinned API requirement and validate it for the channel."""
    requirements = manifest.get("requirements", [])
    matches = [
        index
        for index, requirement in enumerate(requirements)
        if requirement.startswith(API_PACKAGE)
    ]
    if len(matches) != 1:
        raise ValueError(
            f"Expected exactly one {API_PACKAGE} requirement"
        )
    requirement = requirements[matches[0]]
    prefix = f"{API_PACKAGE}=="
    if not requirement.startswith(prefix):
        raise ValueError(f"Expected a released {API_PACKAGE} version pin")
    version = Version(requirement.removeprefix(prefix))
    if version.is_devrelease or (version.is_prerelease and not allow_prerelease):
        raise ValueError(f"Expected a stable {API_PACKAGE} version pin")
    return requirements, matches[0], version


def latest_api_prerelease(released_version):
    """Return the newest usable API prerelease newer than the released pin."""
    request = Request(API_RELEASES_URL, headers={"User-Agent": "wiser-packager"})
    try:
        with urlopen(request, timeout=30) as response:
            releases = json.load(response).get("releases", {})
    except (OSError, ValueError):
        return None

    candidates = []
    for value, files in releases.items():
        try:
            version = Version(value)
        except InvalidVersion:
            continue
        if (
            version > released_version
            and version.is_prerelease
            and any(not file.get("yanked", False) for file in files)
        ):
            candidates.append(version)
    return max(candidates) if candidates else None


def set_api_requirement(
    manifest_path,
    channel,
    release=False,
    use_installed_api=False,
):
    """Select API handling for local, prerelease, and release packages."""
    if release and use_installed_api:
        raise ValueError("--use-installed-api cannot be combined with --release")

    manifest = json.loads(manifest_path.read_text("utf-8"))
    if use_installed_api:
        # Explicit local testing uses whichever API is already installed.
        manifest["requirements"] = [
            requirement for requirement in manifest.get("requirements", [])
            if not requirement.startswith(API_PACKAGE)
        ]
    else:
        requirements, index, pinned_version = api_requirement(
            manifest, allow_prerelease=channel == "dev"
        )
        if channel == "dev":
            # Prefer a newer published API prerelease, retaining the source pin
            # if none is available or PyPI cannot be checked.
            if prerelease := latest_api_prerelease(pinned_version):
                requirements[index] = f"{API_PACKAGE}=={prerelease}"

    manifest_path.write_text(f"{json.dumps(manifest, indent=2)}\n", encoding="utf-8")


def unpacked_output_path(output):
    """Keep the unpacked directory distinct from the archive path."""
    return output.with_suffix("") if output.suffix else output.with_suffix(".unpacked")


def matches_previous_build(directory, output):
    """Check that replacing the unpacked directory will discard only build files."""
    if directory.is_symlink() or not directory.is_dir() or not output.is_file():
        return False

    paths = list(directory.rglob("*"))
    if any(path.is_symlink() or not (path.is_dir() or path.is_file()) for path in paths):
        return False
    files = {
        path.relative_to(directory).as_posix(): path
        for path in paths
        if path.is_file() and path.name != ".DS_Store"
    }
    try:
        with ZipFile(output) as archive:
            archive_files = {
                name for name in archive.namelist()
                if Path(name).name != ".DS_Store"
            }
            return files.keys() == archive_files and all(
                path.read_bytes() == archive.read(name) for name, path in files.items()
            )
    except (BadZipFile, OSError):
        return False


def build_local_frontends(local_root, repositories, definitions, channel):
    """Rebuild every selected frontend before packaging local bundles."""
    projects = {}
    for card, repository in repositories.items():
        project = Path(local_root).resolve() / repository.rsplit("/", 1)[-1]
        if not (project / "package.json").is_file():
            raise ValueError(f"Missing local frontend repository: {project}")
        if not (project / "scripts/build.mjs").is_file():
            raise ValueError(f"Missing frontend build script: {project / 'scripts/build.mjs'}")
        projects.setdefault(project, []).append(definitions[card]["filename"])

    # Check every checkout before starting builds, which may advance dev versions.
    node = shutil.which("node")
    if node is None:
        raise ValueError("Node.js is required for --build-frontend")
    for project, filenames in projects.items():
        print(f"Building frontend: {project.name}", flush=True)
        flag = "--dev" if channel == "dev" else "--release"
        subprocess.run([node, "scripts/build.mjs", flag], cwd=project, check=True)
        for filename in filenames:
            if not (project / "dist" / filename).is_file():
                raise ValueError(f"Frontend build did not produce {project / 'dist' / filename}")


def build(
    source,
    output,
    local_root,
    channel,
    repositories=None,
    release=False,
    without_frontend=False,
    use_installed_api=False,
    build_frontend=False,
):
    """Stage a fresh integration and replace both outputs after a successful build."""
    if build_frontend and (
        release or without_frontend or local_root is None
    ):
        raise ValueError(
            "--build-frontend requires local repositories and cannot be combined "
            "with --release or --without-frontend"
        )
    # Published builds ignore local bundles unless explicitly rebuilding them.
    if release or (channel == "stable" and not build_frontend):
        local_root = None
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as temporary:
        staging = Path(temporary) / "wiser"
        shutil.copytree(
            source, staging,
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".DS_Store"),
        )
        set_api_requirement(
            staging / "manifest.json",
            channel,
            release=release,
            use_installed_api=use_installed_api,
        )
        manifest = validate_registry(
            json.loads((staging / "frontend/cards.json").read_text("utf-8"))
        )
        definitions = {card["id"]: card for card in manifest}
        selected_repositories = select_repositories(definitions, repositories or {})
        if build_frontend:
            build_local_frontends(local_root, selected_repositories, definitions, channel)
        report = fetch_cards(
            channel,
            staging / "frontend",
            selected_repositories,
            local_root=local_root,
            definitions=definitions,
            skip_unavailable=True,
            omit=without_frontend,
        )
        archive_path = Path(temporary) / "wiser.zip"
        with ZipFile(archive_path, "w", compression=ZIP_DEFLATED) as archive:
            for path in sorted(staging.rglob("*")):
                if path.is_file() and path.name != ".DS_Store":
                    archive.write(path, path.relative_to(staging))
        with ZipFile(archive_path) as archive:
            if archive.testzip() is not None:
                raise ValueError("Package integrity check failed")
        report_path = Path(temporary) / "card-releases.json"
        shutil.copyfile(
            staging / "frontend/card-releases.json",
            report_path,
        )

        directory_output = unpacked_output_path(output)
        previous_directory = Path(temporary) / "previous-wiser"
        if directory_output.exists() or directory_output.is_symlink():
            if not matches_previous_build(directory_output, output):
                raise ValueError(
                    f"Cannot replace {directory_output}: it does not match the previous build ZIP"
                )
            directory_output.replace(previous_directory)
        try:
            staging.replace(directory_output)
            archive_path.replace(output)
        except Exception:
            if directory_output.is_dir() and not directory_output.is_symlink():
                shutil.rmtree(directory_output)
            else:
                directory_output.unlink(missing_ok=True)
            if previous_directory.exists() or previous_directory.is_symlink():
                previous_directory.replace(directory_output)
            raise

        report_path.replace(output.parent / "card-releases.json")
        (output.parent / "panel-config-release.json").unlink(missing_ok=True)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--channel", choices=["dev", "stable"], default="dev")
    parser.add_argument(
        "--release",
        action="store_true",
        help=(
            "Build a release package using published frontend assets and "
            "release-aware API selection"
        ),
    )
    parser.add_argument("--local-root", type=Path, default=ROOT.parent,
                        help="Directory containing sibling card repositories")
    parser.add_argument("--output", type=Path, default=ROOT / "dist/wiser.zip")
    parser.add_argument("--repository", action="append", default=[], metavar="ID=OWNER/REPO")
    parser.add_argument(
        "--build-frontend",
        action="store_true",
        help="Rebuild all local cards/panels (--dev or --release to match --channel) before packaging",
    )
    parser.add_argument(
        "--without-frontend",
        action="store_true",
        help="Package cards.json without any card or panel JavaScript bundles",
    )
    parser.add_argument(
        "--use-installed-api",
        action="store_true",
        help=(
            "Omit the API requirement and use the API already installed in "
            "Home Assistant (local builds only)"
        ),
    )
    args = parser.parse_args()
    try:
        report = build(
            ROOT / "custom_components/wiser", args.output, args.local_root,
            args.channel,
            repository_overrides(args.repository),
            release=args.release,
            without_frontend=args.without_frontend,
            use_installed_api=args.use_installed_api,
            build_frontend=args.build_frontend,
        )
    except Exception as error:
        parser.exit(1, f"Build failed: {error}\n")
    print(json.dumps(report, indent=2))
    print(f"Built {args.output.resolve()}")
    print(f"Built {unpacked_output_path(args.output).resolve()}")


if __name__ == "__main__":
    main()
