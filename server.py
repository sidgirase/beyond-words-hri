#!/usr/bin/env python3
"""Local-network Wizard-of-Oz research interface. Python 3.10+, standard library only."""
import argparse, csv, datetime, io, json, os, random, re, sqlite3, threading, uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from contextlib import contextmanager
from urllib.parse import urlparse, parse_qs

ROOT = Path(__file__).resolve().parent
# Post-condition questionnaire (user_study/post_condition_questionnaire.md). Participant ID, block and
# session ID are recorded automatically, so items M1–M3 are not asked.
LOW_HIGH=('Very low','Very high'); AGREE=('Strongly disagree','Strongly agree')
QUESTIONNAIRE={
 'title':'Post-interaction questionnaire',
 'intro':'Please answer based only on the robot interaction block you just completed. There are no right or wrong answers. Please do not include your name or other identifying information.',
 'sections':[
  {'title':'Task workload & frustration','description':'Please rate your experience during the interaction block you just completed on a scale from 1 (Very low) to 7 (Very high).','items':[
   {'id':'Q1','type':'likert','anchors':LOW_HIGH,'text':'How insecure, discouraged, irritated, stressed, and annoyed did you feel during the task?'},
   {'id':'Q2','type':'likert','anchors':LOW_HIGH,'text':'How mentally demanding was the task?'},
   {'id':'Q3','type':'likert','anchors':LOW_HIGH,'text':'How hard did you have to work to accomplish your level of performance?'}]},
  {'title':'Your impression of the robot','description':'For each statement below, select a number from 1 (Strongly disagree) to 7 (Strongly agree). 4 means neither agree nor disagree.','items':[
   {'id':f'Q{i}','type':'likert','anchors':AGREE,'text':t} for i,t in enumerate([
    'I trust the robot.','I can rely on the robot.',"The robot's state was always clear to me.",'The robot reacts unpredictably.',
    'I was able to understand why things happened.','It is difficult to identify what the robot will do next.',
    'The robot is capable of interpreting situations correctly.','The robot works reliably.','A robot malfunction is likely.',
    'The robot is capable of taking over complicated tasks.','The robot might make sporadic errors.',"I am confident about the robot's capabilities."],start=4)]},
  {'title':'Your feedback','description':'','items':[
   {'id':'Q16','type':'text','text':'What, if anything, did you think the robot was communicating through its behavior?','help':'Describe what you noticed in your own words. If you did not notice any communication, you may say so.'},
   {'id':'Q17','type':'text','text':'What, if anything, made this interaction easy, confusing, or frustrating?','help':''},
   {'id':'Q18','type':'text','text':'Did you ever answer Yes or No in a way that did not match the object you chose, either by mistake or on purpose? If so, please describe what happened.','help':'Honest answers help us interpret the data. This will not affect anything.'}]}]}
QUESTION_ITEMS=[q for sec in QUESTIONNAIRE['sections'] for q in sec['items']]
# Subscale scores (1.0–7.0) from the questionnaire guide; '-Qn' means reverse-coded (8 - Qn).
SCALES=[
 {'id':'frustration','label':'Frustration','items':['Q1'],'better':'lower','source':'NASA-TLX'},
 {'id':'workload','label':'Workload','items':['Q2','Q3'],'better':'lower','source':'NASA-TLX'},
 {'id':'trust','label':'Trust','items':['Q4','Q5'],'better':'higher','source':'TiA'},
 {'id':'understandability','label':'Understandability','items':['Q6','-Q7','Q8','-Q9'],'better':'higher','source':'TiA'},
 {'id':'competence','label':'Competence','items':['Q10','Q11','-Q12','Q13','-Q14','Q15'],'better':'higher','source':'TiA'}]
def scale_scores(answers):
 out={}
 for sc in SCALES:
  vals=[8-answers[i[1:]] if i.startswith('-') else answers[i] for i in sc['items'] if isinstance(answers.get(i.lstrip('-')),int)]
  out[sc['id']]=round(sum(vals)/len(vals),3) if len(vals)==len(sc['items']) else None
 return out
def score_summary(rows):
 # Per condition: n, mean and sample SD of each subscale.
 out=[]
 for cond in sorted({r['condition'] for r in rows}):
  group=[r for r in rows if r['condition']==cond]; row={'condition':cond,'label':MODES[cond],'n':len(group)}
  for sc in SCALES:
   v=[r[sc['id']] for r in group if r[sc['id']] is not None]; m=sum(v)/len(v) if v else None
   row[sc['id']]={'mean':round(m,2) if v else None,'sd':round((sum((x-m)**2 for x in v)/(len(v)-1))**0.5,2) if len(v)>1 else None}
  out.append(row)
 return out
# The two oranges in the reference photo are not used in the study (removed from the table).
OBJECTS = [
 {'id':'lemon','label':'Lemon','color':'yellow','kind':'fruit','x':153,'y':162},
 {'id':'green-cylinder','label':'Green cylinder','color':'green','kind':'cylinder','x':286,'y':146},
 {'id':'banana','label':'Banana','color':'yellow','kind':'fruit','x':493,'y':91},
 {'id':'blue-cup','label':'Blue cup','color':'blue','kind':'cup','x':686,'y':87},
 {'id':'green-cup','label':'Green cup','color':'green','kind':'cup','x':143,'y':267},
 {'id':'blue-cube','label':'Blue cube','color':'blue','kind':'cube','x':533,'y':222},
 {'id':'blue-cylinder','label':'Blue cylinder','color':'blue','kind':'cylinder','x':87,'y':362},
 {'id':'yellow-cylinder','label':'Yellow cylinder','color':'yellow','kind':'cylinder','x':210,'y':420},
 {'id':'green-cube','label':'Green cube','color':'green','kind':'cube','x':521,'y':406},
]
OBJ = {o['id']:o for o in OBJECTS}
PROMPTS = {}
for color in ('blue','green','yellow'):
 PROMPTS[color]={'text':f'Pick up a {color} object.','candidates':[o['id'] for o in OBJECTS if o['color']==color]}
for kind in ('cup','cube','cylinder','fruit'):
 PROMPTS[kind]={'text':f'Pick up a {kind}.','candidates':[o['id'] for o in OBJECTS if o['kind']==kind]}
assert all(len(p['candidates'])>=2 for p in PROMPTS.values())
PROTOCOL_VERSION=8
HYBRID_DELAY_MS=5000  # D: question text appears this long after the gesture starts; Yes / No unlocks only at Done
B_NEXT_QUESTION_DELAY_MS=1500  # B: pause between a No and the next question, shown without an operator click
MODES={'A':'Guess + act + verify','B':'Text only','C':'Gesture only','D':'Text + gesture'}
ORDERS=[['A','B','D','C'],['B','C','A','D'],['C','D','B','A'],['D','A','C','B']]
DEFAULT_TRIALS=6
MAX_TRIALS=len(OBJECTS)  # the participant can't reuse an object within a condition
LOCK=threading.RLock()
DATA=ROOT/'data'; DB=None

def now(): return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='milliseconds')
def later(ts,ms): return (datetime.datetime.fromisoformat(ts)+datetime.timedelta(milliseconds=ms)).isoformat(timespec='milliseconds')
def elapsed(a,b): return round((datetime.datetime.fromisoformat(b)-datetime.datetime.fromisoformat(a)).total_seconds()*1000) if a and b else None
@contextmanager
def connect():
 c=sqlite3.connect(DB); c.row_factory=sqlite3.Row
 try:
  with c: yield c
 finally: c.close()

def init(data):
 global DATA,DB
 DATA=Path(data); DATA.mkdir(parents=True,exist_ok=True,mode=0o700); DB=DATA/'study.sqlite3'
 with connect() as c:
  c.executescript('''CREATE TABLE IF NOT EXISTS sessions(id TEXT PRIMARY KEY, participant_id TEXT NOT NULL, state TEXT NOT NULL);
  CREATE TABLE IF NOT EXISTS participants(id TEXT PRIMARY KEY, order_index INTEGER NOT NULL);
  CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY AUTOINCREMENT, session_id TEXT NOT NULL, ts TEXT NOT NULL, actor TEXT NOT NULL, event TEXT NOT NULL, block_no INTEGER, trial_id TEXT, payload TEXT NOT NULL);''')
 os.chmod(DB,0o600)

def require(ok,message='Action not allowed in this state'):
 if not ok: raise ValueError(message)
def new_trial(s):
 b=s['blocks'][s['block_index']]; ts=now()
 # While the previous trial's reset is pending the participant can already choose, but cannot send until reset_done.
 t={'id':str(uuid.uuid4()),'block_no':b['number'],'mode':b['mode'],'trial_no':s['trial_index']+1,'presented_at':ts,'submit_enabled_at':None if s.get('reset_pending') else ts,'guesses':[],'status':'in_progress'}
 s['trials'].append(t); s['phase']='select'; return t

def end_trial(s,t,ts):
 # A trial has ended (completed or aborted). The participant moves straight on (next selection or questionnaire)
 # while the operator returns objects and robot home; reset_done then unlocks the next Send / next block.
 if not s.get('reset_pending'):  # aborting a trial before anything moved keeps the earlier pending reset
  s['reset_pending']={'trial_id':t['id'],'block_no':t['block_no'],'mode':t['mode'],'object':t.get('picked_object') or (t['guesses'][-1]['object'] if t['guesses'] and t['guesses'][-1].get('pickup_completed_at') else None),'outcome':t.get('outcome') or t['status'],'since':ts}
 if s['trial_index']+1>=s['trials_per_block']: finish_or_survey(s)
 else: s['trial_index']+=1; new_trial(s)

def current(s): return s['trials'][-1] if s['trials'] else None
def prompts_for(obj): return [k for k,p in PROMPTS.items() if obj in p['candidates']]
def used_targets(s):
 # Objects the participant already chose in this block (aborted trials don't count).
 bn=s['blocks'][s['block_index']]['number']
 return [t['intended_object'] for t in s['trials'] if t['block_no']==bn and t.get('intended_object') and t['status']!='aborted']
def robot_target(s):
 # The object the teleoperator should act on right now (assigned next candidate, or the locked one).
 t=current(s)
 if not t or not t.get('prompt'): return None
 if s['phase']=='ready':
  used=[g['object'] for g in t['guesses']]; return next((o for o in t['guess_order'] if o not in used),None)
 return t['guesses'][-1]['object'] if t['guesses'] else None

def make_session(c, body):
 pid=str(body.get('participant_id','')).strip()
 if not pid:
  # Blank ID: assign a new random 4-digit participant ID not used before.
  used={r['id'] for r in c.execute('SELECT id FROM participants')}; free=[f'{i:04d}' for i in range(10000) if f'{i:04d}' not in used]
  require(free,'All 4-digit participant IDs are in use'); pid=random.choice(free)
 require(re.fullmatch(r'[A-Za-z0-9_-]{1,32}',pid),'Use a coded participant ID (letters, numbers, _ or -; max 32), or leave it blank for a new one.')
 n=body.get('trials',DEFAULT_TRIALS); require(type(n) is int and 1<=n<=MAX_TRIALS,f'Trials per condition must be a whole number from 1 to {MAX_TRIALS}.')
 row=c.execute('SELECT order_index FROM participants WHERE id=?',(pid,)).fetchone()
 if row: oi=row['order_index']
 else:
  counts={i:0 for i in range(4)}
  for r in c.execute('SELECT order_index,count(*) AS n FROM participants GROUP BY order_index'): counts[r['order_index']]=r['n']
  oi=random.choice([i for i in counts if counts[i]==min(counts.values())]); c.execute('INSERT INTO participants VALUES (?,?)',(pid,oi))
 order=ORDERS[oi][:]; selected=body.get('mode','all'); require(selected=='all' or selected in MODES,'Invalid condition')
 # Blocks are numbered within this session; a single-condition session has one block, numbered 1.
 blocks=[{'number':i+1,'mode':m} for i,m in enumerate(m for m in order if selected in ('all',m))]
 policy=body.get('guess_policy','random'); require(policy=='random','Randomized guesses are mandatory; manual selection is disabled')
 survey=body.get('survey','each'); require(survey in ('each','end'),'Invalid survey setting')
 # Voice (default): B/D speak "Do you mean ...?" instead of showing it, and a short sound marks every Yes/No prompt.
 voice=body.get('voice',True); require(type(voice) is bool,'Invalid voice setting')
 # Yes/No button order alternates between sessions (fixed within a session) to counterbalance any side bias.
 yes_left=c.execute('SELECT count(*) AS n FROM sessions').fetchone()['n']%2==0
 s={'id':uuid.uuid4().hex[:12],'participant_id':pid,'created_at':now(),'protocol_version':PROTOCOL_VERSION,'yes_left':yes_left,'order_index':oi,'planned_order':order,'blocks':blocks,'block_index':0,'trial_index':0,'trials_per_block':n,'guess_policy':policy,'survey_policy':survey,'voice':voice,'trials':[],'surveys':[],'phase':'waiting','version':0}
 c.execute('INSERT INTO sessions VALUES (?,?,?)',(s['id'],pid,json.dumps(s)))
 event(c,s,'operator','session_created',{'planned_order':order,'blocks':[b['mode'] for b in blocks],'guess_policy':policy,'survey_policy':survey,'voice':voice,'protocol_version':PROTOCOL_VERSION}); return s

def event(c,s,actor,name,payload=None,context=None):
 t=current(s); b=s['blocks'][s['block_index']] if s['blocks'] and s['block_index']<len(s['blocks']) else None
 bn,tid=context if context is not None else (b['number'] if b else None,t['id'] if t else None)
 c.execute('INSERT INTO events(session_id,ts,actor,event,block_no,trial_id,payload) VALUES (?,?,?,?,?,?,?)',(s['id'],now(),actor,name,bn,tid,json.dumps(payload or {},ensure_ascii=False)))

def save(c,s):
 s['version']+=1; c.execute('UPDATE sessions SET state=? WHERE id=?',(json.dumps(s,ensure_ascii=False),s['id']))

def confirmation_available(s,ts=None):
 # Server-side response gate: the gesture must be complete even if the text is already visible.
 t=current(s)
 if not t or not t['guesses']: return False
 g=t['guesses'][-1]
 return s['phase'] in ('confirm','post_pickup_confirm') and not g.get('response') and bool(g.get('confirm_at') and g['confirm_at']<=(ts or now()))

def question_visible(s,ts=None):
 t=current(s)
 if not t or not t['guesses'] or s['phase'] not in ('gesturing','confirm'): return False
 g=t['guesses'][-1]; due=g.get('question_due_at')
 return t['mode'] in ('B','D') and not g.get('response') and bool(due and due<=(ts or now()))

def finish_trial(t,ts,picked):
 # Trial outcome compares what the robot ended up with against the participant's chosen object.
 t.update(picked_object=picked,completed_at=ts,status='completed',outcome='no_object_accepted' if picked is None else 'correct_object' if picked==t['intended_object'] else 'wrong_object')

def apply_response(s,t,ts):
 # Every answer is accepted (right or wrong) once the server-side confirmation gate opens; wrong answers play out naturally.
 g=t['guesses'][-1]; response=g['response']; exhausted=len(t['guesses'])>=len(t['candidates'])
 if response=='yes':
  if t['mode']=='A': finish_trial(t,ts,g['object']); end_trial(s,t,ts)  # object already in the gripper
  else: s['phase']='execute_ready'
 elif exhausted: finish_trial(t,ts,None); end_trial(s,t,ts)  # every candidate was declined
 elif t['mode']=='A': s['phase']='retry_reset'
 elif t['mode']=='B':
  # The robot never moves in B, so the next question follows a No after a fixed pause instead of an operator click.
  used=[x['object'] for x in t['guesses']]; nxt=next(o for o in t['guess_order'] if o not in used); due=later(ts,B_NEXT_QUESTION_DELAY_MS)
  t['guesses'].append({'object':nxt,'locked_at':ts,'auto_shown':True,'question_due_at':due,'confirm_at':due}); s['phase']='confirm'
 else: s['phase']='ready'

def public_state(s,role):
 b=s['blocks'][min(s['block_index'],len(s['blocks'])-1)]; t=current(s)
 # Explicit allowlists. Never return raw trials, events or survey answers.
 v={'id':s['id'],'participant_id':s['participant_id'],'phase':s['phase'],'version':s['version'],'block_number':b['number'],'block_position':s['block_index']+1,'block_count':len(s['blocks']),'trial_number':s['trial_index']+1,'trials_per_block':s['trials_per_block']}
 if role=='participant': v.update(yes_left=s.get('yes_left',True),reset_pending=bool(s.get('reset_pending')),voice=s.get('voice',False))
 if role=='operator':
  v.update(mode=b['mode'],mode_label=MODES[b['mode']],guess_policy=s['guess_policy'],reset=s.get('reset_pending'),planned_order=s['planned_order'],conditions=[x['mode'] for x in s['blocks']],survey_policy=s['survey_policy'],voice=s.get('voice',False),protocol_version=s.get('protocol_version',1))
 if t and s['phase'] not in ('waiting','finished','aborted','survey'):
  tv={'id':t['id']}
  # Objects chosen so far in this block (including the current trial's, once sent).
  tv['used_targets']=used_targets(s)
  if t.get('prompt'):
   # Both screens see the participant's chosen object: the participant as a reminder, the operator as protocol context.
   tv.update(prompt=t['prompt'],prompt_text=PROMPTS[t['prompt']]['text'],candidates=t['candidates'],intended_object=t['intended_object'])
  if role=='operator':
   tv.update(guesses=[{'object':g['object'],'response':g.get('response')} for g in t['guesses']],robot_target=robot_target(s),note=t.get('operator_note'),outcome=t.get('outcome'))
  ts=now(); tv['confirmation_enabled']=confirmation_available(s,ts); text_visible=question_visible(s,ts)
  tv['confirmation_visible']=tv['confirmation_enabled'] or text_visible
  if role=='participant' and s['phase']=='post_pickup_confirm':
   tv['verification_question']='Was this the object you intended?'
  if role=='participant' and text_visible:
   # C never receives a candidate name or highlight; B/D see the explicit object name only when due.
   tv['question']=f'Do you mean the {OBJ[t["guesses"][-1]["object"]]["label"].lower()}?'
  if role=='operator' and t['guesses'] and b['mode']=='D':
   tv['early_gesture_pause']=t['guesses'][-1].get('gesture_ended_before_question_due',False)
  v['trial']=tv
 return v

def finish_or_survey(s):
 if s['survey_policy']=='each' or s['block_index']==len(s['blocks'])-1:
  s['phase']='survey'; s['surveys'].append({'block_no':s['blocks'][s['block_index']]['number'],'shown_at':now()})
 else: advance_block(s)

def advance_block(s):
 if s['block_index']+1>=len(s['blocks']): s['phase']='finished'; s['finished_at']=now()
 else: s['block_index']+=1; s['trial_index']=0; s['phase']='between_blocks'

def action(c,s,role,a,p):
 require(s.get('protocol_version')==PROTOCOL_VERSION or (role=='operator' and a in ('abort_trial','abort_session')),'This session uses an earlier protocol. Start a new session for the revised experiment.')
 phase=s['phase']; t=current(s); mode=s['blocks'][s['block_index']]['mode']; ts=now(); payload={}; event_context=(s['blocks'][s['block_index']]['number'],t['id'] if t else None)
 if role=='participant':
  if a=='submit_intent':
   require(phase=='select'); require(p.get('trial_id')==t['id'],'Stale trial'); require(not s.get('reset_pending'),'Please wait until the robot is back at its starting position.'); k=p.get('prompt'); target=p.get('target')
   require(target in OBJ,'Select an object'); require(target not in used_targets(s),'You already chose this object in this block; please pick another one')
   require(k in prompts_for(target),'Choose one of the instructions offered for your object')
   order=PROMPTS[k]['candidates'][:]; random.shuffle(order) # robot guess order is independent of the participant's target
   t.update(prompt=k,candidates=PROMPTS[k]['candidates'][:],intended_object=target,submitted_at=ts,guess_order=order); s['phase']='ready'; payload={'prompt':k,'candidate_count':len(order)}
  elif a=='respond':
   require(confirmation_available(s,ts),'Confirmation is not available yet or has already been answered'); require(p.get('trial_id')==t['id'],'Stale trial'); response=p.get('response'); require(response in ('yes','no'),'Choose Yes or No'); g=t['guesses'][-1]; require(p.get('attempt')==len(t['guesses']),'Stale confirmation')
   correct=response==('yes' if g['object']==t['intended_object'] else 'no')  # did the answer match the participant's own choice?
   g.update(response=response,answer_correct=correct,response_at=ts,response_ms_server=elapsed(g.get('confirm_at'),ts)); payload={'response':response,'attempt':len(t['guesses']),'answer_correct':correct}
   rt=p.get('response_ms_client')
   if isinstance(rt,(int,float)) and 0<=rt<=3600000: g['response_ms_client']=round(rt)
   apply_response(s,t,ts)
   if t['mode']=='B' and s['phase']=='confirm': payload.update(next_object=t['guesses'][-1]['object'],next_question_due_at=t['guesses'][-1]['question_due_at'])
  elif a=='survey_open':
   require(phase=='survey'); s['surveys'][-1].setdefault('opened_at',ts)
  elif a=='survey_submit':
   require(phase=='survey'); raw=p.get('answers'); require(isinstance(raw,dict),'Missing answers'); answers={}
   for q in QUESTION_ITEMS:
    v=raw.get(q['id'])
    if q['type']=='likert': require(type(v) is int and 1<=v<=7,f'Please answer question {q["id"][1:]}.'); answers[q['id']]=v
    else: answers[q['id']]=str(v or '').strip()[:2000]
   s['surveys'][-1].update(submitted_at=ts,answers=answers); advance_block(s)  # answers kept out of the event log
  else: raise ValueError('Unknown participant action')
 else:
  if phase=='ready' and a in ('pickup_done','gesture_start','gesture_pause'):
   # No separate "lock target" or start click: the first click for a candidate records the server-assigned guess.
   # A: Picked up. C: Done (the gesture is already finished, so there is no Start). D: Scan done / Start gesture (it starts the question timer).
   require(a=={'A':'pickup_done','C':'gesture_pause','D':'gesture_start'}.get(mode),'Action not allowed in this state')
   g={'object':robot_target(s),'locked_at':ts}; t['guesses'].append(g); payload={'object':g['object'],'attempt':len(t['guesses'])}
   phase=s['phase']={'A':'execute_ready','C':'gesturing','D':'gesture_ready'}[mode]
  if a=='start':
   require(phase in ('waiting','between_blocks')); require(not s.get('reset_pending'),'Confirm the reset first'); new_trial(s)
  elif a=='guess':
   # B, first candidate only (after the scan): show the text question about the server-assigned candidate. Later ones appear on their own.
   require(phase=='ready' and mode=='B'); choice=p.get('object'); require(choice==robot_target(s),'Use the assigned candidate; operator selection is disabled')
   g={'object':choice,'locked_at':ts,'question_due_at':ts,'confirm_at':ts}; t['guesses'].append(g); payload={'object':choice,'attempt':len(t['guesses'])}; s['phase']='confirm'
  elif a=='gesture_start':
   require(phase=='gesture_ready'); g=t['guesses'][-1]; g['gesture_started_at']=ts; s['phase']='gesturing'
   if mode=='D' and len(t['guesses'])==1: g['scan_done_at']=ts; payload['scan_done_at']=ts  # D's first click marks the end of the scan
   if mode=='D':
    due=later(ts,HYBRID_DELAY_MS)
    g['question_due_at']=due; payload.update(question_due_at=due,delay_ms=HYBRID_DELAY_MS)
  elif a=='gesture_pause':
   require(phase=='gesturing'); require(p.get('trial_id')==t['id'] and p.get('attempt')==len(t['guesses']),'Stale gesture'); g=t['guesses'][-1]; g['gesture_paused_at']=ts
   if mode=='C': g['confirm_at']=ts
   if mode=='D':
    g['confirm_at']=max(ts,g['question_due_at'])
    g['gesture_ended_before_question_due']=ts<=g['question_due_at']
    payload={'gesture_duration_ms':elapsed(g['gesture_started_at'],ts),'confirm_at':g['confirm_at'],'gesture_ended_before_question_due':g['gesture_ended_before_question_due']}
   s['phase']='confirm'
  elif a=='pickup_done':
   # The teleoperator is assumed to pick up the assigned object successfully; only an optional note is recorded.
   # One click after the pickup (no Start pickup step); 'executing' is only reachable in sessions started before this change.
   require(phase in ('execute_ready','executing')); g=t['guesses'][-1]; note=str(p.get('note','')).strip()[:500]
   g['pickup_completed_at']=ts
   if note: g['operator_note']=note
   payload={'object':g['object'],'attempt':len(t['guesses'])}
   if mode=='A': g['confirm_at']=ts; s['phase']='post_pickup_confirm'
   else: finish_trial(t,ts,g['object']); end_trial(s,t,ts)
  elif a=='retry_reset':
   require(mode=='A' and phase=='retry_reset'); require(p.get('trial_id')==t['id'] and p.get('attempt')==len(t['guesses']),'Stale reset')
   g=t['guesses'][-1]; require(g.get('response')=='no'); g['retry_reset_at']=ts
   payload={'attempt':len(t['guesses']),'reset_confirmed_at':ts}; s['phase']='ready'
  elif a=='reset_done':
   # Objects and robot are back in their starting positions after the previous trial.
   r=s.get('reset_pending'); require(r and phase!='aborted','No reset pending'); prev=next(x for x in s['trials'] if x['id']==r['trial_id'])
   prev['reset_confirmed_at']=ts; s['reset_pending']=None; event_context=(prev['block_no'],prev['id']); payload={'reset_ms':elapsed(r['since'],ts)}
   if phase=='select' and t is not prev: t['submit_enabled_at']=ts
  elif a=='next':
   # Sessions created before the overlapped reset only: 'trial_done' is no longer entered.
   require(phase=='trial_done'); t['reset_confirmed_at']=ts
   if s['trial_index']+1>=s['trials_per_block']: finish_or_survey(s)
   else: s['trial_index']+=1; new_trial(s)
  elif a=='abort_trial':
   require(phase in ('select','ready','gesture_ready','gesturing','confirm','execute_ready','executing','post_pickup_confirm','retry_reset')); reason=str(p.get('reason','')).strip()[:500]; t.update(status='aborted',completed_at=ts,operator_note=reason); payload={'reason':reason}; end_trial(s,t,ts)
  elif a=='abort_session':
   require(phase not in ('finished','aborted')); reason=str(p.get('reason','')).strip()[:500]  # reason is optional
   if t and t['status']=='in_progress': t.update(status='aborted',completed_at=ts,operator_note=reason)
   s['phase']='aborted'; s['finished_at']=ts; payload={'reason':reason}
  else: raise ValueError('Unknown operator action')
 event(c,s,role,a,payload,context=None if a=='start' else event_context); save(c,s)

# Used by participant to prevent a delayed click from responding to a different attempt.
def participant_view(s):
 v=public_state(s,'participant'); t=current(s)
 if v.get('trial') and s['phase'] in ('gesturing','confirm','post_pickup_confirm'): v['trial']['attempt']=len(t['guesses'])
 return v

def acknowledge_question(c,s,p):
 # This is an approximate audit marker, not synchronized physical telemetry. It never changes trial phase.
 require(s.get('protocol_version')==PROTOCOL_VERSION,'Older protocol')
 t=next((t for t in s['trials'] if t['id']==p.get('trial_id')),None); require(t and t['mode'] in ('B','D'),'Unknown question')
 i=p.get('attempt'); require(isinstance(i,int) and 1<=i<=len(t['guesses']),'Unknown attempt')
 g=t['guesses'][i-1]; ts=now(); require(g.get('question_due_at') and g['question_due_at']<=ts,'Question not due')
 if not g.get('question_render_ack_at') and s['phase'] not in ('finished','aborted'):
  g['question_render_ack_at']=ts
  event(c,s,'participant','question_render_ack',{'attempt':i},context=(t['block_no'],t['id']))
  # Audit-only write under the same lock as all state updates; no version bump.
  c.execute('UPDATE sessions SET state=? WHERE id=?',(json.dumps(s,ensure_ascii=False),s['id']))


def csv_cell(v):
 if isinstance(v,(dict,list)): v=json.dumps(v,ensure_ascii=False)
 if isinstance(v,str) and v.startswith(('=','+','-','@','\t','\r')): v="'"+v
 return v

def trial_rows(s):
 for t in s['trials']:
  gs=t['guesses']; target=t.get('intended_object'); initial=gs[0]['object'] if gs else None; is_a=t['mode']=='A'; is_d=t['mode']=='D'
  pickups=[g for g in gs if g.get('pickup_completed_at')]
  notes=[g['operator_note'] for g in gs if g.get('operator_note')]+([t['operator_note']] if t.get('operator_note') else [])
  clarifications=0 if is_a else sum(bool((g.get('question_due_at') or g.get('confirm_at')) and (g.get('question_due_at') or g.get('confirm_at'))<=(t.get('completed_at') or now())) for g in gs)
  yield {'participant_id':s['participant_id'],'session_id':s['id'],'protocol_version':s.get('protocol_version',1),'order_index':s['order_index']+1,'planned_order':'-'.join(s['planned_order']),'yes_button_left':int(s.get('yes_left',True)),'question_modality':'voice' if s.get('voice') else 'text',
   'block_no':t['block_no'],'condition':t['mode'],'trial_no':t['trial_no'],'trial_id':t['id'],'guess_policy':s['guess_policy'],'status':t['status'],
   'prompt':t.get('prompt'),'prompt_text':PROMPTS.get(t.get('prompt'),{}).get('text'),'candidate_count':len(t.get('candidates',[])) or None,'candidates':t.get('candidates'),
   'intended_object':target,'initial_guess':initial,'initial_guess_correct':int(initial==target) if initial and target else None,'picked_object':t.get('picked_object'),'outcome':t.get('outcome'),'task_success':int(t.get('outcome')=='correct_object') if t.get('outcome') else None,
   'attempt_count':len(gs),'clarification_count':clarifications,'rejection_count':sum(g.get('response')=='no' for g in gs),
   'post_pickup_confirmation_count':sum(bool(g.get('confirm_at')) for g in gs) if is_a else 0,'pickup_attempt_count':len(pickups),
   'retry_reset_count':sum(bool(g.get('retry_reset_at')) for g in gs),'answer_count':sum(bool(g.get('response')) for g in gs),'wrong_answer_count':sum(g.get('answer_correct') is False for g in gs),'wrong_yes_count':sum(g.get('answer_correct') is False and g.get('response')=='yes' for g in gs),'wrong_no_count':sum(g.get('answer_correct') is False and g.get('response')=='no' for g in gs),'attempts':gs,
   'hybrid_timing_deviation_count':sum(g.get('gesture_ended_before_question_due',False) for g in gs) if is_d else None,
   'hybrid_render_ack_after_pause_count':sum(bool(g.get('question_render_ack_at') and g.get('gesture_paused_at') and g['question_render_ack_at']>=g['gesture_paused_at']) for g in gs) if is_d else None,
   'hybrid_render_ack_missing_count':sum(bool(g.get('question_due_at') and g.get('gesture_paused_at') and not g.get('question_render_ack_at')) for g in gs) if is_d else None,
   'presented_at':t.get('presented_at'),'submit_enabled_at':t.get('submit_enabled_at',t.get('presented_at')),'submitted_at':t.get('submitted_at'),'first_pickup_done_at':pickups[0]['pickup_completed_at'] if pickups else None,'completed_at':t.get('completed_at'),'reset_confirmed_at':t.get('reset_confirmed_at'),
   'selection_ms':elapsed(t.get('presented_at'),t.get('submitted_at')),'task_ms':elapsed(t.get('submitted_at'),t.get('completed_at')),
   'operator_note':' | '.join(notes)}

def load_sessions(c,done_only=True):
 sessions=[json.loads(r['state']) for r in c.execute('SELECT state FROM sessions ORDER BY rowid')]
 return [s for s in sessions if s['phase'] in ('finished','aborted')] if done_only else sessions

def survey_rows(sessions):
 # One row per questionnaire, with raw 1–7 answers (reverse-coding is left to the analysis).
 return [{'participant_id':s['participant_id'],'session_id':s['id'],'condition':next(b['mode'] for b in s['blocks'] if b['number']==r['block_no']),**{k:v for k,v in r.items() if k!='answers'},**r.get('answers',{})} for s in sessions for r in s['surveys']]

def answer_counts(trials):
 # Yes/No accuracy over completed trials. A "target" answer is one about the participant's own object (correct = Yes);
 # an "other" answer is about any other candidate (correct = No).
 n={'trials':len(trials),'successes':sum(t.get('outcome')=='correct_object' for t in trials),'answers':0,'target_answers':0,'other_answers':0,'wrong_yes':0,'wrong_no':0}
 for t in trials:
  for g in t['guesses']:
   if not g.get('response'): continue
   n['answers']+=1; own=g['object']==t.get('intended_object'); n['target_answers' if own else 'other_answers']+=1
   if own and g['response']=='no': n['wrong_no']+=1
   if not own and g['response']=='yes': n['wrong_yes']+=1
 rate=lambda a,b:round(a/b,3) if b else None
 n.update(wrong=n['wrong_yes']+n['wrong_no'],accuracy=rate(n['answers']-n['wrong_yes']-n['wrong_no'],n['answers']),wrong_yes_rate=rate(n['wrong_yes'],n['other_answers']),wrong_no_rate=rate(n['wrong_no'],n['target_answers']),success_rate=rate(n['successes'],n['trials']))
 return n
def accuracy_rows(sessions):
 # One row per participant × block, plus a per-condition summary; flags A/B blocks with 2+ wrong answers (likely inattention).
 rows=[]
 for s in sessions:
  for b in s['blocks']:
   ts=[t for t in s['trials'] if t['block_no']==b['number'] and t['status']=='completed']
   if ts: rows.append({'participant_id':s['participant_id'],'session_id':s['id'],'block_no':b['number'],'condition':b['mode'],**answer_counts(ts)})
 for r in rows: r['flag']=r['condition'] in 'AB' and r['wrong']>=2
 summary=[]
 for cond in sorted({r['condition'] for r in rows}):
  ts=[t for s in sessions for t in s['trials'] if t['mode']==cond and t['status']=='completed']
  summary.append({'condition':cond,'label':MODES[cond],'participants':len({r['participant_id'] for r in rows if r['condition']==cond}),**answer_counts(ts)})
 return rows,summary

def records(c):
 # Everything for the admin page's tables, including sessions still in progress.
 sessions=load_sessions(c,done_only=False)
 accuracy,accuracy_summary=accuracy_rows(list(reversed(sessions)))
 scores=[{'participant_id':s['participant_id'],'session_id':s['id'],'block_no':r['block_no'],'condition':next(b['mode'] for b in s['blocks'] if b['number']==r['block_no']),**scale_scores(r['answers'])} for s in reversed(sessions) for r in s['surveys'] if r.get('answers')]
 return {'questions':[q['id'] for q in QUESTION_ITEMS],
  'sessions':[{'participant_id':s['participant_id'],'session_id':s['id'],'phase':s['phase'],'conditions':'-'.join(b['mode'] for b in s['blocks']),'trials_per_block':s['trials_per_block'],'created_at':s['created_at'],'finished_at':s.get('finished_at'),
    'trials_completed':sum(t['status']=='completed' for t in s['trials']),'trials_aborted':sum(t['status']=='aborted' for t in s['trials']),'questionnaires':sum(bool(r.get('submitted_at')) for r in s['surveys'])} for s in reversed(sessions)],
  'trials':[{k:v for k,v in r.items() if k!='attempts'} for s in reversed(sessions) for r in trial_rows(s)],
  'surveys':[r for r in survey_rows(list(reversed(sessions)))],
  'scales':SCALES,'scores':scores,'score_summary':score_summary(scores),'accuracy':accuracy,'accuracy_summary':accuracy_summary}

def export(c,kind):
 # Exports include finished or aborted sessions only.
 sessions=load_sessions(c)
 if kind=='trials.csv':
  rows=[r for s in sessions for r in trial_rows(s)]; headers=list(rows[0]) if rows else ['participant_id','session_id','condition','trial_id','status']
 elif kind=='surveys.csv':
  rows=survey_rows(sessions)
  headers=['participant_id','session_id','condition','block_no','shown_at','opened_at','submitted_at']+[q['id'] for q in QUESTION_ITEMS]
 elif kind=='events.csv':
  allowed={s['id'] for s in sessions}; rows=[dict(r) for r in c.execute('SELECT * FROM events ORDER BY id') if r['session_id'] in allowed]; headers=['id','session_id','ts','actor','event','block_no','trial_id','payload']
 elif kind=='sessions.json': return json.dumps(sessions,ensure_ascii=False,indent=2).encode(),'application/json'
 else: raise ValueError('Unknown export')
 out=io.StringIO(); w=csv.DictWriter(out,fieldnames=headers,extrasaction='ignore'); w.writeheader(); w.writerows({k:csv_cell(v) for k,v in r.items()} for r in rows); return out.getvalue().encode('utf-8-sig'),'text/csv; charset=utf-8'

class Handler(BaseHTTPRequestHandler):
 def log_message(self,fmt,*args):
  # No access logs containing participant IDs, headers, or submissions.
  pass
 def send(self,data,status=200,ctype='application/json; charset=utf-8',extra=None):
  if not isinstance(data,bytes): data=json.dumps(data,ensure_ascii=False).encode()
  self.send_response(status); self.send_header('Content-Type',ctype); self.send_header('Content-Length',str(len(data))); self.send_header('Cache-Control','no-store'); self.send_header('X-Content-Type-Options','nosniff'); self.send_header('Referrer-Policy','no-referrer'); self.send_header('X-Frame-Options','DENY'); self.send_header('Content-Security-Policy',"default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'")
  for k,v in (extra or {}).items(): self.send_header(k,v)
  self.end_headers(); self.wfile.write(data)
 def key(self): return self.headers.get('Authorization','').removeprefix('Bearer ')
 def run(self,method):
  path=urlparse(self.path).path
  try:
   if method=='GET' and not path.startswith('/api/'):
    routes={'/':'participant.html','/participant':'participant.html','/operator':'operator.html','/admin':'admin.html','/app.css':'app.css','/shared.js':'shared.js','/participant.js':'participant.js','/operator.js':'operator.js','/admin.js':'admin.js','/tabletop.jpg':'tabletop.jpg'}
    if path not in routes: return self.send({'error':'Not found'},404)
    f=ROOT/'static'/routes[path]; ext=f.suffix; typ={'.html':'text/html; charset=utf-8','.css':'text/css; charset=utf-8','.js':'text/javascript; charset=utf-8','.jpg':'image/jpeg'}[ext]; return self.send(f.read_bytes(),ctype=typ)
   p={}
   if method=='POST':
    size=int(self.headers.get('Content-Length','0')); require(0<size<=16000,'Invalid request body'); p=json.loads(self.rfile.read(size)); require(isinstance(p,dict),'Invalid JSON')
   with LOCK,connect() as c:
    if path=='/api/catalog' and method=='GET': return self.send({'objects':OBJECTS,'prompts':PROMPTS,'questionnaire':QUESTIONNAIRE})
    # Operator and admin endpoints have no access code; run this only on a trusted lab network.
    if path.startswith('/api/operator/'):
     if path=='/api/operator/sessions' and method=='GET':
      rows=[]
      for r in c.execute('SELECT state FROM sessions ORDER BY rowid DESC'):
       s=json.loads(r['state']); v=public_state(s,'operator'); rows.append({k:v[k] for k in ('id','participant_id','phase','block_number','block_count','mode','trial_number')})
      return self.send(rows)
     if path=='/api/operator/create' and method=='POST':
      s=make_session(c,p); return self.send({'state':public_state(s,'operator')})
     sid=parse_qs(urlparse(self.path).query).get('id',[''])[0] if method=='GET' else p.get('session_id',''); r=c.execute('SELECT state FROM sessions WHERE id=?',(sid,)).fetchone(); require(r,'Session not found'); s=json.loads(r['state'])
     if path=='/api/operator/state' and method=='GET': return self.send({'state':public_state(s,'operator')})
     if path=='/api/operator/action' and method=='POST':
      # The trial/attempt guard protects the Done click against stale gestures.
      require(p.get('version')==s['version'] or (p.get('action')=='gesture_pause' and s['phase']=='gesturing'),'State changed; review the updated screen and try again'); action(c,s,'operator',p.get('action'),p); return self.send({'state':public_state(s,'operator')})
    if path.startswith('/api/participant/'):
     # Participants sign in with their participant ID; it opens their most recently created session.
     r=c.execute('SELECT state FROM sessions WHERE participant_id=? ORDER BY rowid DESC LIMIT 1',(self.key(),)).fetchone()
     if not r: raise PermissionError('Participant ID not found')
     s=json.loads(r['state'])
     if path=='/api/participant/state' and method=='GET': return self.send(participant_view(s))
     if path=='/api/participant/question-rendered' and method=='POST':
      acknowledge_question(c,s,p); return self.send({'ok':True})
     if path=='/api/participant/action' and method=='POST':
      require(p.get('version')==s['version'] or (p.get('action')=='respond' and confirmation_available(s)),'State changed; review the updated screen and try again'); action(c,s,'participant',p.get('action'),p); return self.send(participant_view(s))
    if path.startswith('/api/admin/export/') and method=='GET':
     kind=path.rsplit('/',1)[-1]
     if kind=='records': return self.send(records(c))
     data,typ=export(c,kind); return self.send(data,ctype=typ,extra={'Content-Disposition':f'attachment; filename="{kind}"'})
   self.send({'error':'Not found'},404)
  except PermissionError as e: self.send({'error':str(e)},403)
  except (ValueError,KeyError,TypeError,OverflowError) as e: self.send({'error':str(e)},400)
  except (BrokenPipeError,ConnectionResetError): pass
  except Exception as e:
   print('Server error:',type(e).__name__,str(e),flush=True); self.send({'error':'Server error; contact the study team'},500)
 def do_GET(self): self.run('GET')
 def do_POST(self): self.run('POST')

def main():
 p=argparse.ArgumentParser(); p.add_argument('--host',default='127.0.0.1'); p.add_argument('--port',type=int,default=8000); p.add_argument('--data',default=str(ROOT/'data')); args=p.parse_args(); init(args.data)
 print(f'Participant: http://{args.host}:{args.port}/participant\nOperator: http://{args.host}:{args.port}/operator\nAdmin: http://{args.host}:{args.port}/admin\nData: {DB}\nNo access codes: run this only on a trusted lab network.',flush=True)
 ThreadingHTTPServer((args.host,args.port),Handler).serve_forever()
if __name__=='__main__': main()
