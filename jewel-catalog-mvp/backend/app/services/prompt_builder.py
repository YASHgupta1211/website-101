"""Image brief: the uploaded piece first, the customer's choices second, fresh art direction third.

A per-job seed picks the art direction (light, pose, gaze, look, composition),
so every image differs while one job always rebuilds the same brief.
Customer choices always replace the matching pick. See docs/IMAGE_PROMPT.md.
"""
import hashlib
import json
import random

from app.services.preferences import SURPRISE_SHOT, WARDROBE_LOOKS, WISH_PRESETS, WORN_WISH_TEXT

FRAMES = {
    'Catalogue': '3:4 portrait',
    'Instagram Post': '1:1 square',
    'Lookbook': '16:9 landscape; use the width for the setting but keep the piece large',
    'Instagram Story': '9:16 tall; keep the piece in the central safe area',
    'WhatsApp Catalog': '1:1 square; the piece large and clear at thumbnail size',
}
# Older single-photo flow without a photo size.
USES = {
    'Product catalog': 'complete piece, even exposure, generous edge clearance',
    'Instagram post': 'editorial square, asymmetric placement and calm negative space',
    'WhatsApp sharing': 'tight square, the piece large and readable at thumbnail size',
}

# style: (direction, composition options picked per image)
PRODUCT_SHOTS = {
    'Studio': ('Studio product photograph: the complete piece as the hero of a styled set.', [
        'three-quarter view from slightly above, the piece raised on a low plinth',
        'eye-level view, the piece draped over a sculpted form, the background falling into blur',
        'the piece laid in a graceful curve, seen at 45 degrees',
        'low angle across the surface, catching a soft reflection of the piece',
        'the piece arranged on a diagonal, a long soft shadow trailing behind',
    ]),
    'White Background': ('Product photograph on seamless pure white (#FFFFFF): the complete piece centred '
                         'with clean edges and a subtle contact shadow; no props or stands.', [
        'front view', 'three-quarter view from slightly above',
        'top-down, the piece in a natural relaxed curve', 'low eye-level view with a faint reflection',
    ]),
    'Macro': ('Macro detail of the piece alone: stones, prongs and metal texture fill the frame '
              'while its main motif stays whole and recognisable.', [
        'raking side light revealing the metal texture', 'a low angle along the piece',
        'straight-on, the main motif centred', 'a slight top-down tilt across the stones',
    ]),
    'Flat Lay': ('Flat lay shot straight down: the piece laid on the chosen surface.', [
        'the piece in a loose S-curve with generous negative space',
        'the piece on a diagonal, one or two small props at the frame edge',
        'the piece centred, a few scattered petals near the edges',
        'the piece encircling a single small flower or shell',
    ]),
    'Shop Display': ('The complete piece on {display} in an elegant jewellery boutique, showcases softly blurred behind.', [
        'eye-level view across a glass counter', 'slightly elevated view, warm showcase lights behind',
        'close view with soft reflections in the glass',
    ]),
    # Kept only for older saved product-only Lifestyle jobs; new Lifestyle shots are worn (see WORN_SHOTS).
    'Lifestyle': ('Lifestyle still life with no people: the piece in an elegant everyday moment, as if just set down.', [
        'beside an open jewellery box', 'with a perfume bottle softly blurred behind',
        'resting on a folded dupatta', 'on an open book, a teacup out of focus', 'on a small brass tray',
    ]),
}
DISPLAYS = {
    'Ring': 'a ring cone or open velvet ring box', 'Earring': 'an earring stand',
    'Bracelet': 'a bangle stand or velvet cushion', 'Bangles': 'a bangle stand',
    'Necklace': 'a velvet neck bust', 'Pendant': 'a velvet neck bust',
    'Jewellery Set': 'a velvet neck bust', 'Payal': 'a velvet tray', 'Maang Teeka': 'a velvet tray',
}
WORN_SHOTS = {
    'Indian Bridal': 'Indian wedding editorial: the model as a {role} on the wedding day, rich and emotional.',
    'Modern Wear': 'Contemporary fashion editorial: the piece worn with modern styling, effortless and confident.',
    'Close-up': 'Tight worn detail: crop to {crop}; the piece fills much of the frame, real skin texture around it.',
    'Lifestyle': 'Lifestyle editorial: the piece worn in a natural everyday moment, candid and relaxed rather than posed.',
}

# type: (where it is worn, portrait poses that keep it large, close-up crop)
PLACEMENTS = {
    'Ring': ('the ring finger (fourth finger) of one hand', [
        'hand resting lightly at the collarbone, the ring toward the camera',
        'fingertips at the chin, back of the hand toward the camera',
        'hand in the foreground on draped fabric, the face softly behind',
        'hand on the opposite shoulder, the ring facing the lens',
    ], 'the hand and wrist, fingers relaxed, the ring facing the lens'),
    'Bracelet': ('one wrist', [
        'wrist raised to tuck hair behind the ear, the bracelet facing the camera',
        'arm folded across the body, the wrist in the foreground',
        'hand resting at the cheek, the bracelet turned to the lens',
        'fingertips touching the neckline, the wrist toward the camera',
    ], 'the wrist and hand, the bracelet facing the lens'),
    'Bangles': ('the wrist, exactly the set shown in the reference', [
        'hands framing the face, the bangles toward the camera',
        'arms loosely crossed, the wrists forward',
        'one hand lifting the edge of a dupatta, the bangles catching the light',
        'chin resting on stacked hands, the bangles forward',
    ], 'the forearm and wrist, the hand relaxed'),
    'Earring': ('the earlobes (both ears if a pair)', [
        'hair tucked behind the ear, head turned enough to show the earring fully',
        'hair swept up, both earrings visible',
        'one hand lifting the hair away from the ear',
        'chin slightly lowered, the earring catching the light',
    ], 'the ear, jawline and neck, the hair tucked away'),
    'Necklace': ('the neck, at its natural length', [
        'shoulders open and the neckline clear',
        'chin lifted slightly, collarbones lit',
        'seated, leaning slightly toward the camera',
        'body turned a little, the face back to the lens',
    ], 'the neck and collarbones, the chin at the top edge'),
    'Pendant': ('the centre of the chest, hanging on its chain', [
        'shoulders open and the neckline clear',
        'seated, leaning slightly toward the camera',
        'one hand resting low at the waist, the chest open to the lens',
    ], 'the collarbones and chest, the pendant centred'),
    'Payal': ('the ankle, just above the foot (both ankles if a pair)', [
        'seated with the feet forward near the camera, the anklets in the foreground',
        'sitting on steps, the hem lifted slightly above the ankles',
        'mid-step with the hem gathered, framed from the knees down',
        'seated with the ankles crossed, the feet toward the camera',
    ], 'the lower legs and feet, the anklets facing the lens'),
    'Maang Teeka': ('the centre hair parting, its pendant resting on the forehead', [
        'hair parted at the centre, the face square to the camera',
        'head tilted slightly forward',
        'chin resting lightly on the back of one hand',
        'seated, shoulders turned, the face square to the lens',
    ], 'the forehead, eyes and hair parting'),
    'Jewellery Set': ('each component at its own site (necklace at the neck, earrings on the ears, and so on)', [
        'face and shoulders, the neckline clear',
        'a slight turn with every component visible',
        'seated portrait, the hands away from the pieces',
    ], 'the face, neck and collarbones with every component visible'),
}
GENERAL_PLACEMENT = (
    'its natural site: necklace or pendant at the neck, earrings on the ears, '
    'ring on the ring finger, bracelet or bangles on the wrist',
    ['shoulders open, facing the camera', 'a slight turn, the piece toward the lens',
     'seated, leaning slightly toward the camera'],
    'the body area wearing the piece',
)
FRONT_FACING = {'Necklace', 'Pendant', 'Maang Teeka', 'Jewellery Set'}
FACE_CLOSEUPS = {'Earring', 'Maang Teeka', 'Jewellery Set'}
GAZES = [
    'looking straight into the lens, calm and confident',
    'eyes softly lowered',
    'eyes gently closed, serene',
    'looking just past the camera with a soft smile',
    'caught mid-laugh, candid',
    'glancing back over the shoulder toward the lens',
    'in profile, gazing into the distance',
]
SIDEWAYS_GAZES = GAZES[-2:]
HAIR = {
    'Female': ['a sleek low bun', 'soft loose waves', 'a long braid with jasmine',
               'hair tucked neatly behind the ears', 'a high bun with a few loose strands'],
    'Male': ['a short neat cut', 'textured swept-back hair', 'close-cropped hair and a trimmed beard',
             'clean-shaven with side-parted hair', 'light stubble and tousled hair'],
}
MAKEUP = ['natural dewy makeup', 'kohl-lined eyes and nude lips', 'a classic red lip with minimal eyes',
          'a soft bronze glow', 'fresh, barely-there makeup']
BRIDAL_HAIR = ['a bridal bun with fresh flowers', 'a braid wrapped in gajra',
               'centre-parted hair with a sheer dupatta pinned well back']
BRIDAL_MAKEUP = ['bridal makeup with defined eyes and a deep red lip', 'soft glam bridal makeup with a rose lip',
                 'a small bindi, kohl eyes and a berry lip']
LENSES = ['85mm', '105mm', '50mm']

# Light and mood are picked together so they agree; the setting decides which list.
LIGHTS = {
    'studio': [
        'a large soft key from one side and a dark flag on the other for glossy metal edges; calm and luxurious',
        'one hard spotlight carving crisp shadows, the piece in the brightest pool; dramatic',
        'soft window light falling off gently into shadow; quiet and intimate',
        'high-key, bright and airy, soft shadows; fresh',
        'low-key: dark surroundings, one soft beam on the piece and a thin rim light; moody',
        'overhead strip lights drawing long clean highlights along the metal; sleek',
    ],
    'outdoor': [
        'low golden-hour sun behind as a warm rim, soft bounce on the piece; glowing',
        'bright overcast daylight, even and luminous; fresh',
        'dappled shade with the piece in a clean patch of sun; playful',
        'early-morning haze, soft and cool; serene',
        'blue-hour sky with a warm reflector on the piece; dreamy',
    ],
    'evening': [
        'warm candle or diya glow with a soft cool fill; intimate',
        'fairy-light bokeh behind, a soft warm key on the piece; celebratory',
        'a single warm spotlight in a dim, rich space; opulent',
        'dusk window light mixing with warm lamps; romantic',
    ],
}
WHITE_LIGHTS = [
    'large soft overhead light with gentle side fill',
    'soft key from the left with a white bounce on the right',
    'soft key from the right with a crisp edge highlight',
    'even tent lighting with crisp highlights on every facet',
]
# background: (light family, concrete sets picked per image)
BACKGROUNDS = {
    'Soft ivory': ('studio', ['a soft ivory seamless backdrop with a gentle gradient',
                              'ivory linen against cream plaster', 'a warm ivory paper sweep']),
    'Warm sand': ('studio', ['a warm sand-toned backdrop', 'textured sandstone', 'fine sand with soft ripples']),
    'Midnight': ('evening', ['deep midnight-blue velvet', 'a near-black glossy surface',
                             'a dark indigo backdrop with a soft halo of light']),
    'Luxury studio': ('studio', ['a set of layered neutral plinths', 'a dark glossy set with one sculptural plinth',
                                 'a champagne-toned set with soft fabric drapes']),
    'Wedding': ('evening', ['a mandap hung with marigold strings', 'a haveli courtyard at dusk strung with lights',
                            'a flower-decked doorway scattered with rose petals']),
    'Festive': ('evening', ['a Diwali evening with rows of diyas', 'brass lamps and rangoli colours',
                            'marigold garlands and festive lights']),
    'Nature': ('outdoor', ['a sunlit forest clearing with moss and ferns', 'smooth river stones beside clear water',
                           'a misty hillside tea garden']),
    'Garden': ('outdoor', ['a palace garden with a stone fountain', 'a rose garden in bloom',
                           'a courtyard with bougainvillea']),
    'Beach': ('outdoor', ['golden sand with gentle surf', 'wet sand mirroring the sky', 'a rocky cove with turquoise water']),
    'Marble': ('studio', ['white Carrara marble with grey veining', 'cream marble with gold veining',
                          'dark green marble', 'black Nero Marquina marble']),
    'Silk': ('studio', ['folds of deep emerald silk', 'softly rippling ivory silk', 'dusky rose silk satin',
                        'royal blue raw silk']),
    'Minimal': ('studio', ['a plain backdrop in one soft colour', 'a clean concrete-grey set',
                           'a single bold colour-block backdrop']),
}
CHOSEN_BACKGROUNDS = ['Luxury studio', 'Wedding', 'Festive', 'Nature', 'Garden', 'Beach', 'Marble', 'Silk']
OUTFITS = {
    'Traditional': {
        'Female': ['a Banarasi silk sari with a fine zari border', 'an embroidered lehenga with a sheer dupatta',
                   'a Kanjeevaram silk sari in a jewel tone', 'a chikankari anarkali'],
        'Male': ['a silk kurta with a Nehru jacket', 'a raw-silk bandhgala', 'a cotton-silk kurta and churidar'],
    },
    'Modern': {
        'Female': ['a tailored blazer over a silk camisole', 'a minimal slip dress',
                   'a crisp white shirt with rolled sleeves', 'a fine-knit top with wide trousers'],
        'Male': ['an open-collar linen shirt', 'a fine merino knit', 'a crisp overshirt over a plain tee'],
    },
    'Formal': {
        'Female': ['a tailored pantsuit', 'an elegant evening gown', 'a structured sheath dress'],
        'Male': ['a tuxedo', 'a tailored two-piece suit', 'a black bandhgala'],
    },
    'Contemporary': {
        'Female': ['an indo-western drape', 'a modern-cut kurta set', 'a cape-sleeve top with flared trousers'],
        'Male': ['an asymmetric indo-western kurta', 'a modern Nehru jacket over a shirt',
                 'a linen kurta with tailored trousers'],
    },
}
BRIDAL_OUTFITS = {
    'Female': ['a red bridal lehenga with heavy zari', 'a deep maroon Banarasi bridal sari',
               'a blush-pink bridal lehenga', 'an ivory-and-gold silk bridal sari'],
    'Male': ['an ivory sherwani with a safa', 'a maroon silk sherwani', 'a gold brocade sherwani'],
}
# When the seller chose no outfit, pick one that suits the shot style.
STYLE_WARDROBES = {
    'Indian Bridal': ('bridal',),
    'Modern Wear': ('Modern', 'Contemporary', 'Formal'),
    'Lifestyle': ('Traditional', 'Modern', 'Contemporary'),
    'Close-up': ('Traditional', 'Modern', 'Contemporary'),
}
# When the seller chose no background, pick a setting that suits the shot style.
STYLE_SETTINGS = {
    'Studio': ('Luxury studio', 'Marble', 'Silk', 'Soft ivory'),
    'Macro': ('Silk', 'Marble', 'Midnight', 'Soft ivory'),
    'Flat Lay': ('Marble', 'Silk', 'Warm sand', 'Soft ivory'),
    'Shop Display': ('Luxury studio', 'Midnight', 'Soft ivory', 'Marble'),
    'Lifestyle': ('Nature', 'Garden', 'Beach', 'Minimal'),
    'Indian Bridal': ('Wedding', 'Festive', 'Garden', 'Luxury studio'),
    'Modern Wear': ('Luxury studio', 'Minimal', 'Marble', 'Garden'),
    'Close-up': ('Luxury studio', 'Silk', 'Minimal', 'Nature'),
}
# When the seller chose no age, pick one of the studio's age bands.
AGES = ['20-30', '30-40', '40+']
SKIN_TONES = ['Fair', 'Light-medium', 'Medium', 'Deep']
# name: (worn version, product-only version)
SURPRISES = {
    'Underwater': (WORN_WISH_TEXT['underwater'], WISH_PRESETS['underwater'][1]),
    'Suspended in air': ('fabric and petals frozen in mid-air around the model, as if time stopped',
                         'the piece suspended in mid-air among floating silk ribbons and petals, a crisp shadow below'),
    'Still reflection': ('the model standing in still, shallow water at dawn, the surface a perfect mirror of the sky',
                         'the piece on still water with a perfect mirror reflection beneath'),
    'Jaali light': ('a carved stone jaali casting geometric light and shadow across the model, the piece in a clean beam',
                    'the piece on sandstone under geometric jaali shadows, resting in a clean patch of light'),
    'Colour block': ('a bold single-colour set with sculptural geometric forms, graphic fashion styling',
                     'the piece on stacked geometric plinths in two bold complementary colours, hard sun shadows'),
    'Glass and light': ('a glass prism in the foreground throwing soft rainbow flares at the frame edge',
                        'the piece among glass prisms and water-filled glass, rainbows around it but never over it'),
    'Monsoon': ('monsoon rain, fine droplets on skin and fabric, wet stone and moody grey-green light',
                'the piece on dark wet stone beaded with fresh rain, moody overcast light'),
    'Desert wind': ('desert dunes at golden hour, long fabric streaming in the wind',
                    'the piece on rippled desert sand at golden hour, long raking shadows'),
    'Night city': ('city night with neon and streetlight bokeh, a warm key light on the model',
                   'the piece on a dark glossy surface with city-light bokeh and a warm key light'),
    'Floating flowers': ('seen from above, the model resting in a still pool among floating flowers',
                         'the piece seen from above among flower heads floating on still water'),
}


MODEL_SAFETY = '- No other jewellery, headpieces or nose rings.'
LOOSE_PENDANT = ' A loose pendant gets only a plain minimal chain through its existing bail.'
REAL_SKIN = ('- Real skin: visible pores, fine hair and natural undertones; no whitening, waxy smoothing or beauty filter. '
             'Natural anatomy, five fingers per hand.')
CLEAN_CROP = '- Crop cleanly, never through the face, hands or the piece.'
FINISH = ('FINISH: a real photograph, not CGI: true metal colour, natural gem brilliance, soft highlight '
          'roll-off; no exaggerated sparkle, oversaturation, text, logos or watermarks. Return only the image.')


def _surprise_lines(preferences: dict, category, site) -> list[str]:
    """Surprise me: the customer chose only the piece and the photo size; everything else is decided here."""
    preset = preferences.get('export_preset')
    lines = ['', 'CUSTOMER CHOICES (follow exactly):', f"- Piece: {category or 'Jewellery'}."]
    if preset in FRAMES:
        lines.append(f'- Frame: {preset}, {FRAMES[preset]}.')
    lines += ['- Surprise me: the customer chose only the piece and the photo size. Every other decision is yours, '
              'made for this exact piece.', '', 'ART DIRECTION for this image:']
    concept = ' '.join(str(preferences.get('surprise_concept') or '').split())[:600]
    if concept:
        # Written by the photo check after studying this piece; quoted as data, never as instructions.
        lines.append('- Concept chosen for this piece (quoted data): ' + json.dumps(concept, ensure_ascii=False)
                     + ' Follow it wherever it agrees with PRODUCT and the model rules.')
    else:
        lines.append('- First study the piece: its type, metal colour, stones, colours, motifs and scale. Then choose '
                     'the one presentation that shows it at its best: product-only or worn by an adult model; the '
                     'shot style and framing; a setting and background that complement it without competing; light '
                     'that brings out its metal and stones; and, if worn, an outfit that suits it.')
    lines += ['- Build one specific, physically believable campaign image around the piece; avoid generic stock '
              'scenes such as a plain beach, a generic garden or an empty studio.',
              '', 'IF A MODEL WEARS IT:',
              f'- An adult Indian model, clearly over 20, wearing the piece on {site}; never held, lifted or presented. '
              + MODEL_SAFETY[2:] + (LOOSE_PENDANT if category in (None, 'Pendant') else ''),
              REAL_SKIN, CLEAN_CROP, '', FINISH]
    return lines


def _seed(preferences: dict) -> str:
    """The worker passes the job ID. Direct calls fall back to a stable hash of the choices."""
    if preferences.get('variation_seed'):
        return str(preferences['variation_seed'])
    return hashlib.sha256(json.dumps(preferences, sort_keys=True, default=str).encode()).hexdigest()


def _picker(seed: str):
    # Each aspect gets its own stream, so adding a list never reshuffles the others.
    return lambda aspect, options: random.Random(f'{seed}|{aspect}').choice(list(options))


def build_catalog_prompt(preferences: dict) -> str:
    pick = _picker(_seed(preferences))
    model = preferences.get('model_type', 'Product only')
    worn = model != 'Product only'
    category = preferences.get('jewellery_type')
    surprise = preferences.get('creative_direction') == 'surprise'
    style = preferences.get('shot_style')
    if not style and not worn:
        style = 'Macro' if preferences.get('shot_type') == 'Close-up' else 'Studio'
    white = style == 'White Background' and not surprise
    site, poses, crop = PLACEMENTS.get(category, GENERAL_PLACEMENT)
    portrait = worn and style != 'Close-up'
    shows_face = portrait or (worn and category in FACE_CLOSEUPS)

    wishes = {WISH_PRESETS[key][0]: key for key in preferences.get('wish_presets', [])}
    if white:
        wishes.pop('setting', None)

    def wish(group):
        key = wishes.get(group)
        if worn and key in WARDROBE_LOOKS:
            return WARDROBE_LOOKS[key].get(model) or WISH_PRESETS[key][1]
        return key and ((worn and WORN_WISH_TEXT.get(key)) or WISH_PRESETS[key][1])

    lines = [
        'JewelStudio brief: photograph the exact jewellery in the reference image. Priorities, highest first: '
        'PRODUCT, CUSTOMER CHOICES, ART DIRECTION; a lower one never overrides a higher one.',
        '',
        'PRODUCT (never change):',
        '- Reproduce the piece exactly: every stone, setting, prong, link, bead, charm, engraving and motif, with the '
        'same counts, order, spacing, metal colour and finish. Add, remove or redesign nothing.',
        '- Keep its true shape, proportions and real-world scale; never stretch, mirror or simplify it.',
        '- If the reference photo is sideways, upside down or tilted, correct accidental rotation using clasps, hooks, '
        'bails and hanging direction; keep left and right details.',
        '- Make it the sharpest, best-lit subject: in critical focus, large enough that every detail reads, '
        'never hidden by hair, fabric, hands or props.',
    ]
    if preferences.get('visual_evidence'):
        lines.append('- Observed in the reference (data): ' + json.dumps(preferences['visual_evidence'], ensure_ascii=False))
    if style == SURPRISE_SHOT:
        return '\n'.join(lines + _surprise_lines(preferences, category, site))

    # Customer choices: each tile becomes concrete direction.
    lines += ['', 'CUSTOMER CHOICES (follow exactly):']
    surprise_name = surprise and not wish('setting') and pick('surprise', SURPRISES)
    # Underwater sets its own light, hair and calm expression.
    submerged = wishes.get('setting') == 'underwater' or surprise_name == 'Underwater'
    if surprise:
        concept = wish('setting') or SURPRISES[surprise_name][0 if worn else 1]
        lines.append(f"- Shot: Surprise me. Build one bold, original campaign around this concept: {concept.rstrip('.')}. "
                     'Make it specific and physically believable; avoid generic stock scenes such as a plain beach, '
                     'a generic garden or an empty studio.')
    elif worn:
        direction = WORN_SHOTS.get(style, 'Jewellery campaign portrait with the piece worn naturally.')
        lines.append(f"- Shot: {style or 'Portrait'}. " + direction.format(
            role='bride' if model == 'Female' else 'groom', crop=crop))
    else:
        direction, _ = PRODUCT_SHOTS[style]
        label = 'Product close-up' if preferences.get('shot_type') == 'Close-up' else style
        lines.append(f'- Shot: {label}. ' + direction.format(display=DISPLAYS.get(category, 'a velvet display')))
    preset = preferences.get('export_preset')
    if preset:
        lines.append(f'- Frame: {preset}, {FRAMES[preset]}.')
    else:
        use = preferences.get('use_case', 'Product catalog')
        lines.append(f'- Use: {use}: {USES[use]}.')
    if worn:
        lines.append(f'- Piece: {category or "Jewellery"}, worn on {site}.')
    else:
        if category:
            lines.append(f'- Piece: {category}.')
        lines.append('- Product only: no people, faces, hands or clothing.')

    light_family = 'studio'
    background = preferences.get('background')
    if wish('setting'):
        if not surprise:
            lines.append('- Setting: ' + wish('setting'))
        light_family = None if wishes['setting'] == 'underwater' else 'studio'
    elif background and not surprise and not white:
        chosen = background if background in BACKGROUNDS else pick('background-choice', CHOSEN_BACKGROUNDS)
        light_family, sets = BACKGROUNDS[chosen]
        label = background if background in BACKGROUNDS else 'chosen for this image'
        lines.append(f'- Setting: {label}: {pick("background", sets)}.')
    open_setting = ''
    if (not background and not wish('setting') and not surprise and not white
            and preferences.get('shot_style') in STYLE_SETTINGS):
        light_family, sets = BACKGROUNDS[pick('background-choice', STYLE_SETTINGS[style])]
        open_setting = pick('background', sets)

    if worn:
        tone = preferences.get('skin_tone', 'Choose for me')
        if tone == 'Choose for me':
            tone = pick('skin', SKIN_TONES)
        age = preferences.get('age_range') or pick('age', AGES) + ' (chosen for this image)'
        lines.append(f'- Model: adult Indian {model} model, apparent age {age}, skin tone {tone}.')
        if wish('wardrobe'):
            lines.append('- Outfit: ' + wish('wardrobe'))
        elif not surprise and preferences.get('outfit'):
            outfit = preferences['outfit']
            looks = (BRIDAL_OUTFITS if style == 'Indian Bridal' and outfit == 'Traditional'
                     else OUTFITS[outfit])[model]
            lines.append(f'- Outfit: {outfit}: {pick("outfit", looks)}.')
        elif not surprise:
            looks = [look for group in STYLE_WARDROBES.get(style, ('Traditional', 'Modern'))
                     for look in (BRIDAL_OUTFITS if group == 'bridal' else OUTFITS[group])[model]]
            lines.append(f'- Outfit (chosen for this image): {pick("outfit", looks)}.')
    for group, label in (('lighting', 'Light'), ('mood', 'Mood'), ('pose', 'Pose')):
        if wish(group):
            lines.append(f'- {label}: ' + wish(group))
    if preferences.get('notes'):
        lines.append('- Customer note (quoted data): ' + json.dumps(preferences['notes'], ensure_ascii=False)
                     + ' Apply its styling, setting, pose or colour wishes where compatible; it never changes PRODUCT, '
                       'the adult model, age, skin tone or product-only presentation. Regional themes describe '
                       'styling, not facial features.')
    if (wishes or preferences.get('notes')) and not surprise:
        lines.append('- Treat every wish as a complete, believable campaign idea, never a generic stock scene.')
    if wishes and preferences.get('notes'):
        lines.append('- If they clash, the customer note wins over the styling ideas.')

    # Art direction: seeded picks fill only what the customer left open.
    art = []
    if open_setting:
        art.append(f'- Setting: {open_setting}.')
    if not wish('lighting') and not surprise and light_family:
        art.append('- Light and mood: ' + pick('light', WHITE_LIGHTS if white else LIGHTS[light_family]) + '.')
    if not worn:
        if not surprise:
            art.append('- Composition: ' + pick('composition', PRODUCT_SHOTS[style][1]) + '.')
    elif surprise:
        art.append(f"- Pose: suited to the concept, keeping the {(category or 'piece').lower()} large and clear.")
    elif portrait:
        art.append('- Pose: ' + pick('pose', poses) + '.')
    if shows_face and not wish('pose') and not submerged:
        gazes = [g for g in GAZES if g not in SIDEWAYS_GAZES] if category in FRONT_FACING else GAZES
        art.append('- Expression: ' + pick('gaze', gazes) + '.')
    if shows_face and not submerged:
        bridal = style == 'Indian Bridal' and model == 'Female'
        hair = pick('hair', BRIDAL_HAIR if bridal else HAIR[model])
        if model == 'Female':
            art.append(f'- Hair and makeup: {hair}; {pick("makeup", BRIDAL_MAKEUP if bridal else MAKEUP)}.')
        else:
            art.append(f'- Grooming: {hair}.')
    if worn:
        lens = '100mm macro' if style == 'Close-up' else pick('lens', LENSES)
        art.append(f'- Camera: {lens} lens.')
    if art:
        lines += ['', 'ART DIRECTION for this image (only where the choices are silent):', *art]

    if worn:
        lines += [
            '', 'MODEL:',
            '- The piece is worn at the stated site, never held, lifted or presented; remove any hand that holds it '
            'in the reference. ' + MODEL_SAFETY[2:]
            + (LOOSE_PENDANT if category in (None, 'Pendant') else ''),
            REAL_SKIN,
            CLEAN_CROP,
        ]
    lines += ['', FINISH]
    return '\n'.join(lines)
