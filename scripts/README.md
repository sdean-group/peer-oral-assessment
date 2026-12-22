# Scripts

There are four scripts, which we ran in this order for each assessment:

1. `make_groups.py` forms the groups and collects their submissions.
2. `upload_to_canvas.py` creates the groups in Canvas and uploads their submissions.
3. `make_feedback_files.py` collects the evaluations of each student into one file.
4. `send_feedback.py` sends each student their file through Canvas.

The first and third work from Gradescope exports. The other two need Canvas and are optional.

## Forming groups

`make_groups.py` randomly assigns every student on the roster to a group of four, with groups of three as needed, and copies the submissions for each group into its own folder. Students who submitted a problem set together are never placed in the same group. Students who did not submit are still assigned to a group.

### Use it for your course

You need Python 3.11 or later and pandas (`pip install pandas`). Work in a private folder outside of this repository, since the inputs and outputs contain student data. Put these files in it:

| File | Contents |
|---|---|
| `submissions1.zip`, `submissions2.zip`, ... | Gradescope submissions export for each problem set, which includes `submission_metadata.yml` |
| `roster.csv` | Class roster, with a `NET ID` column which matches the part of each student's email before the @ |
| `student_resolution_key.csv` (optional) | Corrections, with columns `id_from_gradescope` and `id_or_reason` |

In the corrections file, the first column is the ID or email from Gradescope. The second is either the correct ID on the roster, or `drop` to leave the student out.

Then set `ASSIGNMENT_NUMBERS` at the top of the script, e.g. `[1, 2]`, and run it from that folder. Check the report for submitters who do not match the roster, add them to the corrections file, and run it again.

### Output

- `peer_feedback_groups_.../Group_01/`, etc. The submissions for each group, to share with that group only.
- `debug_output_.../groups.csv`. Every student and their group, including students with no submission. Staff only.
- `debug_output_.../flagged_students_report.csv`. Who submitted what, and which submitters do not match the roster. Staff only.

Each run draws new groups and replaces the folders from the last run for the same assignments. The script prints the random seed it used, and you can set `SEED` to that number to get the same groups again, as long as the inputs have not changed.

## Uploading to Canvas

`upload_to_canvas.py` creates a Canvas group set, adds the students to their groups, and uploads each folder to the files for that group. It uses the output of `make_groups.py`, so run it from the same folder.

1. Install the one extra package with `pip install requests`.
2. Create an access token in your Canvas account settings, and save it in a file called `token.txt` in your private folder. The token gives access to your whole Canvas account, so do not share or commit it.
3. Set `CANVAS_URL`, `COURSE_ID` and `ASSIGNMENT_NUMBERS` at the top of the script.
4. Check the groups in `groups.csv`, then run the script.

Your token needs permission to see login or SIS IDs, since the script only adds students whose ID matches exactly. Anything which fails is listed at the end for you to fix by hand. The script always creates a new group set, so delete the old one in Canvas before running it again for the same problem sets.

## Returning feedback

### Making the files

`make_feedback_files.py` reads the Gradescope export of the [evaluation form](../materials/evaluation_form.md) and writes a file like `netid-hw1.txt` for each student, with the designation and comments from each of their evaluators. It assumes that the form starts with one question for each peer, and that each has the four parts in the same order as ours.

1. Export the submissions of the form from Gradescope for each problem set, and save them as `feedback1.zip`, `feedback2.zip`, and so on in your private folder. The script reads the `submission_metadata.csv` inside.
2. Set `ASSIGNMENT_NUMBERS` at the top of the script. Evaluators are anonymous by default and are listed in a random order, though students in a small group may still guess who wrote what. We recommend setting `GROUP_LIST` to the `groups.csv` from the first script, which catches students who typed the ID of someone outside of their group.
3. Run the script, and check the reports in `feedback_reports`. The file `summary_hw1.csv` lists the designations for each student and notes any Fail or disagreement for a TA to look at. The file `problems_hw1.csv` lists evaluations which were held back, usually because the evaluator mistyped an ID.
4. To fix the held back evaluations, make a file called `feedback_corrections.csv` with columns `hw`, `evaluator`, `typed_id` and `correct_id`, and run the script again. Use `drop` as the correct ID to leave an evaluation out.

### Sending the files

`send_feedback.py` sends each student their file, attached to a comment on a Canvas assignment. Only that student and the course staff can see the comment. The script creates an ungraded assignment for each problem set if there isn't one already.

1. Resolve any disputed designations first, since the files include them.
2. Set `CANVAS_URL` and `COURSE_ID` at the top of the script. It uses the same `token.txt` as the upload script.
3. Run the script. By default it does a dry run, which lists what it would send and any files which do not match a student.
4. Set `DRY_RUN = False` and run it again to send the files.

The script records what it sent in `feedback_sent_log.csv`, so if it stops partway you can run it again without sending duplicates. If you correct a file and want to resend it, delete its line from the log.

## Limitations

- The script does not look at earlier groups, so students may be grouped with someone they have met before.
- The class must have 3, 4, or at least 6 students.
- File names include student IDs, which the other group members will see.
