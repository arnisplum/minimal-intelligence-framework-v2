"""Tkinter chat GUI for the AP backend."""

import threading
import tkinter as tk
from datetime import datetime, timezone
from tkinter import scrolledtext, simpledialog

import httpx

API_BASE = "http://127.0.0.1:8000"
API_PROCESS = f"{API_BASE}/process"
API_PROJECTS = f"{API_BASE}/projects"


def _new_session_id() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")


class ChatApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        root.title("AP Personal AI")
        root.configure(bg="#1e1e2e")
        root.minsize(700, 550)

        root.grid_rowconfigure(1, weight=1)
        root.grid_columnconfigure(0, weight=1)

        self.project = "default"
        self.session_id = _new_session_id()
        self._sessions: list[str] = []
        self.agent_mode = False

        self._build_toolbar()
        self._build_chat_area()
        self._build_input_bar()

        self._refresh_projects_then_sessions()

    # ----- toolbar (row 0) ------------------------------------------------

    def _build_toolbar(self) -> None:
        bar = tk.Frame(self.root, bg="#181825")
        bar.grid(row=0, column=0, sticky="ew", padx=0, pady=0)

        tk.Label(
            bar, text="Project:", font=("Consolas", 10),
            bg="#181825", fg="#6c7086",
        ).pack(side=tk.LEFT, padx=(10, 2), pady=6)

        self._project_var = tk.StringVar(value=self.project)
        self._project_menu = tk.OptionMenu(
            bar, self._project_var, self.project, command=self._on_project_change,
        )
        self._project_menu.configure(
            font=("Consolas", 10), bg="#313244", fg="#cdd6f4",
            activebackground="#45475a", activeforeground="#cdd6f4",
            highlightthickness=0, borderwidth=0,
        )
        self._project_menu.pack(side=tk.LEFT, padx=2, pady=6)

        add_proj_btn = tk.Button(
            bar, text="+ Project", command=self._on_add_project,
            font=("Consolas", 9, "bold"),
            bg="#45475a", fg="#cdd6f4",
            activebackground="#585b70", activeforeground="#cdd6f4",
            borderwidth=0, padx=8, pady=2, cursor="hand2",
        )
        add_proj_btn.pack(side=tk.LEFT, padx=4, pady=6)

        sep = tk.Frame(bar, width=1, bg="#45475a")
        sep.pack(side=tk.LEFT, fill=tk.Y, padx=6, pady=4)

        tk.Label(
            bar, text="Chat:", font=("Consolas", 10),
            bg="#181825", fg="#6c7086",
        ).pack(side=tk.LEFT, padx=(4, 2), pady=6)

        self._session_var = tk.StringVar(value=self.session_id)
        self._session_menu = tk.OptionMenu(
            bar, self._session_var, self.session_id, command=self._on_session_change,
        )
        self._session_menu.configure(
            font=("Consolas", 9), bg="#313244", fg="#cdd6f4",
            activebackground="#45475a", activeforeground="#cdd6f4",
            highlightthickness=0, borderwidth=0, width=16,
        )
        self._session_menu.pack(side=tk.LEFT, padx=2, pady=6)

        new_chat_btn = tk.Button(
            bar, text="New Chat", command=self._on_new_chat,
            font=("Consolas", 9, "bold"),
            bg="#89b4fa", fg="#1e1e2e",
            activebackground="#74c7ec", activeforeground="#1e1e2e",
            borderwidth=0, padx=8, pady=2, cursor="hand2",
        )
        new_chat_btn.pack(side=tk.RIGHT, padx=(4, 10), pady=6)

        self._agent_btn = tk.Button(
            bar, text="Ask", command=self._toggle_agent_mode,
            font=("Consolas", 9, "bold"),
            bg="#585b70", fg="#bac2de",
            activebackground="#6c7086", activeforeground="#cdd6f4",
            borderwidth=0, padx=10, pady=2, cursor="hand2",
        )
        self._agent_btn.pack(side=tk.RIGHT, padx=4, pady=6)

    # ----- chat area (row 1) ----------------------------------------------

    def _build_chat_area(self) -> None:
        self.chat = scrolledtext.ScrolledText(
            self.root,
            wrap=tk.WORD,
            state=tk.DISABLED,
            font=("Consolas", 11),
            bg="#1e1e2e",
            fg="#cdd6f4",
            insertbackground="#cdd6f4",
            selectbackground="#45475a",
            borderwidth=0,
            padx=12,
            pady=12,
        )
        self.chat.grid(row=1, column=0, sticky="nsew")

        self.chat.tag_configure("user", foreground="#89b4fa", font=("Consolas", 11, "bold"))
        self.chat.tag_configure("ai", foreground="#a6e3a1")
        self.chat.tag_configure("meta", foreground="#6c7086", font=("Consolas", 9))
        self.chat.tag_configure("error", foreground="#f38ba8")
        self.chat.tag_configure("system", foreground="#585b70", font=("Consolas", 9, "italic"))

    # ----- input bar (row 2) ----------------------------------------------

    def _build_input_bar(self) -> None:
        input_frame = tk.Frame(self.root, bg="#313244")
        input_frame.grid(row=2, column=0, sticky="ew", padx=8, pady=(4, 8))
        input_frame.grid_columnconfigure(0, weight=1)

        self.entry = tk.Entry(
            input_frame,
            font=("Consolas", 12),
            bg="#313244",
            fg="#cdd6f4",
            insertbackground="#cdd6f4",
            borderwidth=0,
            relief=tk.FLAT,
        )
        self.entry.grid(row=0, column=0, sticky="ew", padx=(8, 4), pady=6)
        self.entry.bind("<Return>", self._on_enter)
        self.entry.focus_set()

        self.send_btn = tk.Button(
            input_frame,
            text="Send",
            command=self._on_enter,
            font=("Consolas", 10, "bold"),
            bg="#89b4fa",
            fg="#1e1e2e",
            activebackground="#74c7ec",
            activeforeground="#1e1e2e",
            borderwidth=0,
            padx=14,
            pady=4,
            cursor="hand2",
        )
        self.send_btn.grid(row=0, column=1, padx=(4, 8), pady=4)

    # ----- helpers --------------------------------------------------------

    def _append(self, text: str, tag: str = "") -> None:
        self.chat.configure(state=tk.NORMAL)
        self.chat.insert(tk.END, text, tag)
        self.chat.configure(state=tk.DISABLED)
        self.chat.see(tk.END)

    def _clear_chat(self) -> None:
        self.chat.configure(state=tk.NORMAL)
        self.chat.delete("1.0", tk.END)
        self.chat.configure(state=tk.DISABLED)

    def _set_busy(self, busy: bool) -> None:
        state = tk.DISABLED if busy else tk.NORMAL
        self.entry.configure(state=state)
        self.send_btn.configure(state=state)
        if not busy:
            self.entry.focus_set()

    # ----- agent mode -----------------------------------------------------

    def _toggle_agent_mode(self) -> None:
        self.agent_mode = not self.agent_mode
        self._update_agent_btn()
        label = "Agent Mode ON" if self.agent_mode else "Agent Mode OFF"
        self._append(f"  [{label}]\n\n", "system")

    def _update_agent_btn(self) -> None:
        if self.agent_mode:
            self._agent_btn.configure(
                text="Agent", bg="#fab387", fg="#1e1e2e",
                activebackground="#f9e2af", activeforeground="#1e1e2e",
            )
        else:
            self._agent_btn.configure(
                text="Ask", bg="#585b70", fg="#bac2de",
                activebackground="#6c7086", activeforeground="#cdd6f4",
            )

    # ----- project management ---------------------------------------------

    def _refresh_projects_then_sessions(self) -> None:
        threading.Thread(target=self._fetch_projects_then_sessions, daemon=True).start()

    def _fetch_projects_then_sessions(self) -> None:
        try:
            resp = httpx.get(API_PROJECTS, timeout=5)
            resp.raise_for_status()
            projects = resp.json().get("projects", [])
        except Exception:
            projects = []

        if not projects:
            projects = ["general"]
        if self.project not in projects:
            projects.append(self.project)
        projects.sort()

        self.root.after(0, self._rebuild_project_menu, projects)
        self._fetch_sessions_and_resume()

    def _rebuild_project_menu(self, projects: list[str]) -> None:
        menu = self._project_menu["menu"]
        menu.delete(0, "end")
        for name in projects:
            menu.add_command(
                label=name,
                command=lambda n=name: (self._project_var.set(n), self._on_project_change(n)),
            )

    def _on_project_change(self, name: str) -> None:
        if name == self.project:
            return
        self.project = name
        self._clear_chat()
        self._append(f"Switched to project: {self.project}\n\n", "system")
        threading.Thread(target=self._fetch_sessions_and_resume, daemon=True).start()

    def _on_add_project(self) -> None:
        name = simpledialog.askstring(
            "New Project", "Project name:",
            parent=self.root,
        )
        if not name or not name.strip():
            return
        name = name.strip().lower().replace(" ", "-")
        self.project = name
        self._project_var.set(name)
        self.session_id = _new_session_id()
        self._session_var.set(self.session_id)
        self._sessions = [self.session_id]
        self.root.after(0, self._rebuild_session_menu)
        self._clear_chat()
        self._append(f"Created project: {self.project}\n\n", "system")
        self._refresh_projects_then_sessions()

    # ----- session management ---------------------------------------------

    def _fetch_sessions_and_resume(self) -> None:
        """Fetch sessions for current project. Resume most recent or start new."""
        try:
            url = f"{API_PROJECTS}/{self.project}/sessions"
            resp = httpx.get(url, timeout=5)
            resp.raise_for_status()
            sessions = resp.json().get("sessions", [])
        except Exception:
            sessions = []

        if sessions:
            self._sessions = sessions
            self.session_id = sessions[0]
            self._session_var.set(self.session_id)
            self.root.after(0, self._rebuild_session_menu)
            self._load_history(self.session_id)
        else:
            self.session_id = _new_session_id()
            self._sessions = [self.session_id]
            self._session_var.set(self.session_id)
            self.root.after(0, self._rebuild_session_menu)

    def _rebuild_session_menu(self) -> None:
        menu = self._session_menu["menu"]
        menu.delete(0, "end")
        for sid in self._sessions:
            menu.add_command(
                label=sid,
                command=lambda s=sid: (self._session_var.set(s), self._on_session_change(s)),
            )

    def _on_session_change(self, session_id: str) -> None:
        if session_id == self.session_id:
            return
        self.session_id = session_id
        self._clear_chat()
        threading.Thread(
            target=self._load_history, args=(session_id,), daemon=True,
        ).start()

    def _on_new_chat(self) -> None:
        self.session_id = _new_session_id()
        self._session_var.set(self.session_id)
        if self.session_id not in self._sessions:
            self._sessions.insert(0, self.session_id)
        self.root.after(0, self._rebuild_session_menu)
        self._clear_chat()
        self._append(f"New chat in project: {self.project}\n\n", "system")

    def _load_history(self, session_id: str) -> None:
        """Fetch and render chat history for a session."""
        try:
            url = f"{API_PROJECTS}/{self.project}/sessions/{session_id}/history"
            resp = httpx.get(url, timeout=10)
            resp.raise_for_status()
            data = resp.json()
            entries = data.get("entries", [])
        except Exception:
            self.root.after(
                0, self._append, f"Could not load history for {session_id}\n\n", "error",
            )
            return

        def render() -> None:
            self._clear_chat()
            if not entries:
                self._append(f"Empty session: {session_id}\n\n", "system")
                return

            total = data.get("total", len(entries))
            shown = len(entries)
            if shown < total:
                self._append(
                    f"Showing last {shown} of {total} messages\n\n", "system",
                )

            for e in entries:
                user = e.get("user_input", "")
                ai = e.get("ai_output", "")
                mode = e.get("mode", "?")
                cap = e.get("capability")
                conf = e.get("confidence", 0)

                self._append(f"You: {user}\n", "user")
                self._append(f"AP: {ai}\n", "ai")
                meta = f"  [{mode}{' → ' + cap if cap else ''} | {conf:.0%}]"
                self._append(f"{meta}\n\n", "meta")

        self.root.after(0, render)

    # ----- sending messages -----------------------------------------------

    def _on_enter(self, _event=None) -> None:
        text = self.entry.get().strip()
        if not text:
            return
        self.entry.delete(0, tk.END)

        self._append(f"You: {text}\n", "user")
        self._set_busy(True)

        threading.Thread(target=self._call_backend, args=(text,), daemon=True).start()

    def _call_backend(self, text: str) -> None:
        try:
            resp = httpx.post(
                API_PROCESS,
                json={
                    "user_input": text,
                    "session_id": self.session_id,
                    "project": self.project,
                    "agent_mode": self.agent_mode,
                    "metadata": {},
                },
                timeout=180,
            )
            resp.raise_for_status()
            data = resp.json()

            exe = data["execution"]
            dec = data["decision"]

            output = exe.get("output", "")
            mode = exe.get("mode_used", "?")
            cap = exe.get("capability_used")
            conf = dec.get("confidence", 0)

            meta = f"  [{mode}{' → ' + cap if cap else ''} | {conf:.0%}]"

            self.root.after(0, self._append, f"AP: {output}\n", "ai")
            self.root.after(0, self._append, f"{meta}\n\n", "meta")

        except httpx.ConnectError:
            self.root.after(
                0, self._append,
                f"[error] Backend not reachable at {API_PROCESS}\n\n", "error",
            )
        except Exception as exc:
            self.root.after(0, self._append, f"[error] {exc}\n\n", "error")
        finally:
            self.root.after(0, self._set_busy, False)


def main() -> None:
    root = tk.Tk()
    ChatApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
