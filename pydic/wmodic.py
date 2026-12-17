"""
Created on Tue Nov 10 13:12:07 2026

@author: gibies
"""
import sys
import os
CURR_PATH=os.path.dirname(os.path.abspath(__file__))
PKGHOME=os.path.dirname(CURR_PATH)
OBSLIB=os.environ.get('OBSLIB',PKGHOME+"/pylib")
sys.path.append(OBSLIB)
OBSDIC=os.environ.get('OBSDIC',PKGHOME+"/pydic")
sys.path.append(OBSDIC)
OBSNML=os.environ.get('OBSNML',PKGHOME+"/nml")
sys.path.append(OBSNML)

import obslib
wmo_seq_file=os.path.join(OBSNML,"wmo_bufr_seq_index.yaml")


def generate_elist(descriptors):
    print(f"Extracted descriptors: {descriptors}")
    seq_dict = obslib.load_yaml_to_dic(wmo_seq_file,"sequence_descriptors")
    if hasattr(descriptors, "__iter__") and not isinstance(descriptors, (str, bytes)):
        desc_list = [int(d) for d in descriptors]
        elist = []
        for d in desc_list:
            if (str(d) in seq_dict and str(seq_dict[str(d)].get("obstype", "")).lower() == "element"):
                eleindx=seq_dict[str(d)].get("elemlist_key")
                print(d,eleindx)
                elist.append(eleindx)
        print(elist)
        return elist
    else:
        return None


def get_subtype_info_from_descriptor(descriptors):
    """
    Retrieves subtype code, subtype name, and element list key
    for a given descriptor or list/array of descriptors from the YAML index as a dictionary.
    """
    #if wmo_seq_file is None:
    #    wmo_seq_file = os.path.join(OBSNML, "wmo_bufr_seq_index.yaml")
    #elif not wmo_seq_file.endswith(".yaml") and not wmo_seq_file.endswith(".yml"):
    #    wmo_seq_file = f"{wmo_seq_file}.yaml"

    seq_dict = obslib.load_yaml_to_dic(wmo_seq_file,"sequence_descriptors")

    if hasattr(descriptors, "__iter__") and not isinstance(descriptors, (str, bytes)):
        desc_list = [int(d) for d in descriptors]
    else:
        desc_list = [int(descriptors)]
    if len(desc_list) == 1:
        filteredlist = desc_list
    else:
        filteredlist=[]
        for d in desc_list:
            if (
            str(d) in seq_dict 
            and str(seq_dict[str(d)].get("obstype", "")).lower() != "metadata"
            and str(seq_dict[str(d)].get("obstype", "")).lower() != "element"
            ):
                filteredlist.append(d)
        # Fallback to full list if filtering eliminated everything
        if not filteredlist:
            filteredlist = desc_list
    #print(filteredlist)
    for desc in filteredlist:
        #print("Checking descriptor:", desc)
        # Match keys reliably
        for k, info in seq_dict.items():
            if int(k) == int(desc):
                # print(info)
                # If the YAML stores info as a dictionary (structured format)
                if isinstance(info, dict):
                    obstype_val = info.get("obstype")
                    # If it's metadata and we have other descriptors, continue
                    if obstype_val.lower() == "metadata" and len(filteredlist) > 1:
                        continue
                    return {
                        "obstype": info.get("obstype"),
                        "subtype_code": info.get("subtype_code"),
                        "subtype_name": info.get("subtype_name"),
                        "elemlist_key": info.get("elemlist_key")
                    }
    elist=generate_elist(descriptors)
    print(elist)
    if elist is not None:
        return {
                "elemlist_key": elist
                }
    raise KeyError(
        f"None of the descriptors in the sequence {desc_list} is registered in WMO descriptor YAML index ({wmo_seq_file})."
    )
    return None

def get_t1t2_list_by_obstype(target_obstype):
    """
    Extracts a list of unique T1T2 bulletin codes associated with a specific obstype
    from the wmo_bufr_seq_index.yaml configuration file.

    Parameters:
        yaml_path (str): Path to the wmo_bufr_seq_index.yaml file.
        target_obstype (str): The observation type to filter by (e.g., 'surface', 'aircraft', 'sonde').

    Returns:
        list: A list of unique T1T2 string identifiers matching the obstype.
    """
    #if not os.path.exists(yaml_path):
    #    raise FileNotFoundError(f"YAML index file not found: {yaml_path}")
    #
    #with open(yaml_path, "r") as f:
    #    config = yaml.safe_load(f)

    seq_dict = obslib.load_yaml_to_dic(wmo_seq_file,"sequence_descriptors")
    t1t2_set = set()

    target_lower = str(target_obstype).strip().lower()

    for desc_id, info in seq_dict.items():
        obstype_val = str(info.get("obstype", "")).strip().lower()
        
        # Match the target observation type
        if obstype_val == target_lower:
            t1t2_codes = info.get("t1t2", [])
            if isinstance(t1t2_codes, list):
                for code in t1t2_codes:
                    if code:
                        t1t2_set.add(code)
            elif isinstance(t1t2_codes, str) and t1t2_codes:
                t1t2_set.add(t1t2_codes)

    return sorted(list(t1t2_set))
