"""Print the image briefs for five sample pieces. Free: no network, no settings, no image calls.

Run from jewel-catalog-mvp/:
    backend/.venv/Scripts/python.exe scripts/preview_prompts.py            # all samples
    backend/.venv/Scripts/python.exe scripts/preview_prompts.py --piece 2  # one sample
    backend/.venv/Scripts/python.exe scripts/preview_prompts.py --no-description --seed job-42

--no-description shows the brief an older photo check (or a mock run) produces, without the
photo check's description of the piece. See docs/IMAGE_PROMPT.md.
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))

from app.services.preferences import CatalogPreferences  # noqa: E402
from app.services.prompt_builder import build_catalog_prompt  # noqa: E402

# (name, studio choices, what the photo check would describe, what it would observe)
SAMPLES = [
    ('Temple gold necklace, Indian Bridal',
     {'jewellery_type': 'Necklace', 'shot_style': 'Indian Bridal', 'model_type': 'Female'},
     {'metal': 'antique gold', 'finishes': ['antique patina'], 'stones': ['faceted coloured gems'],
      'style': 'temple', 'scale': 'statement', 'shown': 'single', 'remove': []},
     'A broad antique-gold temple necklace: a central Lakshmi pendant set with red stones, flanked by '
     'repeating coin-shaped motifs, with a hook clasp.'),
    ('Diamond solitaire ring, White Background',
     {'jewellery_type': 'Ring', 'shot_style': 'White Background', 'model_type': 'Product only'},
     {'metal': 'white metal', 'finishes': ['high polish'], 'stones': ['faceted clear stones'],
      'style': 'diamond fine jewellery', 'scale': 'delicate', 'shown': 'single', 'remove': ['box or packaging']},
     'A thin white-metal band with one round clear stone in a four-prong setting.'),
    ('Pearl drop earrings, Modern Wear',
     {'jewellery_type': 'Earring', 'shot_style': 'Modern Wear', 'model_type': 'Female'},
     {'metal': 'yellow gold', 'finishes': ['high polish'], 'stones': ['pearls'], 'style': 'pearl',
      'scale': 'everyday', 'shown': 'pair', 'remove': ['stand or display card']},
     'A pair of gold studs, each with a single white teardrop pearl hanging below.'),
    ('Polki and kundan set, Studio',
     {'jewellery_type': 'Jewellery Set', 'shot_style': 'Studio', 'model_type': 'Product only'},
     {'metal': 'yellow gold', 'finishes': ['high polish'], 'stones': ['uncut polki', 'kundan', 'enamel'],
      'style': 'kundan or polki', 'scale': 'statement', 'shown': 'set', 'remove': ['price tag or label']},
     'A choker with matching earrings: flat uncut stones in gold foil settings, green enamel on the reverse, '
     'small pearl drops along the lower edge.'),
    ('Oxidised silver payal, Lifestyle',
     {'jewellery_type': 'Payal', 'shot_style': 'Lifestyle', 'model_type': 'Female'},
     {'metal': 'oxidised silver', 'finishes': ['oxidised recesses', 'textured or hammered'], 'stones': ['beads'],
      'style': 'oxidised', 'scale': 'everyday', 'shown': 'pair', 'remove': ['thread or string']},
     'A pair of oxidised silver anklets: a flat engraved chain with small ghungroo bells and blue glass beads.'),
]


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--piece', type=int, choices=range(1, len(SAMPLES) + 1), help='show one sample (1-5)')
    parser.add_argument('--seed', default='preview-1', help='stands in for the job ID that varies the art direction')
    parser.add_argument('--no-description', action='store_true', help='leave out the photo check description')
    arguments = parser.parse_args()
    for number, (name, choices, profile, features) in enumerate(SAMPLES, 1):
        if arguments.piece and number != arguments.piece:
            continue
        values = CatalogPreferences(export_preset='Catalogue', **choices).for_generation()
        values['variation_seed'] = arguments.seed
        if not arguments.no_description:
            values.update(piece_profile=profile, visual_evidence=features)
        prompt = build_catalog_prompt(values)
        print(f'===== {number}. {name} ({len(prompt.split())} words) =====')
        print(prompt)
        print()


if __name__ == '__main__':
    main()
