import os
import shutil
import dill
import json
from datetime import datetime
from pathlib import Path
from typing import Any, Optional, List, Union

from Interfaces.utils import get_project_root
from Interfaces.utils import BLUE, RED, RESET, ORANGE

class EngineGlobalManager:
    """
    Lightweight engine state manager with flexible save/load capabilities.
    """
    
    def __init__(self, project_name: str = "project", overwrite: bool = True) -> None:
        """
        Initialize the engine state manager for a specific project.
        Args:
            project_name: Name of the project (used as directory name for saves)
            overwrite: If True and the folder already exists, wipe it before starting
        """

        project_root = get_project_root()
        project_res = os.path.join(project_root, "res", "engines")
        self.project_name = project_name
        self.save_dir = Path(project_res) / project_name

        # Wipe existing engine state on launch so each run starts clean.
        # The logger opens execution_log_*.txt before __init__ is called, so we must keep the newest log (current session) and remove all older ones.
        if overwrite and self.save_dir.exists():
            log_files = sorted(self.save_dir.glob("execution_log_*.txt"))  # lexicographic = chronological
            current_log = log_files[-1] if log_files else None
            for item in self.save_dir.iterdir():
                if item == current_log:
                    continue
                item.unlink() if item.is_file() else shutil.rmtree(item)
            print(f"{ORANGE}Overwriting existing engine folder: {self.save_dir}{RESET}")

        self.save_dir.mkdir(parents=True, exist_ok=True)

        # Validate project name (no path separators)
        if any(char in project_name for char in ['/', '\\', ':', '*', '?', '"', '<', '>', '|']):
            raise ValueError(f"Invalid project name: '{project_name}' contains invalid characters")

        # Index file to track saves
        self.index_file = self.save_dir / "save_index.json"
        self.save_index = self._load_index()
        self.current_engine = None

        # # list file for tracking revisions (disabled.)
        self.path_uids_revision = self.save_dir / "revision_uids.txt"
    
    def _load_index(self) -> dict:
        """Load the save index or create empty one."""
        if self.index_file.exists():
            with open(self.index_file, 'r') as f:
                return json.load(f)
        return {"saves": [], "counter": 0}
    
    def _update_index(self, save_info: dict):
        """Update and save the index file."""
        self.save_index["saves"].append(save_info)
        self.save_index["counter"] += 1
        with open(self.index_file, 'w') as f:
            json.dump(self.save_index, f, indent=2)
    
    def _save_engine_operations(
        self, engine):
        """
        Save engine operations with automatic naming system.
        """
        engine_operations = engine.all_mgr["map_uid_to_operation"]
        save_path = self.save_dir / f"save_operations.json"
        with open(save_path, 'w', encoding='utf-8') as f:
            json.dump(
                engine_operations, 
                f, 
                indent=2, 
                ensure_ascii=False,
                sort_keys=True  # This ensures consistent ordering
            )
        print(f"{ORANGE}All operations on board are saved to: {save_path}{RESET}")

    def save(
        self,
        engine: Any,
        name: str = None,
        update_uids: bool = True) -> str:
        """
        Save engine with automatic naming system.
        """
        # Store reference to current engine for potential quick access
        self.current_engine = engine
        
        # Generate unique save identifier
        if name is None:
            # Auto-generate name using timestamp + sequential counter
            # Format: YYYYMMDD_HHMMSS_XXX (e.g., 20241201_143022_001)
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            counter = self.save_index["counter"] + 1
            save_id = f"{timestamp}_{counter:03d}"
        else:
            # Use provided custom name as identifier
            save_id = name
        
        # Serialize and save engine object to pkl file
        save_path = self.save_dir / f"{save_id}.pkl"
        with open(save_path, 'wb') as f:
            dill.dump(engine, f)
        
        uids_in_progress = []
        if hasattr(engine, 'all_mgr'):
            mgr = engine.all_mgr
            if 'revision_in_progress' in mgr and mgr['revision_in_progress']:
                uids_in_progress = mgr['revision_in_progress']

        # Create metadata entry for this save
        save_info = {
            "id": save_id,
            "timestamp": datetime.now().isoformat(),
            "counter": self.save_index["counter"] + 1,
            "file_path": str(save_path),
            "uids_in_progress":uids_in_progress
        }
        
        # Update the index file with new save information
        self._update_index(save_info)
        
        print(f"{ORANGE}Engine saved as: {save_id}{RESET}")

        if update_uids:
            self._update_revision_uids()
            print(f"{ORANGE}Updated revision UIDs file: {self.path_uids_revision}{RESET}")

        return save_id
    
    def _update_revision_uids(self):

        """Update the revision UIDs file based on current engine state."""
        if self.current_engine is None:
            return
        
        # Assuming the engine has a method get_all_uids() that returns a list of UIDs
        if hasattr(self.current_engine, 'all_mgr'):
            mgr = self.current_engine.all_mgr
            if mgr['revision_in_progress']:
                uids = mgr['revision_in_progress']
            else:
                uids = []
            with open(self.path_uids_revision, 'w') as f:
                for uid in uids:
                    f.write(f"{uid}\n")
        else:
            print(f"{RED}Warning: Current engine does not have 'all_mgr' attribute. Cannot update revision UIDs.{RESET}")

    def load(self, identifier: Union[str, int] = None) -> Any:
        """
        Load engine by various identifiers.
        
        Args:
            identifier: Can be:
                - None: Load latest save
                - str: Load by exact save ID
                - int: Load by counter number (1-based)
                - negative int: Load from end (-1 = latest, -2 = second latest, etc.)
                
        Returns:
            The loaded engine instance
        """
        # Check if any saves exist
        if not self.save_index["saves"]:
            raise ValueError("No saves found")
        
        saves = self.save_index["saves"]
        
        # Determine which save to load based on identifier type
        if identifier is None:
            # Default behavior: load the most recent save (last in list)
            save_info = saves[-1]
        elif isinstance(identifier, str):
            # Search for save by exact ID match
            save_info = next((s for s in saves if s["id"] == identifier), None)
            if save_info is None:
                raise KeyError(f"Save ID '{identifier}' not found")
        elif isinstance(identifier, int):
            if identifier < 0:
                # Negative indexing: count from end of list
                # -1 = latest, -2 = second latest, etc.
                if abs(identifier) > len(saves):
                    raise IndexError(f"Index {identifier} out of range")
                save_info = saves[identifier]
            else:
                # Positive integer: search by counter number (1-based indexing)
                save_info = next((s for s in saves if s["counter"] == identifier), None)
                if save_info is None:
                    raise KeyError(f"Counter #{identifier} not found")
        else:
            raise ValueError("Invalid identifier type")
        
        # Load the actual engine object from .pkl file
        save_path = Path(save_info["file_path"])
        if not save_path.exists():
            raise FileNotFoundError(f"Save file not found: {save_path}")
        
        # Deserialize engine object from .pkl file
        with open(save_path, 'rb') as f:
            engine = dill.load(f)
        
        # Update current engine reference and return loaded object
        self.current_engine = engine
        print(f"{ORANGE}Loaded engine: {save_info['id']} (#{save_info['counter']}){RESET}")
        return engine
    
    def list_saves(self) -> List[dict]:
        """List all available saves with their info."""
        # Extract essential metadata from each save entry
        return [
            {
                "id": save["id"],
                "counter": save["counter"], 
                "timestamp": save["timestamp"]
            }
            for save in self.save_index["saves"]
        ]
    
    def print_saves(self):
        """Print formatted list of saves."""
        if not self.save_index["saves"]:
            print(f"{RED}No saves found{RESET}")
            return
        
        # Display header with project name
        print(f"\n{ORANGE}Available saves for '{self.project_name}':{RESET}")
        print("-" * 50)
        
        # Format and print each save entry with readable timestamp
        for save in self.save_index["saves"]:
            # Convert ISO timestamp to human-readable format
            timestamp = datetime.fromisoformat(save["timestamp"]).strftime("%Y-%m-%d %H:%M:%S")
            print(f"{ORANGE}#{save['counter']:3d} | {save['id']:<25} | {timestamp}{RESET}")
    
    def delete_save(self, identifier: Union[str, int]):
        """Delete a save by identifier."""
        saves = self.save_index["saves"]
        
        # Find the save to delete using same logic as load method
        if isinstance(identifier, str):
            # Search by save ID and get the index position
            save_idx = next((i for i, s in enumerate(saves) if s["id"] == identifier), None)
        elif isinstance(identifier, int):
            # Search by counter number and get the index position
            save_idx = next((i for i, s in enumerate(saves) if s["counter"] == identifier), None)
        else:
            raise ValueError("Invalid identifier type")
        
        if save_idx is None:
            raise KeyError(f"Save '{identifier}' not found")
        
        # Remove the physical .pkl from filesystem file
        save_info = saves[save_idx]
        save_path = Path(save_info["file_path"])
        if save_path.exists():
            save_path.unlink()
        
        # Remove entry from index and persist changes
        del saves[save_idx]
        with open(self.index_file, 'w') as f:
            json.dump(self.save_index, f, indent=2)
        
        print(f"{ORANGE}Deleted save: {save_info['id']}{RESET}")

    def get_current_engine(self) -> Optional[Any]:
        """Get the currently loaded engine without loading from disk."""
        return self.current_engine

    def cleanup_orphaned_files(self) -> int:
        """
        Remove .pkls that are not referenced in the index. file
        Returns the number of files cleaned up.
        """
        if not self.save_dir.exists():
            return 0
        
        indexed_files = {Path(save["file_path"]) for save in self.save_index["saves"]}
        all_pkl_files = list(self.save_dir.glob("*.pkl"))
        orphaned_files = [f for f in all_pkl_files if f not in indexed_files]
        
        for file_path in orphaned_files:
            file_path.unlink()
        
        return len(orphaned_files)

    def get_save_info(self, identifier: Union[str, int] = None) -> dict:
        """Get metadata for a specific save without loading the engine."""
        # Same identifier resolution logic as load() method
        # but return save_info instead of loading the engine
        if not self.save_index["saves"]:
            raise ValueError("No saves found")
        
        saves = self.save_index["saves"]
        
        if identifier is None:
            save_info = saves[-1]
        elif isinstance(identifier, str):
            save_info = next((s for s in saves if s["id"] == identifier), None)
            if save_info is None:
                raise KeyError(f"Save ID '{identifier}' not found")
        elif isinstance(identifier, int):
            if identifier < 0:
                if abs(identifier) > len(saves):
                    raise IndexError(f"Index {identifier} out of range")
                save_info = saves[identifier]
            else:
                save_info = next((s for s in saves if s["counter"] == identifier), None)
                if save_info is None:
                    raise KeyError(f"Counter #{identifier} not found")
        else:
            raise ValueError("Invalid identifier type")
        
        return save_info