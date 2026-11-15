"""Questions about the application itself (owner report 2026-11-15).

"what are this offline studio app capabilities list all of them", asked in a chat whose earlier message used "we",
was treated as a history search and answered with ten quoted fragments of old chats."""
import unittest

import conversation_memory as cm
import tool_registry as tr


class CapabilityQuestionTests(unittest.TestCase):
    def test_questions_about_the_app_are_recognised(self):
        for text in ('what are this offline studio app capabilities list all of them', 'What can you do?',
                     'what features does this app have', 'what are your capabilities', 'tell me everything about Offline Studio',
                     'what is offline studio capable of', 'List all your features', 'Does Offline Studio support Bluetooth printing?',
                     'can this app translate PDFs?', 'Is there a dark mode option in the app?'):
            self.assertTrue(tr.is_app_capability_question(text), text)

    def test_other_requests_are_not(self):
        for text in ('can you write an essay on climate change', 'what are the features of the iPhone 16',
                     'list the functions of a mitochondria', 'can you tell me the features of python 3.13',
                     'Find the conversation where we discussed Offline Studio'):
            self.assertFalse(tr.is_app_capability_question(text), text)


class CapabilityRegistryTests(unittest.TestCase):
    def test_unconfigured_features_are_marked_and_never_called_available(self):
        rows = {row['feature']: row for row in tr.capability_registry({'chat_model_loaded': True})}
        self.assertEqual(rows['Image generation']['status'], 'needs setup')
        self.assertEqual(rows['Local chat with the loaded model']['status'], 'available')
        context = tr.capability_context({'chat_model_loaded': True}, 'Local 9B')
        self.assertIn('- Image generation (needs setup):', context)
        self.assertIn('Active chat model: Local 9B.', context)

    def test_every_area_is_listed_with_where_to_start(self):
        context = tr.capability_context({key: True for key in ('chat_model_loaded', 'web_allowed', 'memory_enabled', 'image_generation',
                                                               'vision', 'speech_input', 'read_aloud', 'email_configured')})
        for area in ('Chat:', 'Web research:', 'Memory:', 'Documents and knowledge:', 'Images:', 'Voice:', 'PC assistant:', 'Agent:', 'Models:'):
            self.assertIn(area, context)
        self.assertNotIn(' (needs setup):', context)
        self.assertIn('[Image Studio', context)
        self.assertLess(len(context), 5200)  # fits beside a 4,096-token chat window

    def test_the_answer_instruction_forbids_quoting_old_chats(self):
        self.assertIn('not from earlier chats', tr.CAPABILITY_ANSWER)
        self.assertIn('Never claim a feature the registry does not list', tr.CAPABILITY_ANSWER)


class HistoryFollowUpTests(unittest.TestCase):
    def test_a_pronoun_does_not_turn_a_new_question_into_a_history_search(self):
        recent = [{'role': 'user', 'content': 'we should make the sidebar darker'}, {'role': 'assistant', 'content': 'Done.'}]
        intent = cm.memory_intent('what are this offline studio app capabilities list all of them', recent)
        self.assertFalse(intent['retrieve'])

    def test_a_follow_up_to_a_history_question_still_searches_history(self):
        recent = [{'role': 'user', 'content': 'what did we decide about the inference architecture?'},
                  {'role': 'assistant', 'content': 'You chose the bundled llama.cpp server.'}]
        self.assertTrue(cm.memory_intent('why did we choose that?', recent)['retrieve'])
        self.assertTrue(cm.memory_intent('and was it faster than this?', recent)['retrieve'])

    def test_explicit_history_requests_are_unchanged(self):
        for text in ('Find the conversation where we discussed the inference architecture',
                     'Show me the chat in which I talked about my resume', 'Which chat did we discuss the sidebar in?'):
            self.assertTrue(cm.memory_intent(text)['retrieve'], text)
        self.assertTrue(cm.memory_intent('What did we decide about the standalone inference architecture?')['retrieve'])
        self.assertFalse(cm.memory_intent('Tell me everything about Offline Studio')['retrieve'])


if __name__ == '__main__':
    unittest.main()
