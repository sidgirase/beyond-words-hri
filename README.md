# Beyond Words — HRI Experiment Guide

This website supports a Wizard-of-Oz study comparing four ways a robot resolves ambiguous pickup instructions. The participant interacts with the website and physical robot, while a hidden operator controls the robot using the existing teleoperation system. The website coordinates the experiment and saves data; it does not control the robot itself.

## 1. Set up the experiment

**Requirements:** Python 3.10 or newer, a browser, the robot and the nine tabletop objects (the two oranges in the reference photo are not used; leave them off the table), and two computers on the same trusted lab network. No Python packages need to be installed.

1. Extract the ZIP and open a terminal in the `hri_robot_interface_v5` folder.
2. Start the server:
   ```bash
   python3 server.py --host 0.0.0.0
   ```
3. Find the server computer's local IP address:
   - macOS: `ipconfig getifaddr en0`
   - Linux: `hostname -I`
4. Open `http://HOST_IP:8000/operator` on the operator computer (replace `HOST_IP` with that address). If testing on the server computer itself, use `http://localhost:8000/operator`.
5. Click **Continue** on the "Operator portal" screen. There are no access codes. The screen only guards against opening the console in front of a participant by accident, so run the server only on a trusted lab network.

Use **one shared server and database** for all three experimenters. Keep it running during experiments. For testing, two separate browser windows on one computer also work. If another device cannot connect, check the network and firewall (TCP port 8000).

## 2. Run a participant session

1. Obtain consent using the approved study procedure. Reset the robot and tabletop to the agreed starting configuration; refer to the photo in the operator console.
2. In **New session**, leave **Participant ID** blank for a new participant. The server assigns a random, unused 4-digit ID (e.g., `4821`). To resume or add a visit for an existing participant, enter their ID instead. Never use names.
3. Select **All four · counterbalanced**, enter the **Trials per condition** (1–9, e.g. 6), choose **After each condition** for the questionnaire, and leave **Use voice instead of text** checked (the default). For a dry run, use a separate test ID and fewer trials (e.g. 3).
4. Click **Create session** and tell the participant their ID. On the participant's computer, open `http://HOST_IP:8000/participant` and enter the ID (or open the copied participant link). The ID opens that participant's most recent session. Do not let the participant see the operator console.
5. Click **Start first block** when ready. For every step, the dark **Teleoperator instruction** card at the top says what to do (e.g. GESTURE TOWARD · Green cube, PICK UP · Blue cup, HOLD STILL) and has the button to press. There is no separate “lock target” or “start pickup” click: the first button for each candidate (Picked up in A, Done in C, Scan done / Start gesture in D, and Show question for B's first candidate) records the robot's guess, and a pickup needs only the **Picked up** click once it is done. At the start of every trial, once the participant has chosen, the card first says **Scan the table**: rotate the robot slowly left, then right, once, as if looking over the tabletop, and return home. There is no button for this; the normal command for the first candidate follows below it.
6. When a trial ends, the participant moves on immediately: to the next object selection, or to the questionnaire after the last trial of a condition. Meanwhile the card says **Put back** / **Reset**: return every object and the robot to their starting positions, then click **Reset done ✓**. The participant can choose their next object during the reset, but their **Send** button stays locked (“Waiting for the robot…”) until you click Reset done. The next block also cannot start until the reset is confirmed. Allow a break between blocks and click **Start next block** when ready.
7. After the final questionnaire, debrief the participant using the approved procedure.

To resume a session after a break, select it in the **Sessions** list instead of creating a duplicate. The software also supports single-condition sessions (one block, numbered 1). If you use them, run the participant's conditions in their assigned order and avoid repeating one.

### What the participant does

On each trial the participant clicks any object on the tabletop map, then chooses one of the ambiguous instructions that describe it (for example, the blue cube offers "Pick up a blue object." and "Pick up a cube."), and clicks **Send instruction**. Objects already chosen earlier in the same condition are greyed out and can't be picked again. The chosen object and instruction stay visible at the top of the participant's screen for the rest of the trial. The participant watches the robot and answers Yes/No when prompted.

**Voice (default).** With **Use voice instead of text** checked, the B and D question (“Do you mean the blue cube?”) is spoken by the participant computer instead of shown, so no question text appears on screen; all other text stays. A short two-note sound plays whenever Yes/No becomes available, in every condition (in D at Done, after the spoken question). Unchecked, the session shows the question text as before, with no sound. Use speakers or headphones on the participant computer and check the volume before starting. Browsers only allow sound after a click on the page; the participant's ID entry and Send clicks provide that, but if the participant page is reloaded mid-trial, sound starts with their next click. If speech is unavailable or hasn't started within 2 seconds, the question text is shown instead so the trial can continue. The setting is fixed per session and exported as `question_modality` (`voice` / `text`); for voice, the question timing marker (`question_render_ack_at`) records when speech started.

Every Yes/No answer is accepted, and each one is logged as matching the participant's own choice or not (`answer_correct`). Wrong answers play out naturally: a wrong Yes means the robot picks up that object and the trial ends with the wrong object (`outcome = wrong_object`); a wrong No moves on to the next candidate, and if every candidate is declined the trial ends as `no_object_accepted`. Yes and No look identical, and their left/right order alternates between sessions (recorded as `yes_button_left`). Question Q18 asks whether the participant ever answered wrongly by mistake or on purpose.

Each condition has the number of trials set when the session is created (1–9; 6 gives 24 trials in total), and the condition order is counterbalanced across participants.

## 3. Operator workflow

The operator console shows the instruction received, the participant's object (★) and the **robot target**. The robot target is drawn at random from the objects matching the instruction, independently of the participant's choice, so the first guess is right by chance (1 in 2, 3 or 4). Always act on the robot target, never on the participant's object. After a No, the next target is drawn from the remaining objects; rejected objects are not repeated within the trial. The teleoperator is assumed to carry out every command successfully.

| Condition | What the operator does | What the participant sees |
|---|---|---|
| **A — Guess and act** | Pick up the robot target, hold it in view and click **Picked up** (optional note). | No clarification before pickup. After the lift: “Was this the object you intended?” + Yes/No. |
| **B — Text only** | After the scan, click **Show question** and keep the robot stationary. After a No, the next question appears on its own after a fixed 1.5-second pause (no click). On Yes, pick up the object and click **Picked up**. | Immediate named question (e.g., “Do you mean the blue cube?”) + Yes/No; after a No, the next question follows 1.5 s later. |
| **C — Gesture only** | Reach partway toward the object without touching it, stop, and click **Done · show Yes / No** (no Start click; gesture duration is not recorded in C). On Yes, pick it up and click **Picked up**. | Physical gesture; only Yes/No appears after Done, without question text or object name. |
| **D — Text + gesture** | When the scan is finished, click **Scan done · start gesture** and begin reaching immediately (after a No: return the arm home, then click **Start gesture**). Stop at the same partial-reach endpoint as C and click **Done · enable Yes / No**. On Yes, pick it up and click **Picked up**. | Named question appears 5 seconds after the click, while the arm is still moving, with Yes/No shown but disabled; Done enables them. |

**If the participant answers No:** In A, restore the rejected object and reset the robot, then click **Done · show next candidate**. In B, the next question is shown automatically after 1.5 seconds (`B_NEXT_QUESTION_DELAY_MS` in `server.py`; these attempts are marked `auto_shown`). In C/D, the next target is assigned automatically; reset the arm to the standard starting pose before any new gesture. If the participant declines every candidate, the trial ends without a pickup.

**After a pickup:** no outcome form is needed; the pickup is recorded as successful. Use the optional note for anything unusual, or **Abort trial** if something really went wrong.

### Keep procedures consistent

- The operator console now shows the participant's object. Act only on the robot target, keep motion identical whether or not the target is correct, and do not give extra verbal, pointing or other cues. Don't look at the admin export or database.
- Use the same robot starting pose, partial-reach endpoint and safe speed in C and D. Pilot a reaching duration longer than five seconds (e.g., 6–8 seconds if safe), so D's question appears while the arm is still moving. In D, click Scan done / Start immediately before motion; in C and D, click Done once stopped.
- If D's gesture finishes too early, continue normally; the website flags the timing deviation. Do not prolong unsafe motion or repeat a gesture just to fix the timing.
- Start, Done and Abort are website controls, not physical robot controls. Stop the robot safely using the lab's safety controls before aborting a trial or session.

## 4. Questionnaire and results

After the last trial of each condition, the participant sees **Condition complete**, clicks **Proceed to questionnaire**, and answers the post-condition questionnaire on the website (Q1–Q17 from `user_study/post_condition_questionnaire.md`, plus Q18 asking whether any Yes/No answer was wrong by mistake or on purpose; the 1–7 ratings are required, the three open questions optional). Submitting it moves on to the break / next-block screen. Participant ID, block and session ID are recorded automatically.

All website data is saved in `data/study.sqlite3` on the server computer. To export completed or aborted sessions, a researcher opens `http://HOST_IP:8000/admin` and clicks **Continue** on the "Data export portal" screen. The page shows **Sessions**, **Trials** and **Questionnaires** tables (including sessions still in progress, filterable by participant ID), and a **Scores** tab. The Scores tab first shows Yes/No answer accuracy per condition and per block (wrong Yes ÷ answers about other objects, wrong No ÷ answers about the participant's own object, and task success; blocks in A or B with 2+ wrong answers are flagged for review against Q18), then the 1–7 subscale scores from the questionnaire guide (Frustration, Workload, Trust, Understandability, Competence; Q7, Q9, Q12 and Q14 reverse-coded) per questionnaire and as mean ± SD per condition. It offers these downloads:

| Export | Contents |
|---|---|
| `trials.csv` | Participant/session IDs, question modality (voice/text), condition, instruction and candidate count, intended, guessed and picked objects, trial outcome, retries, wrong Yes / wrong No answer counts, Yes-button side, operator notes and task duration |
| `events.csv` | Timestamped interaction events and operator actions |
| `surveys.csv` | One row per completed questionnaire: participant, session, condition, block, timestamps and answers Q1–Q18 |
| `sessions.json` | Full session and attempt records |

Questionnaire answers are stored raw; apply the reverse-coding and averaging from the questionnaire guide during analysis. Task time excludes the initial private selection and final between-trial reset, but includes clarification and intermediate retries/resets. Because the participant can choose during the previous reset, `selection_ms` (presented → submitted) includes any wait for the reset; `submit_enabled_at` records when Send unlocked.

Back up the `data/` folder securely after sessions (stop the server when making a full folder backup). Share exports only through institution-approved restricted storage, away from the operator during data collection. Do not publish this local HTTP prototype to the public internet.

## 5. Before collecting real data

Run a complete two-computer pilot with all four conditions, including a rejected guess in A, a retry in B–D, the five-second question timing in D, questionnaire submission and CSV export. Confirm the tabletop matches the screen, the operator follows the robot target (not the participant's object), and the robot is safe throughout. The backend has automated tests, but live robot motion, browser timing and the external form still need on-site verification. Follow the approved consent, deception/debriefing and data-handling procedures.
