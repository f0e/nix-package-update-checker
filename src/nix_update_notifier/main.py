import os
import re
import tempfile
from pathlib import Path
from typing import List
import typer
from rich.console import Console
from sh import git, tar, nix, darwin_rebuild, script, cat, ErrorReturnCode
import shutil

app = typer.Typer()
console = Console(highlight=False)


def strip_ansi(text: str) -> str:
    return re.sub(r"\x1b\[[0-9;]*m", "", text)


def strip_version(line: str) -> str:
    return re.sub(r"-[0-9].*", "", line)


def load_packages(file_path: Path) -> List[str]:
    if not file_path:
        return []

    try:
        return [
            strip_version(line) for line in cat(file_path).strip().split("\n") if line
        ]
    except ErrorReturnCode:
        return []


def extract_package_name(line: str) -> str | None:
    if match := re.search(r"^\[[A-Z].*?\] ([^ ]*)", strip_ansi(line)):
        return match.group(1)
    return None


def matches_packages(line: str, packages: List[str]) -> bool:
    if pkg_name := extract_package_name(line):
        return any(pkg_name.startswith(wanted) for wanted in packages if wanted)
    return False


def categorize_changes(
    diff_lines: List[str], system_pkgs: List[str], home_pkgs: List[str]
):
    actual_diff_lines = [line for line in diff_lines if line.startswith("[")]

    system_matches = [
        line for line in actual_diff_lines if matches_packages(line, system_pkgs)
    ]
    home_matches = [
        line for line in actual_diff_lines if matches_packages(line, home_pkgs)
    ]

    matched_lines = set(system_matches + home_matches)
    unmatched = [line for line in actual_diff_lines if line not in matched_lines]

    return system_matches, home_matches, unmatched


def print_changes(title: str, changes: List[str]):
    if changes:
        console.print(f"[bold blue]{title}[/bold blue]")
        print("\n".join(changes))
    else:
        console.print(f"[dim]{title}: No changes[/dim]")


@app.command()
def check(
    nix_dir: Path = typer.Option(
        ...,
        "--nix-dir",
        "-n",
        help="Nix dir",
    ),
    configuration: str = typer.Option(
        ...,
        "-c",
        help="Nix configuration",
    ),
    home_packages: Path = typer.Option(
        None,
        "--home-packages",
        "-h",
        help="Path to home manager packages file",
    ),
    system_packages: Path = typer.Option(
        None,
        "--system-packages",
        "-s",
        help="Path to system packages file",
    ),
    show_other: bool = typer.Option(
        False,
        "--show-other",
        "-a",
        help="Show other package changes (defaults to yes if no package files defined)",
    ),
):
    """Check for package changes in a Nix configuration."""

    if not home_packages and not system_packages:
        show_other = True

    # don't want to taint actual nix state, so copy everything to a temporary location
    tmpdir = Path(tempfile.mkdtemp())
    diff_file = Path(tempfile.mktemp())

    try:
        os.chdir(nix_dir)

        with console.status("[bold blue]Extracting git archive..."):
            # only need git-tracked stuff
            archive_bytes = git.archive("--format=tar", "HEAD")
            tar("-xf", "-", "-C", str(tmpdir), _in=archive_bytes)

        os.chdir(tmpdir)

        with console.status("[bold blue]Initializing git..."):
            # flakes needs stuff to be staged for whatever reason
            git.init()
            git.add(".")

        with console.status("[bold blue]Updating flake..."):
            nix.flake.update()

        with console.status("[bold blue]Building darwin configuration..."):
            darwin_rebuild.build("--flake", f"{nix_dir}#{configuration}")

        with console.status("[bold blue]Running diff..."):
            with diff_file.open("w") as f:
                script(
                    "-q",
                    "/dev/null",
                    "dix",
                    "/nix/var/nix/profiles/system",
                    "result",
                    _out=f,
                    _err=f,
                    _ok_code=[0, 1],
                )

        system_pkgs = load_packages(system_packages)
        home_pkgs = load_packages(home_packages)
        diff_lines = diff_file.read_text().splitlines()

        system_changes, home_changes, other_changes = categorize_changes(
            diff_lines, system_pkgs, home_pkgs
        )

        print_changes("System package changes", system_changes)
        console.print()
        print_changes("Home manager package changes", home_changes)

        if show_other:
            console.print()
            print_changes("Other changes", other_changes)
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)
        diff_file.unlink(missing_ok=True)


if __name__ == "__main__":
    app()
