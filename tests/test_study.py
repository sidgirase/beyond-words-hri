import csv, datetime, io, json, sys, tempfile, threading, time, unittest
from unittest.mock import patch
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import server


class Run:
 """One study session driven through the HTTP API, tracking the operator's latest view."""
 def __init__(self,tc,body):
  self.tc=tc; self.s=tc.request('/api/operator/create','',body)['state']; self.sid=self.s['id']; self.pid=self.s['participant_id']
 def refresh(self): self.s=self.tc.request('/api/operator/state?id='+self.sid,'')['state']; return self.s
 def op(self,action,code=200,**args):
  r=self.tc.request('/api/operator/action','',{'session_id':self.sid,'version':self.s['version'],'action':action,**args},code=code)
  if code==200: self.s=r['state']
  return r
 def pv(self): return self.tc.request('/api/participant/state',self.pid)
 def part(self,action,code=200,**args):
  r=self.tc.request('/api/participant/action',self.pid,{'version':self.pv()['version'],'action':action,**args},code=code); self.refresh(); return r
 def submit(self,target,prompt=None,code=200):
  t=self.pv()['trial']; return self.part('submit_intent',code=code,trial_id=t['id'],prompt=prompt or server.prompts_for(target)[0],target=target)
 def truthful(self): return 'yes' if self.s['trial']['robot_target']==self.s['trial']['intended_object'] else 'no'
 def respond(self,response=None,code=200):
  t=self.pv()['trial']; return self.part('respond',code=code,trial_id=t['id'],attempt=t['attempt'],response=response or self.truthful(),response_ms_client=100)
 def ask_b(self,advance):
  """B: the operator shows the first question; after a No the next one appears on its own after a fixed pause."""
  if self.s['phase']=='ready': self.op('guess',object=self.s['trial']['robot_target'])
  else: self.tc.assertFalse(self.pv()['trial']['confirmation_visible']); advance(milliseconds=server.B_NEXT_QUESTION_DELAY_MS); self.refresh()


class StudyTest(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.tmp=tempfile.TemporaryDirectory(); server.init(cls.tmp.name)
  cls.http=server.ThreadingHTTPServer(('127.0.0.1',0),server.Handler); cls.base='http://127.0.0.1:'+str(cls.http.server_port)
  cls.thread=threading.Thread(target=cls.http.serve_forever,daemon=True); cls.thread.start()
 @classmethod
 def tearDownClass(cls):
  cls.http.shutdown(); cls.http.server_close(); cls.tmp.cleanup()
 def request(self,path,key='',body=None,code=200,raw=False):
  req=Request(self.base+path,headers={'Authorization':'Bearer '+key,**({'Content-Type':'application/json'} if body is not None else {})},data=json.dumps(body).encode() if body is not None else None)
  try:
   with urlopen(req,timeout=5) as r: self.assertEqual(r.status,code); data=r.read()
  except HTTPError as e: self.assertEqual(e.code,code); data=e.read()
  return data if raw else json.loads(data)
 def fake_clock(self):
  clock=[datetime.datetime(2026,11,24,12,tzinfo=datetime.timezone.utc)]
  p=patch.object(server,'now',side_effect=lambda:clock[0].isoformat(timespec='milliseconds')); p.start(); self.addCleanup(p.stop)
  def advance(**kw): clock[0]+=datetime.timedelta(**kw)
  return advance
 def export_rows(self,sid):
  rows=csv.DictReader(io.StringIO(self.request('/api/admin/export/trials.csv','',raw=True).decode('utf-8-sig')))
  return [r for r in rows if r['session_id']==sid]

 def run_trial(self,run,target,advance):
  """Play one trial with truthful answers; the teleoperator always does what the command says."""
  run.submit(target); s=run.s; mode=s['mode']
  self.assertEqual(s['trial']['intended_object'],target); self.assertEqual(run.pv()['trial']['intended_object'],target)
  while True:
   goal=run.s['trial']['robot_target']; self.assertIn(goal,run.s['trial']['candidates'])
   if mode=='B' and run.s['trial']['guesses']:
    # After a No, B's next question appears by itself after a fixed pause: no operator click, nothing shown yet.
    self.assertEqual(run.s['phase'],'confirm'); pv=run.pv()['trial']; self.assertFalse(pv['confirmation_visible']); self.assertNotIn('question',pv)
    run.op('guess',code=400,object=goal); run.respond(code=400); advance(milliseconds=server.B_NEXT_QUESTION_DELAY_MS-1); self.assertFalse(run.pv()['trial']['confirmation_visible']); advance(milliseconds=1)
   else:
    self.assertEqual(run.s['phase'],'ready')
    if mode=='B': run.op('guess',object=goal)
   if mode=='A':
    advance(seconds=5); run.op('pickup_done',note='')
    self.assertEqual(run.pv()['trial']['verification_question'],'Was this the object you intended?')
    advance(seconds=1); run.respond()
    if goal==target: self.assertEqual(run.s['reset']['outcome'],'correct_object'); break
    self.assertEqual(run.s['phase'],'retry_reset'); advance(seconds=2); run.op('retry_reset',trial_id=run.s['trial']['id'],attempt=len(run.s['trial']['guesses'])); continue
   if mode in ('C','D'):
    run.op('guess',code=400,object=goal); run.op('pickup_done',code=400)  # no separate lock step
    if mode=='C':
     # C has no Start click: the single Done click (after the gesture) records the candidate and shows Yes / No.
     run.op('gesture_start',code=400); n=len(run.s['trial']['guesses']); run.op('gesture_pause',trial_id=run.s['trial']['id'],attempt=n+1)
     g=run.s['trial']['guesses'][-1]; self.assertEqual(g['object'],goal)
    else:
     run.op('gesture_pause',code=400,trial_id=run.s['trial']['id'],attempt=len(run.s['trial']['guesses'])+1)  # D still needs Start (it starts the question timer)
     run.op('gesture_start'); self.assertEqual((run.s['phase'],run.s['trial']['guesses'][-1]['object']),('gesturing',goal)); self.assertNotIn('question',run.pv()['trial'])
     # The question text appears at the delay while the arm is still moving; Yes / No stays disabled until Done.
     advance(milliseconds=server.HYBRID_DELAY_MS); pv=run.pv()['trial']; self.assertTrue(pv['confirmation_visible']); self.assertFalse(pv['confirmation_enabled']); self.assertIn('question',pv); run.respond(code=400)
     advance(seconds=1); run.op('gesture_pause',trial_id=run.s['trial']['id'],attempt=len(run.s['trial']['guesses']))
   pv=run.pv(); self.assertEqual(pv['phase'],'confirm'); self.assertTrue(pv['trial']['confirmation_enabled']); self.assertEqual('question' in pv['trial'],mode in ('B','D'))
   if mode in ('B','D'): self.assertEqual(pv['trial']['question'],f'Do you mean the {server.OBJ[goal]["label"].lower()}?')
   run.respond()
   if goal==target: break
  if mode!='A':
   self.assertEqual(run.s['phase'],'execute_ready'); run.op('pickup_done',note='Gripper slipped once')
  # The participant moves straight on (next selection or questionnaire) while the operator resets.
  r=run.s['reset']; self.assertEqual((r['outcome'],r['object']),('correct_object',target)); self.assertIn(run.s['phase'],('select','survey'))
  run.op('reset_done'); self.assertIsNone(run.s['reset'])

 def test_complete_four_conditions(self):
  advance=self.fake_clock()
  self.request('/api/operator/create','',{'participant_id':'REJECT_MANUAL','guess_policy':'manual'},code=400)
  for bad in (0,12,2.5,'6',None): self.request('/api/operator/create','',{'participant_id':'BAD_PLAN','trials':bad},code=400)
  self.assertEqual(self.request('/api/operator/create','',{'participant_id':'ODD_PLAN','trials':9,'mode':'B'})['state']['trials_per_block'],9)
  run=Run(self,{'participant_id':'TEST001','trials':6,'mode':'all','survey':'each'}); order=run.s['planned_order']
  self.assertEqual(set(order),set('ABCD')); self.assertEqual(run.s['conditions'],order); self.assertEqual(run.s['block_count'],4)
  targets=[o['id'] for o in server.OBJECTS][:6]
  for n,mode in enumerate(order):
   run.op('start'); self.assertEqual(run.s['mode'],mode); self.assertEqual(run.s['block_number'],n+1)
   for target in targets:
    if target==targets[0] and n==0: self.assertFalse(any(x['id']==run.sid for x in self.request('/api/admin/export/sessions.json','')))
    self.run_trial(run,target,advance)
   self.assertEqual(run.s['phase'],'survey'); run.part('survey_open')
   answers={f'Q{i}':(n+i)%7+1 for i in range(1,16)}|{'Q16':'It pointed at objects','Q17':''}
   if n==0:
    for bad in ({**answers,'Q3':8},{**answers,'Q5':None},{k:v for k,v in answers.items() if k!='Q1'}): run.part('survey_submit',code=400,answers=bad)
    self.assertEqual(run.s['phase'],'survey')
   run.part('survey_submit',answers=answers); self.assertEqual(run.s['phase'],'between_blocks' if n<3 else 'finished')
  self.assertEqual(run.s['phase'],'finished')
  rows=self.export_rows(run.sid); self.assertEqual(len(rows),24)
  for r in rows:
   gs=json.loads(r['attempts']); self.assertEqual(r['status'],'completed'); self.assertEqual(r['picked_object'],r['intended_object']); self.assertEqual((r['wrong_answer_count'],r['outcome'],r['task_success']),('0','correct_object','1')); self.assertEqual(len({g['object'] for g in gs}),len(gs))
   if r['condition']=='A':
    self.assertEqual(int(r['clarification_count']),0); self.assertEqual(int(r['post_pickup_confirmation_count']),len(gs)); self.assertEqual(int(r['pickup_attempt_count']),len(gs)); self.assertEqual(int(r['retry_reset_count']),len(gs)-1)
   else:
    self.assertEqual(int(r['pickup_attempt_count']),1); self.assertEqual(int(r['post_pickup_confirmation_count']),0); self.assertEqual(r['operator_note'],'Gripper slipped once')
   if r['condition']=='B':
    self.assertEqual([bool(g.get('auto_shown')) for g in gs],[False]+[True]*(len(gs)-1)); self.assertEqual(int(r['clarification_count']),len(gs))
    for a,b in zip(gs,gs[1:]): self.assertEqual(server.elapsed(a['response_at'],b['question_due_at']),server.B_NEXT_QUESTION_DELAY_MS)
   if r['condition']=='C':
    for g in gs: self.assertNotIn('gesture_started_at',g); self.assertEqual(g['locked_at'],g['gesture_paused_at']); self.assertEqual(g['confirm_at'],g['gesture_paused_at'])
   if r['condition']=='D':
    self.assertEqual([bool(g.get('scan_done_at')) for g in gs],[True]+[False]*(len(gs)-1)); self.assertEqual(gs[0]['scan_done_at'],gs[0]['gesture_started_at'])
    for g in gs: self.assertEqual(server.elapsed(g['gesture_started_at'],g['question_due_at']),server.HYBRID_DELAY_MS); self.assertEqual(g['confirm_at'],max(g['gesture_paused_at'],g['question_due_at']))
  self.assertEqual(len(self.request('/api/admin/export/sessions.json','')[-1]['surveys']),4)
  surveys=[r for r in csv.DictReader(io.StringIO(self.request('/api/admin/export/surveys.csv',raw=True).decode('utf-8-sig'))) if r['session_id']==run.sid]
  self.assertEqual([r['condition'] for r in surveys],order); self.assertEqual(surveys[0]['Q1'],'2'); self.assertEqual(surveys[0]['Q16'],'It pointed at objects'); self.assertTrue(all(r['submitted_at'] for r in surveys))
  self.assertEqual([q['id'] for sec in self.request('/api/catalog')['questionnaire']['sections'] for q in sec['items']],[f'Q{i}' for i in range(1,19)])
  rec=self.request('/api/admin/export/records'); row=next(x for x in rec['sessions'] if x['session_id']==run.sid)
  self.assertEqual((row['phase'],row['trials_completed'],row['questionnaires']),('finished',24,4))
  self.assertEqual(len([t for t in rec['trials'] if t['session_id']==run.sid]),24); self.assertNotIn('attempts',rec['trials'][0]); self.assertEqual(len([x for x in rec['surveys'] if x['session_id']==run.sid]),4)
  # A later single-condition session keeps the participant's order but has one block, numbered 1.
  single=Run(self,{'participant_id':'TEST001','mode':'D'}).s
  self.assertEqual(single['planned_order'],order); self.assertEqual(single['conditions'],['D']); self.assertEqual((single['block_number'],single['block_count']),(1,1))

 def test_object_first_and_no_repeats_within_block(self):
  advance=self.fake_clock(); run=Run(self,{'participant_id':'REPEAT','mode':'B','trials':3}); run.op('start')
  self.assertEqual(run.pv()['trial']['used_targets'],[])
  run.submit('not-a-real-object',prompt='blue',code=400); run.submit('blue-cube',prompt='green',code=400)  # instruction must describe the chosen object
  self.assertEqual(run.pv()['phase'],'select')
  self.run_trial(run,'blue-cube',advance)
  self.assertEqual(run.pv()['trial']['used_targets'],['blue-cube'])
  run.submit('blue-cube',code=400)
  run.submit('lemon',prompt='fruit'); self.assertEqual(run.s['trial']['candidates'],server.PROMPTS['fruit']['candidates'])
  self.assertEqual(run.pv()['trial']['used_targets'],['blue-cube','lemon'])  # the participant screen shows earlier + current objects
  # An aborted trial frees its object again; the reason is optional.
  run.op('abort_trial'); self.assertEqual((run.s['reset']['outcome'],run.s['reset']['object']),('aborted',None)); run.op('reset_done'); self.assertEqual(run.pv()['trial']['used_targets'],['blue-cube'])

 def test_wrong_answers_are_accepted_and_play_out(self):
  advance=self.fake_clock(); run=Run(self,{'participant_id':'WRONG','mode':'B','trials':3}); run.op('start')
  self.assertIn('yes_left',run.pv())
  # 1) Wrong Yes: robot guesses the other cup, participant says Yes anyway -> that cup is picked up.
  with patch.object(server.random,'shuffle',side_effect=lambda xs:xs.reverse()): run.submit('blue-cup',prompt='cup')
  self.assertEqual(run.s['trial']['robot_target'],'green-cup'); run.op('guess',object='green-cup')
  self.assertEqual(run.pv()['trial']['question'],'Do you mean the green cup?'); run.respond('yes'); self.assertEqual(run.s['phase'],'execute_ready')
  run.op('pickup_done'); self.assertEqual((run.s['phase'],run.s['reset']['outcome'],run.s['reset']['object']),('select','wrong_object','green-cup')); run.op('reset_done')
  # 2) Wrong No on the right object, after a correct No: every candidate declined -> trial ends unresolved.
  with patch.object(server.random,'shuffle',side_effect=lambda xs:xs.reverse()): run.submit('blue-cube',prompt='cube')
  for _ in range(2): run.ask_b(advance); run.respond('no')
  self.assertEqual((run.s['phase'],run.s['reset']['outcome'],run.s['reset']['object']),('select','no_object_accepted',None))
  run.op('abort_session')
  rows=self.export_rows(run.sid)
  self.assertEqual((rows[0]['outcome'],rows[0]['picked_object'],rows[0]['task_success'],rows[0]['wrong_yes_count'],rows[0]['wrong_no_count']),('wrong_object','green-cup','0','1','0'))
  self.assertEqual((rows[1]['outcome'],rows[1]['picked_object'],rows[1]['wrong_answer_count'],rows[1]['wrong_no_count'],rows[1]['yes_button_left']),('no_object_accepted','','1','1',rows[0]['yes_button_left']))
  self.assertEqual([g['answer_correct'] for g in json.loads(rows[1]['attempts'])],[True,False])
  # Admin accuracy breakdown: 3 answers (2 about other objects, 1 about the participant's own), 1 wrong Yes, 1 wrong No.
  rec=self.request('/api/admin/export/records'); acc=next(r for r in rec['accuracy'] if r['session_id']==run.sid)
  self.assertEqual({k:acc[k] for k in ('condition','trials','answers','other_answers','target_answers','wrong_yes','wrong_no','accuracy','wrong_yes_rate','wrong_no_rate','success_rate','flag')},
   {'condition':'B','trials':2,'answers':3,'other_answers':2,'target_answers':1,'wrong_yes':1,'wrong_no':1,'accuracy':0.333,'wrong_yes_rate':0.5,'wrong_no_rate':1.0,'success_rate':0.0,'flag':True})
  self.assertIn('B',[r['condition'] for r in rec['accuracy_summary']])

 def test_A_retries_every_candidate_in_random_order(self):
  run=Run(self,{'participant_id':'A_RETRY','mode':'A'}); run.op('start')
  candidates=server.PROMPTS['cup']['candidates']; target=candidates[0]
  with patch.object(server.random,'shuffle',side_effect=lambda xs:xs.reverse()): run.submit(target,prompt='cup')
  for i,goal in enumerate(reversed(candidates)):
   self.assertEqual(run.s['trial']['robot_target'],goal); run.op('guess',code=400,object=goal); run.op('gesture_start',code=400); run.op('pickup_done'); self.assertEqual(run.s['trial']['guesses'][-1]['object'],goal)
   self.assertEqual(run.s['phase'],'post_pickup_confirm')
   if goal!=target:
    run.respond('no'); self.assertEqual(run.s['phase'],'retry_reset'); run.op('next',code=400); run.op('retry_reset',trial_id=run.s['trial']['id'],attempt=i+1)
   else: run.respond('yes'); self.assertEqual((run.s['reset']['outcome'],run.s['reset']['object']),('correct_object',target))

 def test_reset_overlaps_next_selection_and_questionnaire(self):
  advance=self.fake_clock(); run=Run(self,{'participant_id':'OVERLAP','mode':'B','trials':2,'survey':'each'}); run.op('start')
  def play(target,prompt):
   run.submit(target,prompt=prompt)
   while run.s['phase'] in ('ready','confirm'): run.ask_b(advance); run.respond()
   run.op('pickup_done')
  play('blue-cube','cube')
  # Trial 1 is over: the next selection shows at once, but Send stays locked until the operator confirms the reset.
  self.assertEqual(run.s['phase'],'select'); pv=run.pv(); self.assertTrue(pv['reset_pending']); self.assertEqual(pv['trial']['used_targets'],['blue-cube'])
  run.submit('lemon',prompt='fruit',code=400); run.op('start',code=400)
  advance(seconds=8); run.op('reset_done'); self.assertFalse(run.pv()['reset_pending']); run.op('reset_done',code=400)
  play('lemon','fruit')
  # Last trial of the block: straight to the questionnaire while the operator resets.
  self.assertEqual(run.s['phase'],'survey'); self.assertEqual(run.s['reset']['object'],'lemon'); self.assertTrue(run.pv()['reset_pending'])
  run.part('survey_submit',answers={f'Q{i}':4 for i in range(1,16)}|{'Q16':'','Q17':'','Q18':''}); self.assertEqual(run.s['phase'],'finished')
  run.op('reset_done'); self.assertIsNone(run.s['reset'])
  rows=self.export_rows(run.sid); self.assertTrue(all(r['reset_confirmed_at'] for r in rows))
  self.assertGreater(rows[1]['submit_enabled_at'],rows[1]['presented_at']); self.assertGreaterEqual(rows[1]['submitted_at'],rows[1]['submit_enabled_at'])

 def test_real_question_timer(self):
  run=Run(self,{'participant_id':'REAL_DELAY','mode':'D'}); run.op('start'); run.submit('banana')
  t=run.s['trial']; start=time.monotonic(); run.op('gesture_start'); run.op('gesture_pause',trial_id=t['id'],attempt=1)
  pv=run.pv(); self.assertFalse(pv['trial']['confirmation_visible']); self.assertNotIn('question',pv['trial'])
  while time.monotonic()-start<server.HYBRID_DELAY_MS/1000+.8:
   pv=run.pv()
   if pv['trial']['confirmation_visible']: break
   time.sleep(.05)
  self.assertTrue(pv['trial']['confirmation_visible']); self.assertGreaterEqual(time.monotonic()-start,server.HYBRID_DELAY_MS/1000-.01); self.assertIn('question',pv['trial']); self.assertTrue(pv['trial']['confirmation_enabled'])

 def test_scale_scores(self):
  ans={f'Q{i}':i%7+1 for i in range(1,16)}  # Q1=2 Q2=3 Q3=4 Q4=5 Q5=6 Q6=7 Q7=1 Q8=2 Q9=3 Q10=4 Q11=5 Q12=6 Q13=7 Q14=1 Q15=2
  sc=server.scale_scores(ans)
  self.assertEqual(sc,{'frustration':2,'workload':3.5,'trust':5.5,'understandability':round((7+(8-1)+2+(8-3))/4,3),'competence':round((4+5+(8-6)+7+(8-1)+2)/6,3)})
  self.assertIsNone(server.scale_scores({**ans,'Q2':None})['workload'])
  rows=[{'condition':'B',**sc},{'condition':'B',**{**sc,'trust':3.5}}]
  summ=server.score_summary(rows)[0]; self.assertEqual((summ['n'],summ['trust']['mean'],summ['trust']['sd']),(2,4.5,1.41))
 def test_every_object_has_instructions(self):
  for o in server.OBJECTS:
   keys=server.prompts_for(o['id']); self.assertGreaterEqual(len(keys),2,o['id'])
   sets=[tuple(server.PROMPTS[k]['candidates']) for k in keys]; self.assertEqual(len(sets),len(set(sets)),o['id'])  # no two instructions with identical candidates

 def test_stale_and_invalid_actions(self):
  run=Run(self,{'participant_id':'TEST002','mode':'B'}); v=run.s['version']; run.op('start'); self.request('/api/operator/action','',{'session_id':run.sid,'version':v,'action':'start'},code=400)
  self.request('/api/participant/state','NOT-AN-ID',code=403)
  run.submit('blue-cup'); run.op('pickup_done',code=400); run.op('gesture_start',code=400); run.op('guess',code=400,object='lemon')

 def test_voice_setting(self):
  # Voice is the default; the participant page gets the flag (the question text is still sent, to be spoken), exports record it.
  self.request('/api/operator/create','',{'mode':'B','voice':'yes'},code=400)
  for body,expected in (({'mode':'B'},'voice'),({'mode':'B','voice':False},'text')):
   run=Run(self,body); self.assertEqual(run.s['voice'],expected=='voice'); self.assertEqual(run.pv()['voice'],expected=='voice')
   run.op('start'); run.submit('blue-cup',prompt='cup'); run.op('guess',object=run.s['trial']['robot_target']); self.assertIn('question',run.pv()['trial'])
   run.op('abort_session'); self.assertEqual([r['question_modality'] for r in self.export_rows(run.sid)],[expected])
 def test_yes_button_side_alternates(self):
  sides=[self.request('/api/participant/state',Run(self,{'mode':'B'}).pid)['yes_left'] for _ in range(4)]
  self.assertEqual(sides,[sides[0],not sides[0]]*2)
 def test_portals_need_no_code(self):
  self.assertIsInstance(self.request('/api/operator/sessions'),list)
  self.assertTrue(self.request('/api/admin/export/events.csv',raw=True).startswith('﻿'.encode()))
  self.assertFalse(Path(self.tmp.name,'keys.json').exists())
 def test_generated_participant_id_and_join(self):
  ids=[self.request('/api/operator/create','',{'mode':'B'})['state']['participant_id'] for _ in range(3)]
  for pid in ids: self.assertRegex(pid,r'^[0-9]{4}$')
  self.assertEqual(len(set(ids)),3)
  self.assertEqual(self.request('/api/participant/state',ids[0])['participant_id'],ids[0])
  later=self.request('/api/operator/create','',{'participant_id':ids[0],'mode':'C'})['state']
  self.assertEqual(self.request('/api/participant/state',ids[0])['id'],later['id'])
  self.request('/api/participant/state','NOPE',code=403); self.request('/api/participant/state','',code=403)
if __name__=='__main__': unittest.main(verbosity=2)
