#!/usr/bin/env python

from richcolorlog import setup_logging
import os
os.environ.update({'NO_LOGGING': '1'})
logger = setup_logging()
import asyncio
import sys
import ctraceback
sys.excepthook = ctraceback.CTraceback()

import traceback
import argparse
try:
    from licface import CustomRichHelpFormatter
except:
    CustomRichHelpFormatter = argparse.RawTextHelpFormatter
import websockets
import json
import re
import requests
import platform
if platform.system() == 'Windows':
    import pygetwindow as gw
    import ctypes
from termcolor import colored
from pydebugger.debug import debug
from make_colors import make_colors
from rich.console import Console
from configset import configset
from pathlib import Path
from rich import print as rprint
# import threading
import websockets
from urllib.parse import unquote_plus
console = Console()

CONFIGFILE = str(Path(__file__).parent / 'chrometab.ini')
CONFIG = configset(CONFIGFILE)
WS_URL = None
TABS = None
def get_websocket_debugger_url():
    server = f'http://{(os.getenv("CHROME_REMOTE_DEBUGGING_HOST") or CONFIG.get_config("server", "host", "localhost") or "localhost")}:{(os.getenv("CHROME_REMOTE_DEBUGGING_PORT") or CONFIG.get_config("server", "port", 9222) or 9222)}/json/version'
    print(f"""Chrome Server: "{make_colors(server, 'b', 'lc')}" """)

    response = requests.get(server)
    logger.info(f"response: {response}")
    logger.warning(f"response.content: {response.content}")
    if response.status_code == 200:
        data = response.json()
        logger.debug(f"data: {data}")
        return data['webSocketDebuggerUrl']
    else:
        raise Exception("Unable to retrieve WebSocket URL")

async def get_tabs(ws_url, active_only=True):
    async with websockets.connect(ws_url) as websocket:
        await websocket.send(json.dumps({"id": 1, "method": "Target.getTargets"}))
        response = await websocket.recv()
        targets = json.loads(response).get('result', {}).get('targetInfos', [])
        # Filter out extension tabs
        if active_only:
            tabs = [tab for tab in targets if not tab['url'].startswith('chrome-extension://')]
        else:    
            tabs = [tab for tab in targets]
        # if active_only:
        #     tabs = [tab for tab in tabs if 'suspended' in tab['title'].lower() or "suspended" i tab['url'].lower()]
        return tabs

async def open_new_tab(new_url, ws_url = None):
    """Open a new tab with the specified URL."""
    ws_url = ws_url or get_websocket_debugger_url()
    async with websockets.connect(ws_url) as websocket:
        # Send a request to create a new target (tab) with the specified URL
        await websocket.send(json.dumps({
            "id": 1,
            "method": "Target.createTarget",
            "params": {"url": new_url}
        }))
        response = await websocket.recv()
        result = json.loads(response)
        
        if result.get("result", {}).get("targetId"):
            print(f"New tab opened with URL: {new_url}")
        else:
            print(f"Failed to open a new tab with URL: {new_url}")

def pattern_match(title, pattern):
    regex = re.compile(pattern.replace('*', '.*'), re.IGNORECASE)
    # match = regex.search(title) is not None
    match = regex.search(title) if regex else []
    if os.getenv('DEBUG') == '1':
        print(f"Matching '{title}' against pattern '{pattern}' -> {match}")  # Debugging line
    return match

def show_dot(title, url):
    if not title: title = url
    if title == url or url == title:
        return ''
    else:
        if len(title) + len(url) + 4 >= os.get_terminal_size()[0]:
            return "..."
    return ''

def get_width(title, url):
    dot = show_dot(title, url)
    if not title: title = url
    if title == url or url == title:
        return 0, dot
    else:
        return os.get_terminal_size()[0] - 8 - len(title), dot

def print_tabs(tabs, pattern=None, show_url = False):
    
    if pattern:
        tabs = list(
            [(i+1, tab) for i, tab in enumerate(tabs) if pattern_match(tab['title'], pattern) or pattern_match(tab['url'], pattern)]
        )
    else:
        tabs = [(i+1, tab) for i, tab in enumerate(tabs)]
    debug(tabs = tabs)
    n = 1        
    if len(tabs) == 1:
        for index, tab in tabs:
            length, dot = get_width(tab['title'], tab['url'])
            # console.print(f"[bold #FFFF00]{tab['title']}[/] || [link={tab['url']}][bold #AAAAFF]{unquote_plus(tab['url'][:get_width(tab['title'], tab['url'])] + show_dot(tab['title'], tab['url'])) if show_url else ''}[/][/]")
            console.print(f"[bold #FFFF00]{tab['title']}[/] || [link={tab['url']}][bold #AAAAFF]{unquote_plus(tab['url'][:length]) + ' ' + f'[bold #FF0000]{dot}[/]' if show_url  and tab['url'] else ''}[/][/]")
            #sys.stdout.write(colored(tab['title'], 'yellow'))
    else:
        for index, tab in tabs:
            length, dot = get_width(tab['title'], tab['url'])
            # console.print(f"[bold #00FFFF]{str(n).zfill(len(str(len(tabs))))}.[/] [bold #FFFF00]{tab['title']}[/] || [link={tab['url']}][bold #AAAAFF]{unquote_plus(tab['url'][:get_width(tab['title'], tab['url'])] + show_dot(tab['title'], tab['url'])) if show_url else ''}[/][/]")
            console.print(f"[bold #00FFFF]{str(n).zfill(len(str(len(tabs))))}.[/] [bold #FFFF00]{tab['title']}[/] || [link={tab['url']}][bold #AAAAFF]{unquote_plus(tab['url'][:length]) + ' ' + f'[bold #FF0000]{dot}[/]' if show_url and tab['url'] else ''}[/][/]")
            n += 1
    return tabs

async def bring_tab_to_front(ws_url, tab_id):
    async with websockets.connect(ws_url) as websocket:
        await websocket.send(json.dumps({"id": 2, "method": "Target.activateTarget", "params": {"targetId": tab_id}}))

def bring_window_to_front_hwnd(hwnd):
    """
    Bring window to front using Win32 API via ctypes.
    """
    try:
        SW_SHOW = 5
        # Restore if minimized
        ctypes.windll.user32.ShowWindow(hwnd, SW_SHOW)
        # Bring to foreground
        ctypes.windll.user32.SetForegroundWindow(hwnd)
        return True
    except Exception as e:
        console.log(f"[black on #FFFF00]\[WARNING][/] bring_window_to_front_hwnd failed: [white on red]{e}[/]")
        return False
    
def bring_window_to_front_pywin32(hwnd):
    """
    Bring window to front using pywin32.
    """
    try:
        import win32gui
        import win32con
        win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
        win32gui.ShowWindow(hwnd, win32con.SW_SHOW)
        win32gui.SetForegroundWindow(hwnd)
        return True
    except Exception as e:
        console.log(f"[black on #FFFF00]\[WARNING][/] bring_window_to_front_pywin32 failed: [white on red]{e}[/]")
        return False

def bring_chrome_to_front(force=None):
    system = platform.system() if not force else force
    print(f"SYSTEM: {system}")
    windows = None
    error = False
    if system == "Darwin":  # macOS
        os.system('osascript -e \'tell application "Google Chrome" to activate\'')
    elif system == "Linux":
        os.system('xdotool search --name "Google Chrome" windowactivate')
    elif system == "Windows":
        try:
            windows = gw.getWindowsWithTitle('Google Chrome')
            debug(windows = windows)
            debug(windows_0_title = windows[0].title)
            if windows: windows[0].activate()
            console.log(rf"[black on #00FFFF]\[SUCCESS] \[0][/] Bring to front: [white on blue]{windows[0].title}[/]")
        except Exception as e:
            error = e
            try:
                windows = windows or gw.getWindowsWithTitle('Google Chrome')
                if bring_window_to_front_pywin32(windows[0]._hWnd):
                    console.log(rf"[black on #00FFFF]\[SUCCESS] \[1][/] Bring to front: [white on blue]{windows[0].title}[/]")
                else:
                    raise Exception("bring_window_to_front_pywin32: Failed !")
                    error = "bring_window_to_front_pywin32: Failed !"
            except Exception as e1:
                error = e1
                try:
                    windows = windows or gw.getWindowsWithTitle('Google Chrome')
                    if bring_window_to_front_hwnd(windows[0]._hWnd):
                        console.log(rf"[black on #00FFFF]\[SUCCESS] \[2][/] Bring to front: [white on blue]{windows[0].title}[/]")
                    else:
                        raise Exception("bring_window_to_front_hwnd: Failed !")
                        error = "bring_window_to_front_hwnd: Failed !"
                except Exception as e2:
                    error = e2
                    try:
                        windows = windows or gw.getWindowsWithTitle('Google Chrome')
                        if windows:
                            windows[0].show()
                            console.log(rf"[black on #00FFFF]\[SUCCESS] \[3][/] Bring to front: [white on blue]{windows[0].title}[/]")
                            error = False
                            try:
                                windows[0].activate()
                                error = False
                            except Exception as e3:
                                error = e3
                    except Exception as e4:
                        error = e4
            if error:
                console.log(f"[black on #FFFF00]\[WARNING][/] Failure Activate Chrome Window: [white on blue]{error}[/]")
    else:
        console.log("[bold #FFFF00]Platform not supported for bringing Chrome to front.[/]")
    
async def close_tab(ws_url, target_id):
    """Close a tab by its targetId."""
    async with websockets.connect(ws_url) as websocket:
        await websocket.send(json.dumps({"id": 1, "method": "Target.closeTarget", "params": {"targetId": target_id}}))
        response = await websocket.recv()
        result = json.loads(response)
        if result.get('result', False):
            print(f"Tab with targetId {target_id} closed successfully.")
        else:
            print(f"Failed to close tab with targetId {target_id}.")

async def main(pattern, list_all, active_only = False, force = None, show_url = False, refresh = False, find_duplicate = False):
    global WS_URL
    global TABS

    if refresh:
        ws_url = get_websocket_debugger_url()
        tabs = await get_tabs(ws_url, active_only)
        WS_URL = ws_url
        TABS = tabs
    else:
        ws_url = WS_URL or get_websocket_debugger_url()
        tabs = TABS or await get_tabs(ws_url, active_only)
    
    debug(tabs = tabs)
    debug(list_all = list_all)
    debug(pattern = pattern)
    debug(show_url = show_url)
    debug(find_duplicate = find_duplicate)
    
    # Handle find duplicate functionality
    if find_duplicate:
        duplicates = find_duplicate_tabs(tabs)
        matches = print_duplicate_tabs(duplicates, show_url)
        
        if matches:
            choice = input(colored("Select tab number to activate, '[n,n1-nx,n1,n2]c' = close tabs, 'u' = new tab, 's' = show URL, 'r' = refresh, [q|x = quit]:", 'white', 'on_blue') + " ").strip()
            
            if choice:
                if choice.isdigit():
                    choice = int(choice)
                    if 1 <= choice <= len(matches):
                        selected_tab = matches[choice - 1][1]
                        tab_id = selected_tab['targetId']
                        await bring_tab_to_front(ws_url, tab_id)
                        bring_chrome_to_front(force)
                    else:
                        print("Invalid choice.")
                elif choice.lower() in ['q', 'x', 'quit', 'exit']:
                    sys.exit(make_colors("Exit ... !", 'lw', 'r'))
                elif 'c' == choice.lower()[-1] and choice.lower()[:-1].isdigit():
                    selected_tab = matches[int(choice[:-1]) - 1][1]
                    tab_id = selected_tab['targetId']
                    await close_tab(ws_url, tab_id)
                elif 'c' == choice.lower()[-1] and ("-" in choice.lower()[:-1] or "," in choice.lower()[:-1]):
                    numbers = []
                    for n in choice.lower()[:-1].split(","):
                        if "-" in n:
                            fr, to = n.split("-")
                            if fr and fr.strip().isdigit(): 
                                numbers.extend(range(int(fr.strip()), int(to.strip()) + 1))
                            elif to and to.strip().isdigit():
                                numbers.append(int(to.strip()))
                        elif n.strip().isdigit():
                            numbers.append(int(n.strip()))
                    
                    for num in numbers:
                        if 1 <= num <= len(matches):
                            selected_tab = matches[num - 1][1]
                            tab_id = selected_tab['targetId']
                            await close_tab(ws_url, tab_id)
                elif choice.lower() == 'u':
                    while 1:
                        print(f"[bold black on yellow]URL:[/] ", end = '')
                        url = input()
                        if url:
                            break
                    if not url in ['q', 'x', 'quit', 'exit']:
                        await open_new_tab(url, ws_url)
                elif choice.lower() == 's':
                    return await main(pattern, list_all, active_only, force, not show_url, refresh, find_duplicate)
                elif choice.lower() == 'r':
                    return await main(None, list_all, active_only, force, show_url, True, find_duplicate)
                else:
                    return await main(choice, False, active_only, force, show_url, refresh, False)
        return
    
    matches = print_tabs(tabs, pattern, show_url) if pattern else []
    debug(matches = matches)
    
    if matches and len(matches) == 1:
        selected_tab = (matches if matches else [(i+1, tab) for i, tab in enumerate(tabs)])[0][1]
        tab_id = selected_tab['targetId']
        await bring_tab_to_front(ws_url, tab_id)
        bring_chrome_to_front(force)
    else:
        if list_all:
            print("Tabs retrieved:")
            print_tabs(tabs, show_url = show_url)
        
        debug(matches = matches)
        if matches or list_all:
            choice = input(colored("Please select number, '[n,n1-nx,n1,n2]c = close a tabs, u = open new tab with url, s = show url, r = refresh, fd = find duplicates, [q|x = quit|exit]:", 'white', 'on_blue') + " ").strip()
            
            if choice:
                if choice.isdigit():
                    choice = int(choice)
                    if 1 <= choice <= len(matches if matches else tabs):
                        selected_tab = (matches if matches else [(i+1, tab) for i, tab in enumerate(tabs)])[choice - 1][1]
                        if os.getenv('DEBUG') == "1":
                            print(f"Selected tab structure: {selected_tab}")
                        tab_id = selected_tab['targetId']
                        await bring_tab_to_front(ws_url, tab_id)
                        bring_chrome_to_front(force)
                    else:
                        print("Invalid choice.")
                elif choice.lower() in ['q', 'x', 'quit', 'exit']:
                    sys.exit(make_colors("Exit ... !", 'lw', 'r'))
                elif 'c' == choice.lower()[-1] and choice.lower()[:-1].isdigit():
                    selected_tab = (matches if matches else [(i+1, tab) for i, tab in enumerate(tabs)])[int(choice[:-1]) - 1][1]
                    tab_id = selected_tab['targetId']
                    await close_tab(ws_url, tab_id)
                elif 'c' == choice.lower()[-1] and "-" in choice.lower()[:-1] or "," in choice.lower()[:-1]:
                    numbers = []
                    for n in choice.lower()[:-1].split(","):
                        if "-" in n:
                            fr,to = n.split("-")
                            if fr and fr.strip().isdigit(): numbers.append(int(fr.strip()))
                            if to and to.strip().isdigit(): numbers.append(int(to.strip()))
                        elif n.strip().isdigit():
                            numbers.append(int(n.strip()))
                    for num in numbers:
                        selected_tab = (matches if matches else [(i+1, tab) for i, tab in enumerate(tabs)])[int(num) - 1][1]
                        tab_id = selected_tab['targetId']
                        await close_tab(ws_url, tab_id)
                elif choice.lower() == 'u':
                    while 1:
                        print(f"[bold black on yellow]URL:[/] ", end = '')
                        url = input()
                        if url:
                            break
                    if not url in ['q', 'x', 'quit', 'exit']:
                        await open_new_tab(url, ws_url)
                elif choice.lower() == 's':
                    return await main(pattern, list_all, active_only, force, not show_url, False, False)
                elif choice.lower() == 'r':
                    return await main(None, list_all, active_only, force, True, True, False)
                elif choice.lower() == 'fd':
                    return await main(None, list_all, active_only, force, show_url, refresh, True)
                else:
                    return await main(choice, False, active_only, force, False, False, False)
            else:
                return await main(None, list_all, active_only, force, False, False, False)
        else:
            print("No matching tabs found.")

async def websocket_server_handler(websocket, path):
    """
    Handler untuk menerima perintah dari client:
    - 'get_tabs' -> kirim daftar tab (JSON)
    - 'bring_to_front:<tab_id>' -> aktifkan tab
    """
    ws_url = get_websocket_debugger_url()
    async for message in websocket:
        if message.strip() == "get_tabs":
            tabs = await get_tabs(ws_url, active_only=True)
            # Kirim daftar tab (hanya info penting)
            await websocket.send(json.dumps([
                {"title": tab["title"], "url": tab["url"], "targetId": tab["targetId"]}
                for tab in tabs
            ]))
        elif message.startswith("bring_to_front:"):
            tab_id = message.split(":", 1)[1]
            console.print(f"[bold #FFFF00]Bringing tab to front with ID:[/] [bold #00FFFF]{tab_id}[/]")
            await bring_tab_to_front(ws_url, tab_id)
            await websocket.send("OK")
            bring_chrome_to_front()
        else:
            await websocket.send("Unknown command")

async def start_websocket_server(host='localhost', port=8765):
    """
    Menjalankan WebSocket server di thread terpisah.
    """
    
    host = host or CONFIG.get_config('websocket', 'host')
    port = port or CONFIG.get_config('websocket', 'port')
    
    # loop = asyncio.new_event_loop()
    # asyncio.set_event_loop(loop)
    # server = websockets.serve(websocket_server_handler, host, port)
    # print(f"WebSocket server running at ws://{host}:{port}")
    # loop.run_until_complete(server)
    # loop.run_forever()
    
    host = host or CONFIG.get_config('websocket', 'host')
    port = port or CONFIG.get_config('websocket', 'port')
    server = await websockets.serve(websocket_server_handler, host, port)
    print(f"WebSocket server running at ws://{host}:{port}")
    await server.wait_closed()

async def websocket_client(pattern, host='localhost', port=8765):
    """
    Ambil daftar tab dari server, cari pattern, pilih tab, lalu kirim perintah bring_to_front ke server.
    """
    
    host = host or CONFIG.get_config('websocket', 'host')
    port = port or CONFIG.get_config('websocket', 'port')
    
    uri = f"ws://{host}:{port}"
    async with websockets.connect(uri) as websocket:
        await websocket.send("get_tabs")
        tabs_json = await websocket.recv()
        tabs = json.loads(tabs_json)
        matches = [(i+1, tab) for i, tab in enumerate(tabs) if pattern_match(tab['title'], pattern) or pattern_match(tab['url'], pattern)]
        debug(matches = matches)
        if not matches:
            print(f"Tidak ada tab yang cocok dengan pattern '{pattern}'")
            return
        if len(matches) > 1:
            print("Lebih dari satu tab cocok. Pilih salah satu:")
            for i, (idx, tab) in enumerate(matches, 1):
                print(f"{i}. {tab['title']} ({tab['url']})")
            while True:
                try:
                    choice = int(input("Pilih nomor tab: "))
                    if choice in ['q', 'x', 'quit', 'exit']:
                        print("Exiting ...")
                        return
                    elif 1 <= choice <= len(matches):
                        tab_id = matches[choice-1][1]['targetId']
                        debug(tab_id = tab_id)
                        break
                    else:
                        debug(choice = choice)
                        debug(matches = matches)
                        print("Pilihan tidak valid.")
                except Exception:
                    print("Input tidak valid.")
        else:
            tab_id = matches[0][1]['targetId']

        await websocket.send(f"bring_to_front:{tab_id}")
        resp = await websocket.recv()
        print(f"Tab id '{tab_id}' sent to server, response: {resp}")

def find_duplicate_tabs(tabs):
    """Find tabs with duplicate URLs."""
    from collections import defaultdict
    
    url_groups = defaultdict(list)
    
    # Group tabs by URL
    for i, tab in enumerate(tabs):
        url = tab['url']
        url_groups[url].append((i + 1, tab))
    
    # Filter only URLs that have more than one tab
    duplicates = {url: tab_list for url, tab_list in url_groups.items() if len(tab_list) > 1}
    
    return duplicates

def print_duplicate_tabs(duplicates, show_url=False):
    """Print duplicate tabs in a formatted way."""
    if not duplicates:
        console.print("[bold #FFFF00]No duplicate tabs found.[/]")
        return []
    
    console.print(f"[bold #FF0000]Found {len(duplicates)} URLs with duplicate tabs:[/]\n")
    
    all_duplicate_tabs = []
    group_number = 1
    
    for url, tab_list in duplicates.items():
        console.print(f"[bold #00FFFF]Group {group_number}:[/] [bold #AAAAAA]{len(tab_list)} tabs with same URL[/]")
        if show_url:
            console.print(f"[bold #AAAAAA]URL:[/] [link={url}]{unquote_plus(url)}[/]")
        console.print()
        
        for index, tab in tab_list:
            length, dot = get_width(tab['title'], tab['url'])
            console.print(f"  [bold #00FFFF]{str(len(all_duplicate_tabs) + 1).zfill(2)}.[/] [bold #FFFF00]{tab['title']}[/] || [link={tab['url']}][bold #AAAAFF]{unquote_plus(tab['url'][:length]) + ' ' + f'[bold #FF0000]{dot}[/]' if show_url and tab['url'] else ''}[/][/]")
            all_duplicate_tabs.append((len(all_duplicate_tabs) + 1, tab))
        
        console.print()
        group_number += 1
    
    return all_duplicate_tabs


async def usage():
    # Daftar subcommand
    SUBCOMMANDS = ['serve', 'client']

    # Cek apakah argumen pertama adalah subcommand
    if len(sys.argv) > 1 and sys.argv[1] in SUBCOMMANDS:
        parser = argparse.ArgumentParser(description='Select a Chrome tab by title pattern.', formatter_class=CustomRichHelpFormatter)
        parser.add_argument('--debug', help='Debugging process ...', action='store_true')
        subparsers = parser.add_subparsers(dest='command', help='Sub-commands')

        # Subparser untuk serve
        serve_parser = subparsers.add_parser('serve', help='Run as WebSocket server to receive pattern string.', formatter_class=CustomRichHelpFormatter)
        serve_parser.add_argument('-H', '--host', type=str, default='localhost', help='WebSocket server host (default: localhost)')
        serve_parser.add_argument('-P', '--port', type=int, default=8765, help='WebSocket server port (default: 8765)')
        serve_parser.add_argument('--debug', help='Debugging process ...', action='store_true')

        # Subparser untuk client
        client_parser = subparsers.add_parser('client', help='Send pattern string to WebSocket server.', formatter_class=CustomRichHelpFormatter)
        client_parser.add_argument('pattern', type=str, help='Pattern to send to server.')
        client_parser.add_argument('-H', '--host', type=str, help='WebSocket server host (default: localhost)')
        client_parser.add_argument('-P', '--port', type=int, help='WebSocket server port (default: 8765)')
        client_parser.add_argument('--debug', help='Debugging process ...', action='store_true')

        if len(sys.argv) == 1:
            parser.print_help()
            sys.exit(0)
        args = parser.parse_args()

        if args.debug:
            os.environ.pop('NO_LOGGING')
            os.environ.update({'LOGGING':'1'})
        if args.command == 'serve':
            await start_websocket_server(host=args.host, port=args.port)
        elif args.command == 'client':
            await websocket_client(args.pattern, host=args.host, port=args.port)
        else:
            parser.print_help()
    else:
        usage_text = ("Subcommand:\n- serve\n- client")
        # Mode tanpa subcommand (langsung pattern dan opsi)
        parser = argparse.ArgumentParser(description='Select a Chrome tab by title pattern.', formatter_class=CustomRichHelpFormatter, epilog=usage_text)
        parser.add_argument('pattern', type=str, nargs='?', help='Pattern to match tab titles.')
        parser.add_argument('-i', '--list', action='store_true', help='List all available tabs.')
        parser.add_argument('-a', '--active-only', help = 'Find in all pages not in suspended status', action = 'store_true')
        parser.add_argument('-u', '--url', help = 'Open new Tab with url', action = 'store')
        parser.add_argument('-f', '--force', help = 'Force to use platform for bringing Chrome to front', choices=['linux', 'windows', 'darwin'], default=None)
        parser.add_argument('-H', '--host', help='WebSocket server host (default: localhost)', type=str, default=CONFIG.get_config('websocket', 'host', 'localhost'))
        parser.add_argument('-P', '--port', help='WebSocket server port (default: 8765)', type=int, default=CONFIG.get_config('websocket', 'port', 8765))
        parser.add_argument('-s', '--show-url', action='store_true', help = "Show url")
        parser.add_argument('-fd', '--find-duplicate', action='store_true', help='Find and list tabs with duplicate URLs')
        parser.add_argument('-c', '--close', action='store', type=int, help = 'Close tab number')
        parser.add_argument('--debug', help='Debugging process ...', action='store_true')

        if len(sys.argv) == 1:
            parser.print_help()
            print("\n")
            args = parser.parse_args()
            if args.debug:
                os.environ.pop('NO_LOGGING')
                os.environ.update({'LOGGING':'1'})
            try:
                while 1:
                    # asyncio.run(main(None, True, False, args.force.title() if args.force else None))
                    await main(None, True, False, args.force.title() if args.force else None, args.show_url)
            except KeyboardInterrupt:
                sys.exit(make_colors('Exit ... !', 'lw', 'r'))
        else:
            args = parser.parse_args()
            if args.debug:
                os.environ.pop('NO_LOGGING')
                os.environ.update({'LOGGING':'1'})
            if args.url:
                # asyncio.run(open_new_tab(args.url))
                await open_new_tab(args.url)
            else:
                if platform.system() == "Linux":
                    await websocket_client(
                        args.pattern, 
                        args.host,
                        args.port
                    )
                else:
                    if args.show_url and not args.list:
                        args.list = True
                    # asyncio.run(main(args.pattern, args.list, args.active_only, args.force.title() if args.force else None))
                    await main(args.pattern, args.list, args.active_only, args.force.title() if args.force else None, args.show_url, False, args.find_duplicate)

if __name__ == '__main__':
    try:
        asyncio.run(usage())
    except Exception as e:
        console.print(f"[bold red]Error:[/] {e}")
        ctraceback.CTraceback(*sys.exc_info())
        sys.exit(1)