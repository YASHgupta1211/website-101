import base64
import tempfile
import unittest
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from PIL import Image
from app.services.image_generation import generate_catalog_image
from app.services.preferences import CatalogPreferences, EXPORT_SIZES
from app.services.prompt_builder import build_catalog_prompt
from app.services.recognition import Observation, SurpriseObservation, inspect_photo


class StudioExportTests(unittest.TestCase):
    def test_white_background_shot_keeps_full_product_visible(self):
        preferences = CatalogPreferences(
            jewellery_type='Ring', shot_style='White Background', export_preset='Catalogue',
            background='Garden', wish_presets=['underwater', 'soft_daylight'],
        ).for_generation()
        prompt = build_catalog_prompt(preferences)
        self.assertIn('seamless pure white (#FFFFFF)', prompt)
        self.assertIn('complete piece centred', prompt)
        self.assertIn('Product only: no people', prompt)
        self.assertIn('- Light: Soft daylight', prompt)
        self.assertNotIn('Garden', prompt)
        self.assertNotIn('- Setting:', prompt)
        self.assertNotIn('nderwater', prompt)
        surprise = build_catalog_prompt({**preferences, 'creative_direction': 'surprise'})
        self.assertIn('Underwater: a real underwater photograph', surprise)
        self.assertIn('rippled pale sand', surprise)

    def test_photo_check_passes_orientation_cues_to_the_image_prompt(self):
        observation = Observation(decision='clear', identified_type='Earring',
                                  visible_features='The clasp is at the left of the rotated photo.')
        message = SimpleNamespace(parsed=observation)
        with tempfile.TemporaryDirectory() as directory, patch('app.services.recognition.OpenAI') as client:
            source = Path(directory) / 'sideways-earring.png'
            Image.new('RGB', (40, 20)).save(source)
            parse = client.return_value.chat.completions.parse
            parse.return_value = SimpleNamespace(choices=[SimpleNamespace(message=message)])
            check = inspect_photo(source, 'Earring')
            system_prompt = parse.call_args.kwargs['messages'][0]['content']
        self.assertIn('If a rotated photo is otherwise clear, continue', system_prompt)
        self.assertEqual(check['decision'], 'clear')
        prompt = build_catalog_prompt({'jewellery_type': 'Earring', 'shot_style': 'Studio',
                                       'visual_evidence': check['features']})
        self.assertIn(observation.visible_features, prompt)
        self.assertIn('never stretch, mirror or simplify it', prompt)
        self.assertIn('correct accidental rotation', prompt)

    def test_surprise_photo_check_returns_a_concept_in_the_same_call(self):
        def run(observation, surprise=True):
            message = SimpleNamespace(parsed=observation)
            with tempfile.TemporaryDirectory() as directory, patch('app.services.recognition.OpenAI') as client:
                source = Path(directory) / 'necklace.png'
                Image.new('RGB', (40, 20)).save(source)
                parse = client.return_value.chat.completions.parse
                parse.return_value = SimpleNamespace(choices=[SimpleNamespace(message=message)])
                return inspect_photo(source, 'Necklace', surprise), parse
        clear = SurpriseObservation(decision='clear', identified_type='Necklace', visible_features='Gold temple necklace',
                                    concept='  Worn by a bride   in a Chettinad courtyard at dusk. ')
        check, parse = run(clear)
        self.assertEqual(parse.call_count, 1)
        self.assertIs(parse.call_args.kwargs['response_format'], SurpriseObservation)
        self.assertIn('Surprise me', parse.call_args.kwargs['messages'][0]['content'])
        self.assertEqual(check['concept'], 'Worn by a bride in a Chettinad courtyard at dusk.')
        blurred, _ = run(SurpriseObservation(decision='blur', identified_type=None, visible_features='', concept='x'))
        self.assertNotIn('concept', blurred)
        guided, parse = run(Observation(decision='clear', identified_type='Necklace', visible_features='Gold'), surprise=False)
        self.assertIs(parse.call_args.kwargs['response_format'], Observation)
        self.assertNotIn('concept', guided)

    def test_all_exports_request_matching_canvas_and_deliver_exact_png(self):
        with tempfile.TemporaryDirectory() as directory, patch('app.services.image_generation.OpenAI') as client, patch.dict('os.environ', OPENAI_API_KEY='fixture'):
            source = Path(directory) / 'source.png'
            target = Path(directory) / 'result.png'
            Image.new('RGB', (20, 20)).save(source)
            edit = client.return_value.images.edit
            for preset, (canvas, dimensions) in EXPORT_SIZES.items():
                with self.subTest(preset=preset):
                    sample = BytesIO()
                    Image.new('RGB', canvas).save(sample, 'PNG')
                    edit.return_value = SimpleNamespace(data=[SimpleNamespace(b64_json=base64.b64encode(sample.getvalue()))])
                    generate_catalog_image(source, target, {'export_preset': preset, 'shot_style': 'Studio', 'jewellery_type': 'Ring'})
                    self.assertEqual(edit.call_args.kwargs['size'], f'{canvas[0]}x{canvas[1]}')
                    self.assertIn('correct accidental rotation', edit.call_args.kwargs['prompt'])
                    with Image.open(target) as output:
                        self.assertEqual((output.format, output.size), ('PNG', dimensions))
