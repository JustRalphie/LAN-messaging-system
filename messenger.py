import socket
import threading
import json
import tkinter as tk
from tkinter import messagebox
from datetime import datetime
import time
import hashlib

SERVER_IP = "127.0.0.1"
PORT = 5555

class Messenger:
    def __init__(self):
        # State
        self.sock = None
        self.connected = False
        self.current_chat = None
        self.message_history = {}
        self.typing_timers = {}
        self.unread_counts = {}
        
        # Window
        self.window = tk.Tk()
        self.window.title("Messenger")
        self.window.geometry("1100x750")
        self.window.minsize(900, 600)
        
        # Colors
        self.colors = {
            'bg_darkest': '#0d0d12',
            'bg_darker': '#13131a',
            'bg_dark': '#1a1a24',
            'bg_medium': '#20202e',
            'bg_light': '#2a2a3d',
            'primary': '#667eea',
            'primary_light': '#8b9cf6',
            'success': '#4ade80',
            'error': '#f87171',
            'text_primary': '#f8f9fa',
            'text_secondary': '#cbd5e1',
            'text_tertiary': '#94a3b8',
            'text_muted': '#64748b',
            'message_sent': '#667eea',
            'message_received': '#2a2a3d',
            'border': '#35354a',
        }
        
        # Text emojis that work everywhere
        self.emojis = [
            ':)', ':D', ':P', ';)', ':/', ':(', ':O', 'XD',
            '<3', '</3', ':*', 'B)', '8)', ':S', ':|', '>:(',
            'o.o', '^_^', '-_-', 'T_T', '>_<', 'O_O', '^.^', '._.',
            '+1', '-1', 'OK', '!!', '??', '...', '~~~', '***',
        ]
        
        self.window.configure(bg=self.colors['bg_darkest'])
        self.window.protocol("WM_DELETE_WINDOW", self.close_app)
        
        # Get username
        self.username = self.get_username()
        if not self.username:
            self.window.destroy()
            return
        
        # Connect
        if not self.connect_to_server():
            self.window.destroy()
            return
        
        # Build UI
        self.build_ui()
        
        # Start threads
        threading.Thread(target=self.listen, daemon=True).start()
        threading.Thread(target=self.keepalive, daemon=True).start()
        
        self.window.mainloop()
    
    def get_username(self):
        """Username dialog"""
        dialog = tk.Toplevel(self.window)
        dialog.title("Welcome to Messenger")
        dialog.geometry("400x250")
        dialog.configure(bg=self.colors['bg_dark'])
        dialog.transient(self.window)
        dialog.grab_set()
        dialog.resizable(False, False)
        
        # Center
        dialog.update_idletasks()
        x = (dialog.winfo_screenwidth() // 2) - 200
        y = (dialog.winfo_screenheight() // 2) - 125
        dialog.geometry(f"+{x}+{y}")
        
        username_var = tk.StringVar()
        result = [None]
        
        container = tk.Frame(dialog, bg=self.colors['bg_dark'])
        container.pack(fill=tk.BOTH, expand=True, padx=25, pady=25)
        
        # Title
        tk.Label(
            container,
            text="Messenger",
            font=("Segoe UI", 24, "bold"),
            fg=self.colors['text_primary'],
            bg=self.colors['bg_dark']
        ).pack(pady=(10, 5))
        
        tk.Label(
            container,
            text="Enter your username",
            font=("Segoe UI", 10),
            fg=self.colors['text_tertiary'],
            bg=self.colors['bg_dark']
        ).pack(pady=(0, 20))
        
        # Entry
        entry_frame = tk.Frame(container, bg=self.colors['border'])
        entry_frame.pack(fill=tk.X, pady=10)
        
        entry_inner = tk.Frame(entry_frame, bg=self.colors['bg_medium'])
        entry_inner.pack(fill=tk.BOTH, padx=2, pady=2)
        
        username_entry = tk.Entry(
            entry_inner,
            textvariable=username_var,
            font=("Segoe UI", 12),
            bg=self.colors['bg_medium'],
            fg=self.colors['text_primary'],
            insertbackground=self.colors['primary'],
            relief=tk.FLAT,
            bd=0
        )
        username_entry.pack(fill=tk.X, padx=12, pady=10)
        username_entry.focus()
        
        def submit():
            name = username_var.get().strip()
            if name and len(name) >= 2:
                result[0] = name
                dialog.destroy()
            else:
                messagebox.showwarning("Invalid", "Username must be at least 2 characters")
        
        # Button
        tk.Button(
            container,
            text="Continue",
            command=submit,
            font=("Segoe UI", 10, "bold"),
            bg=self.colors['primary'],
            fg='white',
            activebackground=self.colors['primary_light'],
            relief=tk.FLAT,
            cursor='hand2',
            padx=30,
            pady=8
        ).pack(pady=15)
        
        username_entry.bind('<Return>', lambda e: submit())
        
        self.window.wait_window(dialog)
        return result[0]
    
    def connect_to_server(self):
        """Connect to server"""
        try:
            self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.sock.settimeout(10)
            self.sock.connect((SERVER_IP, PORT))
            self.sock.settimeout(None)
            self.sock.send(self.username.encode('utf-8'))
            self.connected = True
            return True
        except:
            messagebox.showerror(
                "Connection Error",
                f"Cannot connect to server at {SERVER_IP}:{PORT}\n\n" +
                "Make sure:\n" +
                "1. Server is running\n" +
                "2. SERVER_IP is correct\n" +
                "3. Firewall allows port 5555"
            )
            return False
    
    def build_ui(self):
        """Build UI"""
        main = tk.Frame(self.window, bg=self.colors['bg_darkest'])
        main.pack(fill=tk.BOTH, expand=True)
        
        # Top bar
        topbar = tk.Frame(main, bg=self.colors['bg_darker'], height=50)
        topbar.pack(fill=tk.X)
        topbar.pack_propagate(False)
        
        tk.Label(
            topbar,
            text=f"Messenger - {self.username}",
            font=("Segoe UI", 11, "bold"),
            fg=self.colors['text_primary'],
            bg=self.colors['bg_darker']
        ).pack(side=tk.LEFT, padx=20, pady=14)
        
        self.status = tk.Label(
            topbar,
            text="● Online",
            font=("Segoe UI", 9),
            fg=self.colors['success'],
            bg=self.colors['bg_darker']
        )
        self.status.pack(side=tk.RIGHT, padx=20, pady=14)
        
        tk.Frame(topbar, bg=self.colors['border'], height=1).pack(side=tk.BOTTOM, fill=tk.X)
        
        # Content
        content = tk.Frame(main, bg=self.colors['bg_darkest'])
        content.pack(fill=tk.BOTH, expand=True)
        
        # Sidebar
        sidebar = tk.Frame(content, bg=self.colors['bg_darker'], width=260)
        sidebar.pack(side=tk.LEFT, fill=tk.Y)
        sidebar.pack_propagate(False)
        
        tk.Label(
            sidebar,
            text="Contacts",
            font=("Segoe UI", 14, "bold"),
            fg=self.colors['text_primary'],
            bg=self.colors['bg_darker'],
            anchor=tk.W
        ).pack(fill=tk.X, pady=15, padx=15)
        
        tk.Frame(sidebar, bg=self.colors['border'], height=1).pack(fill=tk.X, padx=15)
        
        list_frame = tk.Frame(sidebar, bg=self.colors['bg_darker'])
        list_frame.pack(fill=tk.BOTH, expand=True, pady=5)
        
        self.user_canvas = tk.Canvas(
            list_frame,
            bg=self.colors['bg_darker'],
            highlightthickness=0,
            bd=0
        )
        self.user_canvas.pack(fill=tk.BOTH, expand=True, padx=5)
        
        self.user_list_frame = tk.Frame(self.user_canvas, bg=self.colors['bg_darker'])
        self.user_list_frame.bind(
            "<Configure>",
            lambda e: self.user_canvas.configure(scrollregion=self.user_canvas.bbox("all"))
        )
        
        self.user_canvas.create_window((0, 0), window=self.user_list_frame, anchor=tk.NW, tags="frame")
        self.user_canvas.bind('<Configure>', lambda e: self.user_canvas.itemconfig("frame", width=e.width))
        
        self.user_widgets = {}
        
        # Chat
        chat = tk.Frame(content, bg=self.colors['bg_dark'])
        chat.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        
        # Chat header
        header = tk.Frame(chat, bg=self.colors['bg_darker'], height=55)
        header.pack(fill=tk.X)
        header.pack_propagate(False)
        
        header_content = tk.Frame(header, bg=self.colors['bg_darker'])
        header_content.pack(fill=tk.BOTH, padx=18, pady=12)
        
        self.chat_title = tk.Label(
            header_content,
            text="Select a contact",
            font=("Segoe UI", 13, "bold"),
            fg=self.colors['text_tertiary'],
            bg=self.colors['bg_darker'],
            anchor=tk.W
        )
        self.chat_title.pack(side=tk.LEFT, fill=tk.X, expand=True)
        
        self.typing_indicator = tk.Label(
            header_content,
            text="",
            font=("Segoe UI", 9, "italic"),
            fg=self.colors['text_muted'],
            bg=self.colors['bg_darker']
        )
        self.typing_indicator.pack(side=tk.RIGHT)
        
        tk.Frame(header, bg=self.colors['border'], height=1).pack(side=tk.BOTTOM, fill=tk.X)
        
        # Messages
        msg_container = tk.Frame(chat, bg=self.colors['bg_dark'])
        msg_container.pack(fill=tk.BOTH, expand=True)
        
        self.messages_canvas = tk.Canvas(
            msg_container,
            bg=self.colors['bg_dark'],
            highlightthickness=0,
            bd=0
        )
        
        scrollbar = tk.Scrollbar(
            msg_container,
            orient=tk.VERTICAL,
            command=self.messages_canvas.yview
        )
        
        self.messages_frame = tk.Frame(self.messages_canvas, bg=self.colors['bg_dark'])
        self.messages_frame.bind(
            "<Configure>",
            lambda e: self.messages_canvas.configure(scrollregion=self.messages_canvas.bbox("all"))
        )
        
        self.messages_canvas.create_window((0, 0), window=self.messages_frame, anchor=tk.NW, tags="frame")
        self.messages_canvas.configure(yscrollcommand=scrollbar.set)
        self.messages_canvas.bind('<Configure>', lambda e: self.messages_canvas.itemconfig("frame", width=e.width))
        
        self.messages_canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        
        # Input
        input_area = tk.Frame(chat, bg=self.colors['bg_dark'])
        input_area.pack(fill=tk.X, pady=12, padx=15)
        
        # Emoji shortcuts row
        emoji_row = tk.Frame(input_area, bg=self.colors['bg_dark'])
        emoji_row.pack(fill=tk.X, pady=(0, 6))
        
        for emoji in self.emojis[:16]:  # Show first 16
            tk.Button(
                emoji_row,
                text=emoji,
                font=("Segoe UI", 9),
                bg=self.colors['bg_medium'],
                fg=self.colors['text_secondary'],
                activebackground=self.colors['bg_light'],
                relief=tk.FLAT,
                cursor='hand2',
                command=lambda e=emoji: self.insert_emoji(e),
                padx=4,
                pady=2
            ).pack(side=tk.LEFT, padx=2)
        
        # Input box
        input_border = tk.Frame(input_area, bg=self.colors['border'])
        input_border.pack(fill=tk.X)
        
        input_inner = tk.Frame(input_border, bg=self.colors['bg_medium'])
        input_inner.pack(fill=tk.BOTH, padx=2, pady=2)
        
        text_frame = tk.Frame(input_inner, bg=self.colors['bg_medium'])
        text_frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        
        self.message_entry = tk.Text(
            text_frame,
            font=("Segoe UI", 10),
            bg=self.colors['bg_medium'],
            fg=self.colors['text_primary'],
            insertbackground=self.colors['primary'],
            relief=tk.FLAT,
            bd=0,
            height=2,
            wrap=tk.WORD
        )
        self.message_entry.pack(fill=tk.BOTH, expand=True, padx=12, pady=8)
        self.message_entry.bind('<Return>', self.send_message)
        self.message_entry.bind('<KeyRelease>', self.on_typing)
        
        # Send button
        tk.Button(
            input_inner,
            text="Send",
            command=lambda: self.send_message(None),
            font=("Segoe UI", 10, "bold"),
            bg=self.colors['primary'],
            fg='white',
            activebackground=self.colors['primary_light'],
            relief=tk.FLAT,
            cursor='hand2',
            padx=20,
            pady=8
        ).pack(side=tk.RIGHT, padx=6, pady=6)
    
    def insert_emoji(self, emoji):
        """Insert emoji"""
        self.message_entry.insert(tk.INSERT, emoji + " ")
        self.message_entry.focus()
    
    def create_user_widget(self, username):
        """Create user card"""
        container = tk.Frame(self.user_list_frame, bg=self.colors['bg_darker'], cursor='hand2')
        container.pack(fill=tk.X, pady=2, padx=5)
        
        card = tk.Frame(container, bg=self.colors['bg_dark'])
        card.pack(fill=tk.X, ipady=8, ipadx=10)
        
        # Avatar
        color = ['#667eea', '#f093fb', '#4facfe', '#43e97b', '#fa709a'][hash(username) % 5]
        tk.Label(
            card,
            text=username[0].upper(),
            font=("Segoe UI", 12, "bold"),
            fg='white',
            bg=color,
            width=3
        ).pack(side=tk.LEFT, padx=(0, 8))
        
        # Info
        info = tk.Frame(card, bg=self.colors['bg_dark'])
        info.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        
        name = tk.Label(
            info,
            text=username,
            font=("Segoe UI", 11, "bold"),
            fg=self.colors['text_primary'],
            bg=self.colors['bg_dark'],
            anchor=tk.W
        )
        name.pack(fill=tk.X)
        
        # Unread
        unread = tk.Label(
            card,
            text="",
            font=("Segoe UI", 8, "bold"),
            fg='white',
            bg=self.colors['primary'],
            width=0
        )
        unread.pack(side=tk.RIGHT)
        
        def select(e):
            self.select_user(username)
        
        def hover_in(e):
            card.configure(bg=self.colors['bg_medium'])
            info.configure(bg=self.colors['bg_medium'])
        
        def hover_out(e):
            if self.current_chat != username:
                card.configure(bg=self.colors['bg_dark'])
                info.configure(bg=self.colors['bg_dark'])
        
        for w in [container, card, info, name]:
            w.bind('<Button-1>', select)
            w.bind('<Enter>', hover_in)
            w.bind('<Leave>', hover_out)
        
        self.user_widgets[username] = {
            'container': container,
            'card': card,
            'info': info,
            'name': name,
            'unread': unread
        }
    
    def select_user(self, username):
        """Select user"""
        if self.current_chat and self.current_chat in self.user_widgets:
            w = self.user_widgets[self.current_chat]
            w['card'].configure(bg=self.colors['bg_dark'])
            w['info'].configure(bg=self.colors['bg_dark'])
        
        self.current_chat = username
        w = self.user_widgets[username]
        w['card'].configure(bg=self.colors['bg_medium'])
        w['info'].configure(bg=self.colors['bg_medium'])
        
        if username in self.unread_counts:
            self.unread_counts[username] = 0
            w['unread'].configure(text="", width=0)
        
        self.chat_title.config(text=username, fg=self.colors['text_primary'])
        self.load_history(username)
        self.message_entry.focus()
    
    def load_history(self, username):
        """Load chat history"""
        for w in self.messages_frame.winfo_children():
            w.destroy()
        
        if username in self.message_history:
            for msg in self.message_history[username]:
                self.display_message(msg['text'], msg['time'], msg['is_sent'])
        
        self.scroll_down()
    
    def display_message(self, text, time, is_sent=False):
        """Display message"""
        container = tk.Frame(self.messages_frame, bg=self.colors['bg_dark'])
        container.pack(fill=tk.X, pady=4, padx=15)
        
        if is_sent:
            frame = tk.Frame(container, bg=self.colors['bg_dark'])
            frame.pack(side=tk.RIGHT, padx=(80, 0))
            bubble = tk.Frame(frame, bg=self.colors['message_sent'])
            text_color = 'white'
        else:
            frame = tk.Frame(container, bg=self.colors['bg_dark'])
            frame.pack(side=tk.LEFT, padx=(0, 80))
            bubble = tk.Frame(frame, bg=self.colors['message_received'])
            text_color = self.colors['text_primary']
        
        bubble.pack()
        
        tk.Label(
            bubble,
            text=text,
            font=("Segoe UI", 10),
            fg=text_color,
            bg=bubble['bg'],
            wraplength=400,
            justify=tk.LEFT,
            anchor=tk.W
        ).pack(padx=12, pady=(8, 2), anchor=tk.W)
        
        tk.Label(
            bubble,
            text=time,
            font=("Segoe UI", 7),
            fg=text_color,
            bg=bubble['bg']
        ).pack(padx=12, pady=(0, 6), anchor=tk.E if is_sent else tk.W)
        
        self.scroll_down()
    
    def send_message(self, event):
        """Send message"""
        if event and event.state & 0x1:
            return
        
        if not self.current_chat:
            messagebox.showwarning("No Contact", "Select a contact")
            return
        
        text = self.message_entry.get("1.0", tk.END).strip()
        if not text:
            return
        
        time = datetime.now().strftime("%H:%M")
        
        packet = {
            "type": "chat",
            "from": self.username,
            "to": self.current_chat,
            "message": text,
            "time": time
        }
        
        try:
            self.sock.send((json.dumps(packet) + "\n").encode('utf-8'))
            
            if self.current_chat not in self.message_history:
                self.message_history[self.current_chat] = []
            
            self.message_history[self.current_chat].append({
                'text': text,
                'time': time,
                'is_sent': True
            })
            
            self.display_message(text, time, True)
            self.message_entry.delete("1.0", tk.END)
            
        except:
            messagebox.showerror("Error", "Failed to send")
        
        return 'break'
    
    def on_typing(self, event):
        """Typing indicator"""
        if self.current_chat:
            try:
                self.sock.send((json.dumps({"type": "typing", "from": self.username, "to": self.current_chat}) + "\n").encode('utf-8'))
            except:
                pass
    
    def show_typing(self, username):
        """Show typing"""
        if username == self.current_chat:
            self.typing_indicator.config(text="typing...")
            if username in self.typing_timers:
                self.window.after_cancel(self.typing_timers[username])
            self.typing_timers[username] = self.window.after(3000, lambda: self.typing_indicator.config(text=""))
    
    def update_users(self, users):
        """Update user list"""
        for u in list(self.user_widgets.keys()):
            if u not in users:
                self.user_widgets[u]['container'].destroy()
                del self.user_widgets[u]
        
        for u in users:
            if u not in self.user_widgets:
                self.create_user_widget(u)
                self.unread_counts[u] = 0
    
    def scroll_down(self):
        """Scroll down"""
        self.messages_canvas.update_idletasks()
        self.messages_canvas.yview_moveto(1.0)
    
    def listen(self):
        """Listen"""
        buffer = ""
        while self.connected:
            try:
                data = self.sock.recv(8192).decode('utf-8')
                if not data:
                    break
                buffer += data
                while "\n" in buffer:
                    line, buffer = buffer.split("\n", 1)
                    if line.strip():
                        try:
                            msg = json.loads(line)
                            self.handle_msg(msg)
                        except:
                            pass
            except:
                if self.connected:
                    self.connected = False
                    self.window.after(0, self.disconnect)
                break
    
    def handle_msg(self, msg):
        """Handle message"""
        t = msg.get("type")
        
        if t == "chat":
            sender = msg["from"]
            text = msg["message"]
            time = msg["time"]
            
            if sender not in self.message_history:
                self.message_history[sender] = []
            
            self.message_history[sender].append({'text': text, 'time': time, 'is_sent': False})
            
            if sender == self.current_chat:
                self.window.after(0, lambda: self.display_message(text, time, False))
            else:
                if sender not in self.unread_counts:
                    self.unread_counts[sender] = 0
                self.unread_counts[sender] += 1
                if sender in self.user_widgets:
                    self.window.after(0, lambda: self.user_widgets[sender]['unread'].configure(
                        text=str(self.unread_counts[sender]), width=2, padx=4, pady=2))
        
        elif t == "user_list":
            self.window.after(0, lambda: self.update_users(msg["users"]))
        
        elif t == "typing":
            self.window.after(0, lambda: self.show_typing(msg["from"]))
        
        elif t == "error":
            self.window.after(0, lambda: messagebox.showwarning("Server", msg["message"]))
    
    def disconnect(self):
        """Disconnect"""
        self.status.configure(text="● Offline", fg=self.colors['error'])
        messagebox.showerror("Disconnected", "Lost connection")
        self.close_app()
    
    def keepalive(self):
        """Keepalive"""
        while self.connected:
            try:
                time.sleep(30)
                if self.connected:
                    self.sock.send((json.dumps({"type": "ping"}) + "\n").encode('utf-8'))
            except:
                break
    
    def close_app(self):
        """Close"""
        self.connected = False
        try:
            self.sock.close()
        except:
            pass
        self.window.destroy()

if __name__ == "__main__":
    Messenger()
