import itertools
import unittest

from pydantic import ValidationError

from app.services.preferences import EXPORT_SIZES, WORN_STYLES, CatalogPreferences
from app.services.prompt_builder import GAZES, SURPRISES, WHITE_LIGHTS, build_catalog_prompt

TYPES = ['Jewellery Set', 'Bracelet', 'Earring', 'Ring', 'Bangles', 'Necklace', 'Pendant', 'Payal', 'Maang Teeka']
STYLES = ['Macro', 'Flat Lay', 'Studio', 'White Background', 'Shop Display', 'Indian Bridal', 'Modern Wear',
          'Close-up', 'Lifestyle']


def brief(seed, **choices):
    worn = choices.get('shot_style') in WORN_STYLES
    values = {'jewellery_type': 'Ring', 'shot_style': 'Studio', 'export_preset': 'Catalogue',
              'model_type': 'Female' if worn else 'Product only', **choices}
    return build_catalog_prompt({**CatalogPreferences(**values).for_generation(), 'variation_seed': seed})


def lines(prompt, prefix):
    return [line for line in prompt.splitlines() if line.startswith(prefix)]


class PromptVarietyTests(unittest.TestCase):
    def test_same_seed_repeats_and_different_seeds_vary(self):
        choices = {'shot_style': 'Indian Bridal', 'background': 'Wedding'}
        self.assertEqual(brief('job-1', **choices), brief('job-1', **choices))
        art = {tuple(lines(brief(f'job-{n}', **choices), ('- Light', '- Pose', '- Expression', '- Hair')))
               for n in range(20)}
        self.assertGreaterEqual(len(art), 15)

    def test_gaze_varies_instead_of_always_looking_away(self):
        expressions = [lines(brief(n, shot_style='Modern Wear', jewellery_type='Earring'), '- Expression: ')[0]
                       for n in range(40)]
        self.assertGreaterEqual(len(set(expressions)), 5)
        straight = '- Expression: ' + GAZES[0] + '.'
        self.assertIn(straight, expressions)
        # Front-facing pieces never get a profile or over-the-shoulder look.
        for n in range(40):
            prompt = brief(n, shot_style='Indian Bridal', jewellery_type='Maang Teeka')
            self.assertNotIn('profile', prompt)
            self.assertNotIn('over the shoulder', prompt)

    def test_ring_is_worn_on_the_ring_finger(self):
        for style in ('Indian Bridal', 'Modern Wear', 'Close-up'):
            self.assertIn('ring finger (fourth finger)', brief(1, shot_style=style))

    def test_every_brief_keeps_product_rules_and_length_caps(self):
        for category, style, preset in itertools.product(TYPES, STYLES, EXPORT_SIZES):
            for direction in ('guided', 'surprise'):
                prompt = brief(7, jewellery_type=category, shot_style=style, export_preset=preset,
                               background='Wedding', creative_direction=direction)
                with self.subTest(category=category, style=style, preset=preset, direction=direction):
                    self.assertIn('PRODUCT (never change):', prompt)
                    self.assertIn('correct accidental rotation', prompt)
                    self.assertIn('never stretch, mirror or simplify it', prompt)
                    self.assertIn('no exaggerated sparkle', prompt)
                    self.assertLessEqual(len(prompt.split()), 390 if style in WORN_STYLES else 260)

    def test_product_only_briefs_have_no_model(self):
        for style in ('Macro', 'Flat Lay', 'Studio', 'Shop Display', 'Lifestyle'):
            prompt = brief(3, shot_style=style, background='Garden')
            self.assertIn('Product only: no people', prompt)
            for model_line in ('\nMODEL:\n', '- Pose:', '- Expression:', '- Model:', '- Outfit:'):
                self.assertNotIn(model_line, prompt)

    def test_choices_become_concrete_direction(self):
        prompt = brief(2, shot_style='Indian Bridal', background='Wedding', outfit='Formal', skin_tone='Medium')
        self.assertRegex(prompt, r'- Setting: Wedding: (a mandap|a haveli|a flower-decked)')
        self.assertRegex(prompt, r'- Outfit: Formal: (a tailored pantsuit|an elegant evening gown|a structured sheath)')
        self.assertIn('skin tone Medium', prompt)
        self.assertIn('Light and mood', prompt)
        lit = brief(2, shot_style='Indian Bridal', background='Wedding', wish_presets=['dramatic_shadows'])
        self.assertIn('- Light: Dramatic shadows', lit)
        self.assertNotIn('Light and mood', lit)
        posed = brief(2, shot_style='Modern Wear', wish_presets=['natural_pose'])
        self.assertIn('- Pose: Natural pose', posed)
        self.assertNotIn('- Expression:', posed)
        dressed = brief(2, shot_style='Modern Wear', wish_presets=['kerala_festive'])
        self.assertIn('- Outfit: Kerala festive', dressed)

    def test_choose_for_me_skin_tone_varies(self):
        tones = {lines(brief(n, shot_style='Modern Wear'), '- Model: ')[0] for n in range(30)}
        self.assertGreaterEqual(len(tones), 3)

    def test_white_background_stays_pure_white(self):
        for n in range(12):
            prompt = brief(n, shot_style='White Background', background='Beach', wish_presets=['underwater'])
            self.assertIn('seamless pure white (#FFFFFF)', prompt)
            self.assertNotIn('- Setting:', prompt)
            self.assertNotIn('nderwater', prompt)
            light = lines(prompt, '- Light and mood: ')[0].removeprefix('- Light and mood: ').rstrip('.')
            self.assertIn(light, WHITE_LIGHTS)

    def test_underwater_is_a_real_underwater_shot(self):
        worn = brief(4, shot_style='Modern Wear', jewellery_type='Necklace', wish_presets=['underwater'])
        self.assertIn('model fully submerged', worn)
        self.assertIn('caustic light', worn)
        self.assertNotIn('- Expression:', worn)
        self.assertNotIn('Light and mood', worn)
        product = brief(4, shot_style='Studio', wish_presets=['underwater'])
        self.assertIn('rippled pale sand', product)
        self.assertNotIn('submerged', product)

    def test_surprise_me_picks_bold_concepts(self):
        concepts = set()
        for n in range(30):
            prompt = brief(n, shot_style='Modern Wear', background='Beach', outfit='Formal',
                           creative_direction='surprise')
            self.assertIn('avoid generic stock scenes', prompt)
            self.assertNotIn('- Setting:', prompt)
            self.assertNotIn('- Outfit:', prompt)
            concepts.update(name for name, (worn, _) in SURPRISES.items() if worn.rstrip('.') in prompt)
        self.assertGreaterEqual(len(concepts), 6)

    def test_clients_cannot_choose_the_seed(self):
        with self.assertRaises(ValidationError):
            CatalogPreferences(model_type='Female', variation_seed='fixed')


if __name__ == '__main__':
    unittest.main()
