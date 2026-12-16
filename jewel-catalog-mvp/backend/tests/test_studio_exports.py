import base64
import json
import tempfile
import unittest
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from PIL import Image
from pydantic import ValidationError

from app.job_policy import validate_deployment
from app.services.image_generation import generate_catalog_image, image_quality, log_usage
from app.services.preferences import CatalogPreferences, EXPORT_SIZES
from app.services.prompt_builder import build_catalog_prompt
from app.services.recognition import Observation, PieceProfile, SurpriseObservation, clip, inspect_photo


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
                                  visible_features='The clasp is at the left of the rotated photo.', profile=None)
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
                                    profile=None, concept='  Worn by a bride   in a Chettinad courtyard at dusk. ')
        check, parse = run(clear)
        self.assertEqual(parse.call_count, 1)
        self.assertIs(parse.call_args.kwargs['response_format'], SurpriseObservation)
        self.assertIn('Surprise me', parse.call_args.kwargs['messages'][0]['content'])
        self.assertEqual(check['concept'], 'Worn by a bride in a Chettinad courtyard at dusk.')
        blurred, _ = run(SurpriseObservation(decision='blur', identified_type=None, visible_features='', profile=None,
                                             concept='x'))
        self.assertNotIn('concept', blurred)
        guided, parse = run(Observation(decision='clear', identified_type='Necklace', visible_features='Gold',
                                        profile=None), surprise=False)
        self.assertIs(parse.call_args.kwargs['response_format'], Observation)
        self.assertNotIn('concept', guided)

    def test_photo_check_describes_the_piece_in_the_same_call(self):
        def run(decision, profile):
            observation = Observation(decision=decision, identified_type='Necklace',
                                      visible_features='A temple necklace with a Lakshmi pendant.', profile=profile)
            message = SimpleNamespace(parsed=observation)
            with tempfile.TemporaryDirectory() as directory, patch('app.services.recognition.OpenAI') as client:
                source = Path(directory) / 'necklace.png'
                Image.new('RGB', (40, 20)).save(source)
                parse = client.return_value.chat.completions.parse
                parse.return_value = SimpleNamespace(choices=[SimpleNamespace(message=message)])
                return inspect_photo(source, 'Necklace'), parse
        profile = PieceProfile(metal='antique gold', finishes=['antique patina'], stones=['kundan', 'pearls'],
                               style='temple', scale='statement', shown='single', remove=['price tag or label'])
        check, parse = run('clear', profile)
        self.assertEqual(parse.call_count, 1)
        self.assertIn('uncut polki are flat', parse.call_args.kwargs['messages'][0]['content'])
        self.assertEqual(check['profile'], profile.model_dump())
        self.assertEqual(json.loads(json.dumps(check)), check)  # stored as JSON text with the check
        prompt = build_catalog_prompt({'jewellery_type': 'Necklace', 'shot_style': 'Studio',
                                       'visual_evidence': check['features'], 'piece_profile': check['profile']})
        self.assertIn('- Antique gold: soft raking light', prompt)
        self.assertIn('- Kundan: flat, glassy stones', prompt)
        self.assertIn('such as the price tag.', prompt)
        self.assertIn('Where this note and the reference image differ, the image wins.', prompt)
        blurred, _ = run('blur', profile)
        self.assertNotIn('profile', blurred)
        # A long description is shortened at a word boundary, never mid-word, and the prompt asks for
        # the attachment first so the orientation cue survives.
        self.assertIn('Start with the attachment', parse.call_args.kwargs['messages'][0]['content'])
        self.assertEqual(clip('one  two\nthree', 100), 'one two three')
        long = ' '.join(['filigree'] * 150) + ' attached by a lever-back hook'
        shortened = clip(long, 1000)
        self.assertLessEqual(len(shortened), 1000)
        self.assertTrue(long.startswith(shortened) and long[len(shortened)] == ' ')
        self.assertGreater(len(shortened), 950)
        # The schema must stay strict: every field required, nothing extra.
        schema = Observation.model_json_schema()
        self.assertIn('profile', schema['required'])
        with self.assertRaises(ValidationError):
            PieceProfile(metal='gold', finishes=[], stones=[], style='other', scale='everyday', shown='single',
                         remove=[])

    def test_all_exports_request_matching_canvas_and_deliver_exact_png(self):
        with tempfile.TemporaryDirectory() as directory, patch('app.services.image_generation.OpenAI') as client, \
                patch.dict('os.environ', OPENAI_API_KEY='fixture', IMAGE_QUALITY=''):
            source = Path(directory) / 'source.png'
            target = Path(directory) / 'result.png'
            Image.new('RGB', (20, 20)).save(source)
            edit = client.return_value.images.edit
            for preset, (canvas, dimensions) in EXPORT_SIZES.items():
                with self.subTest(preset=preset):
                    # Never enlarged: the canvas is at least the export size, in the same ratio, in multiples of 16.
                    self.assertTrue(canvas[0] >= dimensions[0] and canvas[1] >= dimensions[1])
                    self.assertEqual(canvas[0] * dimensions[1], canvas[1] * dimensions[0])
                    self.assertEqual((canvas[0] % 16, canvas[1] % 16), (0, 0))
                    sample = BytesIO()
                    Image.new('RGB', canvas).save(sample, 'PNG')
                    edit.return_value = SimpleNamespace(data=[SimpleNamespace(b64_json=base64.b64encode(sample.getvalue()))])
                    generate_catalog_image(source, target, {'export_preset': preset, 'shot_style': 'Studio', 'jewellery_type': 'Ring'})
                    self.assertEqual(edit.call_args.kwargs['size'], f'{canvas[0]}x{canvas[1]}')
                    self.assertEqual(edit.call_args.kwargs['quality'], 'high')
                    self.assertIn('correct accidental rotation', edit.call_args.kwargs['prompt'])
                    with Image.open(target) as output:
                        self.assertEqual((output.format, output.size), ('PNG', dimensions))

    def test_quality_setting_and_token_log(self):
        sample = BytesIO()
        Image.new('RGB', (1152, 1536)).save(sample, 'PNG')
        usage = SimpleNamespace(input_tokens=2300, output_tokens=1629, total_tokens=3929,
                                input_tokens_details=SimpleNamespace(text_tokens=770, image_tokens=1530))
        with tempfile.TemporaryDirectory() as directory, patch('app.services.image_generation.OpenAI') as client, \
                patch.dict('os.environ', OPENAI_API_KEY='fixture', IMAGE_QUALITY=' Max ',
                           IMAGE_MODEL='gpt-image-2.5-sunburst'):
            source = Path(directory) / 'source.png'
            Image.new('RGB', (20, 20)).save(source)
            client.return_value.images.edit.return_value = SimpleNamespace(
                data=[SimpleNamespace(b64_json=base64.b64encode(sample.getvalue()))], usage=usage)
            with self.assertLogs('jewel.image_usage', 'INFO') as logged:
                generate_catalog_image(source, Path(directory) / 'result.png',
                                       {'export_preset': 'Catalogue', 'shot_style': 'Studio', 'jewellery_type': 'Ring',
                                        'variation_seed': 'job-7', 'notes': 'private seller note'})
            self.assertEqual(client.return_value.images.edit.call_args.kwargs['quality'], 'max')
            self.assertEqual(client.call_args.kwargs['timeout'], 300)
        line = logged.output[0]
        for part in ('job=job-7', 'quality=max', 'size=1152x1536', 'input_text=770', 'input_image=1530',
                     'output=1629', 'total=3929'):
            self.assertIn(part, line)
        # 770 x $5 + 1530 x $8 + 1629 x $30 per million tokens.
        self.assertIn('estimated_usd=0.0650', line)
        self.assertNotIn('private seller note', line)
        self.assertNotIn('fixture', line)
        # Prices are known only for exact model names; a variant logs tokens without a guessed cost.
        with self.assertLogs('jewel.image_usage', 'INFO') as variant:
            log_usage('job-8', 'gpt-image-2.5-mini', 'high', '1152x1536', usage)
        self.assertIn('output=1629', variant.output[0])
        self.assertNotIn('estimated_usd', variant.output[0])
        for value in ('ultra', 'hd'):
            with patch.dict('os.environ', IMAGE_QUALITY=value), self.assertRaisesRegex(ValueError, 'IMAGE_QUALITY'):
                validate_deployment()
        with patch.dict('os.environ', IMAGE_QUALITY=''):
            self.assertEqual(image_quality(), 'high')
