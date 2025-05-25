#!/usr/bin/env python
import asyncio
import sys
import ctraceback
sys.excepthook = ctraceback.CTraceback()

import traceback

import websockets
import json
import re   
import argparse
import requests
import platform
if platform.system() == 'Windows': import pygetwindow as gw
import os
from termcolor import colored
from pydebugger.debug import debug
from make_colors import make_colors
from rich.console import Console
from configset import configset
from pathlib import Path
from rich import print as rprint
# import threading
import websockets

console = Console()

CONFIGFILE = str(Path(__file__).parent / 'chrometab.ini')
CONFIG = configset(CONFIGFILE)

def get_websocket_debugger_url():
    server = f'http://{(os.getenv("CHROME_REMOTE_DEBUGGING_HOST") or CONFIG.get_config("server", "host", "localhost") or "localhost")}:{(os.getenv("CHROME_REMOTE_DEBUGGING_PORT") or CONFIG.get_config("server", "port", 9222) or 9222)}/json/version'
    print(f"""Chrome Server: "{make_colors(server, 'b', 'lc')}" """)

    response = requests.get(server)
    if response.status_code == 200:
        data = response.json()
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

def print_tabs(tabs, pattern=None, show_url = False):
    if pattern:
        tabs = list(
            [(i+1, tab) for i, tab in enumerate(tabs) if pattern_match(tab['title'], pattern) or pattern_match(tab['url'], pattern)]
        )
    else:
        tabs = [(i+1, tab) for i, tab in enumerate(tabs)]
    
    n = 1        
    if len(tabs) == 1:
        for index, tab in tabs:
            print( colored(tab['title'], 'yellow'))        
            #sys.stdout.write(colored(tab['title'], 'yellow'))
    else:
        for index, tab in tabs:
            print(colored(n, 'cyan') + ". " + colored(tab['url'] if show_url else tab['title'], 'yellow'))
            n += 1
    return tabs

async def bring_tab_to_front(ws_url, tab_id):
    async with websockets.connect(ws_url) as websocket:
        await websocket.send(json.dumps({"id": 2, "method": "Target.activateTarget", "params": {"targetId": tab_id}}))

def bring_chrome_to_front(force=None):
    system = platform.system() if not force else force
    print(f"SYSTEM: {system}")
    windows = None
    if system == "Darwin":  # macOS
        os.system('osascript -e \'tell application "Google Chrome" to activate\'')
    elif system == "Linux":
        os.system('xdotool search --name "Google Chrome" windowactivate')
    elif system == "Windows":
        try:
            windows = gw.getWindowsWithTitle('Google Chrome')
            debug(windows = windows, debug = 1)
            debug(windows_0_title = windows[0].title , debug = 1)
            if windows: windows[0].activate()
        except Exception as e:
            try:
                windows = windows or gw.getWindowsWithTitle('Google Chrome')
                if windows:
                    windows[0].show()
                    try:
                        windows[0].activate()
                    except Exception as e1:
                        pass
            except Exception as e2:
                pass
                
            console.log(f"[black on #FFFF00]\[WARNING][/] Failure Activate Chrome Window: [white on blue]{e}[/]")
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

async def main(pattern, list_all, active_only = False, force = None):
    ws_url = get_websocket_debugger_url()
    tabs = await get_tabs(ws_url, active_only)
    debug(list_all = list_all)
    matches = print_tabs(tabs, pattern) if pattern else []
    # print(f"matches: {matches}")
    # Debug print to check the structure of tabs
    #print("Tabs retrieved:")
    #for tab in tabs:
        #print(tab)
    
    if matches and len(matches) == 1:
        #print("Tabs retrieved: ", end = '')
        selected_tab = (matches if matches else [(i+1, tab) for i, tab in enumerate(tabs)])[0][1]
        tab_id = selected_tab['targetId']
        await bring_tab_to_front(ws_url, tab_id)
        bring_chrome_to_front(force)
    else:
        print("Tabs retrieved:")
        if list_all:
            print_tabs(tabs)
        
        debug(matches = matches)
        if matches or list_all:
            #print(colored("Please select number:", 'blue') + " ", end = '')
            choice = input(colored("Please select number, '[n,n1-nx,n1,n2]c = close a tabs, u = open new tab with url, [q|x = quit|exit]:", 'white', 'on_blue') + " ").strip()
            if choice.isdigit():
                choice = int(choice)
                if 1 <= choice <= len(matches if matches else tabs):
                    selected_tab = (matches if matches else [(i+1, tab) for i, tab in enumerate(tabs)])[choice - 1][1]
                    if os.getenv('DEBUG') == "1":
                        print(f"Selected tab structure: {selected_tab}")  # Debugging line to print the selected tab structure
                    tab_id = selected_tab['targetId']
                    await bring_tab_to_front(ws_url, tab_id)
                    bring_chrome_to_front(force)
                else:
                    print("Invalid choice.")
            elif choice and choice.lower() in ['q', 'x', 'quit', 'exit']:
                sys.exit(make_colors("Exit ... !", 'lw', 'r'))
            elif choice and 'c' == choice.lower()[-1] and choice.lower()[:-1].isdigit():
                selected_tab = (matches if matches else [(i+1, tab) for i, tab in enumerate(tabs)])[int(choice[:-1]) - 1][1]
                tab_id = selected_tab['targetId']
                await close_tab(ws_url, tab_id)
            elif choice and  'c' == choice.lower()[-1] and "-" in choice.lower()[:-1] or "," in choice.lower()[:-1]:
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
                    open_new_tab(url, ws_url)
            elif choice:
                return await main(choice, None, active_only)
                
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

# ... kode argparse dan main tetap seperti sebelumnya ...

async def usage():
    # Daftar subcommand
    SUBCOMMANDS = ['serve', 'client']

    # Cek apakah argumen pertama adalah subcommand
    if len(sys.argv) > 1 and sys.argv[1] in SUBCOMMANDS:
        parser = argparse.ArgumentParser(description='Select a Chrome tab by title pattern.')
        subparsers = parser.add_subparsers(dest='command', help='Sub-commands')

        # Subparser untuk serve
        serve_parser = subparsers.add_parser('serve', help='Run as WebSocket server to receive pattern string.')
        serve_parser.add_argument('-H', '--host', type=str, default='localhost', help='WebSocket server host (default: localhost)')
        serve_parser.add_argument('-P', '--port', type=int, default=8765, help='WebSocket server port (default: 8765)')

        # Subparser untuk client
        client_parser = subparsers.add_parser('client', help='Send pattern string to WebSocket server.')
        client_parser.add_argument('pattern', type=str, help='Pattern to send to server.')
        client_parser.add_argument('-H', '--host', type=str, help='WebSocket server host (default: localhost)')
        client_parser.add_argument('-P', '--port', type=int, help='WebSocket server port (default: 8765)')

        args = parser.parse_args()

        if args.command == 'serve':
            await start_websocket_server(host=args.host, port=args.port)
        elif args.command == 'client':
            await websocket_client(args.pattern, host=args.host, port=args.port)
    else:
        # Mode tanpa subcommand (langsung pattern dan opsi)
        parser = argparse.ArgumentParser(description='Select a Chrome tab by title pattern.')
        parser.add_argument('pattern', type=str, nargs='?', help='Pattern to match tab titles.')
        parser.add_argument('-i', '--list', action='store_true', help='List all available tabs.')
        parser.add_argument('-a', '--active-only', help = 'Find in all pages not in suspended status', action = 'store_true')
        parser.add_argument('-u', '--url', help = 'Open new Tab with url', action = 'store')
        parser.add_argument('-f', '--force', help = 'Force to use platform for bringing Chrome to front', choices=['linux', 'windows', 'darwin'], default=None)
        parser.add_argument('-H', '--host', help='WebSocket server host (default: localhost)', type=str, default=CONFIG.get_config('websocket', 'host', 'localhost'))
        parser.add_argument('-P', '--port', help='WebSocket server port (default: 8765)', type=int, default=CONFIG.get_config('websocket', 'port', 8765))

        args = parser.parse_args()

        if len(sys.argv) == 1:
            parser.print_help()
            print("\n")
            try:
                while 1:
                    # asyncio.run(main(None, True, False, args.force.title() if args.force else None))
                    await main(None, True, False, args.force.title() if args.force else None)
            except KeyboardInterrupt:
                sys.exit(make_colors('Exit ... !', 'lw', 'r'))
        else:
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
                    # asyncio.run(main(args.pattern, args.list, args.active_only, args.force.title() if args.force else None))
                    await main(args.pattern, args.list, args.active_only, args.force.title() if args.force else None)

if __name__ == '__main__':
    try:
        asyncio.run(usage())
    except Exception as e:
        console.print(f"[bold red]Error:[/] {e}")
        traceback.print_exc()
        sys.exit(1)