import argparse
import json
import zipfile
from pathlib import Path, PurePosixPath

import pathspec
from rich.console import Console
from rich.progress import track
from rich.table import Table
from rich.tree import Tree
from rich.text import Text
import shutil

MAX_ARCHIVE_SIZE = 20 * 1024**3
MAX_FILE_COUNT = 100_000
MAX_MANIFEST_SIZE = 1024**2

console = Console()

folder = Path.cwd()
ignored = [
    "node_modules",
    ".git",
    ".venv",
    "__pycache__",
    "target",
    ".turbo",
    ".next",
    "__pycache__",
    ".pytest_cache",
]

installation_commands = {
    "requirements.txt": "pip install -r requirements.txt",
    "package-lock.json": "npm ci",
    "pnpm-lock.yaml": "pnpm install",
    "yarn.lock": "yarn install",
    "Cargo.toml": "cargo build",
    "go.mod": "go mod download",
}

def load_gitignore(folder):
    gitignore_path = folder / ".gitignore"
    content = []
    if gitignore_path.is_file():
        content = gitignore_path.read_text(encoding="utf-8").splitlines()
    gitignore_spec = pathspec.GitIgnoreSpec.from_lines(content)
    return gitignore_spec


def scan(folder, root=None, spec=None):
    all_files = []

    if root == None:
        root = folder
    if spec == None:
        spec = load_gitignore(root)

    for entry in folder.iterdir():
        relative_path = entry.relative_to(root).as_posix()
        if entry.is_dir():
            relative_path += "/"
        if spec.match_file(relative_path):
            continue
        if (
            entry.name not in ignored
            and not entry.is_symlink()
            and not is_sensitive(entry)
        ):
            if entry.suffix == ".ferry":
                continue
            elif entry.is_dir():
                all_files.extend(scan(entry, root, spec))
            elif entry.is_file():
                all_files.append(entry)
    return all_files


def format_size(size):
    units = ["B", "KiB", "MiB", "GiB", "TiB"]
    for i in units:
        if size < 1024:
            return f"{size:.2f} {i}"
        elif i == "TiB":
            return f"{size:.2f} {i}"
        else:
            size /= 1024


def pack(folder, output):
    all_files = scan(folder)
    total_size = 0
    table = Table(title="Package Summary")
    table.add_column("Metric")
    table.add_column("Value")

    if output == None:
        output = Path(folder.resolve().name + ".ferry")

    for items in all_files:
        total_size += items.stat().st_size

    if total_size > MAX_ARCHIVE_SIZE:
        raise ValueError("Total size exceeds MAX_ARCHIVE_SIZE")
    if len(all_files) > MAX_FILE_COUNT:
        raise ValueError("Total file count exceeds MAX_FILE_COUNT")

    manifest = {
        "version": 1,
        "project_name": folder.resolve().name,
        "file_count": len(all_files),
        "original_size": total_size,
        "ignored": ignored,
        "dependencies": detect_dependencies(folder),
    }

    with zipfile.ZipFile(
        output, "x", compression=zipfile.ZIP_DEFLATED, compresslevel=6
    ) as archive:
        archive.writestr("manifest.json", json.dumps(manifest, indent=4))
        for items in track(all_files, description="Packaging workspace..."):
            archive.write(items, arcname=Path("workspace") / items.relative_to(folder))

    # Calculate archive size and savings
    archive_size = Path(output).stat().st_size
    total_saved = ((1 - (archive_size / total_size)) * 100) if total_size > 0 else 0
    table.add_row("Files included", str(len(all_files)))
    table.add_row("Original size", format_size(total_size))
    table.add_row("Archive size", format_size(archive_size))
    table.add_row("Space saved", f"{total_saved:.2f}%")

    console.print(table)


def validate_ferry_archive(archive):
    names = archive.namelist()
    file_counter = 0
    total_uncompressed_size = 0

    if len(names) != len(set(names)):
        raise ValueError("The archive contains duplicate entries")

    for entry in archive.infolist():
        if entry.filename.startswith("workspace/") and not entry.is_dir():
            file_counter += 1
            total_uncompressed_size += entry.file_size
            relative_path = entry.filename.removeprefix("workspace/")
            path = PurePosixPath(relative_path)
            if path.is_absolute() or ".." in path.parts or not path.parts or "\\" in relative_path or ":" in relative_path:
                raise ValueError(f"Unsafe archive: {relative_path}")

    if "manifest.json" not in archive.namelist():
        raise ValueError("Not a valid .ferry archive")
    if archive.getinfo("manifest.json").file_size > MAX_MANIFEST_SIZE:
        raise ValueError("Manifest size exceeds the MAX_MANIFEST_SIZE")
    manifest = json.loads(archive.read("manifest.json"))
    if not isinstance(manifest, dict):
        raise ValueError("Invalid manifest structure")
    if type(manifest.get("version")) is not int or not manifest.get("version") == 1:
        raise ValueError("Manifest version doesn't exist or is invalid")
    if not isinstance(manifest.get("project_name"), str) or not manifest.get("project_name") or not manifest.get("project_name").strip():
        raise ValueError("Project name is invalid or is empty")
    if type(manifest.get("file_count")) is not int or not manifest.get("file_count") >= 0:
        raise ValueError("File count is invalid or doesn't exist")
    if type(manifest.get("original_size")) is not int or not manifest.get("original_size") >= 0:
        raise ValueError("The original total size of the workspace is invalid or doesn't exist")
    if total_uncompressed_size != manifest.get("original_size"):
        raise ValueError("Workspace size mismatch")
    if file_counter != manifest["file_count"]:
        raise ValueError("Workspace file count mismatch")
    if file_counter > MAX_FILE_COUNT:
        raise ValueError("File count exceeds MAX_FILE_COUNT")
    if total_uncompressed_size > MAX_ARCHIVE_SIZE:
        raise ValueError("Total uncompressed size exceeds the MAX_ARCHIVE_SIZE")
    return manifest

def inspect(archive_path):
    table = Table(title="Project Information")

    with zipfile.ZipFile(archive_path, "r") as archive:
        manifest = validate_ferry_archive(archive)
        tree = Tree(Text(str(manifest["project_name"])))
        branches = {(): tree}

        for entry in archive.namelist():
            if entry.startswith("workspace/") and not entry.endswith("/"):
                entry = PurePosixPath(entry.removeprefix("workspace/"))
                parts = entry.parts
                if not parts:
                    continue
                directories = parts[:-1]
                filename = parts[-1]
                current_path = ()

                for directory in directories:
                    current_path += (directory,)
                    if current_path not in branches:
                        parent_path = current_path[:-1]
                        parent = branches[parent_path]
                        branches[current_path] = parent.add(Text(directory))
                branches[current_path].add(Text(filename))

        table.add_column("Property")
        table.add_column("Value")
        table.add_row("Project Name", str(manifest["project_name"]))
        table.add_row("Format Version", str(manifest["version"]))
        table.add_row("File Count", str(manifest["file_count"]))
        table.add_row("Original Size", format_size(manifest["original_size"]))
        table.add_row("Archive Size", format_size(Path(archive_path).stat().st_size))

    console.print(table)
    console.print(tree)


def unpack(archive_path, destination):
    destination_path = Path(destination).resolve()

    with zipfile.ZipFile(archive_path, "r") as archive:
        validate_ferry_archive(archive)

        if destination_path.exists():
            raise FileExistsError
        else:
            destination_path.mkdir(parents=True, exist_ok=False)

        for items in track(archive.namelist(), description="Restoring your workspace..."):
            if items.startswith("workspace/"):
                relative_path = items.removeprefix("workspace/")
                output_path = (destination_path / relative_path).resolve()

                # Safety Check, Dir Check and Duplicate prevention
                if not output_path.is_relative_to(destination_path):
                    raise ValueError(f"Unsafe archive path: {relative_path}")

                if items.endswith("/"):
                    continue
                if output_path.exists():
                    raise ValueError(f"Output path already exists: {relative_path}")

                output_path.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(items, "r") as source:
                    with output_path.open("xb") as target:
                        shutil.copyfileobj(source, target, length=1024 * 1024)
    commands = detect_dependencies(destination_path)
    if commands:
        console.print("[bold]Restore your dependencies through these commands:[/bold]")
        for cmd in commands:
            print(cmd)


def is_sensitive(entry):
    if entry.name.startswith(".env.") or entry.name == ".env":
        return True
    elif entry.name in ("credentials.json", "id_rsa", "id_ed25519"):
        return True
    elif entry.suffix in (".pem", ".key"):
        return True
    else:
        return False


def detect_dependencies(folder):
    commands = []
    for file, cmd in installation_commands.items():
        if (folder / file).is_file():
            commands.append(cmd)
    return commands


def main():
    # Arg parse setup
    parser = argparse.ArgumentParser(
        description="Ferry - Portable workspace transfering tool"
    )
    subparsers = parser.add_subparsers(dest="command")
    pack_parser = subparsers.add_parser("pack", help="Pack a workspace")
    scan_parser = subparsers.add_parser("scan", help="Scan a workspace")
    unpack_parser = subparsers.add_parser("unpack", help="Unpack a .ferry file")
    inspect_parser = subparsers.add_parser("inspect", help="Inspect a .ferry file")
    pack_parser.add_argument("folder", type=Path)
    pack_parser.add_argument("--output", type=Path)
    scan_parser.add_argument("folder", type=Path)
    inspect_parser.add_argument("archive_path", type=Path)
    unpack_parser.add_argument("archive_path", type=Path)
    unpack_parser.add_argument("destination", type=Path)
    args = parser.parse_args()

    try:
        if args.command == "pack":
            pack(args.folder, args.output)
        elif args.command == "unpack":
            unpack(args.archive_path, args.destination)
        elif args.command == "inspect":
            inspect(args.archive_path)
        elif args.command == "scan":
            scanned_files = scan(args.folder)
            for i in scanned_files:
                print(i.relative_to(args.folder))
        else:
            parser.print_help()
    except FileNotFoundError:
        console.print("[bold red]File not found![/bold red]")
        raise SystemExit(1)
    except FileExistsError:
        console.print("[bold red]Archive already exists![/bold red]")
        raise SystemExit(1)
    except PermissionError:
        console.print("[bold red]Insufficient Permissions[/bold red]")
        raise SystemExit(1)
    except NotADirectoryError:
        console.print("[bold red]File was supplied instead of folder[/bold red]")
        raise SystemExit(1)
    except zipfile.BadZipFile:
        console.print("[bold red]Invalid or corrupted archive[/bold red]")
        raise SystemExit(1)
    except json.JSONDecodeError:
        console.print("[bold red]Invalid manifest JSON[/bold red]")
        raise SystemExit(1)
    except ValueError as error:
        console.print(str(error), style="bold red", markup=False)
        raise SystemExit(1)
if __name__ == "__main__":
    main()
