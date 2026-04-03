import os
import csv
import json
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from Interfaces.utils import get_project_root, print_step
from Interfaces.utils import RED, RESET

class RevisionOperatorVisualier:
    
    def __init__(self, df=None):
        if df is not None:
            self.df = df
        else:
            self.df = pd.DataFrame(columns=["Component", "Operation", "Scope", "Description"])

    def set_data(self, df):
        self.df = df

    def visualization(
        self,
        output_path,
        row_height=50,
        col_width=140,
        multi_column_per_cell=True,
        output_html=True,
        output_pdf=False,
        show_plot=False,):
        """
        Create visualization and save to both HTML and PDF formats.
        
        Args:
            output_path: Path where to save the output files
            row_height: Height of each row in pixels
            col_width: Width of each column in pixels  
            multi_column_per_cell: Whether to use multi-column layout per cell
        """
        if self.df.empty:
            print("No data available to plot.")
            return
        
        # Fixed orders
        components_order = ["ROOF", "WINDOW", "DOOR", "COLUMN", "WALL", "STAIR", "SLAB"]
        scopes_order = ["BuildingStorey", "Space", "Element", "Element Family Type", "Element Property"]

        # Apply fixed order (only those present in data)
        components = [comp for comp in components_order if comp in self.df["Component"].unique()]
        scopes = [scope for scope in scopes_order if scope in self.df["Scope"].unique()]
        operations = ["CREATE", "MODIFY", "SWAP", "DELETE"]

        n_rows, n_cols = len(components), len(scopes)
        fig = make_subplots(rows=n_rows, cols=n_cols, horizontal_spacing=0.02, vertical_spacing=0.02)
        annotations = []

        for i, component in enumerate(components):
            for j, scope in enumerate(scopes):
                subset = self.df[(self.df["Component"] == component) & (self.df["Scope"] == scope)]

                if multi_column_per_cell:
                    z_row = []
                    hover_row = []
                    for op in operations:
                        sub_op = subset[subset["Operation"] == op]
                        if sub_op.empty:
                            z_row.append(0)
                            hover_row.append("")
                        else:
                            description_text = sub_op["Description"].values[0]
                            # Detect if it's 'Advanced' or 'None'
                            if description_text.strip().lower() == "advanced":
                                z_row.append(2)
                            elif description_text.strip().lower() == "none":
                                z_row.append(0)
                            else:
                                z_row.append(1)
                            hover_row.append(description_text)

                    z = [z_row]
                    hover = [hover_row]

                    fig.add_trace(go.Heatmap(
                        z=z,
                        zmin=0,
                        zmax=2,
                        x=operations,
                        y=[""],
                        text=hover,
                        hoverinfo='text',
                        showscale=False,
                        colorscale=[
                            [0, '#d3d3d3'],    # none (grey)
                            [0.5, '#000080'],  # normal (navy)
                            [1, '#008080']     # advanced (teal)
                        ]
                    ), row=i+1, col=j+1)
                else:
                    # fallback to single column multi-row if needed
                    z_row = []
                    hover_row = []
                    for op in operations:
                        sub_op = subset[subset["Operation"] == op]
                        if sub_op.empty:
                            z_row.append([0])
                            hover_row.append([""])
                        else:
                            description_text = sub_op["Description"].values[0]
                            if description_text.strip().lower() == "advanced":
                                z_row.append([2])
                            elif description_text.strip().lower() == "none":
                                z_row.append([0])
                            else:
                                z_row.append([1])
                            hover_row.append([description_text])

                    fig.add_trace(go.Heatmap(
                        z=z_row,
                        zmin=0,
                        zmax=2,
                        x=[""],
                        y=operations[::-1],
                        text=hover_row,
                        hoverinfo='text',
                        showscale=False,
                        colorscale=[
                            [0, '#d3d3d3'],
                            [0.5, '#000080'],
                            [1, '#008080']
                        ]
                    ), row=i+1, col=j+1)

                fig.update_xaxes(showticklabels=(i == n_rows - 1), row=i+1, col=j+1)
                fig.update_yaxes(showticklabels=False, row=i+1, col=j+1)

        fig.update_layout(height=row_height * n_rows + 150, width=col_width * n_cols + 200)
        fig_dict = fig.to_plotly_json()
        layout = fig_dict["layout"]

        # Column header alignment (Scope)
        for j in range(n_cols):
            axis_index = 1 + j  # first row, col (j+1)
            axis_key = "xaxis" if axis_index == 1 else f"xaxis{axis_index}"
            if axis_key in layout:
                domain = layout[axis_key]["domain"]
                center = sum(domain) / 2
                annotations.append(dict(
                    text=scopes[j],
                    x=center,
                    y=1.1,  # lifted a bit higher
                    xref='paper',
                    yref='paper',
                    showarrow=False,
                    font=dict(size=10),
                    align="center"
                ))

        # Row header alignment (Component)
        for i in range(n_rows):
            axis_index = 1 + i * n_cols
            axis_key = "yaxis" if axis_index == 1 else f"yaxis{axis_index}"
            if axis_key in layout:
                domain = layout[axis_key]["domain"]
                center = sum(domain) / 2
                annotations.append(dict(
                    text=components[i],
                    x=0,
                    xanchor="right",
                    y=center,
                    xref='paper',
                    yref='paper',
                    showarrow=False,
                    font=dict(size=10),
                    align="right"
                ))

        fig.update_layout(
            annotations=annotations,
            margin=dict(t=100, l=120),
            title="Mapping database among component categories (rows), scopes of changes (columns), and change operation types (cellulars).",
            showlegend=False
        )
        
        # Always generate both HTML and PDF outputs
        html_path = str(output_path)
        pdf_path = str(output_path).replace('.html', '.pdf')
        
        # Show interactive plot
        if show_plot:
            fig.show()
        
        # Save HTML format
        if output_html:
            try:
                fig.write_html(html_path)
                print(f"\u2705 Dependency Graph (HTML) saved at: {html_path} \u2705")
            except Exception as e:
                print(f"\u274C Error saving HTML file: {str(e)}")
        
        # Save PDF format
        if output_pdf:
            try:
                fig.write_image(pdf_path, format="pdf")
                print(f"\u2705 Dependency Graph (PDF) saved at: {pdf_path} \u2705")
            except Exception as e:
                print(f"\u274C Error saving PDF file: {str(e)}")
                # print("For PDF export, ensure kaleido is installed: pip install kaleido")

def convert_xlsx_to_csv(xlsx_path: str, csv_path: str, sheet_name: int = 0) -> bool:
    """
    Convert XLSX file to CSV format using openpyxl engine.
    
    Args:
        xlsx_path: Path to the input XLSX file
        csv_path: Path to the output CSV file
        sheet_name: Sheet name or index to read (default: 0)
    
    Returns:
        bool: True if conversion successful, False otherwise
    """
    try:
        # Read the Excel file with openpyxl engine
        df = pd.read_excel(
            xlsx_path, 
            sheet_name=sheet_name, 
            engine='openpyxl', 
            na_values=[], 
            keep_default_na=False
        )
        # print(f"✅ Successfully read Excel file using openpyxl engine")
        
        # Export to CSV - preserve "None" as text
        df.to_csv(csv_path, index=False, na_rep='None')
        print(f"\u2705 Successfully converted {xlsx_path} to {csv_path} \u2705")
        return True
        
    except ImportError:
        print(f"\u274C openpyxl engine not available")
        print("💡 Try installing openpyxl: pip install openpyxl")
        return False
    except FileNotFoundError:
        print(f"\u274C Excel file not found: {xlsx_path}")
        return False
    except Exception as e:
        print(f"\u274C Error processing Excel file: {str(e)}")
        return False

def transform_csv_to_list(csv_path):
    with open(csv_path, newline='', encoding='utf-8-sig') as csvfile:
        reader = csv.reader(csvfile)
        return list(reader)[1:]  # skip header

def get_operation_paths(operation_dir):
    """
    Get file paths for operation processing.
    
    Args:
        operation_dir: Directory containing operation files
    
    Returns:
        tuple: (xlsx_path, operation_editable_path, operation_authoring_aware_path, operation_visualization_path)
    """
    filename_op_editable = 'operators_editable'
    xlsx_path = os.path.join(operation_dir, filename_op_editable+'.xlsx')
    operation_editable_path = os.path.join(operation_dir, filename_op_editable+'.csv')
    
    filename_op_authoring_aware = 'operators_authoring_aware'
    operation_authoring_aware_path = os.path.join(operation_dir, filename_op_authoring_aware+'.csv')
    operation_visualization_path = os.path.join(operation_dir, filename_op_authoring_aware+'.html')
    
    return xlsx_path, operation_editable_path, operation_authoring_aware_path, operation_visualization_path

def process_xlsx_file(xlsx_path, operation_database_path):
    """Process XLSX file conversion if it exists."""
    if os.path.exists(xlsx_path):
        print(f"Found XLSX file: {xlsx_path}")
        convert_xlsx_to_csv(xlsx_path, operation_database_path)
    else:
        print(f"XLSX file not found: {xlsx_path}")

def load_and_filter_data(operation_database_path, filtered_csv_path):
    """Load CSV data and apply filtering."""
    sample_data = transform_csv_to_list(operation_database_path)
    sample_df = pd.DataFrame(sample_data, columns=["Component", "Operation", "Scope", "Description"])

    # If needed, filter to the focused operators
    # excluded_components = ["ROOF", "WINDOW", "COLUMN", "SLAB"]

    excluded_components = []
    filtered_df = sample_df[
        (~sample_df['Description'].str.strip().str.lower().isin(['none'])) &
        (~sample_df['Component'].isin(excluded_components))
    ]
    filtered_df.to_csv(filtered_csv_path, index=False, encoding='utf-8-sig')
    
    return sample_df

def create_visualization(sample_df, operation_visualization_path):
    """
    Create and save the visualization in both HTML and PDF formats.
    
    Args:
        sample_df: DataFrame containing the visualization data
        operation_visualization_path: Path where to save the visualization
    """
    
    # visualize the operators
    operator_visualier = RevisionOperatorVisualier()
    operator_visualier.set_data(sample_df)
    operator_visualier.visualization(
        output_path=operation_visualization_path, 
        multi_column_per_cell=True,
        show_plot=False,
    )

def generate_env_from_csv(csv_path, env_output_path):
    """
    Generate operators.env file from CSV data.
    
    Args:
        csv_path: Path to the CSV file containing operator data
        env_output_path: Path where the .env file should be created
    
    Returns:
        bool: True if successful, False otherwise
    """
    try:
        # Read CSV file
        df = pd.read_csv(csv_path)
        
        # Convert DataFrame rows to the format expected by prompts.py
        # Each row becomes: "Component | Operation | Scope | Description"
        formatted_entries = []
        
        for _, row in df.iterrows():
            component = row['Component']
            operation = row['Operation']
            scope = row['Scope']
            description = row['Description']
            
            # Create the formatted entry
            formatted_entry = f"{component} | {operation} | {scope} | {description}"
            formatted_entries.append(formatted_entry)
        
        # Convert to JSON array format for .env file
        json_array = json.dumps(formatted_entries)
        env_content = f"VALID_OPERATORS_COMBINATIONS={json_array}"
        
        # Write to .env file
        with open(env_output_path, 'w', encoding='utf-8') as f:
            f.write(env_content)
        
        print(f"Successfully generated {env_output_path} from {csv_path}")
        print("{}{}{} operator combinations are generated.".format(
            RED, len(formatted_entries), RESET
        ))
        return True
        
    except FileNotFoundError:
        print(f"CSV file not found: {csv_path}")
        return False
    except Exception as e:
        print(f"Error generating .env file: {str(e)}")
        return False

def generate_env_from_csv_auto(csv_path, env_output_path):
    """
    Automatically generate operators.env from the authoring aware CSV file.
    Uses the project structure to find the correct paths.
    """
    try:
        # Check if CSV exists
        if not os.path.exists(csv_path):
            print(f"CSV file not found: {csv_path}")
            return False
        
        # Generate the .env file
        success = generate_env_from_csv(csv_path, env_output_path)
        
        if success:
            print(f"You can now reload prompts.py to use the updated operators")
            print(f"The .env file will be automatically loaded when prompts.py is imported")
        
        return success
        
    except Exception as e:
        print(f"Error in auto generation: {str(e)}")
        return False

# SAVE for future reference.
# def generate_authoring_parameter_maps():
#     """
#     sdsdsd
#     """

def main(base_dir=None):
    
    print_step()
    
    # Use the project root and the operation database directory
    project_root = get_project_root()
    operation_dir = os.path.join(project_root, 'Interfaces', 'databases', 'operation')
    
    # Get all file paths
    xlsx_path, operation_editable_path, operation_authoring_aware_path, operation_visualization_path = get_operation_paths(operation_dir)
    
    # Process XLSX file
    process_xlsx_file(xlsx_path, operation_editable_path)
    
    # Load and filter data
    sample_df = load_and_filter_data(operation_editable_path, operation_authoring_aware_path)
    
    # Create visualization (will generate both HTML and PDF)
    create_visualization(sample_df, operation_visualization_path)
    
    # ----------------------------------------------------------------------------------
    # Generate operators.env file automatically when CSV is created/updated
    env_output_path = os.path.join(project_root, "operators.env")

    success_env_operators = generate_env_from_csv_auto(csv_path=operation_authoring_aware_path, env_output_path=env_output_path)
    if success_env_operators:
        print("Successfully generated operators.env!")
    else:
        print("Failed to generate operators.env")
        
if __name__ == "__main__":

    main()
