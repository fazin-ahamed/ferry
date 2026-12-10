import argparse
import json
import pathspec
from rich.consolee import Console
import zipfile
from pathlib import Path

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
]

installation_commands = {
    "requirements.txt": "pip install -r requirements.txt",
    "package-lock.json": "npm ci",
    "pnpm-lock.yaml": "pnpm install",
    "yarn.lock": "yarn install",
    "Cargo.toml": "cargo build",
    "go.mod": "go mod download"
}

# Arg parse setup
parser = argparse.ArgumentParser(
    description="Ferry - Portable workspace transfering tool"
)
subparsers = parser.add_subparsers(dest="command")
pack_parser = subparsers.add_parser(
    "pack", help="Pack a workspace"
)
scan_parser = subparsers.add_parser(
    "scan", help="Scan a workspace"
)
unpack_parser = subparsers.add_parser(
    "unpack", help="Unpack a .ferry file"
)
inspect_parser = subparsers.add_parser(
    "inspect", help="Inspect a .ferry file"
)
pack_parser.add_argument("folder", type=Path)
pack_parser.add_argument("--output", type=Path)
scan_parser.add_argument("folder", type=Path)
inspect_parser.add_argument("archive_path", type=Path)
unpack_parser.add_argument("archive_path", type=Path)
unpack_parser.add_argument("destination", type=Path)
args = parser.parse_args()

def load_gitignore(folder):
    gitignore_path = folder / ".gitignore"
    content = []
    if gitignore_path.is_file():
        content =  gitignore_path.read_text(encoding="utf-8").splitlines()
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
        if entry.name not in ignored and not entry.is_symlink() and not is_sensitive(entry):
            if entry.suffix == ".ferry":
                continue
            elif entry.is_dir():
                all_files.extend(scan(entry, root, spec))
            elif entry.is_file():
                all_files.append(entry)
    return all_files

def pack(folder, output):
    all_files = scan(folder)
    total_size = 0

    if output == None:
        output=Path(folder.resolve().name + ".ferry")

    for items in all_files:
        total_size += items.stat().st_size
    for items in all_files:
        print(items.relative_to(folder))
    manifest = {
        "version": 1,
        "project_name": folder.name,
        "file_count": len(all_files),
        "original_size": total_size,
        "ignored": ignored,
        "dependencies": detect_dependencies(folder)
    }

    with zipfile.ZipFile(
        output, "x", compression=zipfile.ZIP_DEFLATED, compresslevel=6
    ) as archive:
        archive.writestr("manifest.json", json.dumps(manifest, indent=4))
        for items in all_files:
            archive.write(items, arcname=Path("workspace") / items.relative_to(folder))

    # Calculate archive size and savings
    archive_size = Path(output).stat().st_size
    total_saved = ((1 - (archive_size / total_size)) * 100) if total_size > 0 else 0

    print(f"Original Size : {total_size} bytes")
    print(f"Zipfile Size : {archive_size} bytes")
    print(f"You saved {total_saved:.2f}%!!!")


def inspect(archive_path):
    with zipfile.ZipFile(archive_path, "r") as archive:
        print(archive.namelist())
        print(json.loads(archive.read("manifest.json")))


def unpack(archive_path, destination):
    destination_path = Path(destination).resolve()

    if destination_path.exists():
        console.print("[bold yellow]Destination already exists![/bold yellow]")
        return
    else:
        destination_path.mkdir(parents=True, exist_ok=False)

    with zipfile.ZipFile(archive_path, "r") as archive:
        for items in archive.namelist():
            if items.startswith("workspace/"):
                relative_path = items.removeprefix("workspace/")
                output_path = (destination_path / relative_path).resolve()

                # Safety Check, Dir Check and Duplicate prevention
                if not output_path.is_relative_to(destination_path):
                    print(f"[bold yellow]{relative_path} is unsafe!![/bold yellow]")
                    continue
                if items.endswith("/"):
                    continue
                if output_path.exists():
                    print("[bold yellow]Output path already exists![/bold yellow]")
                    continue

                output_path.parent.mkdir(parents=True, exist_ok=True)
                output_path.write_bytes(archive.read(items))
    commands = detect_dependencies(destination_path)
    if commands:
        print("[bold]Restore your dependencies through these commands:[/bold]")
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
