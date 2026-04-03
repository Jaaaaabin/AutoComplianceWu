import os
import json
from dotenv import load_dotenv
from prompts import PROMPT_GUID_NOT_IN_DESCRIPTION, PROMPT_GUID_IS_IN_DESCRIPTION
from prompts import PROMPT_TRANSFORMATION_BASE

# Load environment variables from .env file
load_dotenv() # normal path constants
load_dotenv(dotenv_path="key.env", override=True) # llm api constants

def get_env_list(var, default=None):
    val = os.getenv(var)
    if val is None:
        return default if default is not None else []
    try:
        # Try to parse as JSON list
        return json.loads(val)
    except Exception:
        # Fallback: split by comma
        return [v.strip() for v in val.split(",") if v.strip()]

BASE_PATH = get_env_list("RELA_PATH_RVT_RES", default=[])
INI_BASE_PATH = get_env_list("RELA_PATH_RVT_RES_INT", default=[])
REL_PATH_BATCH = get_env_list("REL_PATH_BATCH", default=[])
REL_PATH_RES_BCFZIP = get_env_list("REL_PATH_RES_BCFZIP", default=[])
REL_PATH_MODEL_IFC = get_env_list("REL_PATH_MODEL_IFC", default=[])
REL_PATH_CHECKLIST_IBC = get_env_list("REL_PATH_CHECKLIST_IBC", default=[])
REAL_PATH_TEXT_RULE = get_env_list("REAL_PATH_TEXT_RULE", default=[])
REAL_PATH_TEXT_SOLUTION = get_env_list("REAL_PATH_TEXT_SOLUTION", default=[])

# ============================================================================
# LLM CONFIGURATION
# ============================================================================
class LLMConfig:
    
    # OpenRouter
    OPENROUTER_API_KEY = os.getenv("OPENROUTER_MODEL")
    OPENROUTER_MODEL = os.getenv("OPENROUTER_MODEL")

    # OpenAI
    OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
    OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini") # default version.
    
    # DeepSeek
    DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY")
    DEEPSEEK_MODEL = os.getenv("DEEPSEEK_MODEL", "deepseek-reasoner")
    DEEPSEEK_BASE_URL = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com")

    PROMPTS = {
        "guid_not_in_description": PROMPT_GUID_NOT_IN_DESCRIPTION,
        "guid_is_in_description": PROMPT_GUID_IS_IN_DESCRIPTION,
        "ppt_transformation_base": PROMPT_TRANSFORMATION_BASE,
    }
    
    # Provider
    PROVIDER = os.getenv("deepseek", "openai").lower()

# ============================================================================
# PROJECT EXECUTION CONFIGURATION
# ============================================================================
def str_to_bool(value):
    """Convert string to boolean."""
    if isinstance(value, bool):
        return value
    if value is None:
        return False
    return str(value).lower() in ('true', '1', 'yes')

def str_to_none_or_int(value):
    """Convert string to None if 'None', otherwise convert to int."""
    if value is None or (isinstance(value, str) and value.lower() == 'none'):
        return None
    try:
        return int(value)
    except (ValueError, TypeError):
        return None

def get_project_config():
    """Load project configuration from environment variables."""

    # Load batch and round settings first
    ruleset_group_label = int(os.getenv('RULESET_GROUP_LABEL', '7')) # Default to 7 for all rules
    ini_batch_size = int(os.getenv('COUNT_SIZE_BATCH', '1'))
    react_batch_size = int(os.getenv('COUNT_SIZE_REACT', '2'))
    criterion_intervention = int(os.getenv('COUNT_ACCEPT_MIN', '3'))
    ablate_planning = str_to_bool(os.getenv('ABLATE_PLANNING', 'False'))
    ablate_react    = str_to_bool(os.getenv('ABLATE_REACT',    'False'))

    revision_rounds = int(os.getenv('COUNT_REVISION_ROUNDS', '1')) #[not marked any more.]
    rule_prioritization = str_to_bool(os.getenv('ENABLE_CLAUSE_PRIORITIZATION', 'True')) #[not marked any more] 
    ini_sampling_mode = int(os.getenv('SAMPLING_MODE', '1')) # Default to 1 (per_type) [not marked any more.] 

    random_seed = int(os.getenv('RANDOM_SEED', '0'))

    # Auto-generate PROJECT_NAME if not set or set to 'auto'
    project_name = os.getenv('PROJECT_NAME', 'auto')
    if project_name.lower() == 'auto':
        seed_tag = f'seed{int(random_seed)}'
        ablation_tag = f'ablationadjust{int(ablate_react)}'
        project_name = f'IBC{ruleset_group_label}_ini{ini_batch_size}_adj{react_batch_size}_need{criterion_intervention}_{ablation_tag}_{seed_tag}'

    config = {
        # Project identification
        'PROJECT_NAME': project_name,
        'RULESET_GROUP_LABEL': ruleset_group_label,
        
        # Batch and round settings
        'SAMPLING_MODE': ini_sampling_mode,
        'COUNT_SIZE_BATCH': ini_batch_size,
        'COUNT_SIZE_REACT': react_batch_size,
        'COUNT_ACCEPT_MIN': criterion_intervention,
        'COUNT_REVISION_ROUNDS': revision_rounds,
        
        # Pipeline control flags
        'IF_RUN_BUILD_RESOLUTION': str_to_bool(os.getenv('IF_RUN_BUILD_RESOLUTION', 'False')),
        'IF_RUN_INI_REVIT_SOLIBRI_SET': str_to_bool(os.getenv('IF_RUN_INI_REVIT_SOLIBRI_SET', 'False')),
        'IF_RUN_INI_EXTRACT': str_to_bool(os.getenv('IF_RUN_INI_EXTRACT', 'False')),
        
        # Model configuration
        'LLM_MODEL': os.getenv('OPENAI_MODEL', 'gpt-4o-mini'),  # This is correct - reads from OPENAI_MODEL
        
        # Existing results flags
        'USE_EXISTING_RVT_RES': str_to_bool(os.getenv('USE_EXISTING_RVT_RES', 'True')),
        'USE_EXISTING_ACC_RES': str_to_bool(os.getenv('USE_EXISTING_ACC_RES', 'True')),
        'USE_EXISTING_LLM_RES': str_to_bool(os.getenv('USE_EXISTING_LLM_RES', 'True')),
        
        # Feature flags
        'ENABLE_CLAUSE_PRIORITIZATION': str_to_bool(os.getenv('ENABLE_CLAUSE_PRIORITIZATION', 'True')),

        # Ablation study flags
        'ABLATE_PLANNING': ablate_planning,
        'ABLATE_REACT':    ablate_react,
    }
    
    return config

def get_clause_prioritization_map():
    """Load clause prioritization mapping from environment variable."""
    # 1 is the lowest priority, 7 is the highest priority.
    clause_map = {
        "1006_2_1": 4, # should be higher.
        "1007_1_1": 3, # should be lower.
        "1009_1": 7,
        "1017_2": 6,
        "1020_2": 5,
        "1104_3": 2,
        "1204_2": 1
        }

    return clause_map

def print_project_config(config):
    """Pretty print project configuration."""

    GROUP_PREFIXES = [
        ("Project",   ["PROJECT_", "RULESET_", "COUNT_ACCEPT_"]),
        ("Batch",     ["COUNT_SIZE_"]),
        ("Ablation",  ["ABLATE_"]),
        ("SEED",      ["RANDOM_SEED"]),
        ("Pipeline",  ["SAMPLING_","IF_RUN_"]),
        ("Model",     ["LLM_"]),
        ("Cache",     ["USE_EXISTING_"]),
        ("Features",  ["ENABLE_"])
    ]

    def get_group(key):
        for group, prefixes in GROUP_PREFIXES:
            if any(key.startswith(p) for p in prefixes):
                return group
        return "Other"

    print("\n" + "="*60)
    print("Project Configuration Settings:")
    print("="*60)
    current_group = None
    for key, value in config.items():
        group = get_group(key)
        if group != current_group:
            if current_group is not None:
                print("-"*60)
            current_group = group
        print(f"{key:30s}: {value}")
    print("="*60 + "\n")