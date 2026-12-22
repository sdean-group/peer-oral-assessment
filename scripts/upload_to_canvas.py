"""
Create Canvas groups from the output of make_groups.py, and upload each
group's submissions to its own group files. See README.md.
"""
import os
import csv
import requests
from pathlib import Path

# ==========================================
# CONFIGURATION
# ==========================================
CANVAS_URL = "https://canvas.example.edu"   # <-- your institution's Canvas address
COURSE_ID = "YOUR_COURSE_ID"                # <-- the number in your course's web address
TOKEN_FILE = "token.txt"                    # holds your Canvas access token. Never share or commit it.

ASSIGNMENT_NUMBERS = [1, 2]   # <-- keep in sync with the grouping script

GROUP_CATEGORY_NAME = f"Peer Assessment Groups - {'&'.join(map(str, ASSIGNMENT_NUMBERS))}"
_RUN_TAG = '_'.join(f'HW{n}' for n in ASSIGNMENT_NUMBERS)
GROUPS_DIR = Path(f"./peer_feedback_groups_{_RUN_TAG}")
GROUP_LIST = Path(f"./debug_output_{_RUN_TAG}/groups.csv")

# ==========================================
# CANVAS REST API HELPER CLASS
# ==========================================
class CanvasAPIClient:
    """Helper class to interact with Canvas REST API using raw requests."""
    def __init__(self, base_url, token):
        self.base_url = base_url.rstrip('/')
        self.headers = {
            "Authorization": f"Bearer {token}",
            "Accept": "application/json"
        }

    def get_user_by_sis_id(self, course_id, netid):
        """
        Looks up a Canvas User ID by NetID / SIS User ID.
        Only accepts an exact match, since Canvas search also returns similar names
        and a wrong match would share submissions with the wrong student.
        """
        url = f"{self.base_url}/api/v1/courses/{course_id}/users"
        params = {"search_term": netid, "per_page": 100}
        resp = requests.get(url, headers=self.headers, params=params)
        resp.raise_for_status()
        for user in resp.json():
            login_id = (user.get('login_id') or '').lower()
            sis_id = (user.get('sis_user_id') or '').lower()
            if netid.lower() in (login_id, login_id.split('@')[0], sis_id):
                return user['id']
        return None

    def create_group_category(self, course_id, name):
        """Creates a Group Category (Group Set) in the course."""
        url = f"{self.base_url}/api/v1/courses/{course_id}/group_categories"
        payload = {"name": name}
        resp = requests.post(url, headers=self.headers, data=payload)
        resp.raise_for_status()
        return resp.json()

    def create_group(self, category_id, group_name):
        """Creates an individual group within a Group Category."""
        url = f"{self.base_url}/api/v1/group_categories/{category_id}/groups"
        payload = {"name": group_name}
        resp = requests.post(url, headers=self.headers, data=payload)
        resp.raise_for_status()
        return resp.json()

    def add_user_to_group(self, group_id, user_id):
        """Adds a student to a Canvas group."""
        url = f"{self.base_url}/api/v1/groups/{group_id}/memberships"
        payload = {"user_id": user_id}
        resp = requests.post(url, headers=self.headers, data=payload)
        resp.raise_for_status()
        return resp.json()

    def upload_file_to_group(self, group_id, file_path):
        """Uploads a file to a Canvas group's folder storage."""
        filename = Path(file_path).name
        file_size = os.path.getsize(file_path)

        # Step 1: Initiate upload with Canvas
        init_url = f"{self.base_url}/api/v1/groups/{group_id}/files"
        payload = {
            "name": filename,
            "size": file_size,
            "parent_folder_path": "/",
            "on_duplicate": "overwrite"
        }
        resp = requests.post(init_url, headers=self.headers, data=payload)
        resp.raise_for_status()
        upload_data = resp.json()

        # Step 2: Perform actual multipart upload to target upload URL
        upload_url = upload_data['upload_url']
        upload_params = upload_data.get('upload_params', {})
        
        with open(file_path, 'rb') as f:
            files = {'file': f}
            upload_resp = requests.post(upload_url, data=upload_params, files=files, allow_redirects=False)
        
        # Canvas file uploads may return 200 or 301/308 redirect
        if upload_resp.status_code in (200, 201):
            return upload_resp.json()
        elif upload_resp.status_code in (301, 302, 303, 307, 308):
            confirm_url = upload_resp.headers.get('Location')
            confirm_resp = requests.get(confirm_url, headers=self.headers)
            confirm_resp.raise_for_status()
            return confirm_resp.json()
        else:
            upload_resp.raise_for_status()

# ==========================================
# MAIN CANVAS WORKFLOW SCRIPT
# ==========================================
def load_group_members():
    """Reads {group name: [netids]} from the list written by make_groups.py."""
    members = {}
    with open(GROUP_LIST, newline='') as f:
        for row in csv.DictReader(f):
            members.setdefault(row['group'], []).append(row['netid'])
    return members

def run_canvas_automation():
    for path in (GROUPS_DIR, GROUP_LIST, Path(TOKEN_FILE)):
        if not path.exists():
            raise FileNotFoundError(f"'{path}' not found. See README.md for the setup steps.")

    client = CanvasAPIClient(CANVAS_URL, Path(TOKEN_FILE).read_text().strip())
    members = load_group_members()
    problems = []

    print(f"\n[1/3] Looking up {sum(map(len, members.values()))} students in Canvas...")
    canvas_ids = {netid: client.get_user_by_sis_id(COURSE_ID, netid)
                  for netids in members.values() for netid in netids}
    if not any(canvas_ids.values()):
        raise RuntimeError("No students matched, so nothing was created in Canvas. "
                           "Check that your token can see students' login or SIS IDs.")

    print(f"\n[2/3] Creating Canvas Group Set: '{GROUP_CATEGORY_NAME}'...")
    category_id = client.create_group_category(COURSE_ID, GROUP_CATEGORY_NAME)['id']

    print(f"\n[3/3] Creating {len(members)} groups and uploading submissions...")
    for group_name, netids in sorted(members.items()):
        group_id = client.create_group(category_id, group_name)['id']
        print(f"\n--- {group_name} (Canvas ID: {group_id}) ---")

        for netid in netids:
            if canvas_ids[netid] is None:
                problems.append(f"{group_name}: could not find '{netid}' in Canvas")
                continue
            try:
                client.add_user_to_group(group_id, canvas_ids[netid])
                print(f"    - Enrolled '{netid}'")
            except requests.RequestException as e:
                problems.append(f"{group_name}: could not enroll '{netid}': {e}")

        for pdf_file in sorted((GROUPS_DIR / group_name).glob("*.pdf")):
            try:
                client.upload_file_to_group(group_id, pdf_file)
                print(f"    ^ Uploaded '{pdf_file.name}'")
            except requests.RequestException as e:
                problems.append(f"{group_name}: could not upload '{pdf_file.name}': {e}")

    if problems:
        print(f"\n[WARNING] Finished with {len(problems)} problem(s) to fix by hand in Canvas:")
        for problem in problems:
            print(f"    ! {problem}")
    else:
        print("\nAll groups created and submissions uploaded.")

if __name__ == "__main__":
    run_canvas_automation()
