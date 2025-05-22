import sys
from ctraceback import CTraceback
sys.excepthook = CTraceback


import json
import websocket
import threading
import requests
import gntp.notifier

# Growl notifier setup
growl = gntp.notifier.GrowlNotifier(
    applicationName="Web Notifications",
    notifications=["Notification"],
    defaultNotifications=["Notification"],
)
growl.register()

def handle_tab(websocket_url):
    """Handle a specific tab by listening to its WebSocket."""
    def on_message(ws, message):
        data = json.loads(message)

        # Look for notifications in Runtime events
        if "method" in data and data["method"] == "Runtime.consoleAPICalled":
            for arg in data["params"]["args"]:
                if "value" in arg:
                    notification_data = json.loads(arg["value"])
                    title = notification_data.get("title", "Notification")
                    body = notification_data.get("body", "No content")
                    print(f"body: {body}")        
                    # Forward to Growl
                    growl.notify(
                        noteType="Notification",
                        title=title,
                        description=body,
                        sticky=False,
                        priority=1,
                    )
                    print(f"Notification: {title} - {body}")

    def on_error(ws, error):
        # print(f"Error in tab {websocket_url}: {error}")
        pass

    def on_close(ws, close_status_code, close_msg):
        # print(f"WebSocket closed for tab {websocket_url}")
        pass

    def on_open(ws):
        # Enable necessary Chrome DevTools Protocol domains
        ws.send(json.dumps({"id": 1, "method": "Runtime.enable"}))
        ws.send(json.dumps({
            "id": 2,
            "method": "Runtime.evaluate",
            "params": {
                "expression": """
                    (function() {
                        const originalNotification = Notification;
                        window.Notification = function(title, options) {
                            console.log(JSON.stringify({ title, body: options?.body }));
                            return new originalNotification(title, options);
                        };
                        window.Notification.permission = originalNotification.permission;
                        window.Notification.requestPermission = originalNotification.requestPermission.bind(originalNotification);
                    })();
                """
            }
        }))
        print(f"Injected script and listening on {websocket_url}")

    ws = websocket.WebSocketApp(
        websocket_url,
        on_message=on_message,
        on_error=on_error,
        on_close=on_close,
    )
    ws.on_open = on_open
    ws.run_forever()

def get_tabs():
    """Retrieve all open tabs with their WebSocket debugger URLs."""
    response = requests.get("http://localhost:9222/json")
    if response.status_code == 200:
        tabs = response.json()
        return [tab["webSocketDebuggerUrl"] for tab in tabs if "webSocketDebuggerUrl" in tab]
    else:
        print("Failed to fetch tabs")
        return []

def main():
    try:
        while 1:
            tabs = get_tabs()
            if not tabs:
                print("No tabs found or Chrome not running with debugging enabled.")
                return

            threads = []
            for tab_url in tabs:
                thread = threading.Thread(target=handle_tab, args=(tab_url,))
                threads.append(thread)
                thread.start()

            # Wait for all threads to complete
            for thread in threads:
                thread.join()
    except KeyboardInterrupt:
        sys.exit()
if __name__ == "__main__":
    main()
