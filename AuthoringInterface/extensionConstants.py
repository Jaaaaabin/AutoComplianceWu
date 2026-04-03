import os
from pathlib import Path

def get_script_directory():
    return Path(__file__).resolve().parent

# Base directory
BASE_DIR = get_script_directory()
ROOT_DIR = BASE_DIR.parent  # Going two levels up to CCDesignSupport

## Directory constants for add-in update
# Source
SRC_TAB_DIR = ROOT_DIR / "AuthoringInterface" / "extension" / "extensions.extension" / "earlydesign.tab"

# Destination
USER_HOME = Path(os.getenv("APPDATA")) / "pyRevit" / "Extensions" / "extensions.extension"
DES_TAB_DIR = USER_HOME / "earlydesign.tab"

## Directory constants for the output of the add-in execution
RES_DIR = ROOT_DIR / "data_from_checks" / "design"
RES_INTER_DIR = RES_DIR / "int"

RES_IFC_DIR = ROOT_DIR / "data_from_checks" / "models"
RES_DATA_HANDLER_DIR = ROOT_DIR / "data_from_checks" / "handler"

