#!/usr/bin/env python3
"""Validate the tag, package native binaries, and prepare one release manifest."""

import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tarfile
import tomllib
import zipfile

ROOT = Path.cwd()
SUPPORTED_TARGETS = {
    "x86_64-unknown-linux-gnu": "ubuntu-24.04",
    "aarch64-unknown-linux-gnu": "ubuntu-24.04-arm",
    "aarch64-apple-darwin": "macos-15",
    "x86_64-apple-darwin": "macos-15-intel",
    "x86_64-pc-windows-msvc": "windows-2025",
}
VERSION_PATTERN = re.compile(r"v(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)(?:-([0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?")


def command(*args):
    return subprocess.check_output(args, cwd=ROOT, text=True).strip()


def read_release():
    with (ROOT / "release.toml").open("rb") as file:
        config = tomllib.load(file)
    binary = config["binary"]
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*", binary):
        raise ValueError("Invalid binary name in release.toml")
    targets = config["targets"]
    triples = [target["triple"] for target in targets]
    if not targets or len(set(triples)) != len(triples):
        raise ValueError("Release requires a nonempty list of unique native targets")
    for target in targets:
        if (set(target) != {"runner", "triple"}
            or not re.fullmatch(r"[a-z0-9_-]+", target["triple"])
            or SUPPORTED_TARGETS.get(target["triple"]) != target["runner"]):
            raise ValueError(f"Invalid release target: {target}")
    return binary, targets


def exact_tag():
    tag = os.environ.get("GITHUB_REF_NAME", "")
    match = VERSION_PATTERN.fullmatch(tag)
    if os.environ.get("GITHUB_REF_TYPE") != "tag" or match is None:
        raise ValueError("Select an existing exact vMAJOR.MINOR.PATCH[-PRERELEASE] tag")
    if match[4] and any(part.isdigit() and len(part) > 1 and part.startswith("0") for part in match[4].split(".")):
        raise ValueError("A numeric prerelease identifier cannot have leading zeros")
    tag_commit = command("git", "rev-parse", "--verify", f"refs/tags/{tag}^{{commit}}")
    event_commit = command("git", "rev-parse", "--verify", f"{os.environ['GITHUB_SHA']}^{{commit}}")
    if tag_commit != command("git", "rev-parse", "HEAD") or tag_commit != event_commit:
        raise ValueError("The tag, event commit, and checkout must identify the same source")
    return tag


def write_output(key, value):
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as file:
        file.write(f"{key}={value}\n")


def archive_name(binary, tag, triple):
    extension = ".zip" if "windows" in triple else ".tar.gz"
    return f"{binary}-{tag}-{triple}{extension}"


def preflight():
    tag = exact_tag()
    _, targets = read_release()
    for path in ("dist", "artifacts"):
        if (ROOT / path).exists():
            raise ValueError(f"Release output directory already exists: {path}")
    write_output("tag", tag)
    write_output("matrix", json.dumps({"include": targets}, separators=(",", ":")))


def package(triple):
    tag = exact_tag()
    binary_name, targets = read_release()
    if triple not in {target["triple"] for target in targets}:
        raise ValueError(f"Unsupported release target: {triple}")
    actual_host = re.search(r"^host: (.+)$", command("rustc", "-vV"), re.MULTILINE)
    if actual_host is None or actual_host[1] != triple:
        raise ValueError(f"The release target {triple} requires a matching native runner")
    environment = {**os.environ, "RELEASE_VERSION": tag[1:]}
    subprocess.run(["cargo", "test", "--locked", "--workspace", "--target", triple], cwd=ROOT, env=environment, check=True)
    subprocess.run(["cargo", "build", "--locked", "--release", "--workspace", "--bin", binary_name, "--target", triple], cwd=ROOT, env=environment, check=True)
    executable = binary_name + (".exe" if "windows" in triple else "")
    binary = ROOT / "target" / triple / "release" / executable
    version = subprocess.check_output([str(binary), "--version"], text=True, cwd=ROOT)
    if tag[1:] not in version.split():
        raise ValueError("The built CLI must report the release version via --version")
    files = [(binary, executable, 0o755), (ROOT / "LICENSE", "LICENSE", 0o644)]
    dist = ROOT / "dist"
    dist.mkdir(exist_ok=True)
    destination = dist / archive_name(binary_name, tag, triple)
    if destination.suffix == ".zip":
        with zipfile.ZipFile(destination, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for path, name, mode in files:
                info = zipfile.ZipInfo(name)
                info.external_attr = mode << 16
                info.compress_type = zipfile.ZIP_DEFLATED
                archive.writestr(info, path.read_bytes())
    else:
        with destination.open("wb") as raw, gzip.GzipFile(fileobj=raw, mode="wb", filename="", mtime=0) as compressed:
            with tarfile.open(fileobj=compressed, mode="w") as archive:
                for path, name, mode in files:
                    info = tarfile.TarInfo(name)
                    info.size = path.stat().st_size
                    info.mode = mode
                    with path.open("rb") as source:
                        archive.addfile(info, source)
    print(destination)



def verify_sbom(sbom):
    with sbom.open(encoding="utf-8") as file:
        document = json.load(file)
    if document.get("bomFormat") != "CycloneDX" or not any(
        component.get("type") == "library" and component.get("version")
        for component in document.get("components", [])
    ):
        raise ValueError("Expected a CycloneDX SBOM with Cargo package components")

def stage():
    tag = exact_tag()
    binary, targets = read_release()
    expected = {archive_name(binary, tag, target["triple"]) for target in targets}
    artifacts = ROOT / "artifacts/binaries"
    if {path.name for path in artifacts.iterdir()} != expected or any(not path.is_file() for path in artifacts.iterdir()):
        raise ValueError("Downloaded release assets differ from the expected native matrix")
    dist = ROOT / "dist"
    dist.mkdir()
    for name in sorted(expected):
        shutil.copyfile(artifacts / name, dist / name)
    sbom = ROOT / "artifacts/evidence/sbom.cdx.json"
    verify_sbom(sbom)
    shutil.copyfile(sbom, dist / sbom.name)
    manifest = dist / "checksums.txt"
    with manifest.open("w", encoding="utf-8", newline="\n") as file:
        for path in sorted(dist.iterdir()):
            if path == manifest:
                continue
            file.write(f"{hashlib.sha256(path.read_bytes()).hexdigest()}  {path.name}\n")
    files = [f"dist/{name}" for name in sorted(expected | {sbom.name, manifest.name, "checksums.txt.asc"})]
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as file:
        file.write("files<<RELEASE_FILES\n" + "\n".join(files) + "\nRELEASE_FILES\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    operations = parser.add_subparsers(dest="operation", required=True)
    operations.add_parser("preflight")
    operations.add_parser("check-tag")
    build = operations.add_parser("package")
    build.add_argument("triple")
    operations.add_parser("stage")
    sbom = operations.add_parser("check-sbom")
    sbom.add_argument("path", type=Path)
    args = parser.parse_args()
    if args.operation == "preflight":
        preflight()
    elif args.operation == "check-tag":
        print(exact_tag())
    elif args.operation == "package":
        package(args.triple)
    elif args.operation == "stage":
        stage()
    else:
        verify_sbom(args.path)


if __name__ == "__main__":
    main()
