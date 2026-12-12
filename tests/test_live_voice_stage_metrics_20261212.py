"""Live Voice stage latencies reach Run Diagnostics (2026-12-12): each measured once per turn, from the end of the
user's turn to the first word heard, and a failing diagnostics hook never breaks the call."""
import unittest
from live_voice import LiveVoiceSession

class StageMetricTests(unittest.TestCase):
 def setUp(self):
  self.now=0.;self.metrics=[]
  self.s=LiveVoiceSession(lambda e:None,lambda:self.now,metric=lambda *a:self.metrics.append(a))
  self.s.start('a');self.s.tick(chat='a',busy=False)
 def at(self,seconds):self.now=seconds
 def run_turn(self):
  s=self.s;turn=s.begin_capture(s.session_id,s.generation,'a',False,False)
  self.at(.4);s.speech_detected(s.session_id,turn)
  self.at(2.0);self.assertTrue(s.finalized(s.session_id,turn))
  self.at(2.6);self.assertTrue(s.claim_submission(s.session_id,turn));s.bind_response('m1')
  self.at(3.5);s.mark('first_llm_token')
  self.at(4.1);s.tick(chat='a',busy=True,speech={'state':'speaking','messageId':'m1','metrics':{'time_to_first_audio_ms':300}})
  return turn
 def test_each_stage_latency_is_reported_once(self):
  self.run_turn()
  got={name:(ms,slow) for name,ms,slow in self.metrics}
  self.assertEqual(got['voice.stt_final_ms'],(600.0,1200))
  self.assertEqual(got['voice.llm_first_token_ms'],(900.0,2000))
  self.assertEqual(got['voice.tts_first_audio_ms'],(600.0,1500))
  self.assertEqual(got['voice.reply_latency_ms'],(2100.0,3000))
  count=len(self.metrics)
  self.at(5);self.s.tick(chat='a',busy=True,speech={'state':'speaking','messageId':'m1','metrics':{'time_to_first_audio_ms':300}})
  self.s.mark('first_llm_token')
  self.assertEqual(len(self.metrics),count)
 def test_a_broken_hook_never_breaks_the_turn(self):
  def boom(*a):raise RuntimeError('diagnostics off')
  self.s.metric=boom
  self.run_turn()
  self.assertEqual(self.s.state,'speaking')
 def test_without_a_hook_nothing_is_reported(self):
  self.s.metric=None;self.run_turn();self.assertEqual(self.metrics,[])

if __name__=='__main__':unittest.main()
