import os
import shutil
from pathlib import Path
from itertools import islice
import json
import re
import math
import inspect
import sys
import time
import threading
import platform
from contextlib import contextmanager
from datetime import datetime
from functools import wraps

from playwright.sync_api import sync_playwright

# =============================================================================
# Main Color constants for logging
RED = "\033[91m"
GREEN = "\033[92m"
BLUE = "\033[94m"
RESET = "\033[0m"
ORANGE = "\033[33m"

# Additional Color constants.
GREY = "\033[90m"
YELLOW = "\033[93m"
PURPLE = "\033[95m"
MAGENTA = "\033[35m"
CYAN = "\033[96m"

# =============================================================================
# Timing utilities
# =============================================================================

def format_duration(seconds):
    """
    Format duration in seconds to human-readable string.
    """
    if seconds < 60:
        return f"{seconds:.2f}s"
    elif seconds < 3600:
        minutes = int(seconds // 60)
        remaining_seconds = seconds % 60
        return f"{minutes}m {remaining_seconds:.1f}s"
    else:
        hours = int(seconds // 3600)
        minutes = int((seconds % 3600) // 60)
        remaining_seconds = seconds % 60
        return f"{hours}h {minutes}m {remaining_seconds:.1f}s"

@contextmanager
def time_task(task_name, verbose=True):
    """
    Context manager for timing task execution.
    
    Args:
        task_name: Name of the task being timed
        verbose: Whether to print timing information
    
    Usage:
        with time_task("Data Processing"):
            # your code here
    """
    start_time = time.time()
    if verbose:
        print(f"{CYAN}[TIMING] Starting: {task_name}{RESET}")
    
    try:
        yield
    finally:
        end_time = time.time()
        duration = end_time - start_time
        if verbose:
            print(f"{GREEN}[TIMING] Completed: {task_name} - Duration: {format_duration(duration)}{RESET}")

def time_function(task_name=None, verbose=True):
    """
    Decorator for timing function execution.
    
    Args:
        task_name: Custom name for the task (defaults to function name)
        verbose: Whether to print timing information
    
    Usage:
        @time_function("Custom Task Name")
        def my_function():
            # your code here
    """
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            name = task_name or func.__name__
            start_time = time.time()
            if verbose:
                print(f"{CYAN}[TIMING] Starting: {name}{RESET}")
            
            try:
                result = func(*args, **kwargs)
                return result
            finally:
                end_time = time.time()
                duration = end_time - start_time
                if verbose:
                    print(f"{GREEN}[TIMING] Completed: {name} - Duration: {format_duration(duration)}{RESET}")
        return wrapper
    return decorator

class TaskTimer:
    """
    Class for tracking multiple tasks and their timing.
    Useful for getting a summary of all task timings.
    """
    
    def __init__(self):
        self.tasks = {}
        self.current_task = None
        self.start_time = None
    
    def start_task(self, task_name):
        """Start timing a task."""
        if self.current_task:
            self.end_task()
        
        self.current_task = task_name
        self.start_time = time.time()
        print(f"{CYAN}[TIMER] Starting: {task_name}{RESET}")
    
    def end_task(self):
        """End timing the current task."""
        if self.current_task and self.start_time:
            duration = time.time() - self.start_time
            self.tasks[self.current_task] = duration
            print(f"{GREEN}[TIMER] Completed: {self.current_task} - Duration: {format_duration(duration)}{RESET}")
            self.current_task = None
            self.start_time = None
    
    def get_summary(self):
        """Get a summary of all timed tasks."""
        if not self.tasks:
            return "No tasks timed yet."
        
        total_time = sum(self.tasks.values())
        summary = f"\n{YELLOW}=== TIMING SUMMARY ==={RESET}\n"
        
        for task, duration in self.tasks.items():
            percentage = (duration / total_time) * 100 if total_time > 0 else 0
            summary += f"{task}: {format_duration(duration)} ({percentage:.1f}%)\n"
        
        summary += f"{YELLOW}Total Time: {format_duration(total_time)}{RESET}\n"
        return summary
    
    def print_summary(self):
        """Print the timing summary."""
        print(self.get_summary())

# Global timer instance for easy access
global_timer = TaskTimer()

def print_step():
    """
    Print a step in blue with caller's file name.
    """
    frame = inspect.currentframe().f_back
    filename = os.path.basename(frame.f_code.co_filename)
    
    separator = "=" * 80
    print("{0}{1}{2}".format(BLUE, separator, RESET))
    print("{0}-- STEP in {1}{2}".format(BLUE, filename, RESET))
    print("{0}{1}{2}".format(BLUE, separator, RESET))

def print_success():
    """
    Print a success/ending message in green with caller's file name.
    """

    frame = inspect.currentframe().f_back
    filename = os.path.basename(frame.f_code.co_filename)

    separator = "=" * 80
    print("{0}{1}{2}".format(BLUE, separator, RESET))
    print("{0}[SUCCESS] in {1}{2}".format(GREEN, filename, RESET))

def print_warning():
    """
    Print a warning in red with caller's file name.
    """

    frame = inspect.currentframe().f_back
    filename = os.path.basename(frame.f_code.co_filename)
    print("{0}[WARNING] in {1}{2}".format(RED, filename, RESET))

# =============================================================================
# llm model selection or reset.
def set_openai_model(model_name: str | None = None, env_file: str = ".env"):
    """
    If `model_name` is given, replace or add the OPENAI_MODEL line in the .env file.
    If no model_name is passed, do nothing.
    """
    if not model_name:
        print("[INFO] No model name provided — leaving .env unchanged.")
        return

    env_path = Path(get_project_root()) / env_file

    if env_path.exists():
        text = env_path.read_text()
        
        # Replace any existing OPENAI_MODEL line (with or without quotes)
        new_text, n = re.subn(
            r'^OPENAI_MODEL\s*=.*$',
            f'OPENAI_MODEL="{model_name}"',
            text,
            flags=re.MULTILINE,
        )
        if n == 0:  # no line was replaced → append instead
            new_text = text.rstrip("\n") + f'\nOPENAI_MODEL="{model_name}"\n'
        
    else:
        raise FileNotFoundError(f".env file not found at expected location: {env_path}")

    env_path.write_text(new_text)

    # Confirm the final llm model.
    for line in env_path.read_text().splitlines():
        if line.strip().startswith("OPENAI_MODEL="):
            print("LLM model setting: {0}{1}{2}".format(RED, line, RESET))
            return

# =============================================================================
# Utility functions for the operation organization.
def value_to_list(value):
    """
    Return [] for None; ensure a list for scalars; pass through lists/tuples.
    """
    if value is None:
        return []
    return value if isinstance(value, (list, tuple)) else [value]

def parse_operation_type(op_type):
    if not op_type:
        return None, None
    parts = [str(op_type).strip() for op_type in str(op_type).split(",")]
    return (parts[0] if len(parts) > 0 else None,
            parts[1] if len(parts) > 1 else None)

def priority_value(op_item, default_value=10**9):
    """
    Extract integer priority or return a large default to sort last.
    """
    p = (op_item or {}).get("priority")
    return p if isinstance(p, int) else default_value

# =============================================================================
# safe conversion to float
def str_to_float(v):
    try:
        x = float(v)
        return x if math.isfinite(x) else None
    except Exception:
        return None

# =============================================================================
# wall space location calcuation.
def angle_space_to_wall_projection(space_location, w_location, clamp_to_segment=True, eps=1e-9):
    """
    Angle in [0, 360) of the directed vector from the space point S
    to the orthogonal projection of S onto the wall line/segment AB (ignore Z).

    Args:
        space_location: [xs, ys, zs]
        w_location: [x1, y1, z1, x2, y2, z2]
        clamp_to_segment: True → clamp projection to segment AB; False → infinite line
        eps: tolerance for degeneracy / zero-length checks

    Returns:
        angle_deg in [0, 360). Returns float('nan') if wall is degenerate
        or S projects exactly onto itself (zero-length direction).
    """
    xs, ys = float(space_location[0]), float(space_location[1])
    x1, y1, x2, y2 = map(float, (w_location[0], w_location[1], w_location[3], w_location[4]))

    ux, uy = (x2 - x1), (y2 - y1)               # AB
    denom = ux*ux + uy*uy
    if denom < eps:                              # degenerate wall
        return float('nan')

    # projection parameter t of S on AB: A + t*(B-A)
    t = ((xs - x1)*ux + (ys - y1)*uy) / denom
    if clamp_to_segment:
        t = 0.0 if t < 0.0 else (1.0 if t > 1.0 else t)

    px, py = x1 + t*ux, y1 + t*uy               # projected point P
    vx, vy = (px - xs), (py - ys)               # S->P
    if abs(vx) < eps and abs(vy) < eps:         # no direction
        return float('nan')

    angle = math.degrees(math.atan2(vy, vx))    # [-180, 180]
    return round((angle + 360.0) % 360.0, 2)             # [0, 360)

def closest_value(seq, target, tie_break='lower'):
    """
    Return the original element in seq whose numeric value is closest to target.
    Elements that cannot be parsed to a finite float are ignored.

    tie_break:
      - 'lower': if equidistant, pick the smaller numeric value
      - 'upper': if equidistant, pick the larger numeric value
    """
    if not seq:
        raise ValueError("seq is empty")
    if tie_break not in ('lower', 'upper'):
        raise ValueError("tie_break must be 'lower' or 'upper'")

    t = str_to_float(target)
    if t is None:
        raise ValueError("target is not number-like")

    # Build (numeric_value, original_value) candidates, skipping non-numeric
    candidates = []
    for v in seq:
        fv = str_to_float(v)
        if fv is not None:
            candidates.append((fv, v))

    if not candidates:
        raise ValueError("no numeric-like items in seq")

    key = (lambda item: (abs(item[0] - t), item[0])) if tie_break == 'lower' \
          else (lambda item: (abs(item[0] - t), -item[0]))

    return min(candidates, key=key)[1]
    
# ============================================================================
# key function for finding the project root and script directory
def get_project_root(project_name='CCDesignSupport'):
    """
    Returns the absolute path to the project root (CCDesignSupport),
    regardless of where this module is called from.
    Walks up the directory tree until it finds 'CCDesignSupport'.
    """
    current = os.path.abspath(os.path.dirname(__file__))
    while True:
        if os.path.basename(current) == project_name:
            return current
        parent = os.path.dirname(current)
        if parent == current:
            raise RuntimeError(f"Could not find project root {project_name} in directory tree.")
        current = parent

def get_script_directory():
    """
    Returns the directory where the script is located.
    """
    return os.path.dirname(os.path.abspath(__file__))

def copy_file(source_path, target_path, label="File"):
    """
    Generic file copy function with existence check and folder creation.
    """
    if not os.path.isfile(source_path):
        raise FileNotFoundError(f"{label} not found at: {source_path}")
    
    os.makedirs(os.path.dirname(target_path), exist_ok=True)
    shutil.copy2(source_path, target_path)
    
def get_ifc_files(models_dir, target_filenames=None):
    """
    Get all IFC files from the specified models directory.
    """
    
    if target_filenames is None or target_filenames == []:
        return []
    
    models_dir = os.path.abspath(models_dir)

    ifc_files = sorted([
        f for f in os.listdir(models_dir)
        if f.lower().endswith('.ifc') and os.path.isfile(os.path.join(models_dir, f))
    ])

    if target_filenames:
        ifc_files = [f for f in ifc_files if Path(f).stem in target_filenames]

    return ifc_files

def get_operations_count_keys(operations_file):
    """Get the number of operations from the specified operations JSON file."""
    operations_file = os.path.abspath(operations_file)
    
    try:
        with open(operations_file, 'r', encoding='utf-8') as f:
            operations_data = json.load(f)
        
        # Count the number of available operations
        num_operations = len(operations_data)
        uids_models = list(operations_data.keys())
        print("{}[Authoring]{} Found {} operations {} in {}".format(BLUE, RED, num_operations, RESET, operations_file))
        return num_operations, uids_models
        
    except (FileNotFoundError, json.JSONDecodeError) as e:
        print("{}Error:{} Failed to read operations file: {}".format(RED, RESET, e))
        return 1, [] # Fallback to default value

# =============================================================================
# function for printing directory tree
# adapted from the source: https://stackoverflow.com/questions/9727673/list-directory-tree-structure-in-python
def tree(dir_path: Path, level: int=-1, limit_to_directories: bool=True,
         length_limit: int=1000):
    """
    Given a directory Path object, print a visual tree structure while skipping .git and temp* folders.
    """
    
    space = '    '
    branch = '│   '
    tee = '├── '
    last = '└── '

    dir_path = Path(dir_path)  # Accept string coercible to Path
    files = 0
    directories = 0
    
    def should_skip(path: Path): # Skip .git and temp* folders, with possibility to add more.
        return path.name == ".git" or path.name.startswith("temp")
    
    def inner(dir_path: Path, prefix: str='', level=-1):
        nonlocal files, directories
        if not level:
            return  # Stop iterating when level reaches 0
        
        if limit_to_directories:
            contents = [d for d in dir_path.iterdir() if d.is_dir() and not should_skip(d)] # subject to change
        else:
            contents = [d for d in dir_path.iterdir() if not should_skip(d)] # subject to change
        
        pointers = [tee] * (len(contents) - 1) + [last]  # Adjust visual pointers
        for pointer, path in zip(pointers, contents):
            if path.is_dir():
                yield prefix + pointer + path.name
                directories += 1
                extension = branch if pointer == tee else space
                yield from inner(path, prefix=prefix+extension, level=level-1)
            elif not limit_to_directories:
                yield prefix + pointer + path.name
                files += 1
    
    print(dir_path.name)
    iterator = inner(dir_path, level=level)
    for line in islice(iterator, length_limit):
        print(line)
    
    if next(iterator, None):
        print(f'... length_limit, {length_limit}, reached, counted:')
    
    print(f'\n{directories} directories' + (f', {files} files' if files else ''))

# =============================================================================
# Functions for monitoring the console.
def disable_quick_edit():
    """
    Windows-only: QuickEdit can 'pause' the console when the user selects text.
    Disabling it prevents accidental freezes that look like a hung process.
    
    Returns:
        bool: True if successfully disabled, False otherwise
    """
    if platform.system() != "Windows":
        print("Quick Edit mode is Windows-specific. Skipping on this platform.")
        return True
        
    try:
        import ctypes
        from ctypes import wintypes
        
        kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
        
        # Console mode constants
        STD_INPUT_HANDLE = -10
        ENABLE_QUICK_EDIT_MODE = 0x0040
        ENABLE_MOUSE_INPUT = 0x0010
        
        # Get console handle
        hStdin = kernel32.GetStdHandle(STD_INPUT_HANDLE)
        if hStdin == -1:  # INVALID_HANDLE_VALUE
            print("Warning: Could not get console handle")
            return False
            
        # Get current console mode
        mode = wintypes.DWORD()
        if not kernel32.GetConsoleMode(hStdin, ctypes.byref(mode)):
            print("Warning: Could not get console mode")
            return False
            
        # Calculate new mode (disable Quick Edit and Mouse Input)
        new_mode = mode.value & ~ENABLE_QUICK_EDIT_MODE & ~ENABLE_MOUSE_INPUT
        
        # Set the new console mode
        if kernel32.SetConsoleMode(hStdin, new_mode):
            print("Quick Edit mode disabled successfully")
            return True
        else:
            print("Warning: Could not set console mode")
            return False
            
    except Exception as e:
        print(f"Error disabling Quick Edit mode: {e}")
        return False
    
def check_quick_edit_status():
    """
    Check if Quick Edit mode is currently enabled (Windows only)
    
    Returns:
        bool or None: True if enabled, False if disabled, None if not Windows/error
    """
    if platform.system() != "Windows":
        print("Quick Edit status check skipped (not Windows).")
        return None
        
    try:
        import ctypes
        from ctypes import wintypes
        
        kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
        
        STD_INPUT_HANDLE = -10
        ENABLE_QUICK_EDIT_MODE = 0x0040
        
        hStdin = kernel32.GetStdHandle(STD_INPUT_HANDLE)
        mode = wintypes.DWORD()
        
        if kernel32.GetConsoleMode(hStdin, ctypes.byref(mode)):
            status = bool(mode.value & ENABLE_QUICK_EDIT_MODE)
            print(f"Quick Edit mode is currently: {'ENABLED' if status else 'DISABLED'}")
            return status
        else:
            print("Could not retrieve Quick Edit status.")
            return None
        
    except Exception as e:
        print(f"Error checking Quick Edit status: {e}")
        return None
    
def set_console_no_edit():
    """
    Overall function for setting the console to no quick edit mode on Windows.
    This prevents accidental freezes that look like a hung process.
    """

    print(f"Running on {platform.system()}")
    check_quick_edit_status()
    disable_quick_edit()
    check_quick_edit_status()

def _send_enter_to_console():
    """
    Inject a REAL 'Enter' key into the console INPUT buffer on Windows.
    - This targets stdin at the OS level (WriteConsoleInputW), which is what
      apps waiting on a keypress need. Printing '\n' to stdout is NOT enough.
    - On non-Windows, we just print a newline as a harmless fallback.
    """
    if platform.system() != "Windows":
        sys.stdout.write("\n"); sys.stdout.flush()
        return

    import ctypes
    from ctypes import wintypes
    kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)

    # Minimal KEY_EVENT payloads for a press + release of VK_RETURN
    class KEY_EVENT_RECORD(ctypes.Structure):
        _fields_ = [
            ("bKeyDown", wintypes.BOOL),
            ("wRepeatCount", wintypes.WORD),
            ("wVirtualKeyCode", wintypes.WORD),
            ("wVirtualScanCode", wintypes.WORD),
            ("uChar", wintypes.WCHAR),
            ("dwControlKeyState", wintypes.DWORD),
        ]
    class EVENT_UNION(ctypes.Union):
        _fields_ = [("KeyEvent", KEY_EVENT_RECORD)]
    class INPUT_RECORD(ctypes.Structure):
        _fields_ = [("EventType", wintypes.WORD), ("Event", EVENT_UNION)]

    KEY_EVENT, VK_RETURN = 0x0001, 0x0D
    hStdin = kernel32.GetStdHandle(-10)  # STD_INPUT_HANDLE
    if not hStdin or hStdin == ctypes.c_void_p(-1).value:
        # No console attached → safest fallback is a visible newline
        sys.stdout.write("\n"); sys.stdout.flush()
        return

    recs = (INPUT_RECORD * 2)()
    # Key down
    recs[0].EventType = KEY_EVENT
    recs[0].Event.KeyEvent = KEY_EVENT_RECORD(True, 1, VK_RETURN, 0, '\r', 0)
    # Key up
    recs[1].EventType = KEY_EVENT
    recs[1].Event.KeyEvent = KEY_EVENT_RECORD(False, 1, VK_RETURN, 0, '\r', 0)

    written = wintypes.DWORD(0)
    kernel32.WriteConsoleInputW(hStdin, recs, 2, ctypes.byref(written))

# Global state for the monitor thread
_last_output_time = time.time()
_stop_event = None
_monitor_thread = None

def start_console_monitor(
    max_silence_second: int = 5,
    check_interval_second: int = 1,
    verbose: bool = True):
    """
    Start a background thread that 'nudges' the console if there's been no
    output/activity for > max_silence_second by injecting Enter.
    - Use small sleep chunks so stop() is responsive.
    - Guard against double-start by checking _stop_event.
    """
    global _last_output_time, _stop_event, _monitor_thread
    _last_output_time = time.time()
    if _stop_event is not None:
        return  # already running

    _stop_event = threading.Event()

    def _loop():
        global _last_output_time
        while not _stop_event.is_set():
            if time.time() - _last_output_time > max_silence_second:
                _send_enter_to_console()
                if verbose:
                    print("{}[Monitor]{} Injected 'Enter' to wake console.".format(GREEN,RESET), flush=True)
                _last_output_time = time.time()
            
            # small sleep increments so stop is responsive
            end = time.time() + check_interval_second
            while not _stop_event.is_set() and time.time() < end:
                time.sleep(0.2)

    _monitor_thread = threading.Thread(target=_loop, name="ConsoleMonitor", daemon=True)
    _monitor_thread.start()

def stop_console_monitor(timeout: float = 5.0):
    """
    Stop the background monitor thread cleanly.
    - Safe to call multiple times.
    """
    global _stop_event, _monitor_thread
    if _stop_event is None:
        return
    _stop_event.set()
    if _monitor_thread is not None:
        _monitor_thread.join(timeout=timeout)
    _stop_event = None
    _monitor_thread = None

def refresh_silence_timer():
    """
    Manually mark 'recent activity' without printing (e.g., after a blocking call
    that produced no console output but you know progress happened).
    """
    global _last_output_time
    _last_output_time = time.time()

@contextmanager
def log_execution(
    log_file=None,
    test_name=None,
    log_base="engines"):

    project_root = get_project_root()
    if test_name is None:
        log_directory = os.path.join(project_root, "res", "logs")
    else:
        log_directory = os.path.join(project_root, "res", log_base, test_name)

    if log_file is None:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        os.makedirs(log_directory, exist_ok=True)
        log_file = os.path.join(log_directory, "execution_log_{}.txt".format(timestamp))
    else:
        # If caller passes a custom path, ensure its directory exists too
        os.makedirs(os.path.dirname(os.path.abspath(log_file)), exist_ok=True)
    
    class Tee:
        def __init__(self, *files):
            self.files = files

        def write(self, txt):
            if not isinstance(txt, str):
                txt = str(txt)
            for fp in self.files:
                try:
                    fp.write(txt)
                except UnicodeEncodeError:
                    # Fallback: replace unencodable characters for this stream
                    enc = getattr(fp, "encoding", None) or "utf-8"
                    safe_txt = txt.encode(enc, errors="replace").decode(enc, errors="replace")
                    fp.write(safe_txt)
                fp.flush()

        def flush(self):
            for fp in self.files:
                fp.flush()

    original_stdout = sys.stdout
    original_stderr = sys.stderr

    # Optional: try to reconfigure console to be UTF-8-friendly
    for stream in (original_stdout, original_stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")  # Python 3.7+
        except Exception:
            pass

    # Ensure the log file itself is UTF-8 so you can read it anywhere
    with open(log_file, 'w', encoding='utf-8', errors='replace') as log_fp:
        try:
            sys.stdout = Tee(original_stdout, log_fp)
            sys.stderr = Tee(original_stderr, log_fp)
            
            # Reset global timer for this execution
            global global_timer
            global_timer = TaskTimer()
            
            start_time = time.time()
            print("=== Execution started at {} ===".format(datetime.now()))
            yield log_file
        finally:
            end_time = time.time()
            total_duration = end_time - start_time
            
            print("=== Execution finished at {} ===".format(datetime.now()))
            print(f"=== Total execution time: {format_duration(total_duration)} ===")
            
            # Print timing summary if any tasks were timed
            if global_timer.tasks:
                print(global_timer.get_summary())
            
            sys.stdout = original_stdout
            sys.stderr = original_stderr

# --------------------------------------------------
# Result Verification: Check if ACC results exist and are complete
def verify_acc_results_exist(
    model_file: str,
    result_set: list = None,
    verbose: bool = True,
    combo_mode: bool = False) -> tuple[bool, list]:
    """
    Verify if all required ACC result directories exist and contain files.
    
    Args:
        model_file: IFC model filename (e.g., "0001.ifc")
        result_set: List of result directory names to check. Default: ['smc', 'bcfzip']
        verbose: Whether to print verification messages
        
    Returns:
        Tuple of (all_results_exist: bool, missing_results: list)
        - all_results_exist: True if all directories exist and are not empty
        - missing_results: List of strings describing missing or empty directories
    """
    if result_set is None:
        result_set = ['smc', 'bcfzip']
    
    model_uid = model_file.split('.')[0]  # Extract UID from filename (e.g., "0001.ifc" -> "0001")
    project_root = get_project_root()
    
    missing_results = []
    for res in result_set:
        path_res_dir = os.path.join(project_root, "data_from_checks_combo" if combo_mode else "data_from_checks", "res", res, model_uid)
        # Check if directory exists and is not empty
        if not os.path.exists(path_res_dir):
            missing_results.append(f"{res} (directory missing)")
        elif not os.listdir(path_res_dir):  # Check if directory is empty
            missing_results.append(f"{res} (directory empty)")
    
    all_results_exist = len(missing_results) == 0
    
    if verbose:
        if all_results_exist:
            print(f"\n============ Use the existing {ORANGE}ACC{RESET} results for: {model_file} ============")
        else:
            print(f"\n============ Missing ACC results for: {model_file} ============")
            # print(f"Missing or empty result directories: {', '.join(missing_results)}")
            print("Proceeding with full check process...")
    
    return all_results_exist, missing_results


# REVISION LOGGING PER ROUND FUNCTION
def _save_revision_log(
    revision_round,
    relationships,
    output_directory,
    log_type=None):
    """
    Save react log relationships to JSON file, replacing existing content if present.
    
    Args:
        relationships: Dictionary mapping rev_key to list of tosee_key strings
        revision_round: Revision round identifier for the log file name
        output_directory: Directory path where the JSON file should be saved
    """
    if log_type is None:
        return
    
    # Ensure output directory exists
    os.makedirs(output_directory, exist_ok=True)
    
    # Create JSON filename
    json_filename = os.path.join(output_directory, f"logs_{log_type}_{revision_round}.json")
    
    # Save relationships to JSON file (replaces existing file if present)
    with open(json_filename, 'w', encoding='utf-8') as f:
        json.dump(relationships, f, indent=2, ensure_ascii=False)

# ==========================================
# html to pdf
# ==========================================

def html_to_pdf(
    html_path,
    pdf_path=None,
    width=1800,
    height=900,
    scale=2.0,
    wait_time=2000,
):
    html_path = Path(html_path)
    
    # Validate input
    if not html_path.exists():
        raise FileNotFoundError(f"HTML file not found: {html_path}")
    
    if not html_path.suffix.lower() == '.html':
        raise ValueError(f"Input file must be HTML, got: {html_path.suffix}")
    
    # Default: create PDF next to HTML file
    if pdf_path is None:
        pdf_path = html_path.with_suffix('.pdf')
    else:
        pdf_path = Path(pdf_path)
    
    # Create output directory if needed
    pdf_path.parent.mkdir(parents=True, exist_ok=True)
    
    print("Converting HTML to PDF with Playwright...")
    
    try:
        with sync_playwright() as p:
            # Launch browser
            browser = p.chromium.launch(headless=True)
            page = browser.new_page(viewport={'width': width, 'height': height})
            
            # Load HTML file
            page.goto(f'file:///{html_path.resolve()}')
            
            # Wait for rendering (important for Plotly/D3/dynamic content)
            print(f"   ⏳ Waiting {wait_time}ms for rendering...")
            page.wait_for_timeout(wait_time)
            
            # Generate PDF
            print(f"   📄 Generating PDF...")
            page.pdf(
                path=str(pdf_path),
                width=f'{width}px',
                height=f'{height}px',
                scale=scale,
                print_background=True,
                display_header_footer=False,
                prefer_css_page_size=False
            )
            
            browser.close()

        return pdf_path
        
    except Exception as e:
        print(f"❌ Failed to convert HTML to PDF: {e}")
        raise

# ==========================================
# console graphic symbols.
# ==========================================

def print_completion():
    print()
    print("  *  *  *  *  *  *  *  *  *  *  *  *  *  *  *")
    print("  *                                           *")
    print("  *   All issues found their solutions.       *")
    print("  *                                           *")
    print("  *   - - - - - - - - - - - - - - - - - - -   *")
    print("  *                \   /                      *")
    print("  *                 \O/                       *")
    print("  *                  |                        *")
    print("  *                 / \                       *")
    print("  *                                           *")
    print("  *   - - - - - - - - - - - - - - - - - - -   *")
    print("  *                                           *")
    print("  *         good job, keep it up!             *")
    print("  *                                           *")
    print("  *  *  *  *  *  *  *  *  *  *  *  *  *  *  *")
    print()

def print_abandon():
    print()
    print("  *  *  *  *  *  *  *  *  *  *  *  *  *  *  *")
    print("  *                                           *")
    print("  *           Something happened.             *")
    print("  *                                           *")
    print("  *   - - - - - - - - - - - - - - - - - - -   *")
    print("  *                                           *")
    print("  *                  O                        *")
    print("  *        x---------|---------x              *")
    print("  *                 / \                       *")
    print("  *                                           *")
    print("  *   - - - - - - - - - - - - - - - - - - -   *")
    print("  *                                           *")
    print("  *             please check out!             *")
    print("  *                                           *")
    print("  *  *  *  *  *  *  *  *  *  *  *  *  *  *  *")
    print()