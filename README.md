# CCDesignSupport
A prototype to support early building design for code compliance 

## Overview

CCDesignSupport is a comprehensive system that automates code compliance checking for early building design stages. It integrates with Autodesk Revit for model authoring and Solibri for compliance validation, providing a complete pipeline from design creation to compliance verification.

## Project Structure

### Core Modules

**`main.py`** - Main orchestrator script that coordinates the entire compliance pipeline. Contains functions to run individual steps or the complete workflow. Supports both full pipeline execution and individual step testing.

**`config.py`** - Configuration file containing project-wide settings, paths, and constants used throughout the application. Centralizes all configuration parameters for easy maintenance.

**`.env`** - Environment variables file for sensitive configuration data (API keys, database connections, etc.). Should be kept secure and not committed to version control.

### Interface Modules

**`Interfaces/`** - Core pipeline and processing modules:

- **`databases`** 
   - `mechanism/` Logic programming rules and mechanism definitions for advanced reasoning and rule-based design analysis (e.g., ASP/LP files for dropout and merging logic).

   - `operation/` - Operation mapping, operator definitions, and related resources for design revision and transformation steps (includes operator CSVs, mappings, and implementation notes).

- **`pipeline/`** - Modular pipeline steps organized for maintainability:
  - `build_resolution.py` - Build conceptual resolutions via Transformation prompts
  - `pre_check.py` - Pre-process the models before code compliance checking
  - `run_check.py` - Execute code compliance checking with Solibri Office 
  - `post_check.py` - Collect and post-process and checking results  
  - `extract_check.py` - Extract checking results via Extraction prompts
  - `examine_check.py` - Examine the structured results for next round
  - `authoring_call.py` - Execute design revision operations with authoring tool
  - `translate_graph.py` - Convert BIM data into dependency graphs for operation analysis

- **`AuthoringCall.py`** - Foundation classes for Revit model authoring workflow
- **`ASPEngine.py`** - Logic rule engine for identifying, filtering, and merging design operations using Answer Set Programming (ASP)
- **`DependencyGraphConstructor.py`** - Builds and manages component dependency graphs
- **`FuzzyRuleEngine.py`** - Applies fuzzy logic rules for design analysis
- **`IssueConstructor.py`** - Constructs and manages compliance issues
- **`utils.py`** - Utility functions including project root path resolution

### Interface for Authoring Tool

**`AuthoringInterface/`** – Interface and automation scripts for Autodesk Revit authoring and extension:

- **`BatchRun.py`** – Automates the application of design revisions and exports IFC models using the Revit API and custom revision logic.
- **`AInitialRun.py`** – Scripts for initial or progressive batch processing of Revit models.
- **`config/`** – Configuration files for batch and authoring workflows (e.g., `BatchRvt.Settings.json`, `authoring_model_list.txt`).
- **`extension/`** – Revit extension package for pyRevit:

### Checking Repository

**`checks_with_solibri/`** - Temporary checking repository with Solibri (where dynamic checking happens):
- **`models/`** - IFC models for checking
- **`setup/`** - Solibri configuration and rulesets for compliance validation
- **`res/`** - Checking results and logs from Solibri processing

### Data and Results

**`res/`** - Placeholder for final results and output files.

**`data/`** - Placeholder for input data and test files. Contains sample Revit models and test datasets.

**`data_from_checks/`** - All related data collected from code compliance checking:
- **`models/`** - IFC model files exported from Revit
- **`design/`** - Design data and operation files including revision instructions
- **`handler/`** - Data handling and processing files for workflow management
- **`res/`** - Data handling for intermediate results and workflow management

### Resources

**`tempo-resources/`** - Temporary resources and working files for intermediate processing steps

**`prompts.py`** - LLM prompt templates and configurations for AI-powered analysis and resolution generation

### Databases

**`databases/mechanism/`** - Logic programming rules and mechanism definitions for advanced reasoning and rule-based design analysis (e.g., ASP/LP files for dropout and merging logic).

**`databases/operation/`** - Operation mapping, operator definitions, and related resources for design revision and transformation steps (includes operator CSVs, mappings, and implementation notes).

---

## Quick Start

### Prerequisites
- Python 3.10+
- Anaconda or Miniconda
- Autodesk Revit (for authoring workflow)
- Solibri (for compliance checking)

### Installation

1. **Clone the repository:**
   ```bash
   git clone <repository-url>
   cd CCDesignSupport
   ```

2. **Create conda environment from .yml:**
   ```bash
   conda env create -f conda-earlyheal.yml
   ```

3. **Activate the environment:**
   ```bash
   conda activate earlyheal
   ```

4. **Set up environment variables:**
   ```bash
   cp .env.example .env
   # Edit .env with your specific configuration
   ```

5. **Add your key.env file for API keys (required for LLM features):**
   ```bash
   # Create key.env in the project root and add your API keys, e.g.:
   echo "OPENAI_API_KEY=your_openai_key" > key.env
   echo "DEEPSEEK_API_KEY=your_deepseek_key" >> key.env
   # (Add any other required keys as needed)
   ```
   > ⚠️ Each user must create their own `key.env` file with valid API keys. This file is not tracked by git for security reasons.

## Project Set up via .yml
### export the conda environment settings to .yml 
```bash
conda env export > conda-earlyheal.yml
```

### (re)create the conda environment from a .yml
```bash
conda env create -f conda-earlyheal.yml
```

## Usage

### Running the Complete Pipeline

```bash
python main.py
```

### Running Individual Steps

The main.py script supports running individual pipeline steps for testing and development:

```python
# Run only authoring workflow
only_call_authoring()

# Run only compliance checking
run_full_check_for_all_models()

# Run complete pipeline (authoring + checking)
run_full_pipeline()
```

### Pipeline Steps

1. **Pre-check**: Validates input models and prepares for processing
2. **Run-check**: Executes compliance checking using Solibri
3. **Post-check**: Organizes and processes results
4. **Build-resolution**: Generates resolution suggestions using LLM
5. **Summarize**: Creates comprehensive reports
6. **examine_check.py**: Examines and summarizes compliance issues across models (ensemble analysis, issue tracking)
7. **extract_check.py**: Extracts and standardizes compliance issues from BCF/IFC data, using LLMs for extraction and post-processing

---

## Running the Pipeline with Administrator Privileges

Some steps in the compliance pipeline (such as automated Solibri integration) require administrator privileges to run without manual approval dialogs (UAC prompts). The recommended and safest way to achieve this is to use the Anaconda Prompt (conda console) in administrator mode.

### Steps:

1. **Open Anaconda Prompt as Administrator**
   - Click the Windows Start menu, search for "Anaconda Prompt".
   - Right-click on "Anaconda Prompt" and select **"Run as administrator"**.

2. **Activate your conda environment** (if needed):
   ```sh
   conda activate yourenv
   ```

3. **Navigate to your project directory**:
   ```sh
   cd C:\dev\phd\earlySupport\CCDesignSupport
   ```

4. **Run your pipeline script**:
   ```sh
   python main.py
   ```

### Run on network disk

- **Open Anaconda Prompt as Administrator**
- **Activate your conda environment**
- **Map a fixed letter for the current (admin) session** (e.g., map '\\nas...' -> as 'H:')
   ```sh
   net use H: \\nas.ads.mwn.de\ge58quh
   H:
   cd H:\dev\YourDirectoryLocatedInNetworkDisk
   python main.py
   ```

### Why use this method?
- Only the console and processes you launch from it will have administrator rights (safer than running your entire editor as admin).
- This avoids manual UAC approval dialogs when launching Solibri or other privileged applications from your scripts.
- It is suitable for both interactive and automated (batch) runs.

---

## Development

### Adding New Pipeline Steps

1. Create a new module in `Interfaces/pipeline/`
2. Implement a `main()` function with appropriate parameters
3. Add the step to the orchestrator in `main.py`
4. Update imports and test the integration

### Configuration

- Modify `config.py` for project-wide settings
- Update `prompts.py` for LLM prompt customization
- Adjust BatchRvt.Settings.json for Revit batch processing parameters

### Testing

Individual pipeline steps can be tested independently using the `only_call_*()` functions in `main.py`.

---

For regular development and editing, you do **not** need administrator rights. Only use admin mode when running the full pipeline or automating privileged tasks.

## Author

Jiabin Wu

Chair of Computing in Civil and Building Engineering | TUM Georg Nemetschek Institute – AI for the Built World

Technical University of Munich (TUM)
