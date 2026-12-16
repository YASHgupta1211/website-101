"""Image brief: the uploaded piece first, the customer's choices second, fresh art direction third.

A per-job seed picks the art direction (light, pose, gaze, look, composition),
so every image differs while one job always rebuilds the same brief.
Customer choices always replace the matching pick. The photo check's description
of the piece (metal, stones, finish, scale) adds lighting and camera rules for
those materials and steers picks away from light or sets that would hurt it.
See docs/IMAGE_PROMPT.md.
"""
import hashlib
import json
import random

from app.services.preferences import SURPRISE_SHOT, WARDROBE_LOOKS, WISH_PRESETS, WORN_WISH_TEXT

FRAMES = {
    'Catalogue': '3:4 portrait',
    'Instagram Post': '1:1 square',
    'Lookbook': '16:9 landscape; use the width for the setting while the piece stays the clear focal point',
    'Instagram Story': '9:16 tall; keep the piece in the central safe area',
    'WhatsApp Catalog': '1:1 square; framed close so the piece reads clearly at thumbnail size',
}
# Older single-photo flow without a photo size.
USES = {
    'Product catalog': 'complete piece, even exposure, generous edge clearance',
    'Instagram post': 'editorial square, asymmetric placement and calm negative space',
    'WhatsApp sharing': 'tight square, framed close so the piece reads at thumbnail size',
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
        'the piece on a diagonal, one or two small, softly toned props at the frame edge',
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
# Mid-laugh and closed eyes were dropped: they often distort the face or read as amateur in a catalogue.
GAZES = [
    'looking straight into the lens, calm and confident',
    'eyes softly lowered',
    'a poised half-smile toward the lens',
    'looking just past the camera with a soft smile',
    'chin slightly lowered, eyes to the lens',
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
# Portrait lengths only: a 50mm lens distorts faces and hands at jewellery distances.
LENSES = ['85mm', '105mm', '135mm']

# Lights a piece's materials can rule out, named so the filters below never depend on list order.
# The spotlight keeps soft fill but is still a focused hard source, so pearls and polki skip it.
SPOTLIGHT = 'a focused spotlight with soft fill, the piece in the brightest pool and every detail still lit; dramatic'
LOW_KEY = 'low-key: dark surroundings, one soft beam on the piece and a thin rim light; moody'
DAPPLED_SUN = 'dappled shade with the piece in a clean patch of sun; playful'
WARM_SPOT = 'a single warm spotlight in a dim, rich space; opulent'
# Light and mood are picked together so they agree; the setting decides which list.
LIGHTS = {
    'studio': [
        'a large soft key from one side and a dark flag on the other for glossy metal edges; calm and luxurious',
        SPOTLIGHT,
        'soft window light falling off gently into shadow; quiet and intimate',
        'high-key, bright and airy, soft shadows; fresh',
        LOW_KEY,
        'overhead strip lights drawing long clean highlights along the metal; sleek',
    ],
    'outdoor': [
        'low golden-hour sun behind as a warm rim, soft bounce on the piece; glowing',
        'bright overcast daylight, even and luminous; fresh',
        DAPPLED_SUN,
        'early-morning haze, soft and cool; serene',
        'blue-hour sky with a warm reflector on the piece; dreamy',
    ],
    'evening': [
        'warm candle or diya glow with a soft cool fill; intimate',
        'fairy-light bokeh behind, a soft warm key on the piece; celebratory',
        WARM_SPOT,
        'dusk window light mixing with warm lamps; romantic',
    ],
}
WHITE_LIGHTS = [
    'large soft overhead light with gentle side fill',
    'soft key from the left with a white bounce on the right',
    'soft key from the right with a crisp edge highlight',
    'even tent lighting with crisp highlights on every facet',
]
# Hard light flattens pearls, polki, kundan, enamel and cabochons; dark light swallows oxidised
# silver. Only picks are filtered: a light the customer chose is never changed.
HARD_LIGHTS = {SPOTLIGHT, DAPPLED_SUN, WARM_SPOT}
DARK_LIGHTS = {LOW_KEY, WARM_SPOT}
SOFT_LIGHT_STONES = {'pearls', 'uncut polki', 'kundan', 'enamel', 'cabochons'}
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
# Picked sets that would not set off the metal: gold disappears on sand, oxidised silver on dark sets.
# Whole families drop out only when the setting is open; a family the customer chose is kept.
SAND_SETS = {'a warm sand-toned backdrop', 'textured sandstone', 'fine sand with soft ripples',
             'golden sand with gentle surf', 'wet sand mirroring the sky'}
DARK_SETS = {'deep midnight-blue velvet', 'a near-black glossy surface', 'a dark indigo backdrop with a soft halo of light',
             'a dark glossy set with one sculptural plinth', 'dark green marble', 'black Nero Marquina marble'}
AVOID_SETS = {'yellow gold': SAND_SETS, 'antique gold': SAND_SETS, 'rose gold': SAND_SETS,
              'oxidised silver': DARK_SETS}
# Open outfits narrowed to suit the piece's style, within what the shot style allows.
PIECE_WARDROBES = {
    'temple': ('Traditional',), 'kundan or polki': ('Traditional',), 'antique': ('Traditional',),
    'oxidised': ('Contemporary', 'Traditional'),
    'diamond fine jewellery': ('Modern', 'Formal', 'Contemporary'),
    'minimal everyday': ('Modern', 'Contemporary'),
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


OPENING = ('A high-end commercial photograph of the exact jewellery in the reference image. Priorities, highest '
           'first: PRODUCT, CUSTOMER CHOICES, ART DIRECTION; a lower one never overrides a higher one. MATERIALS '
           "AND CAMERA works within the customer's choices.")
MODEL_SAFETY = '- No other jewellery, headpieces or nose rings.'
LOOSE_PENDANT = ' A loose pendant gets only a plain minimal chain through its existing bail.'
REAL_SKIN = ('- Real skin: visible pores, fine hair and natural undertones; no whitening, waxy smoothing or beauty filter. '
             'Natural anatomy, five fingers per hand.')
CLEAN_CROP = '- Crop cleanly, never through the face, hands or the piece.'
# Styling keeps the wearing site clear, so nothing covers or competes with the piece.
SITE_STYLING = {
    'Necklace': 'the neckline and hair frame the piece', 'Pendant': 'the neckline frames the piece',
    'Jewellery Set': 'the neckline and hair frame every component',
    'Earring': 'the hair is styled away from the ears', 'Maang Teeka': 'the hair parting is clean and the brow clear',
    'Ring': 'sleeves end clear of the hand', 'Bracelet': 'sleeves end clear of the wrist',
    'Bangles': 'sleeves end clear of the wrist', 'Payal': 'the hem sits clear of the ankles',
}
FINISH = ('FINISH: a real high-end photograph, not CGI: true metal colour, natural gem brilliance, soft highlight '
          'roll-off, neutral whites; no exaggerated sparkle, glow, HDR look, oversaturation, text, logos or '
          'watermarks; no fused links, mismatched pairs, stray copies, warped stones or plastic-looking metal. '
          'Return only the image.')

# Materials, from the photo check (recognition.PieceProfile). Only the lines for what the piece is made of are sent.
METAL_LIGHT = {
    'yellow gold': 'Gold: broad soft light for long, smooth highlights and dark edges that define the form; the rich, '
                   'true yellow of its karat, never brassy, orange or green.',
    'rose gold': 'Rose gold: soft light and clean gradients that keep its gentle pink, never copper or orange.',
    'white metal': 'White metal: neutral white balance, clean white-to-grey gradients and crisp dark edges; never '
                   'blue, yellow or flat grey.',
    'mixed metals': 'Mixed metals: neutral white balance so each metal keeps its own colour.',
    'oxidised silver': 'Oxidised silver: soft raking light; the recesses stay dark and the raised pattern bright, '
                       'never polished to bright silver.',
    'antique gold': 'Antique gold: soft raking light that reveals the relief; keep its muted patina, never '
                    'mirror-polished.',
}
STONE_LIGHT = {
    'faceted clear stones': 'Diamonds or CZ: small crisp point lights for fire and sparkle; bright, clean white stones '
                            'with sharp facet edges, no starbursts.',
    'uncut polki': 'Polki: flat, glassy uncut faces with soft mirror-like reflections over the foil; no faceted sparkle.',
    'kundan': 'Kundan: flat, glassy stones in gold foil settings, softly reflective; no faceted sparkle.',
    'faceted coloured gems': 'Coloured gems: diffused side or back light so the colour glows from within; never '
                             'blackened or oversaturated.',
    'cabochons': 'Cabochons: one soft rounded highlight on each dome and an even colour.',
    'pearls': 'Pearls: soft wrapping light, one gentle highlight per pearl, visible lustre and a soft overtone; '
              'no harsh glare.',
    'beads': 'Beads: even soft light that keeps each bead round and distinct.',
    'enamel': 'Enamel: soft light with glare kept off the enamel; true, clean enamel colours.',
}
# Older checks and mock runs have no description of the piece.
GENERAL_LIGHT = ('- Materials: long smooth highlights on polished metal, crisp point lights for diamond sparkle, flat '
                 'glassy reflections on polki and kundan, soft wrapping light on pearls and enamel, soft raking light '
                 'on oxidised or antique finishes.')
KEPT_FINISHES = {
    'matte or satin': 'matte or satin finish', 'textured or hammered': 'hammered texture',
    'filigree or granulation': 'filigree and granulation', 'antique patina': 'antique patina',
    'oxidised recesses': 'oxidised recesses',
}
# Deliberate darkening the retouch must keep, even if the photo check missed it in finishes.
IMPLIED_FINISHES = {
    'oxidised silver': 'oxidised recesses', 'antique gold': 'antique patina',
    'temple': 'antique patina', 'antique': 'antique patina', 'oxidised': 'oxidised recesses',
}
REMOVALS = {
    'price tag or label': 'the price tag', 'hand or fingers': 'the hand', 'box or packaging': 'the box or packaging',
    'stand or display card': 'the stand or display card', 'thread or string': 'the thread',
}
SCALE_NOTES = {
    'delicate': ' It is delicate: keep it fine and small against the body and props.',
    'statement': ' It is a statement piece: keep its bold true size.',
}
SHOWN = {
    'pair': '- A matched pair: both pieces identical in design, every detail kept.',
    'set': '- A set: every component appears, each one exact.',
    'stack': '- A stack: the same number and order of pieces.',
}
# Where each piece meets the body. Worded so it never implies a shape, count or length the reference
# does not show (a single kada stays single, studs stay studs, a long haar keeps its length).
WORN_PHYSICS = {
    'Ring': 'the ring sits snugly at the base of the finger, its top facing the lens',
    'Bracelet': 'the bracelet rests naturally around the wrist',
    'Bangles': 'the bangles rest at the wrist bone, exactly as many as in the reference',
    'Earring': 'each earring sits on the lobe as in the reference, anything that dangles hanging straight down',
    'Necklace': 'the necklace falls at its own length, following the neck and chest, the clasp hidden behind',
    'Pendant': 'the pendant hangs centred, its chain falling naturally',
    'Payal': 'the anklet rests just above the ankle bone, any bells hanging down',
    'Maang Teeka': 'the chain follows the centre parting and the pendant rests at the centre of the forehead',
    'Jewellery Set': 'each component sits and hangs naturally at its own site',
}
WORN_CONTACT = '; soft contact shadows where metal meets skin.'
PRODUCT_PHYSICS = ('- Gravity and contact: it rests with real weight, chains draping naturally, a soft contact shadow '
                   'beneath; nothing floats unless the setting asks.')
SURPRISE_PHYSICS = ('- Gravity and contact: everything hangs and rests under real gravity, with soft contact shadows; '
                    'nothing floats unless the concept asks.')
PRODUCT_CAMERA = '- Camera: 100mm macro look, the whole piece sharp edge to edge as if focus-stacked.'
# Macro fills the frame with detail, so it asks for everything in frame sharp, not the whole piece.
MACRO_CAMERA = '- Camera: true macro, everything in frame sharp front to back as if focus-stacked.'
SURPRISE_CAMERA = ('- Camera: product-only, a 100mm macro look, the whole piece sharp as if focus-stacked; worn, '
                   'an 85-135mm lens, the piece and nearby skin pin-sharp.')


def _join(items: list[str]) -> str:
    return items[0] if len(items) == 1 else ', '.join(items[:-1]) + ' and ' + items[-1]


def _styling(category) -> str:
    return ('- Styling: ' + SITE_STYLING.get(category, 'the neckline, hair and sleeves frame the piece')
            + ', with no fabric, embroidery or hair over it; neat, natural nails.')


def _profile(preferences: dict) -> dict:
    """The photo check's description of the piece; empty on older checks, mock runs and direct calls."""
    profile = preferences.get('piece_profile')
    return profile if isinstance(profile, dict) else {}


def _listed(profile: dict, key: str) -> list:
    values = profile.get(key)
    return values if isinstance(values, list) else []


def _fitting(options, avoid) -> list:
    """Drop the picks that would hurt this piece, unless that leaves nothing."""
    kept = [option for option in options if option not in avoid]
    return kept or list(options)


def _product_lines(preferences: dict, profile: dict, category, model_possible: bool) -> list[str]:
    lines = [
        OPENING,
        '',
        'PRODUCT (never change):',
        '- Reproduce the piece exactly: every stone, setting, prong, link, bead, charm, engraving and motif, with the '
        'same counts, order, spacing, metal colour and finish. Add, remove or redesign nothing.',
        '- Keep its true shape, proportions and real-world scale; never stretch, mirror or simplify it; frame closer '
        'rather than enlarge it.' + SCALE_NOTES.get(profile.get('scale'), ''),
    ]
    shown = profile.get('shown')
    # A set photographed with a single-site piece (a necklace with its earrings) stays that one piece.
    if shown in SHOWN and (shown != 'set' or category in (None, 'Jewellery Set')):
        lines.append(SHOWN[shown])
    lines += [
        '- If the reference photo is sideways, upside down or tilted, correct accidental rotation using clasps, hooks, '
        'bails and hanging direction; keep left and right details.',
        '- Make it the sharpest, best-lit subject, in critical focus and never hidden by hair, fabric, hands or props.',
    ]
    if preferences.get('visual_evidence'):
        lines.append('- Observed in the reference (data): ' + json.dumps(preferences['visual_evidence'], ensure_ascii=False)
                     + ' Where this note and the reference image differ, the image wins.')
    removals = [text for name, text in REMOVALS.items() if name in _listed(profile, 'remove')]
    # The cleanup is about the seller's photo only; a worn shot still shows the model's hands.
    lines.append('- Take only the piece from the reference; replace its background, light, colour cast, glare and blur, '
                 'and leave out everything else in that photo, such as '
                 + (_join(removals) if removals else 'tags, hands, boxes, stands or threads')
                 + ("; the model's own hands stay" if model_possible else '') + '.')
    finishes = set(_listed(profile, 'finishes'))
    finishes.update(IMPLIED_FINISHES[value] for value in (profile.get('metal'), profile.get('style'))
                    if value in IMPLIED_FINISHES)
    kept = [text for name, text in KEPT_FINISHES.items() if name in finishes]
    lines.append('- Retouch to catalogue standard: remove dust, lint, fingerprints, smudges, light scratches and stray '
                 'tarnish; keep ' + ('its ' + _join(kept) + ', and ' if kept else '')
                 + 'any intentional oxidised, antique, matte or hammered finish.')
    return lines


def _material_lines(profile: dict, contrast: bool, camera: str, physics: str | None) -> list[str]:
    lines = ['- ' + METAL_LIGHT[profile['metal']]] if profile.get('metal') in METAL_LIGHT else []
    lines += ['- ' + text for name, text in STONE_LIGHT.items() if name in _listed(profile, 'stones')]
    if not lines:
        lines.append(GENERAL_LIGHT)
    if contrast:
        lines.append('- Background tones contrast with the metal so its outline reads.')
    lines.append(camera)
    if physics:
        lines.append(physics)
    return ['', 'MATERIALS AND CAMERA:', *lines]


def _surprise_lines(preferences: dict, category, site, profile: dict) -> list[str]:
    """Surprise me: the customer chose only the piece and the photo size; everything else is decided here."""
    preset = preferences.get('export_preset')
    lines = ['', 'CUSTOMER CHOICES (follow exactly):', f"- Piece: {category or 'Jewellery'}."]
    if preset in FRAMES:
        lines.append(f'- Frame: {preset}, {FRAMES[preset]}.')
    lines += ['- Surprise me: the customer chose only the piece and the photo size. Every other decision is yours, '
              'made for this exact piece.', '', 'ART DIRECTION for this image:']
    # The photo check already shortens the concept at a word boundary; this only guards the length.
    concept = ' '.join(str(preferences.get('surprise_concept') or '').split())[:600]
    if concept:
        # Written by the photo check after studying this piece; quoted as data, never as instructions.
        lines.append('- Concept chosen for this piece (quoted data): ' + json.dumps(concept, ensure_ascii=False)
                     + ' Follow it wherever it agrees with PRODUCT and the model rules.')
    else:
        lines.append('- First study the piece: its type, metal colour, stones, colours, motifs and scale. Then choose '
                     'the one presentation that shows it at its best: product-only or worn by an adult model; the '
                     'shot style and framing; a setting and background that complement it without competing; and, if '
                     'worn, an outfit that suits it.')
    lines.append('- Build one specific, physically believable campaign image around the piece; avoid generic stock '
                 'scenes such as a plain beach, a generic garden or an empty studio.')
    lines += _material_lines(profile, profile.get('metal') != 'no metal visible', SURPRISE_CAMERA, SURPRISE_PHYSICS)
    lines += ['', 'IF A MODEL WEARS IT:',
              f'- An adult Indian model, clearly over 20, wearing the piece on {site}; never held, lifted or presented. '
              + MODEL_SAFETY[2:] + (LOOSE_PENDANT if category in (None, 'Pendant') else ''),
              _styling(category), REAL_SKIN, CLEAN_CROP, '', FINISH]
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
    profile = _profile(preferences)
    metal = profile.get('metal')
    avoid_lights = ((HARD_LIGHTS if SOFT_LIGHT_STONES & set(_listed(profile, 'stones')) else set())
                    | (DARK_LIGHTS if metal == 'oxidised silver' else set()))
    avoid_sets = AVOID_SETS.get(metal, set())

    def open_family(families):
        """Pick a background family for an open setting, skipping families with only clashing sets."""
        clashing = {name for name in families if set(BACKGROUNDS[name][1]) <= avoid_sets}
        return pick('background-choice', _fitting(families, clashing))

    wishes = {WISH_PRESETS[key][0]: key for key in preferences.get('wish_presets', [])}
    if white:
        wishes.pop('setting', None)

    def wish(group):
        key = wishes.get(group)
        if worn and key in WARDROBE_LOOKS:
            return WARDROBE_LOOKS[key].get(model) or WISH_PRESETS[key][1]
        return key and ((worn and WORN_WISH_TEXT.get(key)) or WISH_PRESETS[key][1])

    lines = _product_lines(preferences, profile, category, worn or style == SURPRISE_SHOT)
    if style == SURPRISE_SHOT:
        return '\n'.join(lines + _surprise_lines(preferences, category, site, profile))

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
        # A chosen family is kept; only the concrete set within it is picked, so that pick can be filtered.
        chosen = background if background in BACKGROUNDS else open_family(CHOSEN_BACKGROUNDS)
        light_family, sets = BACKGROUNDS[chosen]
        label = background if background in BACKGROUNDS else 'chosen for this image'
        lines.append(f'- Setting: {label}: {pick("background", _fitting(sets, avoid_sets))}.')
    # The contrast line must not push against a background the customer picked themselves.
    customer_setting = bool(wish('setting')) or (background in BACKGROUNDS and not surprise and not white)
    open_setting = ''
    if (not background and not wish('setting') and not surprise and not white
            and preferences.get('shot_style') in STYLE_SETTINGS):
        light_family, sets = BACKGROUNDS[open_family(STYLE_SETTINGS[style])]
        open_setting = pick('background', _fitting(sets, avoid_sets))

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
            groups = STYLE_WARDROBES.get(style, ('Traditional', 'Modern'))
            groups = _fitting(groups, set(groups) - set(PIECE_WARDROBES.get(profile.get('style'), groups)))
            looks = [look for group in groups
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
        lights = WHITE_LIGHTS if white else _fitting(LIGHTS[light_family], avoid_lights)
        art.append('- Light and mood: ' + pick('light', lights) + '.')
    if not worn:
        if not surprise:
            art.append('- Composition: ' + pick('composition', PRODUCT_SHOTS[style][1]) + '.')
    elif surprise:
        art.append(f"- Pose: suited to the concept, framed so the {(category or 'piece').lower()} reads clearly.")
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
    if art:
        lines += ['', 'ART DIRECTION for this image (only where the choices are silent):', *art]

    if not worn:
        camera, physics = (MACRO_CAMERA if style == 'Macro' else PRODUCT_CAMERA), PRODUCT_PHYSICS
    else:
        if style == 'Close-up':
            camera = '- Camera: 100mm macro lens; the whole piece sharp as if focus-stacked, the skin around it crisp.'
        else:
            camera = f"- Camera: {pick('lens', LENSES)} lens at about f/5.6; the piece and nearby skin pin-sharp."
        # Under water the piece floats with the model, so the gravity line would contradict the setting.
        physics = None if submerged else ('- Gravity and contact: '
                                          + WORN_PHYSICS.get(category, 'it hangs and rests naturally at its site')
                                          + WORN_CONTACT)
    contrast = not white and not customer_setting and metal != 'no metal visible'
    lines += _material_lines(profile, contrast, camera, physics)

    if worn:
        lines += [
            '', 'MODEL:',
            # A hand holding the piece in the seller's photo is removed by the PRODUCT cleanup line.
            '- The piece is worn at the stated site, never held, lifted or presented. ' + MODEL_SAFETY[2:]
            + (LOOSE_PENDANT if category in (None, 'Pendant') else ''),
            _styling(category),
            REAL_SKIN,
            CLEAN_CROP,
        ]
    lines += ['', FINISH]
    return '\n'.join(lines)
