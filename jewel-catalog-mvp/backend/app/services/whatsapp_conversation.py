"""The WhatsApp question flow: the website studio's choices, one tap-to-pick message at a time.

Pure functions only; app/whatsapp_bot.py sends the messages and stores the answers.
Keep the options in step with src/StudioTiles.tsx.
"""
from dataclasses import dataclass
from typing import get_args

from app.services.preferences import EXPORT_SIZES, SURPRISE_SHOT, WORN_STYLES, CatalogPreferences, JewelleryType

YOU_CHOOSE = 'You choose'
WHITE_BACKGROUND = 'White Background'
SHOTS = (
    ('Macro', 'Stones, settings and texture'),
    ('Flat Lay', 'Top-down on a surface'),
    (WHITE_BACKGROUND, 'Full detail on pure white'),
    ('Shop Display', 'On a stand or shelf'),
    ('Indian Bridal', 'Traditional bridal portrait'),
    ('Modern Wear', 'Contemporary styling'),
    ('Close-up', 'Detail worn on a model'),
    ('Lifestyle', 'Worn in an everyday moment'),
    (SURPRISE_SHOT, 'We direct one creative image'),
)
RATIOS = {'Catalogue': '3:4', 'Instagram Post': '1:1', 'Lookbook': '16:9', 'Instagram Story': '9:16', 'WhatsApp Catalog': '1:1'}
SIZES = tuple((name, f'{RATIOS[name]} · {width} × {height}') for name, (_, (width, height)) in EXPORT_SIZES.items())
PICK_FOR_ME = 'We pick what suits each image'


@dataclass(frozen=True)
class Step:
    field: str
    question: str
    button: str
    options: tuple


STEPS = {
    'jewellery': Step('jewellery_type', 'Which piece is in your photo?', 'Choose piece',
                      tuple((name, '') for name in get_args(JewelleryType))),
    'shot': Step('shot_style', 'Which shot would you like?', 'Choose shot', SHOTS),
    'model': Step('model_type', 'Who should wear it?', '', (('Female', ''), ('Male', ''))),
    'age': Step('age_range', 'How old should the model look?', 'Choose age',
                (('20-30', ''), ('30-40', ''), ('40+', ''), (YOU_CHOOSE, PICK_FOR_ME))),
    'skin': Step('skin_tone', 'Which skin tone?', 'Choose skin tone',
                 (('Fair', ''), ('Medium', ''), ('Deep', ''), (YOU_CHOOSE, PICK_FOR_ME))),
    'background': Step('background', 'Which background?', 'Choose background',
                       (('Luxury studio', ''), ('Wedding', ''), ('Festive', ''), ('Nature', ''), (YOU_CHOOSE, PICK_FOR_ME))),
    'size': Step('export_preset', 'Which photo size?', 'Choose size', SIZES),
}


def next_step(answers):
    """The first unanswered step, or 'confirm' when the request is complete."""
    if 'jewellery_type' not in answers:
        return 'jewellery'
    if 'shot_style' not in answers:
        return 'shot'
    shot = answers['shot_style']
    if shot in WORN_STYLES:
        for step in ('model', 'age', 'skin'):
            if STEPS[step].field not in answers:
                return step
    elif shot not in (SURPRISE_SHOT, WHITE_BACKGROUND) and 'background' not in answers:
        return 'background'
    if 'export_preset' not in answers:
        return 'size'
    return 'confirm'


def parse_reply(step, reply_id, text):
    """A tapped option id for this step, an option number, or an option name; otherwise None."""
    options = STEPS[step].options
    if reply_id:
        prefix, _, index = reply_id.partition(':')
        if prefix == step and index.isdigit() and int(index) < len(options):
            return options[int(index)][0]
        return None
    value = (text or '').strip().casefold()
    if value.isdigit() and 1 <= int(value) <= len(options):
        return options[int(value) - 1][0]
    return next((name for name, _ in options if name.casefold() == value), None)


def answer(answers, step, value):
    # "You choose" is stored as an empty answer: the prompt then decides per image.
    return {**answers, STEPS[step].field: '' if value == YOU_CHOOSE else value}


def question(step, intro=''):
    """('buttons', body, [(id, title)]) or ('list', body, button, [(id, title, description)])."""
    definition = STEPS[step]
    body = (intro + '\n\n' if intro else '') + definition.question
    if len(definition.options) <= 3:
        return 'buttons', body, [(f'{step}:{index}', name) for index, (name, _) in enumerate(definition.options)]
    numbered = body + '\nTap *' + definition.button + '*, or reply with a number.'
    return 'list', numbered, definition.button, [
        (f'{step}:{index}', name, detail) for index, (name, detail) in enumerate(definition.options)]


def preferences(answers):
    """The validated generation brief, exactly as the website would send it. Raises ValueError."""
    shot = answers['shot_style']
    values = {'jewellery_type': answers['jewellery_type'], 'shot_style': shot, 'export_preset': answers['export_preset']}
    if shot == SURPRISE_SHOT:
        values.update(model_type='Product only', creative_direction='surprise')
    elif shot in WORN_STYLES:
        values['model_type'] = answers['model_type']
        values.update({field: answers[field] for field in ('age_range', 'skin_tone') if answers.get(field)})
    else:
        values['model_type'] = 'Product only'
        if answers.get('background'):
            values['background'] = answers['background']
    return CatalogPreferences(**values).for_generation()


def title(answers):
    return ' · '.join(filter(None, (answers.get('jewellery_type'), answers.get('shot_style'))))


def summary(answers):
    shot = answers.get('shot_style')
    lines = [f"*Piece:* {answers.get('jewellery_type')}", f'*Shot:* {shot}']
    if shot in WORN_STYLES:
        lines += [f"*Model:* {answers.get('model_type')}", f"*Age:* {answers.get('age_range') or YOU_CHOOSE}",
                  f"*Skin tone:* {answers.get('skin_tone') or YOU_CHOOSE}"]
    elif shot not in (SURPRISE_SHOT, WHITE_BACKGROUND):
        lines.append(f"*Background:* {answers.get('background') or YOU_CHOOSE}")
    size = answers.get('export_preset')
    lines.append(f'*Size:* {size} ({RATIOS.get(size, "")})')
    return '\n'.join(lines)
