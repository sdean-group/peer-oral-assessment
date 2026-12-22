"""
Form random peer assessment groups from Gradescope exports.
Students who submitted together are never grouped together. See README.md.
"""
import re
import random
import shutil
import zipfile
import contextlib
import pandas as pd
from pathlib import Path

# ==========================================
# CONFIGURATION & PATHS
# ==========================================
ASSIGNMENT_NUMBERS = [1, 2]   # <-- change this each time: e.g. [1, 2] or [3]
SEED = None                   # set to a number to reproduce an earlier run

# Derived: {"HW3": "submissions3.zip", "HW4": "submissions4.zip"}
ASSIGNMENTS = {f"HW{n}": f"submissions{n}.zip" for n in ASSIGNMENT_NUMBERS}
ROSTER_FILE = "roster.csv"
RESOLUTION_KEY_FILE = "student_resolution_key.csv"

# Output folders are tagged with the assignments so a new run doesn't wipe an old one
_RUN_TAG = "_".join(ASSIGNMENTS)
OUTPUT_DIR = Path(f"./peer_feedback_groups_{_RUN_TAG}")
DEBUG_DIR = Path(f"./debug_output_{_RUN_TAG}")

# ==========================================
# LOAD RESOLUTION KEY
# ==========================================
def load_resolution_key(key_path):
    """
    Reads CSV with columns [id_from_gradescope, id_or_reason].
    Returns:
      - remap_dict: {gradescope_id_or_email: roster_netid}
      - drop_set: set(ids_or_emails_to_drop)
    """
    remap_dict = {}
    drop_set = set()

    if not Path(key_path).exists():
        print(f"[INFO] No '{key_path}' found. Proceeding without manual remapping/drop overrides.")
        return remap_dict, drop_set

    key_df = pd.read_csv(key_path)
    for _, row in key_df.iterrows():
        gs_id = str(row['id_from_gradescope']).strip().lower()
        val = str(row['id_or_reason']).strip().lower()

        if val == 'drop':
            drop_set.add(gs_id)
        else:
            remap_dict[gs_id] = val

    print(f"[KEY LOADED] Loaded {len(remap_dict)} remappings and {len(drop_set)} drops from '{key_path}'.")
    return remap_dict, drop_set

# ==========================================
# PARSER FOR GRADESCOPE ZIP
# ==========================================
def parse_gradescope_zip(zip_path, prefix, remap_dict, drop_set):
    file_map = {}
    conflicts = {}
    submitters = set()
    records = []

    if not Path(zip_path).exists():
        raise FileNotFoundError(f"Archive '{zip_path}' not found.")

    with zipfile.ZipFile(zip_path, 'r') as z:
        metadata_filename = None
        for name in z.namelist():
            if name.endswith("submission_metadata.yml"):
                metadata_filename = name
                break
        
        if not metadata_filename:
            raise FileNotFoundError(f"Could not locate 'submission_metadata.yml' in '{zip_path}'.")

        with z.open(metadata_filename) as f:
            content = f.read().decode('utf-8', errors='ignore')

    pdf_blocks = re.split(r'\n(?=[\w\-]+\.pdf:)', '\n' + content)

    for block in pdf_blocks:
        lines = block.strip().splitlines()
        if not lines:
            continue
        
        header_match = re.match(r'^([\w\-]+\.pdf):', lines[0].strip())
        if not header_match:
            continue
        
        pdf_filename = header_match.group(1)
        emails = [e.strip().lower() for e in re.findall(r':email:\s*(\S+)', block)]
        names = [n.strip() for n in re.findall(r':name:\s*(.+)', block)]
        sids = [s.strip("'\"") for s in re.findall(r':sid:\s*(\S+)', block)]

        group_netids = []
        for idx, email in enumerate(emails):
            if '@' in email:
                raw_netid = email.split('@')[0].strip().lower()
                
                # Check drop list
                if raw_netid in drop_set or email in drop_set:
                    continue

                # Apply remapping key to ensure official NetID is used across conflicts and matching
                resolved_netid = remap_dict.get(raw_netid, remap_dict.get(email, raw_netid))
                group_netids.append(resolved_netid)
                
                records.append({
                    'assignment': prefix,
                    'raw_netid': raw_netid,
                    'resolved_netid': resolved_netid,
                    'email': email,
                    'name': names[idx] if idx < len(names) else '',
                    'sid': sids[idx] if idx < len(sids) else '',
                    'submission_file': pdf_filename
                })

        # Register submission and co-submitter conflicts using resolved NetIDs
        for netid in group_netids:
            submitters.add(netid)
            file_map[netid] = pdf_filename
            
            if netid not in conflicts:
                conflicts[netid] = set()
            conflicts[netid].update(set(group_netids) - {netid})

    return file_map, conflicts, submitters, pd.DataFrame(records)

# ==========================================
# MULTI-ASSIGNMENT AUDIT & MATCHING POOL
# ==========================================
def process_assignments():
    DEBUG_DIR.mkdir(exist_ok=True)

    remap_dict, drop_set = load_resolution_key(RESOLUTION_KEY_FILE)

    labels = list(ASSIGNMENTS)
    maps, confs, subs = {}, {}, {}
    for label, zip_path in ASSIGNMENTS.items():
        maps[label], confs[label], subs[label], _ = parse_gradescope_zip(zip_path, label, remap_dict, drop_set)

    # Load Roster
    roster_df = pd.read_csv(ROSTER_FILE)
    roster_df['clean_netid'] = roster_df['NET ID'].astype(str).str.strip().str.lower()
    
    # Filter out students marked 'drop' directly by roster NetID or Gradescope ID
    roster_df = roster_df[~roster_df['clean_netid'].isin(drop_set)]
    active_roster_netids = set(roster_df['clean_netid'])

    all_submitters = set().union(*subs.values())
    
    # Audit Categorization
    unenrolled_submitters = all_submitters - active_roster_netids
    no_submission_students = active_roster_netids - all_submitters
    all_submitted_students = set.intersection(*subs.values()).intersection(active_roster_netids)

    # Students who submitted every other assignment but missed exactly this one
    # (only meaningful when running more than one assignment)
    missing_only = {}
    if len(labels) > 1:
        for label in labels:
            others = [subs[l] for l in labels if l != label]
            missing_only[label] = (set.intersection(*others) - subs[label]).intersection(active_roster_netids)

    # MATCHING POOL: All active roster students (including 0-submission students not dropped)
    # Sorted so that the same seed always gives the same groups
    eligible_netids = sorted(active_roster_netids)

    # Build Audit CSV Report
    report_rows = []
    for _, row in roster_df.iterrows():
        netid = row['clean_netid']
        submitted = {label: netid in subs[label] for label in labels}
        missing = [label for label in labels if not submitted[label]]

        if len(missing) == len(labels):
            status = "Enrolled - 0 Submissions (Matched)"
        elif missing:
            status = f"Missing {' & '.join(missing)} Only (Matched)"
        else:
            status = "Submitted All Assignments (Matched)"

        student_dict = row.to_dict()
        student_dict['AUDIT_STATUS'] = status
        student_dict['INCLUDED_IN_MATCHING'] = True
        for label in labels:
            student_dict[f'SUBMITTED_{label}'] = submitted[label]
        report_rows.append(student_dict)

    # Unenrolled submitters remaining after key resolution
    for netid in sorted(unenrolled_submitters):
        unmapped = {
            'NET ID': netid,
            'NAME': 'Unknown / Unmapped Submitter',
            'AUDIT_STATUS': "Submitted but Not Enrolled/Mapped (Excluded)",
            'INCLUDED_IN_MATCHING': False,
        }
        for label in labels:
            unmapped[f'SUBMITTED_{label}'] = netid in subs[label]
        report_rows.append(unmapped)

    report_df = pd.DataFrame(report_rows)
    report_csv_path = DEBUG_DIR / "flagged_students_report.csv"
    report_df.to_csv(report_csv_path, index=False)

    print("\n" + "="*70)
    print(f" ASSIGNMENT AUDIT REPORT ({', '.join(labels)})")
    print("="*70)
    print(f"Total Active Roster Students:               {len(active_roster_netids)}")
    print(f"  - Submitted ALL ({' + '.join(labels)}):".ljust(44) + f"{len(all_submitted_students)}")
    for label in missing_only:
        print(f"  - Missing {label} ONLY (Matched):".ljust(44) + f"{len(missing_only[label])}")
    print(f"  - 0 Submissions Found (FLAGGED & MATCHED): {len(no_submission_students)}")
    print(f"\nTotal Matching Pool (All Active Roster):   {len(eligible_netids)}")

    if no_submission_students:
        print(f"\n[FLAGGED] {len(no_submission_students)} enrolled student(s) with 0 submissions (MATCHED INTO GROUPS):")
        for netid in sorted(no_submission_students):
            print(f"    • {netid}")

    if unenrolled_submitters:
        print(f"\n[UNRESOLVED] {len(unenrolled_submitters)} submitter(s) not mapped to roster (EXCLUDED):")
        for netid in sorted(unenrolled_submitters):
            print(f"    • {netid}")

    print(f"\n[OUTPUT] Audit report written to: '{report_csv_path}'")
    print("="*70 + "\n")

    # Combine conflicts across all assignments
    combined_conflicts = {}
    eligible_set = set(eligible_netids)
    for netid in eligible_netids:
        combined = set().union(*(confs[label].get(netid, set()) for label in labels))
        combined_conflicts[netid] = combined.intersection(eligible_set)

    return maps, combined_conflicts, eligible_netids, subs

# ==========================================
# GROUP GENERATOR & FILE ORGANIZER
# ==========================================
def generate_valid_groups(eligible_netids, conflict_map, max_retries=3000):
    n = len(eligible_netids)
    if n == 0:
        raise ValueError("Cannot form groups: Matching pool is empty.")
    if n in (1, 2, 5):
        raise ValueError(f"Cannot split {n} student(s) into groups of 3 and 4.")

    num_groups_of_3 = (4 - (n % 4)) % 4
    num_groups_of_4 = (n - (3 * num_groups_of_3)) // 4
    target_sizes = [4] * num_groups_of_4 + [3] * num_groups_of_3

    for attempt in range(max_retries):
        pool = eligible_netids.copy()
        random.shuffle(pool)
        groups, success = [], True

        for size in target_sizes:
            group = []
            for _ in range(size):
                candidate = None
                for student in pool:
                    if all(student not in conflict_map[member] for member in group):
                        candidate = student
                        break
                
                if candidate is None:
                    success = False
                    break
                
                group.append(candidate)
                pool.remove(candidate)
            
            if not success:
                break
            groups.append(group)

        if success:
            print(f"Successfully matched {len(groups)} groups ({num_groups_of_4} of 4, {num_groups_of_3} of 3).")
            return groups

    raise RuntimeError("Could not find a valid grouping respecting co-submitter conflicts.")

def organize_group_folders(groups, maps):
    if OUTPUT_DIR.exists():
        shutil.rmtree(OUTPUT_DIR)
    OUTPUT_DIR.mkdir(parents=True)

    with contextlib.ExitStack() as stack:
        zips = {label: stack.enter_context(zipfile.ZipFile(ASSIGNMENTS[label], 'r')) for label in maps}
        idxs = {label: {Path(info.filename).name: info.filename for info in z.infolist()}
                for label, z in zips.items()}

        for group_idx, group in enumerate(groups, start=1):
            group_folder = OUTPUT_DIR / f"Group_{group_idx:02d}"
            group_folder.mkdir()

            copied_files = set()

            for netid in group:
                for label in maps:
                    pdf = maps[label].get(netid)
                    if pdf and pdf in idxs[label]:
                        dest_name = f"{netid}_{label}_{pdf}"
                        if dest_name not in copied_files:
                            with zips[label].open(idxs[label][pdf]) as src, open(group_folder / dest_name, "wb") as dst:
                                shutil.copyfileobj(src, dst)
                            copied_files.add(dest_name)

    print(f"All group folders populated in '{OUTPUT_DIR}'.")

def write_group_list(groups, subs):
    """List every student and their group, including students with no submission."""
    rows = [
        {'group': f"Group_{idx:02d}", 'netid': netid,
         **{f'submitted_{label}': netid in subs[label] for label in subs}}
        for idx, group in enumerate(groups, start=1) for netid in group
    ]
    path = DEBUG_DIR / "groups.csv"
    pd.DataFrame(rows).to_csv(path, index=False)
    print(f"Group list written to '{path}'.")

if __name__ == "__main__":
    seed = SEED if SEED is not None else random.randrange(10**6)
    random.seed(seed)
    print(f"Random seed: {seed}")

    maps, combined_conflicts, eligible_netids, subs = process_assignments()
    groups = generate_valid_groups(eligible_netids, combined_conflicts)
    organize_group_folders(groups, maps)
    write_group_list(groups, subs)
