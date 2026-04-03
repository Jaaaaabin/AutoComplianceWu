from pathlib import Path
from collections import defaultdict
import os
import re
import ast
import json
import uuid
import zipfile
import shutil
import string
import xml.dom.minidom as minidom
import pandas as pd
import ifcopenshell
from typing import List, Dict, Any, Optional, Tuple
from Interfaces.utils import get_project_root, str_to_float

class Topic:

    def __init__(self, topic_id, directory=None, description=None):
        
        self.directory = directory
        self.path = Path(directory)/topic_id if directory else None
        self.description = description
        self.id = topic_id
        self.title = None
        self.description = None
        self.author = None
        self.snapshot = None

        self.ifc_guids = []
        
        if self.description is None:
            self._extract_topic_data()
    
    def _extract_topic_data(self):

        if self.path:

            markup = minidom.parse(str(self.path/'markup.bcf'))
            self.title = markup.getElementsByTagName('Title')[0].childNodes[0].nodeValue
            self.title = string.capwords(self.title, sep=None) # Capitalize all the words in the title.

            self.description = markup.getElementsByTagName('Description')[0].childNodes[0].nodeValue if markup.getElementsByTagName('Description')[0].childNodes else '' # in case there's no description.
            self.author = markup.getElementsByTagName('CreationAuthor')[0].childNodes[0].nodeValue
            self.snapshot = self.path/markup.getElementsByTagName('Snapshot')[0].childNodes[0].nodeValue

            # Get the referenced ifc guids
            viewpoint_xml = minidom.parse(str(self.path/'viewpoint.bcfv'))
            components = viewpoint_xml.getElementsByTagName('Component')

            for component in components:
                guid = component.getAttribute('IfcGuid')
                self.ifc_guids.append(guid)

    def __repr__(self) -> str:
        return  "Topic ID: {}\nTitle: {}\nDescription: {}\nAuthor: {}\n\n".format(
            self.id, self.title, self.description, self.author
        )

class ComplianceIssue():
    
    def __init__(self, id: str, description: str, ifc_guids):
        
        self.id = id
        self.description = description
        self.ifc_guids = ifc_guids

        # Additional attributes specific to ComplianceIssue
        self.info_issue = {
            "regulation_clause": str(),
            "core_component_type": str(),
            "core_component_type_number": str(),
            "core_component_GUID": str(),
            "checking_variable_name": str(),
            "checking_variable_unit": str(),
            "required_variable_value": str(), 
            "actual_variable_value": str(),
            "bcf_id": str(),
            "other_component_GUID": list(), 
            #we use this to store the ifcguids from the viewpoint file.
        }
    
    def disassemble_prompt_response_to_issue_parts(
        self, 
        details_string: str):
        
        details_dic_cleaned = re.sub(r"```(?:python)?\n|\n```", "", details_string).strip()
        
        try:
            # Parse string into dictionary
            details_dict = ast.literal_eval(details_dic_cleaned)
            
            # Update self.info_issue with parsed values
            for key in self.info_issue.keys():
                if key in details_dict:
                    self.info_issue[key] = details_dict[key]

        except (SyntaxError, ValueError) as e:
            print(f"Error parsing string: {e}")

class IfcInfoProvider:

    def __init__(self, ifc_file_path, read='triangle'):
        
        self.ifc_file_path = ifc_file_path  # Store path instead of loading file
        self.ifc_model = None  # Lazy loading placeholder
        self.type_geo = read

    def _load_ifc_model(self):
        """
        Loads the IFC model only when needed.
        This enables the deep copy of the initialized model.
        """
        if self.ifc_model is None:
            self.ifc_model = ifcopenshell.open(self.ifc_file_path)
        
    def _match_by_name(
        self, collection_elements: dict, attribute_target: str) -> str:
        """Matches an element by its Name or LongName attribute."""
        
        target = str(attribute_target).lower()
        for guid, element in collection_elements.items():
            element_name = getattr(element, "Name", None)
            element_name_long = getattr(element, "LongName", None)
            if element_name is None and element_name_long is None:
                continue  # sanity check: skip if both are None, fall through to next mechanism
            if target == (element_name or "").lower() or target == (element_name_long or "").lower():
                return guid
        return ''

    def _match_by_ifcspace(
        self, collection_elements: dict) -> str:
        
        """Fallback: returns the GUID of the first IfcSpace found in the collection."""
        for guid, element in collection_elements.items():
            if element.is_a("IfcSpace"):
                return guid
        return ''

    def filter_space_guids(self, ifc_guids: list) -> list:
        """Return only the GUIDs that correspond to IfcSpace elements."""
        self._load_ifc_model()
        return [g for g in ifc_guids if (el := self.ifc_model.by_guid(g)) and el.is_a("IfcSpace")]

    def match_objects(self, ifc_guids: list, attribute_target, verbose=False):

        self._load_ifc_model()  # Load IFC model only when accessing entities
        self.collection_elements = {}

        for guid in ifc_guids:
            element = self.ifc_model.by_guid(guid)
            if element:
                self.collection_elements[guid] = element

        # 1st mechanism: match by Name / LongName
        matched_guid = self._match_by_name(self.collection_elements, attribute_target)
        if verbose:
            print("*" * 80)
            print(f"[match_by_name] target={attribute_target!r} -> {matched_guid}")

        # 2nd mechanism (fallback): if name matching failed, try matching by IfcSpace type
        if not matched_guid:
            matched_guid = self._match_by_ifcspace(self.collection_elements)
            if verbose:
                print(f"[match_by_ifcspace] -> {matched_guid}")
                print("*" * 80)

        return matched_guid

class BcfExtractor:

    def __init__(self, zip_file_path):
        """
        Initializes the BcfExtractor with the given zip file path.
        Args:
            zip_file_path (str): The path to the BCF zip file.
        Raises:
            ValueError: If the provided zip_file_path is None.
        Attributes:
            path (str): The path to the BCF zip file.
            extract_path (str): The path where the BCF zip file will be extracted.
            topics (list[Topic]): A list of Topic objects extracted from the BCF zip file.
        """
        
        self.path = zip_file_path
        if self.path is None:
            raise ValueError(f"The 'self.path' is 'None', please make sure it is properly initialized.")

        # unzip the bcfzip file.
        self.extract_path = self._create_extraction_path()
        self._extract_bcfzip()
        
        # extract the topics from the bcfzip.
        self.topics: list[Topic] = []
        self._create_topics()
        self._sort_topics_alphabetically()

        # # copy the snapshots to a new temporary directory.
        # self._copy_snapshots()
    
    def _create_extraction_path(self):    
        """
        Creates a unique temporary extraction directory to avoid conflicts.
        """
        
        temp_base = Path(self.path).parent.parent / "temp"
        temp_base.mkdir(parents=True, exist_ok=True)
        
        # Create a unique subdirectory
        extraction_path = temp_base / str(uuid.uuid4())
        extraction_path.mkdir(parents=True, exist_ok=True)

        return extraction_path
        
    def _extract_bcfzip(self):
        """
        Extracts the contents of a BCFZIP file to a specified directory.

        This method opens the BCFZIP file located at `self.path` and extracts all
        its contents to the directory specified by `self.extract_path`.

        Raises:
            zipfile.BadZipFile: If the file is not a zip file or it is corrupted.
            FileNotFoundError: If the file specified by `self.path` does not exist.
            PermissionError: If there are permission issues accessing the file or the extraction path.
        """
        with zipfile.ZipFile(self.path, 'r') as zip:
            zip.extractall(self.extract_path)
    
    def _create_topics(self):
        """
        Creates topics by iterating through the files in the extract_path directory.
        
        This method skips the 'bcf.version' file and appends a new Topic object to the 
        topics list for each valid topic_id found in the directory.
        """
        for topic_id in os.listdir(self.extract_path):
            if topic_id == 'bcf.version':
                continue # skip the additional bcf.version file.
            self.topics.append(Topic(topic_id, self.extract_path))
    
    def _sort_topics_alphabetically(self):
        self.topics.sort(key = lambda x: x.title)

    def _copy_snapshots(self):
        
        snapshot_collection_path = Path(self.path).parent.parent / "temp-snapshots"
        
        # If the directory exists, remove all its contents
        if snapshot_collection_path.exists():
            shutil.rmtree(snapshot_collection_path)  # Delete the folder and all contents
        
        snapshot_collection_path.mkdir(parents=True, exist_ok=True)  # Recreate the folder

        destination = Path(snapshot_collection_path)
        destination.mkdir(parents=True, exist_ok=True)

        for topic in self.topics:
            if topic.snapshot and topic.snapshot.exists():
                shutil.copy(topic.snapshot, destination / f"{topic.id}.png")

    def drop_topics_by_description_key(self, description):
        self.topics = [topic for topic in self.topics if description not in topic.description]
    
class BcfAnalyzer:
    
    def __init__(self, bcf_extractor):
        """
        Analyzes and organizes topics extracted from a BCF file.
        
        Args:
            bcf_extractor (BcfExtractor): An instance of BcfExtractor containing extracted topics.
        """
        self.path = bcf_extractor.path
        self.topics = bcf_extractor.topics
        self.ifcguid_mapping = defaultdict(list)
        self.description_mapping = defaultdict(list)
        
        self._classify_topics()
        self._summarize_topics()

    def _extract_description_identifier(self, description):

        return description.split(".")[0].strip() if description else "Unknown"
    
    def _classify_topics(self):

        for topic in self.topics:
            for guid in topic.ifc_guids:
                self.ifcguid_mapping[guid].append(topic)
            
            desc_id = self._extract_description_identifier(topic.description)
            if desc_id:
                self.description_mapping[desc_id].append(topic)
    
    def _summarize_topics(self):

        self.topic_summary = {
            "ifcguid": pd.DataFrame([
                {"ifc guid": guid, "number of issues": len(topics), "related topics": ", ".join(t.title for t in topics)}
                for guid, topics in self.ifcguid_mapping.items()
            ]),
            "description": pd.DataFrame([
                {"description identifier": desc, "number of issues": len(topics), "related topics": ", ".join(t.title for t in topics)}
                for desc, topics in self.description_mapping.items()
            ])
        }

    def _get_topics_by_ifcguid(self, guid):
        """
        Retrieves topics associated with a specific IFC GUID.
        """
        return self.ifcguid_mapping.get(guid, [])
    
    def _get_topics_by_description(self, description):
        """
        Retrieves topics associated with a specific description identifier.
        """
        return self.description_mapping.get(self._extract_description_identifier(description), [])
    
    def organize_bcf_topics_via_rule_keys(self, rule_keys:list):
        """ Filters topics whose description identifier matches any of the given rule keys. """

        topic_by_description = self.topic_summary.get("description", pd.DataFrame()) if isinstance(self.topic_summary, dict) else pd.DataFrame()

        if topic_by_description.empty or "description identifier" not in topic_by_description:
            print("No BCF topics found (topic_summary['description'] is missing or invalid).")
            self.prioritized_topics = []
            return

        # Filter description identifiers that match any rule key
        related_topic_descriptions = [
            row["description identifier"]
            for _, row in topic_by_description.iterrows()
            if any(rule_k in row["description identifier"] for rule_k in rule_keys)
        ]

        # Get topics related to the matching descriptions
        flatten = lambda lst: [item for sublist in lst for item in sublist]
        self.prioritized_topics = [self._get_topics_by_description(related_topic) for related_topic in related_topic_descriptions]
        self.prioritized_topics = flatten(self.prioritized_topics)

        if not self.prioritized_topics:
            print("No matching BCF topics found for the given rule keys.")

        # Solibri reminder: 
        # Solibri Autorun make presentation but not for every element.
        # using Autorun "maxsnapshotsincategory", please check out the Autorun Documentation assuming 
        # your ruleset categories are setup the way you want, you can set a high limit to the category to 
        # force autorun to generate a presentation slide on each issue.
        # <autocomment zoom="TRUE" maxsnapshotsincategory="1000"/> would probably give you plenty
        # https://society.solibri.com/topic/1958/solibri-autorun-make-presentation-but-not-for-every-element/2