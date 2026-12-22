# Peer oral assessment for problem sets

These are the materials we used to grade problem sets by peer oral assessment in an introductory reinforcement learning course at Cornell with about 130 students, in Fall 2026. Students meet in groups of four, each presents randomly assigned problems at a board, and the group evaluates each presenter. The materials are written so that you can adapt them to your own course.

## How it works

Students complete and submit a problem set as usual, alone or with up to three collaborators. Course staff then assign everyone to a new assessment group, which never includes two people who submitted together. The group schedules its own in-person session of about 45 minutes per problem set and records it on Zoom.

At the start of the session, the group uses [random.org](https://www.random.org/lists/) to randomize its order, which determines who presents which problems. Each student presents for 5 to 10 minutes and may refer only to their own submitted solution. The others ask clarifying questions, help if the presenter gets stuck, and take notes. Afterwards, each student fills out a form with a completion check, a designation (Fail, Low Pass, Pass or High Pass) and written comments for each peer.

We sometimes grouped two problem sets into one session, and we drew new groups at random each time.

## How it is graded

| Component | Share of course grade | Determined by |
|---|---|---|
| Problem sets | 15% | Half completion of the submission, half the pass/fail designation from peers |
| Peer feedback | 10% | Completion of the recording and the feedback form |

Low Pass and High Pass are diagnostic and do not change the grade. TAs spot-check the feedback, address disputes and have final say on grades. If evaluators disagree on whether a student passes, the TAs resolve the designations into a single score. Evaluators are expected to respond if a TA follows up, and lose their completion credit if they do not. Students must attend in person to earn a Pass, and those who attend remotely receive credit only for evaluating. A student who did not turn in the problem set may still present without a solution to refer to, and so can earn up to half credit. A student who misses their session receives a Fail, and can attend a makeup session later in the semester. Makeup sessions use the same format, with exam questions in place of the problem set.

## What is here

| File | Use |
|---|---|
| [`materials/syllabus_language.md`](materials/syllabus_language.md) | Paragraphs for your syllabus |
| [`materials/student_explainer.md`](materials/student_explainer.md) | Course page which explains the process to students |
| [`materials/student_faq.md`](materials/student_faq.md) | Answers to questions students raised before the first session |
| [`materials/session_handout.md`](materials/session_handout.md) | Step-by-step instructions, one per session |
| [`materials/evaluation_form.md`](materials/evaluation_form.md) | Questions for the feedback form, which we built in Gradescope |
| [`materials/surveys.md`](materials/surveys.md) | Questions we asked students before and after |
| [`scripts/`](scripts/) | Scripts which form the groups, share submissions through Canvas and return feedback to students |

Text in `[BRACKETS]` is for you to fill in.

## Running the assessment

1. Close submissions, and export them from Gradescope.
2. Run the [grouping script](scripts/) to form groups and make one folder of submissions per group.
3. Share each folder with its group only. If you use Canvas, the [upload script](scripts/#uploading-to-canvas) creates the groups and uploads the folders.
4. Fill in the session handout with the problem assignments, and post it with the solutions. Our solutions included suggested follow-up questions for each problem, to help evaluators probe understanding.
5. Open the feedback form. We gave students about two weeks to meet and submit it.
6. Spot-check the recordings and comments, record grades, and return the comments to students. If you use Canvas, the [feedback scripts](scripts/#returning-feedback) can prepare and send them.

## License

Everything here, including the code, is dedicated to the public domain under [CC0 1.0](LICENSE). You are free to use, change and share it for any purpose, and you do not need to credit us, though we appreciate it if you do. A link to this repository is plenty.

## Disclaimer

These materials were carefully designed by me and stress tested over the semester. I used various AI tools along the way, mostly Gemini and Claude, including to write the scripts. I made heavy use of Claude for preparing this public repo, with only light proofreading. This includes edits to the scripts, which have been tested only on made-up data since. Everything is provided as is, without warranty of any kind.
