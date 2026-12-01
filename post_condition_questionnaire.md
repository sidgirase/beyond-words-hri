# Post-Condition Questionnaire & Analysis Guide (*Beyond Words* HRI Study)

This document contains everything needed to build the Google Form (administered **after each of the 4 experimental blocks**: `A`, `B`, `C`, `D`) and analyze the resulting metrics alongside the objective logs from `hri_robot_interface_v5`.

---

## 1. Questionnaire Items (Ready to Copy into Google Forms)

### Form Header
* **Title:** `Robot Interaction Study – Post-Interaction Questionnaire`
* **Instructions:** *"Thank you for taking part in this study. Please answer based only on the robot interaction block you just completed. There are no right or wrong answers. Please do not include your name or other identifying information."*
* **Form Settings:** Allow repeated submissions (`Limit to 1 response` **OFF**), since each participant completes this form 4 times (once per block).

---

### Section 1: Session Identifiers (Required to match `trials.csv` & `surveys.csv`)

> **Setup note:** In [server.py](file:///C:/Users/india/Desktop/GT_sem_3/HRI/Project/user_study/hri_robot_interface_v5/server.py), set `FORM` to this Google Form's URL and optionally set `HRI_FORM_ID_ENTRY`, `HRI_FORM_BLOCK_ENTRY`, and `HRI_FORM_SESSION_ENTRY` to auto-prefill these three fields.

* **M1. Participant ID** *(Required)*
  * **Question Type:** `Short answer`
  * **Prompt:** `Participant ID (4-digit code shown on your screen)`

* **M2. Block Number** *(Required)*
  * **Question Type:** `Short answer` *(or `Multiple choice`: `1`, `2`, `3`, `4`)*
  * **Prompt:** `Block Number (1–4, shown on your screen)`

* **M3. Session ID** *(Required)*
  * **Question Type:** `Short answer`
  * **Prompt:** `Session ID (shown on your screen)`

---

### Section 2: Task Workload & Frustration

* **Section Description:** *"Please rate your experience during the interaction block you just completed on a scale from 1 (Very low) to 7 (Very high)."*

* **Q1.** `How insecure, discouraged, irritated, stressed, and annoyed did you feel during the task?`
  * **Question Type:** `Likert item` (Linear scale `1–7`)
  * **Scale Numbers:** `1` — `2` — `3` — `4` — `5` — `6` — `7`
  * **Left Anchor (`1`):** `Very low`
  * **Right Anchor (`7`):** `Very high`

* **Q2.** `How mentally demanding was the task?`
  * **Question Type:** `Likert item` (Linear scale `1–7`)
  * **Scale Numbers:** `1` — `2` — `3` — `4` — `5` — `6` — `7`
  * **Left Anchor (`1`):** `Very low`
  * **Right Anchor (`7`):** `Very high`

* **Q3.** `How hard did you have to work to accomplish your level of performance?`
  * **Question Type:** `Likert item` (Linear scale `1–7`)
  * **Scale Numbers:** `1` — `2` — `3` — `4` — `5` — `6` — `7`
  * **Left Anchor (`1`):** `Very low`
  * **Right Anchor (`7`):** `Very high`

---

### Section 3: Your Impression of the Robot

* **Section Description:** *"For each statement below, select a number from 1 (Strongly disagree) to 7 (Strongly agree). 4 means neither agree nor disagree."*

* **Q4.** `I trust the robot.`
  * **Question Type:** `Likert item` (Linear scale `1–7`)
  * **Scale Numbers:** `1` — `2` — `3` — `4` — `5` — `6` — `7`
  * **Left Anchor (`1`):** `Strongly disagree`
  * **Right Anchor (`7`):** `Strongly agree`

* **Q5.** `I can rely on the robot.`
  * **Question Type:** `Likert item` (Linear scale `1–7`)
  * **Scale Numbers:** `1` — `2` — `3` — `4` — `5` — `6` — `7`
  * **Left Anchor (`1`):** `Strongly disagree`
  * **Right Anchor (`7`):** `Strongly agree`

* **Q6.** `The robot's state was always clear to me.`
  * **Question Type:** `Likert item` (Linear scale `1–7`)
  * **Scale Numbers:** `1` — `2` — `3` — `4` — `5` — `6` — `7`
  * **Left Anchor (`1`):** `Strongly disagree`
  * **Right Anchor (`7`):** `Strongly agree`

* **Q7.** `The robot reacts unpredictably.`
  * **Question Type:** `Likert item` (Linear scale `1–7`)
  * **Scale Numbers:** `1` — `2` — `3` — `4` — `5` — `6` — `7`
  * **Left Anchor (`1`):** `Strongly disagree`
  * **Right Anchor (`7`):** `Strongly agree`

* **Q8.** `I was able to understand why things happened.`
  * **Question Type:** `Likert item` (Linear scale `1–7`)
  * **Scale Numbers:** `1` — `2` — `3` — `4` — `5` — `6` — `7`
  * **Left Anchor (`1`):** `Strongly disagree`
  * **Right Anchor (`7`):** `Strongly agree`

* **Q9.** `It is difficult to identify what the robot will do next.`
  * **Question Type:** `Likert item` (Linear scale `1–7`)
  * **Scale Numbers:** `1` — `2` — `3` — `4` — `5` — `6` — `7`
  * **Left Anchor (`1`):** `Strongly disagree`
  * **Right Anchor (`7`):** `Strongly agree`

* **Q10.** `The robot is capable of interpreting situations correctly.`
  * **Question Type:** `Likert item` (Linear scale `1–7`)
  * **Scale Numbers:** `1` — `2` — `3` — `4` — `5` — `6` — `7`
  * **Left Anchor (`1`):** `Strongly disagree`
  * **Right Anchor (`7`):** `Strongly agree`

* **Q11.** `The robot works reliably.`
  * **Question Type:** `Likert item` (Linear scale `1–7`)
  * **Scale Numbers:** `1` — `2` — `3` — `4` — `5` — `6` — `7`
  * **Left Anchor (`1`):** `Strongly disagree`
  * **Right Anchor (`7`):** `Strongly agree`

* **Q12.** `A robot malfunction is likely.`
  * **Question Type:** `Likert item` (Linear scale `1–7`)
  * **Scale Numbers:** `1` — `2` — `3` — `4` — `5` — `6` — `7`
  * **Left Anchor (`1`):** `Strongly disagree`
  * **Right Anchor (`7`):** `Strongly agree`

* **Q13.** `The robot is capable of taking over complicated tasks.`
  * **Question Type:** `Likert item` (Linear scale `1–7`)
  * **Scale Numbers:** `1` — `2` — `3` — `4` — `5` — `6` — `7`
  * **Left Anchor (`1`):** `Strongly disagree`
  * **Right Anchor (`7`):** `Strongly agree`

* **Q14.** `The robot might make sporadic errors.`
  * **Question Type:** `Likert item` (Linear scale `1–7`)
  * **Scale Numbers:** `1` — `2` — `3` — `4` — `5` — `6` — `7`
  * **Left Anchor (`1`):** `Strongly disagree`
  * **Right Anchor (`7`):** `Strongly agree`

* **Q15.** `I am confident about the robot's capabilities.`
  * **Question Type:** `Likert item` (Linear scale `1–7`)
  * **Scale Numbers:** `1` — `2` — `3` — `4` — `5` — `6` — `7`
  * **Left Anchor (`1`):** `Strongly disagree`
  * **Right Anchor (`7`):** `Strongly agree`

---

### Section 4: Open-Ended Feedback & Manipulation Check

* **Q16.** `What, if anything, did you think the robot was communicating through its behavior?`
  * **Question Type:** `Short answer` *(or `Paragraph` in Google Forms)*
  * **Helper Text:** `Describe what you noticed in your own words. If you did not notice any communication, you may say so.`

* **Q17.** `What, if anything, made this interaction easy, confusing, or frustrating?`
  * **Question Type:** `Short answer` *(or `Paragraph` in Google Forms)*

---

## 2. Description of the Scales Used

This questionnaire combines **two validated instruments** harmonized onto a **1–7 Likert format** for concise repeated administration after each block:

### A. Raw NASA-TLX (Hart & Staveland, 1988; Hart, 2006) — Selected Subscales
* **What it measures:** Subjective task workload and affective strain.
* **Items used:** **Q1** (Frustration), **Q2** (Mental Demand), **Q3** (Effort).
* **Why selected subscales only:** *Physical Demand* is omitted because participants interact via mouse/keyboard clicks; *Temporal Demand* is omitted because there is no countdown timer; *Performance* is omitted to avoid redundancy with perceived competence.
* **Adaptation note:** Standard NASA-TLX uses a 21-tick line (scored 0–100) with optional pairwise weights. Using unweighted ratings (**Raw TLX**) on a **1–7 Likert scale** is a common HCI/HRI adaptation to minimize post-condition survey fatigue while keeping the official item definitions verbatim.

### B. Trust in Automation (TiA) Questionnaire (Körber, 2019) — Selected Subscales
* **What it measures:** Human trust, perceived predictability/transparency, and perceived reliability/competence of an automated or robotic agent.
* **Subscales used (12 items total):**
  1. **Trust in Automation** (**Q4–Q5**, 2 items): Direct overall trust and willingness to rely on the robot.
  2. **Understandability / Predictability** (**Q6–Q9**, 4 items): Whether the robot's state, intent, and next action are clear—critical for comparing Gesture-only (`C`), Text-only (`B`), and Text+Gesture (`D`).
  3. **Reliability / Competence** (**Q10–Q15**, 6 items): Whether the robot is perceived as capable, reliable, and error-free—replaces single-adjective RoSAS ratings with plain-English statements.
* **Omitted TiA subscales:** *Familiarity* (2 items), *Intention of Developers* (2 items), and *Propensity to Trust* (3 items) are omitted because they measure pre-existing user traits or developer attitudes rather than condition-specific behavior across within-subjects blocks.
* **Adaptation note:** *"the system"* is replaced with *"the robot"*, and the response scale is harmonized from Körber's original `1–5` scale to **`1–7`** (`Strongly disagree` to `Strongly agree`) to match the 7-point NASA-TLX section. *(Report both adaptations in your methodology section.)*

---

## 3. Item-to-Metric Mapping & Reverse Coding

| Metric | Source Scale | Items | Reverse-Coded Items |
| :--- | :--- | :--- | :--- |
| **User Frustration** *(Primary)* | Raw NASA-TLX (`Frustration`) | **Q1** | None |
| **Cognitive Workload / Effort** *(Secondary)* | Raw NASA-TLX (`Mental Demand`, `Effort`) | **Q2, Q3** | None |
| **Robot Trust** *(Primary)* | Körber TiA (`Trust in Automation`) | **Q4, Q5** | None |
| **Understandability / Predictability** *(Primary for C vs. B/D)* | Körber TiA (`Understandability/Predictability`) | **Q6, Q7, Q8, Q9** | **Q7, Q9** |
| **Perceived Competence** *(Primary)* | Körber TiA (`Reliability/Competence`) | **Q10, Q11, Q12, Q13, Q14, Q15** | **Q12, Q14** |
| **Manipulation Check (Gesture Clarity)** | Custom Open-Ended | **Q16** | N/A (qualitative coding) |
| **Qualitative Diagnostics** | Custom Open-Ended | **Q17** | N/A (thematic coding) |
| **Answer Honesty (exclusion aid)** | Custom Open-Ended | **Q18** | N/A (used only for Step 4e) |

---

## 4. How to Compute Final Metrics

### Step 1: Join Form Data with Interface Exports
1. Export `trials.csv` and `surveys.csv` from `/admin` in `hri_robot_interface_v5`.
2. Export Google Form responses as CSV.
3. Join form rows to condition labels (`A`, `B`, `C`, `D`) using `(participant_id, session_id, block_no)` from `surveys.csv` (which maps each `block_no` to its counterbalanced `condition`).

### Step 2: Reverse-Code Negative Items (1–7 Scale)
Before averaging any subscale, transform every reverse-coded item $x \in \{1,2,3,4,5,6,7\}$ using:

$$x_{\text{rev}} = 8 - x$$

Specifically:
* `Q7_rev = 8 - Q7`
* `Q9_rev = 8 - Q9`
* `Q12_rev = 8 - Q12`
* `Q14_rev = 8 - Q14`

### Step 3: Compute Subjective Metric Scores (Per Participant × Condition)
All final subjective scores range from **`1.0` to `7.0`**:

* **User Frustration:**
  $$\text{Frustration} = Q_1$$
* **Cognitive Workload (Optional Secondary):**
  $$\text{Workload} = \frac{Q_2 + Q_3}{2}$$
  *(Or compute a 3-item overall TLX load score $\frac{Q_1 + Q_2 + Q_3}{3}$, while still analyzing `Q1` Frustration separately.)*
* **Robot Trust:**
  $$\text{Trust} = \frac{Q_4 + Q_5}{2}$$
* **Understandability / Predictability:**
  $$\text{Understandability} = \frac{Q_6 + (8 - Q_7) + Q_8 + (8 - Q_9)}{4}$$
* **Perceived Competence:**
  $$\text{Competence} = \frac{Q_{10} + Q_{11} + (8 - Q_{12}) + Q_{13} + (8 - Q_{14}) + Q_{15}}{6}$$

*(Check internal consistency with Cronbach's $\alpha$ for Understandability and Competence, and Spearman–Brown reliability for the 2-item Trust and Workload pairs.)*

### Step 4: Compute Objective Metrics (From `trials.csv`, Per Participant × Condition)
The interface accepts every Yes/No answer, including ones that do not match the participant's chosen object, and lets it play out: a wrong **Yes** makes the robot pick up (or, in `A`, keep) the wrong object; a wrong **No** moves on to the next candidate, and declining every candidate ends the trial with no object.

**Trial filtering.** Drop only aborted trials (`status != 'completed'`) and report how many per condition. Do **not** drop trials whose `outcome` is `wrong_object` or `no_object_accepted` — they are the data. Hardware problems are recorded only as free-text `operator_note`; review them and exclude a trial only for a documented robot failure, reported separately.

**4a. Answer accuracy (primary objective legibility measure).** Each attempt in the `attempts` JSON has `answer_correct`; per trial, `answer_count`, `wrong_answer_count`, `wrong_yes_count` and `wrong_no_count`. Keep the two kinds of error apart:
* **Wrong Yes rate** = wrong Yes ÷ answers about a candidate that was *not* the participant's object (accepted a gesture/question that pointed elsewhere).
* **Wrong No rate** = wrong No ÷ answers about the participant's own object (rejected a gesture/question that pointed at it).
* **Accuracy** = correct answers ÷ all answers.

The admin page's **Scores** tab shows these per condition and per block. Expected pattern: `B` names the object and `A` asks with the object already in the gripper, so both should be near 100%; the informative contrasts are **`C` vs `D`** and **`C` vs `B`**. Analyse at the answer level with a mixed logistic model, `answer_correct ~ condition + (1 | participant)` (optionally `+ yes_button_left` to check the button-side counterbalance), or, more simply, per-participant accuracy per condition with a Friedman test followed by Holm-corrected Wilcoxon signed-rank tests.

**4b. Task success (secondary).** `task_success` (1 when `outcome == 'correct_object'`) per participant × condition. In `B–D` it largely mirrors answer accuracy, so report it descriptively or as a secondary outcome rather than a separate hypothesis.

**4c. Task time.** `task_ms / 1000`, reported as *end-to-end interaction time* (it includes operator and teleoperation time and, in `A`, physical resets; it excludes the private selection and the final reset). Wrong answers change trial length — wrong No lengthens a trial, wrong Yes can end it early — so compare times on **successful trials only** (`task_success == 1`), or report all trials and successful-only side by side.

**4d. Interaction turns (descriptive / covariates).**
* `attempt_count` — candidates tried in the trial.
* `rejection_count` — all No answers. It now mixes correct rejections and wrong No answers: correct rejections = `rejection_count − wrong_no_count`. Only correct rejections are driven purely by the robot's random guess order.
* `initial_guess_correct` — whether the robot's first guess was the participant's object. This is random, so the number of wrong first guesses per block is a legitimate covariate for the questionnaire analyses.
* `clarification_count` (`B–D`) and `post_pickup_confirmation_count` (`A`) — questions asked, by definition before vs. after acting.

**4e. Exclusions (fix these before running participants).** Wrong answers in `A` or `B` are unlikely to be honest misreadings. Flag any block in `A` or `B` with **2 or more wrong answers** (the Scores tab marks these) and decide using **Q18**: answers describing deliberate wrong answers lead to excluding that participant; slips are kept and noted. **Never exclude for errors in `C` or `D`** — misreading the gesture is the effect being measured. Report all exclusion counts.

**4f. Relating errors to the questionnaire.** Misreadings are caused by the condition, so they are part of the treatment effect, not a confound: do **not** adjust for `wrong_answer_count` when testing condition effects on Trust, Frustration or Competence. Use it only in an exploratory mediation analysis (e.g. "`C` lowers trust *because* participants misread it"). The number of wrong first guesses (4d) and block position may be used as covariates.

**4g. Manipulation check.** Compare Q16 (did they understand the reach-and-pause as a question?) with answer accuracy in `C`: a participant who reports understanding the gesture but made several wrong answers in `C` is informative in both directions.

---

## 5. How to Interpret Each Metric

| Metric | Scale / Units | Better Direction | What It Tells You in *Beyond Words* |
| :--- | :--- | :--- | :--- |
| **Answer Accuracy (`answer_correct`)** | Proportion of Yes/No answers | **Higher** is more legible | The most direct objective test of **legibility**. Expect near 100% in `A` and `B`. If `C` is clearly lower than `D`/`B`, the gesture alone did not communicate which object the robot meant; if `C` is close to `B`, it did. |
| **Wrong Yes Rate (`wrong_yes_count`)** | Wrong Yes ÷ answers about other objects | **Lower** is better | Participant accepted a gesture or question that pointed at a *different* object. High in `C` = people read a vague reach as "probably mine" (over-acceptance); the robot then picks the wrong object. |
| **Wrong No Rate (`wrong_no_count`)** | Wrong No ÷ answers about their own object | **Lower** is better | Participant rejected a gesture or question that pointed at *their* object. High in `C` = people could not tell the reach was aimed at their object (under-acceptance); the trial drags on or ends with no object. |
| **Task Success (`task_success`, `outcome`)** | Proportion of trials ending with the right object | **Higher** is better | Practical result of the interaction. `wrong_object` follows a wrong Yes; `no_object_accepted` follows declining every candidate. In `B–D` it mostly mirrors answer accuracy. |
| **Task Completion Time (`task_ms`)** | Seconds (`ms / 1000`) | **Lower** is faster | End-to-end interaction time, including operator, teleoperation and (in `A`) physical reset time. Wrong initial guesses in `A` add pick-and-reset penalties compared with quick checks in `B–D`. Compare on successful trials, since wrong answers lengthen or shorten trials. |
| **Interaction Turns (`attempt_count`, correct rejections)** | Count per trial | **Lower** is fewer turns | Correct rejections (`rejection_count − wrong_no_count`) depend only on the robot's random guess order and should be similar in expectation across `A–D`; use them, and wrong first guesses, as descriptors/covariates rather than outcomes. Extra turns from wrong No answers belong to the accuracy measures above. |
| **User Frustration (`Q1`)** | `1.0 – 7.0` | **Lower** is better | Captures negative affective cost. High scores in `A` reflect annoyance at wrong physical pickups; high scores in `C` reflect annoyance if gestures are ambiguous; low scores in `B`/`D` support non-intrusive clarification. |
| **Cognitive Workload (`Q2–Q3`)** | `1.0 – 7.0` | **Lower** is easier | Measures mental effort required to track what the robot is doing and respond. Useful for testing whether `C` (gesture-only) forces extra visual/mental effort compared to `B` or `D`. |
| **Robot Trust (`Q4–Q5`)** | `1.0 – 7.0` | **Higher** is better | Measures confidence and willingness to rely on the robot. Acting physically without asking (`A`) typically reduces trust after errors compared to asking before acting (`B–D`). |
| **Understandability / Predictability (`Q6–Q9`)** | `1.0 – 7.0` | **Higher** is clearer | Directly tests **legibility**. If `C` (Gesture-only) scores close to `B`/`D`, partial reaching successfully communicated intent; if `C` scores low and `D` scores high, text resolves gestural ambiguity. |
| **Perceived Competence (`Q10–Q15`)** | `1.0 – 7.0` | **Higher** is more capable | Captures whether asking smart clarifications (`B`, `C`, `D`) makes the robot seem more capable and reliable than blindly guessing (`A`). |
| **Manipulation Check (`Q16`)** | Binary / coded text | Pass = recognized confirmation | Code responses for Condition `C` (and `D`) as `1` if the participant recognized that reaching-and-pausing meant *"asking/confirming which object I wanted"*, and `0` if they thought it was stuck, malfunctioning, or picking randomly. Cross-check against answer accuracy in `C`. |
| **Answer Honesty (`Q18`)** | Coded text | — | Not an outcome. Used only to classify flagged wrong answers in `A`/`B` as slips (keep) or deliberate (exclude), per Step 4e. |
