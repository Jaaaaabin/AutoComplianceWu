import winreg
import os
import subprocess
from Interfaces.utils import get_project_root

class SolibriRegistryManager:
    
    REGISTRY_PATH = r"Software\JavaSoft\Prefs\com\solibri\saf\plugins\java3dplugin"
    BACKUP_FILE = os.path.join(get_project_root(), "checks_with_solibri", "backup_solibri_settings.reg")
    
    def __init__(self):
        self.settings = {
            "back-clip-distance": None,
            "front-clip-distance": None,
            "field-of-view": None,
            "height-of-eyes": None
        }
    
    def check_registry_path(self):
        """Check if the registry path exists."""
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, self.REGISTRY_PATH):
                return True
        except FileNotFoundError:
            return False
    
    def export_registry(self):
        """Export registry settings to a .reg backup file."""
        # print(f"Backing up registry settings to {self.BACKUP_FILE}...")
        command = f'reg export "HKCU\\{self.REGISTRY_PATH}" {self.BACKUP_FILE} /y'
        os.system(command)
    
    def read_registry_settings(self):
        """Read registry values for defined settings."""
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, self.REGISTRY_PATH) as key:
                for setting in self.settings.keys():
                    try:
                        value, _ = winreg.QueryValueEx(key, setting)
                        self.settings[setting] = value
                    except FileNotFoundError:
                        self.settings[setting] = None
        except FileNotFoundError:
            print("Registry path not found!")
    
    def modify_registry(self, new_settings: dict):
        """Modify multiple registry settings."""
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, self.REGISTRY_PATH, 0, winreg.KEY_SET_VALUE) as key:
                for setting, new_value in new_settings.items():
                    if setting in self.settings:
                        winreg.SetValueEx(key, setting, 0, winreg.REG_SZ, str(new_value))
                        # print(f"Updated {setting} to {new_value}")
        except FileNotFoundError:
            print("Error: Registry path not found!")
    
    def restore_registry(self):
        """Restore registry settings from the backup file."""
        if os.path.exists(self.BACKUP_FILE):
            # print("Restoring registry settings...")
            subprocess.run(["regedit", "/s", self.BACKUP_FILE], check=True)
            # print("Registry restored.")
        else:
            print("No backup found!")
    
    def update_solibri_3d_settings(self, new_values: dict):
        """Runs the full process: backup, read, modify, and restore registry settings."""
        if self.check_registry_path():
            self.export_registry()
            self.read_registry_settings()
            self.modify_registry(new_values)
            
            # Uncomment to restore backup after modification
            # self.restore_registry()
        else:
            print("Registry path not found!")
    
