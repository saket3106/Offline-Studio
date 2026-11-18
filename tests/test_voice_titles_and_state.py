"""Voice-mode titling, research skip and state labels (owner evidence 01/02/14)."""
import unittest

from app import answer_title, clean_model_title, refusal_answer
from live_voice import voice_response_policy


class VoiceTitleTests(unittest.TestCase):
    def test_title_comes_from_the_answer_not_the_transcript(self):
        self.assertEqual(answer_title('Machine learning is a way for computers to learn patterns.'), 'Machine learning')
        self.assertEqual(answer_title('Sure! The capital of France is Paris.'), 'The capital of France')
        self.assertEqual(answer_title('Yes.'), '')
        self.assertLessEqual(len(answer_title('Quantum computers use qubits to represent many states at once.').split()), 6)

    def test_refusals_never_become_chat_titles(self):
        """Real app 13zj: "No File System Access" / "No Access To Project" titles came from refusal answers."""
        self.assertTrue(refusal_answer("I don't have access to your file system, but here is how to check it."))
        self.assertTrue(refusal_answer('**Sorry**, I cannot open that project.'))
        self.assertFalse(refusal_answer('The capital of Japan is Tokyo.'))
        self.assertEqual(answer_title("I don't have access to your project folder."), '')
        for bad in ('No File System Access', 'No Access To Project', 'Unable To Access Files', 'Feature Not Available', 'Lack of Internet Access'):
            self.assertEqual(clean_model_title('{"title": "%s"}' % bad), '', bad)
        # PARITY A2: titles are sentence case; names keep their capitals.
        for good, shown in (('Capital Of Japan', 'Capital of Japan'), ('Python Script Review', 'Python script review'),
                            ('Access Control Lists Explained', 'Access control lists explained'), ('No-Code App Builders', 'No-Code app builders'),
                            ('Capital of Japan', 'Capital of Japan'), ('Trip to Lonavala', 'Trip to Lonavala')):
            self.assertEqual(clean_model_title('{"title": "%s"}' % good), shown, good)

    def test_short_spoken_answers_by_default(self):
        policy = voice_response_policy('what is machine learning', 900)
        self.assertFalse(policy['long_response']); self.assertLessEqual(policy['max_tokens'], 192)
        self.assertIn('1 to 4 short sentences', policy['instruction']); self.assertIn('No markdown', policy['instruction'])

    def test_explicit_length_is_still_honoured(self):
        self.assertTrue(voice_response_policy('explain transformers in 500 words', 4000)['long_response'])


if __name__ == '__main__':
    unittest.main()
