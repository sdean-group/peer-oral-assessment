"""
Send each student their peer feedback, as a file attached to a private comment
on a Canvas assignment. See README.md.
"""
import re
import csv
import requests
from pathlib import Path

# ==========================================
# CONFIGURATION
# ==========================================
CANVAS_URL = "https://canvas.example.edu"   # <-- your institution's Canvas address
COURSE_ID = "YOUR_COURSE_ID"                # <-- the number in your course's web address
TOKEN_FILE = Path("token.txt")              # holds your Canvas access token. Never share or commit it.

FEEDBACK_DIR = Path("./feedback_files")   # folder containing netid-hwN.txt files

# Optional: homework number (the N in "netid-hwN.txt") -> existing Canvas assignment ID.
# Any HW number not listed here gets a Canvas assignment named FEEDBACK_ASSIGNMENT_NAME,
# created automatically (or reused if one with that exact name already exists).
ASSIGNMENT_IDS = {}
FEEDBACK_ASSIGNMENT_NAME = "Peer Feedback HW{n}"

COMMENT_TEXT = "Your peer feedback for HW{n} is attached."

DRY_RUN = True   # True = only report what would be sent; set False to actually send
SENT_LOG = Path("./feedback_sent_log.csv")   # makes re-runs skip already-sent files

FILENAME_RE = re.compile(r'^(?P<netid>[a-z0-9._-]+?)[-_ ](?:hw|pset)(?P<n>\d+)\.txt$', re.IGNORECASE)
def assignment_name(n):
    return FEEDBACK_ASSIGNMENT_NAME.format(n=n)

def comment_text(n):
    return COMMENT_TEXT.format(n=n)

API = f"{CANVAS_URL.rstrip('/')}/api/v1"
HEADERS = {"Accept": "application/json"}   # main() adds the token

# ==========================================
# CANVAS HELPERS
# ==========================================
def get_all_pages(url, params=None):
    """GET a paginated Canvas list endpoint and return every item."""
    results = []
    while url:
        resp = requests.get(url, headers=HEADERS, params=params)
        resp.raise_for_status()
        results.extend(resp.json())
        url = resp.links.get("next", {}).get("url")
        params = None  # the "next" URL already carries the query string
    return results

def load_student_ids():
    """
    Returns {netid: canvas_user_id} for every student in the course.
    Exact matches only: a file is never sent to a "closest" search result.
    """
    users = get_all_pages(
        f"{API}/courses/{COURSE_ID}/users",
        params={"enrollment_type[]": "student", "include[]": ["email"], "per_page": 100},
    )
    id_map = {}
    for key in ("login_id", "sis_user_id"):
        for u in users:
            val = (u.get(key) or "").strip().lower()
            if val:
                id_map.setdefault(val, u["id"])
                id_map.setdefault(val.split("@")[0], u["id"])
    # Use the email only for students whose IDs are not visible to this token, and
    # never let it override an ID, since a personal address may match another NetID.
    for u in users:
        email = (u.get("email") or "").strip().lower()
        if email and not u.get("login_id") and not u.get("sis_user_id"):
            id_map.setdefault(email.split("@")[0], u["id"])
    return id_map

def find_or_create_assignment(n):
    """
    Returns (assignment_id, created) for the feedback assignment for homework n.
    Reuses an assignment with the exact name if one exists, so re-runs don't make duplicates.
    In a dry run nothing is created and assignment_id is None.
    """
    name = assignment_name(n)
    existing = get_all_pages(
        f"{API}/courses/{COURSE_ID}/assignments",
        params={"search_term": name, "per_page": 100},
    )
    for a in existing:
        if a["name"] == name:
            return str(a["id"]), False

    if DRY_RUN:
        return None, True

    resp = requests.post(
        f"{API}/courses/{COURSE_ID}/assignments",
        headers=HEADERS,
        data={
            "assignment[name]": name,
            "assignment[submission_types][]": "none",
            "assignment[grading_type]": "not_graded",
            "assignment[omit_from_final_grade]": "true",
            "assignment[published]": "true",
            "assignment[description]": f"{comment_text(n)} You'll find it as a comment on this assignment.",
        },
    )
    resp.raise_for_status()
    return str(resp.json()["id"]), True

def upload_comment_file(assignment_id, user_id, path):
    """Uploads a file to be attached to a submission comment. Returns the Canvas file ID."""
    init = requests.post(
        f"{API}/courses/{COURSE_ID}/assignments/{assignment_id}/submissions/{user_id}/comments/files",
        headers=HEADERS,
        data={"name": path.name, "size": path.stat().st_size, "content_type": "text/plain"},
    )
    init.raise_for_status()
    info = init.json()

    with open(path, "rb") as f:
        up = requests.post(
            info["upload_url"],
            data=info.get("upload_params", {}),
            files={"file": (path.name, f, "text/plain")},
            allow_redirects=False,
        )

    if up.status_code in (301, 302, 303, 307, 308):
        confirm = requests.get(up.headers["Location"], headers=HEADERS)
        confirm.raise_for_status()
        return confirm.json()["id"]
    up.raise_for_status()
    return up.json()["id"]

def post_comment_with_file(assignment_id, user_id, file_id, text):
    """Adds a submission comment (visible only to that student and instructors) with the file attached."""
    resp = requests.put(
        f"{API}/courses/{COURSE_ID}/assignments/{assignment_id}/submissions/{user_id}",
        headers=HEADERS,
        data={"comment[text_comment]": text, "comment[file_ids][]": file_id},
    )
    resp.raise_for_status()

# ==========================================
# SENT LOG (prevents duplicate comments on re-run)
# ==========================================
def load_sent():
    if not SENT_LOG.exists():
        return set()
    with open(SENT_LOG, newline="") as f:
        return {(r["netid"], r["hw"]) for r in csv.DictReader(f)}

def record_sent(netid, n, file_id):
    is_new = not SENT_LOG.exists()
    with open(SENT_LOG, "a", newline="") as f:
        w = csv.writer(f)
        if is_new:
            w.writerow(["netid", "hw", "file_id"])
        w.writerow([netid, n, file_id])

# ==========================================
# MAIN
# ==========================================
def main():
    if not FEEDBACK_DIR.exists():
        raise FileNotFoundError(f"Directory '{FEEDBACK_DIR}' not found.")
    if not TOKEN_FILE.exists():
        raise FileNotFoundError(f"'{TOKEN_FILE}' not found. See README.md for the setup steps.")
    HEADERS["Authorization"] = f"Bearer {TOKEN_FILE.read_text().strip()}"

    parsed, bad_names = [], []
    all_files = sorted(p for p in FEEDBACK_DIR.rglob("*") if p.is_file())
    for p in all_files:
        if p.suffix.lower() != ".txt":
            continue
        m = FILENAME_RE.match(p.name)
        if m:
            parsed.append((m["netid"].strip().lower(), int(m["n"]), p))
        else:
            bad_names.append(p.name)

    if not parsed:
        print("\n[DIAGNOSTIC] No 'netid-hwN.txt' files found.")
        print(f"  Looking in (absolute path): {FEEDBACK_DIR.resolve()}")
        print(f"  Files found there, including subfolders: {len(all_files)}")
        for p in all_files[:15]:
            print(f"    • {p.relative_to(FEEDBACK_DIR)}")
        if len(all_files) > 15:
            print(f"    ... and {len(all_files) - 15} more")
        return

    needed = sorted({n for _, n, _ in parsed})

    print("\n" + "=" * 70)
    print(f" FEEDBACK DISTRIBUTION {'(DRY RUN)' if DRY_RUN else ''}")
    print("=" * 70)
    print(f"Found {len(parsed)} feedback file(s) for HW {', '.join(map(str, needed))} in '{FEEDBACK_DIR}'.")

    resolved_ids = {}
    for n in needed:
        name = assignment_name(n)
        given = str(ASSIGNMENT_IDS.get(n, ""))
        if given.isdigit():
            resolved_ids[n] = given
            print(f"Using configured assignment ID {given} for '{name}'.")
            continue
        assignment_id, created = find_or_create_assignment(n)
        if assignment_id is None:
            print(f"[dry run] Would create assignment '{name}'.")
        elif created:
            print(f"Created assignment '{name}' (ID {assignment_id}).")
        else:
            print(f"Using existing assignment '{name}' (ID {assignment_id}).")
        resolved_ids[n] = assignment_id

    student_ids = load_student_ids()
    print(f"Loaded {len(student_ids)} student identifiers from Canvas.\n")

    sent = load_sent()
    unmatched, skipped, failed, ok = [], [], [], 0

    for netid, n, path in parsed:
        if (netid, str(n)) in sent:
            skipped.append(path.name)
            continue

        user_id = student_ids.get(netid)
        if user_id is None:
            unmatched.append(path.name)
            continue

        assignment_id = resolved_ids[n]
        if DRY_RUN:
            print(f"  [dry run] {path.name} -> '{netid}' (Canvas ID {user_id}), "
                  f"assignment {assignment_id or '(new)'}")
            ok += 1
            continue

        try:
            file_id = upload_comment_file(assignment_id, user_id, path)
            post_comment_with_file(assignment_id, user_id, file_id, comment_text(n))
            record_sent(netid, n, file_id)
            print(f"  ^ Sent {path.name} -> '{netid}' (Canvas ID {user_id})")
            ok += 1
        except requests.RequestException as e:
            detail = e.response.text[:200] if e.response is not None else ""
            print(f"  ! [ERROR] {path.name}: {e} {detail}")
            failed.append(path.name)

    print("\n" + "-" * 70)
    print(f"{'Would send' if DRY_RUN else 'Sent'}: {ok}")
    if skipped:
        print(f"Skipped (already in '{SENT_LOG}'): {len(skipped)}")
    if unmatched:
        print(f"[UNMATCHED] No Canvas student with this NetID ({len(unmatched)}):")
        for name in unmatched:
            print(f"    • {name}")
    if bad_names:
        print(f"[IGNORED] Filenames not matching 'netid-hwN.txt' ({len(bad_names)}):")
        for name in bad_names:
            print(f"    • {name}")
    if failed:
        print(f"[FAILED] ({len(failed)}):")
        for name in failed:
            print(f"    • {name}")
    print("=" * 70 + "\n")

if __name__ == "__main__":
    main()