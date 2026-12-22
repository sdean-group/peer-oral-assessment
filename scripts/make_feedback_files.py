"""
Turn Gradescope exports of the evaluation form into one feedback file per student,
ready for send_feedback.py. See README.md.
"""
import csv
import io
import difflib
import random
import re
import zipfile
from pathlib import Path

# ==========================================
# CONFIGURATION
# ==========================================
ASSIGNMENT_NUMBERS = [1, 2]    # <-- reads feedback1.zip, feedback2.zip (or .csv)
NAME_EVALUATORS = False        # True = show who wrote each comment
INCLUDE_DESIGNATION = True     # False = send only the written comments

# Optional: the list written by make_groups.py, e.g. "debug_output_HW1_HW2/groups.csv".
# If set, evaluations of someone outside the evaluator's group are held back for review.
GROUP_LIST = None

CORRECTIONS_FILE = Path("feedback_corrections.csv")   # optional, see README.md
FEEDBACK_DIR = Path("./feedback_files")
REPORT_DIR = Path("./feedback_reports")

# ==========================================
# READING THE INPUTS
# ==========================================
# What students type for an unused slot
EMPTY = {"n/a", "na", "none", "-"}

def clean_id(text):
    """'  AB123@school.edu ' -> 'ab123'"""
    return text.strip().lower().split("@")[0].strip()

def read_export(n):
    """Returns the rows of the Gradescope export for homework n."""
    for path in (Path(f"feedback{n}.zip"), Path(f"feedback{n}.csv")):
        if not path.exists():
            continue
        if path.suffix == ".csv":
            text = path.read_text(encoding="utf-8-sig")
        else:
            with zipfile.ZipFile(path) as z:
                names = [name for name in z.namelist() if name.endswith("submission_metadata.csv")]
                if not names:
                    raise FileNotFoundError(f"No 'submission_metadata.csv' in '{path}'.")
                text = z.read(names[0]).decode("utf-8-sig")
        return list(csv.DictReader(io.StringIO(text, newline="")))
    raise FileNotFoundError(f"'feedback{n}.zip' not found.")

def load_corrections():
    """Returns {(hw, evaluator, typed id): correct id, or 'drop'}."""
    if not CORRECTIONS_FILE.exists():
        return {}
    with open(CORRECTIONS_FILE, newline="", encoding="utf-8-sig") as f:
        return {(row["hw"].strip(), clean_id(row["evaluator"]), clean_id(row["typed_id"])): clean_id(row["correct_id"])
                for row in csv.DictReader(f)}

def load_groups():
    """Returns {netid: group name}, or None if no group list is set."""
    if GROUP_LIST is None:
        return None
    with open(GROUP_LIST, newline="", encoding="utf-8-sig") as f:
        return {clean_id(row["netid"]): row["group"] for row in csv.DictReader(f)}

# ==========================================
# COLLECTING THE EVALUATIONS
# ==========================================
def collect(n, rows, corrections, groups):
    """
    Returns ({student: [evaluation, ...]}, [problem, ...]).
    An ID which does not match the class is never guessed. It goes in the problems.
    """
    # The export lists the whole class, including students who did not submit the form
    names = {clean_id(row["Email"]): row["Name"] for row in rows if row["Email"].strip()}
    peers = sorted({int(m[1]) for col in rows[0] if (m := re.fullmatch(r"Question (\d+)\.4 Response", col))})
    if not peers:
        raise ValueError("No 'Question 1.4 Response' column. Does the form match materials/evaluation_form.md?")

    received, problems, seen = {}, [], set()
    for row in rows:
        evaluator = clean_id(row["Email"])
        for q in peers:
            typed, complete, designation, comment = (
                (row.get(f"Question {q}.{part} Response") or "").strip() for part in range(1, 5))
            peer = clean_id(typed)
            if not (typed or designation or comment) or (peer in EMPTY and peer not in names):
                continue   # an unused slot, e.g. in a group of three

            fixed = corrections.get((str(n), evaluator, peer))
            if fixed == "drop":
                continue
            peer = fixed or peer

            reason = None
            if peer not in names:
                by_name = [netid for netid, name in names.items() if name.strip().lower() == peer]
                close = by_name if len(by_name) == 1 else difflib.get_close_matches(peer, names, n=1)
                reason = "ID not in class" + (f" (closest: {close[0]})" if close else "")
            elif peer == evaluator:
                reason = "evaluated themselves"
            elif (evaluator, peer) in seen:
                reason = "evaluated the same student twice"
            elif groups is not None and groups.get(peer) != groups.get(evaluator):
                reason = "not in the same group"
            if reason:
                problems.append({"hw": n, "evaluator": evaluator, "typed_id": typed, "reason": reason})
                continue

            seen.add((evaluator, peer))
            received.setdefault(peer, []).append({
                "evaluator": names[evaluator], "complete": complete,
                "designation": designation, "comment": comment})
    return received, problems

# ==========================================
# WRITING THE OUTPUTS
# ==========================================
def write_feedback(n, received):
    for netid, evaluations in received.items():
        # Shuffled, since the export is in a fixed order which could reveal the evaluators
        evaluations = random.sample(evaluations, len(evaluations))
        parts = [f"Peer feedback for HW{n}\n"]
        for i, e in enumerate(evaluations, start=1):
            parts.append(f"\n===== {e['evaluator'] if NAME_EVALUATORS else f'Evaluator {i}'} =====\n")
            if INCLUDE_DESIGNATION:
                parts.append(f"Assessment: {e['designation'] or '(left blank)'}\n")
            parts.append(f"\n{e['comment'] or '(no comments)'}\n")
        (FEEDBACK_DIR / f"{netid}-hw{n}.txt").write_text("".join(parts), encoding="utf-8")

def summarize(n, rows, received):
    """One row per student, with a note for anything a TA should look at."""
    summary = []
    for row in rows:
        netid = clean_id(row["Email"])
        evaluations = received.get(netid, [])
        fails = sum(e["designation"] == "Fail" for e in evaluations)
        notes = []
        if not evaluations:
            notes.append("no feedback received")
        if fails:
            notes.append("all evaluators chose Fail" if fails == len(evaluations) else "evaluators disagree on Fail")
        if any(e["complete"] == "No" for e in evaluations):
            notes.append("marked incomplete")
        if row["Status"] == "Missing":
            notes.append("did not submit the form")
        summary.append({"hw": n, "netid": netid, "evaluations": len(evaluations),
                        "designations": "; ".join(e["designation"] or "blank" for e in evaluations),
                        "review": "; ".join(notes)})
    return summary

def write_csv(path, fields, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)

def main():
    corrections, groups = load_corrections(), load_groups()
    FEEDBACK_DIR.mkdir(exist_ok=True)
    REPORT_DIR.mkdir(exist_ok=True)

    for n in ASSIGNMENT_NUMBERS:
        rows = read_export(n)
        received, problems = collect(n, rows, corrections, groups)

        # Clear files from an earlier run, in case a correction moved some feedback
        for old in FEEDBACK_DIR.glob(f"*-hw{n}.txt"):
            old.unlink()
        write_feedback(n, received)

        summary = summarize(n, rows, received)
        write_csv(REPORT_DIR / f"summary_hw{n}.csv", list(summary[0]), summary)
        write_csv(REPORT_DIR / f"problems_hw{n}.csv", ["hw", "evaluator", "typed_id", "reason"], problems)

        print(f"\nHW{n}: wrote {len(received)} feedback files from {sum(map(len, received.values()))} evaluations.")
        print(f"  Evaluations held back:       {len(problems)}   (problems_hw{n}.csv)")
        print(f"  Students with a Fail:        {sum('Fail' in s['review'] for s in summary)}   (summary_hw{n}.csv)")
        print(f"  Students with no feedback:   {sum(s['evaluations'] == 0 for s in summary)}   (summary_hw{n}.csv)")

    print(f"\nCheck the reports in '{REPORT_DIR}' before sending the files in '{FEEDBACK_DIR}'.")

if __name__ == "__main__":
    main()
