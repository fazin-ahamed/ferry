# Ferry

Its basically a cli tool to easily move your codebases or workspaces without any hassle, it takes takes not of the commands that you might need to run to setup and make everything work fine aswel and its super lightweight.

## Why Ferry?

Sometimes moving an unfinished project between computers or laptops are kinda annoying. You might have some uncommitted changes, untracked files or those huge dependency folders that you dont wanna transfer.

Ferry just pacckages the important parts of your work into a portable `.ferry` archive that can be easily unpacked and resotred on another machine.

## Features

- Package workspaces into compressed `.ferry` archives.
- Preserves the uncommitted changes and untracked files that arent excluded.
- Respect root `.gitignore` rules that the user defines.
- Automatically exclude common dependency dirs like node_modules and also excludes sensitive filenames.
- Inspect the directory tree of the archive via terminal
- Detect dependencies and suggest installation commands for it.

## Installation from source

Requires Python 3.9 or newer.

Clone the repo and navigate to the project directory:

```bash
git clone https://github.com/fazin-ahamed/ferry.git
cd ferry
```

Install it:

```bash
pip install .
```

Verify the install:

```bash
ferry --help
```

![](images/help.png)

## Usage

### Scan a workspace

```bash
ferry scan ./my-project-or-wtvr-project
```

![](images/scan.png)

### Pack a workspace

```bash
ferry pack ./my-project-or-wtvr-project
```

Specify custom location:

```bash
ferry pack ./my-project-or-wtvr-project --output <custom location>
```

![](images/pack.png)

### Inspect archive

View the project info, archive size and directory tree without extracting:

```bash
ferry inspect project.ferry
```

![](images/inspect.png)

### Restore a workspace

Extract the `.ferry` into a new directory

```bash
ferry unpack project.ferry ./restored-dir
```

![](images/unpack.png)

Ferry also will suggest dependency installation commands if any supported dependency files are detected.

## How it works

A `.ferry` file is a compressed ZIP archive containing workspace files and a manifest.json that describes the project.

It excludes the unnecessary files during packaging and validates the archive before unpacking.

## Limitations (Will be solved with the later updates)

- Git history is not transferable as of right now
- Symbolic links and empty dirs are not preserved
- Dependency installation is not done automatically (probably will not make it automated)
- Sensitive file detection is based on file names and doesn't guarantee that all secrets will be excluded
- Nested `.gitignore` files do not get processed as of right now
