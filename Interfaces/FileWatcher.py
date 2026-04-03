import os
import time
import subprocess
from watchdog.events import FileSystemEventHandler
from watchdog.observers import Observer

class FileChangeHandler(FileSystemEventHandler):
    def __init__(self, watches, min_pause_time=10):
        self.watches = watches
        self.min_pause_time = min_pause_time

        self.watched_files = set()
        for k in watches:
            if isinstance(k, (tuple, list)):
                self.watched_files.update(map(os.path.abspath, k))
            else:
                self.watched_files.add(os.path.abspath(k))

        self.last_modified_times = {f: self.safe_get_mtime(f) for f in self.watched_files}
        self.last_trigger_times = {script: 0 for script in watches.values()}
        self.executed_scripts = {script: False for script in watches.values()}
        self.group_modification_state = {script: set() for script in watches.values()}

    def safe_get_mtime(self, file_path):
        try:
            return os.path.getmtime(file_path)
        except FileNotFoundError:
            return 0

    def on_any_event(self, event):
        if event.event_type not in ("modified", "created", "moved"):
            return

        event_path = os.path.abspath(event.src_path)
        if event_path not in self.watched_files:
            return

        now = time.time()

        for file_group, script_path in self.watches.items():
            files = file_group if isinstance(file_group, (tuple, list)) else [file_group]
            files = [os.path.abspath(f) for f in files]

            if event_path not in files:
                continue

            self.group_modification_state[script_path].add(event_path)
            self.last_modified_times[event_path] = self.safe_get_mtime(event_path)

            if all(f in self.group_modification_state[script_path] for f in files):
                if now - self.last_trigger_times[script_path] >= self.min_pause_time:
                    self.last_trigger_times[script_path] = now
                    self.group_modification_state[script_path].clear()

                    file_list = ", ".join([os.path.basename(f) for f in files])
                    print(f"\033[1m\033[94m [Group Triggered] \033[0m All files touched: [{file_list}]. Running: '{script_path}'")

                    try:
                        subprocess.run(["python", script_path], check=True)
                        self.executed_scripts[script_path] = True
                    except subprocess.CalledProcessError as e:
                        print(f"❌ Failed to run {script_path}: {e}")

class FileWatcher:
    
    def __init__(self, watches: dict, min_pause_time: int = 10):
        """
        Sets up monitoring for multiple files or file groups and dispatches triggers.
        :param watches: Dictionary mapping file paths (or tuples of file paths) to script paths.
        :param min_pause_time: Minimum time (in seconds) between script triggers.
        """
        self.watches = watches
        self.min_pause_time = min_pause_time
        self.observer = Observer()

    def start(self):
        event_handler = FileChangeHandler(self.watches, self.min_pause_time)
        watched_dirs = set()

        all_files = set()
        for key in self.watches:
            if isinstance(key, (tuple, list)):
                all_files.update(key)
            else:
                all_files.add(key)

        for file_path in all_files:
            dir_path = os.path.dirname(file_path)
            if dir_path not in watched_dirs:
                self.observer.schedule(event_handler, path=dir_path, recursive=False)
                watched_dirs.add(dir_path)

            print(f"\033[1m\033[94m [Watching Changes]\033[0m for file '{os.path.basename(file_path)}' (in directory '{dir_path}')")

        self.observer.start()
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            self.observer.stop()
        self.observer.join()
