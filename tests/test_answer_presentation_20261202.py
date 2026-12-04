"""Owner 2026-12-02: "can we get answers like chatgpt ... with some diagram boxes structured chat engine". Answers use
sections, tables for comparisons and ```mermaid diagrams (drawn offline by frontend-source/src/diagram.js) when a
process is the point, diagram requests stay in chat instead of going to the image model, and whatever format the user
asks for or rules out wins."""
import unittest

from intelligence import CONVERSATION_STYLE, diagram_requested, response_plan
from image_pipeline import ImageOperation, select_image_operation
from router import image_turn_intent


class DiagramPlanTests(unittest.TestCase):
    def test_diagram_requests_get_the_supported_syntax(self):
        for text in ('draw a flowchart of the login process', 'make a mind map of video codecs',
                     'show me a sequence diagram for an HTTPS request', 'visualize the CI pipeline'):
            plan = response_plan(text)
            self.assertEqual(plan['kind'], 'diagram', text)
            for phrase in ('```mermaid', 'flowchart TD', 'sequenceDiagram', 'mindmap', 'at most 12 boxes', 'no style, classDef',
                           'Title<br/>short description', 'A --> B & C', 'S(["Input"])', 'stateDiagram-v2', 'Idle --> Busy : start', 'one ID per box'):
                self.assertIn(phrase, plan['guidance'], text)

    def test_processes_invite_one_diagram_and_simple_questions_do_not(self):
        for text in ('explain how does the TCP handshake work', 'give detailed info about the video encoding pipeline'):
            self.assertIn('```mermaid', response_plan(text)['guidance'], text)
        for text in ('What is the capital of Australia?', 'Explain recursion', 'write a poem about rain', 'hi'):
            self.assertNotIn('mermaid', response_plan(text)['guidance'], text)

    def test_ruling_out_a_diagram_wins(self):
        for text in ('explain how TCP works without diagrams', 'how does a refrigerator work, plain text only',
                     "draw the flow of a login but don't draw a diagram"):
            plan = response_plan(text)
            self.assertNotIn('```mermaid', plan['guidance'], text)
            self.assertNotEqual(plan['kind'], 'diagram', text)
        self.assertFalse(diagram_requested('no flowchart please, just explain it'))


class TableAndStyleTests(unittest.TestCase):
    def test_comparisons_are_side_by_side_tables_unless_ruled_out(self):
        plan = response_plan('Compare SSD and HDD for a gaming PC.')
        self.assertEqual(plan['kind'], 'comparison')
        self.assertIn('Markdown table with one column per item', plan['guidance'])
        plain = response_plan('compare ssd and hdd, no table')
        self.assertNotIn('Markdown table', plain['guidance'])
        self.assertIn('"no table": follow that exactly', plain['guidance'])
        self.assertEqual(response_plan('give me a table of planets but no table borders')['kind'], 'table')

    def test_brief_comparisons_stay_short(self):
        plan = response_plan('Briefly compare Python and JavaScript for a beginner')
        self.assertEqual(plan['detail'], 'short')
        self.assertNotIn('Markdown table', plan['guidance'])

    def test_style_asks_for_scannable_structure(self):
        for phrase in ('"## " headings', '**bold** key terms', 'table to compare items', 'No emojis'):
            self.assertIn(phrase, CONVERSATION_STYLE)
        self.assertNotIn('a table only when asked', CONVERSATION_STYLE)

    def test_exact_formats_are_not_decorated(self):
        plan = response_plan('Reply with only the word yes, no table.')
        self.assertEqual(plan['kind'], 'exact_format')
        self.assertNotIn('follow that exactly', plan['guidance'])


class DiagramRoutingTests(unittest.TestCase):
    def test_diagrams_stay_in_chat(self):
        for text in ('draw a flowchart of the login process', 'draw a diagram of the TCP handshake',
                     'generate a flowchart for user signup', 'sketch a diagram of a plant cell', 'make a mind map of codecs'):
            self.assertEqual(image_turn_intent(text), 'none', text)
            self.assertIsNone(select_image_operation(text)[0], text)

    def test_tables_and_lists_are_text(self):
        for text in ('Make a table of the last four Summer Olympics with year, host city and the country that topped the gold medal table, with sources.',
                     'create a short list of car brands', 'Make a comparison table of dog breeds', 'make me a timeline of robot history', 'create a table with the population of each city',
                     'Create a summary about the city of Pune', 'write a story about a cat'):
            self.assertIsNone(select_image_operation(text)[0], text)
        for text in ('draw a city', 'make a car on a mountain road', 'draw a picture of a gold medal on a table', 'make a wooden table with a cat on it', 'create an image of a list on a wall',
                     'draw a table with a cat on it'):
            self.assertEqual(select_image_operation(text)[0], ImageOperation.TEXT_TO_IMAGE, text)

    def test_pictures_are_still_pictures(self):
        for text in ('draw a red apple', 'generate an image of a robot', 'draw a picture of a flowchart on a whiteboard'):
            self.assertEqual(image_turn_intent(text), 'generate', text)
        self.assertEqual(select_image_operation('generate an image of a robot')[0], ImageOperation.TEXT_TO_IMAGE)
        self.assertEqual(select_image_operation('create a realistic illustration of a flowchart poster')[0], ImageOperation.TEXT_TO_IMAGE)


if __name__ == '__main__':
    unittest.main()
