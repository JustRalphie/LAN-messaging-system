import socket
import threading
import json
import time
from datetime import datetime
from collections import defaultdict
import sys
import signal

HOST = "0.0.0.0"
PORT = 5555
MAX_FILE_SIZE = 5 * 1024 * 1024

# Thread-safe data structures
clients_lock = threading.Lock()
clients = {}
message_queue = defaultdict(list)
file_queue = defaultdict(list)

# Server state
server_running = True

# Colors for beautiful output
class Style:
    HEADER = '\033[95m'
    BLUE = '\033[94m'
    CYAN = '\033[96m'
    GREEN = '\033[92m'
    YELLOW = '\033[93m'
    RED = '\033[91m'
    END = '\033[0m'
    BOLD = '\033[1m'

def log(message, level="INFO"):
    """Thread-safe logging"""
    timestamp = datetime.now().strftime("%H:%M:%S")
    
    colors = {
        "INFO": Style.CYAN,
        "SUCCESS": Style.GREEN,
        "WARNING": Style.YELLOW,
        "ERROR": Style.RED,
        "MESSAGE": Style.BLUE
    }
    
    color = colors.get(level, Style.CYAN)
    print(f"{color}[{timestamp}] [{level}]{Style.END} {message}", flush=True)

def broadcast_user_list():
    """Safely broadcast user list"""
    try:
        with clients_lock:
            users = list(clients.keys())
        
        packet = json.dumps({
            "type": "user_list",
            "users": users,
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        })
        
        with clients_lock:
            disconnected = []
            for username, client_data in clients.items():
                try:
                    client_data["socket"].send((packet + "\n").encode('utf-8'))
                except (BrokenPipeError, ConnectionResetError, OSError):
                    disconnected.append(username)
            
            # Remove disconnected clients
            for username in disconnected:
                log(f"Removing disconnected client: {username}", "WARNING")
                try:
                    clients[username]["socket"].close()
                except:
                    pass
                del clients[username]
    
    except Exception as e:
        log(f"Error broadcasting user list: {e}", "ERROR")

def send_system_message(username, message, msg_type="system"):
    """Send system message to user"""
    try:
        packet = json.dumps({
            "type": msg_type,
            "message": message,
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        })
        
        with clients_lock:
            if username in clients:
                try:
                    clients[username]["socket"].send((packet + "\n").encode('utf-8'))
                    return True
                except Exception as e:
                    log(f"Failed to send system message to {username}: {e}", "ERROR")
                    return False
    except Exception as e:
        log(f"Error in send_system_message: {e}", "ERROR")
        return False

def send_queued_content(username):
    """Send queued messages and files"""
    try:
        with clients_lock:
            # Send queued messages
            if username in message_queue and message_queue[username]:
                count = len(message_queue[username])
                log(f"Delivering {count} queued messages to {username}", "INFO")
                
                for msg in message_queue[username]:
                    try:
                        clients[username]["socket"].send((json.dumps(msg) + "\n").encode('utf-8'))
                    except Exception as e:
                        log(f"Failed to send queued message: {e}", "ERROR")
                
                message_queue[username].clear()
            
            # Send queued files
            if username in file_queue and file_queue[username]:
                count = len(file_queue[username])
                log(f"Delivering {count} queued files to {username}", "INFO")
                
                for file_msg in file_queue[username]:
                    try:
                        clients[username]["socket"].send((json.dumps(file_msg) + "\n").encode('utf-8'))
                    except Exception as e:
                        log(f"Failed to send queued file: {e}", "ERROR")
                
                file_queue[username].clear()
    
    except Exception as e:
        log(f"Error sending queued content: {e}", "ERROR")

def handle_chat_message(message, sender):
    """Route chat message"""
    try:
        receiver = message.get("to")
        text = message.get("message", "")
        
        if not receiver or not text:
            return
        
        message["server_timestamp"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        
        with clients_lock:
            if receiver in clients:
                try:
                    clients[receiver]["socket"].send((json.dumps(message) + "\n").encode('utf-8'))
                    log(f"{sender} → {receiver}: {text[:50]}{'...' if len(text) > 50 else ''}", "MESSAGE")
                except Exception as e:
                    log(f"Failed to deliver message, queuing: {e}", "WARNING")
                    message_queue[receiver].append(message)
            else:
                message_queue[receiver].append(message)
                log(f"User {receiver} offline - message queued", "WARNING")
                send_system_message(sender, f"User '{receiver}' is offline. Message queued.", "error")
    
    except Exception as e:
        log(f"Error handling chat message: {e}", "ERROR")

def handle_file_transfer(message, sender):
    """Handle file transfer"""
    try:
        receiver = message.get("to")
        filename = message.get("filename", "unknown")
        file_data = message.get("data", "")
        file_size = message.get("size", 0)
        
        if not receiver:
            return
        
        log(f"{sender} sending '{filename}' ({file_size/1024:.1f}KB) to {receiver}", "INFO")
        
        message["server_timestamp"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        
        with clients_lock:
            if receiver in clients:
                try:
                    clients[receiver]["socket"].send((json.dumps(message) + "\n").encode('utf-8'))
                    log(f"File '{filename}' delivered to {receiver}", "SUCCESS")
                except Exception as e:
                    log(f"Failed to transfer file, queuing: {e}", "WARNING")
                    file_queue[receiver].append(message)
            else:
                file_queue[receiver].append(message)
                log(f"User {receiver} offline - file queued", "WARNING")
                send_system_message(sender, f"User '{receiver}' is offline. File queued.", "error")
    
    except Exception as e:
        log(f"Error handling file transfer: {e}", "ERROR")

def handle_client(client_socket, username, addr):
    """Handle client connection"""
    buffer = ""
    
    try:
        # Send welcome
        send_system_message(username, f"Welcome to the server, {username}!")
        
        # Broadcast updated user list
        broadcast_user_list()
        
        # Send queued content
        send_queued_content(username)
        
        # Main message loop
        while server_running:
            try:
                # Update last seen
                with clients_lock:
                    if username in clients:
                        clients[username]["last_seen"] = time.time()
                
                # Receive data
                data = client_socket.recv(8192).decode('utf-8')
                
                if not data:
                    log(f"{username} disconnected gracefully", "INFO")
                    break
                
                buffer += data
                
                # Process complete messages
                while "\n" in buffer:
                    line, buffer = buffer.split("\n", 1)
                    
                    if not line.strip():
                        continue
                    
                    try:
                        message = json.loads(line)
                        msg_type = message.get("type")
                        
                        if msg_type == "chat":
                            handle_chat_message(message, username)
                        
                        elif msg_type == "file":
                            handle_file_transfer(message, username)
                        
                        elif msg_type == "ping":
                            pong = json.dumps({"type": "pong", "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S")})
                            client_socket.send((pong + "\n").encode('utf-8'))
                        
                        elif msg_type == "typing":
                            receiver = message.get("to")
                            if receiver:
                                with clients_lock:
                                    if receiver in clients:
                                        try:
                                            clients[receiver]["socket"].send((json.dumps(message) + "\n").encode('utf-8'))
                                        except:
                                            pass
                    
                    except json.JSONDecodeError as e:
                        log(f"Invalid JSON from {username}: {e}", "ERROR")
                    except Exception as e:
                        log(f"Error processing message from {username}: {e}", "ERROR")
            
            except ConnectionResetError:
                log(f"{username} connection reset", "WARNING")
                break
            except OSError as e:
                if "Bad file descriptor" not in str(e):
                    log(f"Socket error for {username}: {e}", "ERROR")
                break
            except Exception as e:
                log(f"Unexpected error in message loop for {username}: {e}", "ERROR")
                break
    
    except Exception as e:
        log(f"Error in client handler for {username}: {e}", "ERROR")
    
    finally:
        # Cleanup
        with clients_lock:
            if username in clients:
                del clients[username]
        
        try:
            client_socket.close()
        except:
            pass
        
        log(f"{username} ({addr[0]}) left the server", "INFO")
        broadcast_user_list()

def print_banner():
    """Print server banner"""
    banner = f"""
{Style.CYAN}{Style.BOLD}
╔═══════════════════════════════════════════════════╗
║                                                   ║
║              ✦ LUXURY MESSENGER SERVER ✦         ║
║                                                   ║
║         Secure & Reliable LAN Communication       ║
║                                                   ║
╚═══════════════════════════════════════════════════╝
{Style.END}
    """
    print(banner)

def signal_handler(signum, frame):
    """Handle shutdown signals"""
    global server_running
    print(f"\n\n{Style.YELLOW}[SHUTDOWN] Shutting down server gracefully...{Style.END}")
    server_running = False
    
    # Notify all clients
    with clients_lock:
        for username in list(clients.keys()):
            try:
                send_system_message(username, "Server is shutting down. Please reconnect later.", "error")
            except:
                pass
    
    sys.exit(0)

def start_server():
    """Start the server"""
    global server_running
    
    print_banner()
    
    # Setup signal handlers
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)
    
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    
    try:
        server.bind((HOST, PORT))
        server.listen(10)
        server.settimeout(1.0)  # Allow periodic checking of server_running
        
        log(f"Server started successfully", "SUCCESS")
        log(f"Listening on {HOST}:{PORT}", "INFO")
        log(f"Maximum file size: {MAX_FILE_SIZE / (1024*1024):.1f}MB", "INFO")
        print(f"\n{Style.BOLD}{'─' * 53}{Style.END}\n")
        
        while server_running:
            try:
                client_socket, addr = server.accept()
                
                # Set socket timeout for username reception
                client_socket.settimeout(10)
                
                try:
                    username = client_socket.recv(1024).decode('utf-8').strip()
                    
                    if not username:
                        client_socket.close()
                        continue
                    
                    # Remove timeout after receiving username
                    client_socket.settimeout(None)
                    
                    # Check for duplicate username
                    with clients_lock:
                        if username in clients:
                            error_msg = json.dumps({
                                "type": "error",
                                "message": "Username already taken. Please choose another."
                            })
                            client_socket.send((error_msg + "\n").encode('utf-8'))
                            client_socket.close()
                            log(f"Rejected duplicate username: {username} from {addr[0]}", "WARNING")
                            continue
                        
                        # Add client
                        clients[username] = {
                            "socket": client_socket,
                            "address": addr,
                            "last_seen": time.time(),
                            "connected_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                        }
                    
                    log(f"{username} connected from {addr[0]}:{addr[1]}", "SUCCESS")
                    
                    # Start client handler thread
                    thread = threading.Thread(
                        target=handle_client,
                        args=(client_socket, username, addr),
                        daemon=True,
                        name=f"Client-{username}"
                    )
                    thread.start()
                
                except socket.timeout:
                    log(f"Client from {addr[0]} timed out during handshake", "WARNING")
                    client_socket.close()
                except Exception as e:
                    log(f"Error during client handshake from {addr[0]}: {e}", "ERROR")
                    try:
                        client_socket.close()
                    except:
                        pass
            
            except socket.timeout:
                # This is expected - allows us to check server_running
                continue
            except Exception as e:
                if server_running:
                    log(f"Error accepting connection: {e}", "ERROR")
    
    except KeyboardInterrupt:
        print(f"\n\n{Style.YELLOW}[SHUTDOWN] Keyboard interrupt received{Style.END}")
    except Exception as e:
        log(f"Fatal server error: {e}", "ERROR")
        import traceback
        traceback.print_exc()
    finally:
        log("Closing server socket", "INFO")
        try:
            server.close()
        except:
            pass
        
        log("Server shutdown complete", "SUCCESS")
        print(f"\n{Style.GREEN}Goodbye!{Style.END}\n")

if __name__ == "__main__":
    try:
        start_server()
    except Exception as e:
        print(f"\n{Style.RED}{Style.BOLD}[FATAL ERROR]{Style.END} {e}\n")
        import traceback
        traceback.print_exc()
        sys.exit(1)
