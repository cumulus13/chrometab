#!/usr/bin/env python3
# -*- coding: utf-8 -*-

from rich import print
from rich.console import Console
from rich.table import Table
import os
import sys
import subprocess
import re

# === Configuration ===
CHROME_PATH = r"C:\Program Files\Google\Chrome Dev\Application\chrome.exe"
USER_DATA_DIR = r"C:\Users\Admin\AppData\Local\Google\Chrome Dev\User Data"
PORT = 9555
console = Console()

# === List all profiles from folder only ===
def list_profiles():
    try:
        folders = os.listdir(USER_DATA_DIR)
    except Exception as e:
        console.print(f"[bold red]✖ Failed to list user data folders:[/bold red] {e}")
        return []

    profiles = []
    for folder in folders:
        if folder == "Default" or re.match(r"Profile \d+", folder):
            profiles.append(folder)

    if not profiles:
        console.print("[bold yellow]⚠ No Chrome profiles found.[/bold yellow]")
        return []

    def profile_sort(folder):
        if folder == "Default":
            return 0
        match = re.match(r"Profile (\d+)", folder)
        return int(match.group(1)) if match else 9999

    sorted_profiles = sorted(profiles, key=profile_sort)

    table = Table(title="🧭 Chrome Dev Profiles", show_lines=True)
    table.add_column("🔢 Index", style="cyan", justify="right")
    table.add_column("📁 Folder", style="green")

    for i, folder in enumerate(sorted_profiles, start=1):
        table.add_row(str(i), folder)

    console.print(table)
    return sorted_profiles

# === Launch Chrome with selected profile ===
def launch_profile(profile_folder):
    console.print(f":rocket: Launching Chrome with profile: [bold green]{profile_folder}[/bold green]")
    subprocess.Popen([
        CHROME_PATH,
        f'--user-data-dir={USER_DATA_DIR}',
        f'--profile-directory={profile_folder}',
        f'--remote-debugging-port={PORT}',
        '--no-first-run',
        '--no-default-browser-check'
    ])

# === Display help screen ===
def print_help():
    console.print("[bold cyan]chromeprofile.py[/bold cyan]\n", style="cyan")
    console.print("A simple CLI tool to list and launch Chrome Dev profiles with remote debugging enabled.\n")
    
    console.print("[bold]🧾 Usage[/bold]")
    console.print("  [cyan]chromeprofile.py l[/cyan]                [green]List all Chrome profiles[/green]")
    console.print("  [cyan]chromeprofile.py <index>[/cyan]         [green]Launch Chrome by index[/green]")
    console.print("  [cyan]chromeprofile.py \"<profile folder>\"[/cyan] [green]Launch Chrome by folder name[/green]")

    console.print("\n[bold]💡 Example[/bold]")
    console.print("  chromeprofile.py l")
    console.print("  chromeprofile.py 2")
    console.print("  chromeprofile.py \"Profile 3\"")

# === Main Entry ===
if __name__ == "__main__":
    if len(sys.argv) != 2:
        print_help()
        sys.exit(1)

    arg = sys.argv[1]
    profiles = list_profiles()

    if arg.lower() == "l":
        pass  # already listed
    elif arg.isdigit():
        index = int(arg)
        if 1 <= index <= len(profiles):
            launch_profile(profiles[index - 1])
        else:
            console.print(f"[bold red]✖ Invalid profile index: {index}[/bold red]")
    else:
        launch_profile(arg)
