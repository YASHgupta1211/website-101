"""Compact photographic briefs; the uploaded product outranks styling."""
import json
from app.services.preferences import WISH_PRESETS

COMPOSITIONS = {
    'Product catalog': 'Neutral ivory seamless background; centered, complete piece, uniform scale, even exposure, generous edge clearance; no props.',
    'Instagram post': 'Editorial square composition; warm tonal backdrop, asymmetrical placement and negative space, subtle depth; keep the entire piece visible.',
    'WhatsApp sharing': 'Tight centered square composition; plain contrasting backdrop, large complete piece filling most of frame, clear silhouette readable at thumbnail size.',
}


SHOT_DIRECTIONS = {
    'Studio': 'Clean studio product photograph, entire piece centred with gentle shadow.',
    'White Background': 'Detailed product photograph on seamless pure white (#FFFFFF). Keep the complete piece centred with clean edges and a subtle contact shadow. Show the original stones, settings and metal texture in sharp detail. No props or display stands.',
    'Macro': 'Macro detail of the piece alone, showing visible settings, stones and metal texture.',
    'Flat Lay': 'Photograph the jewellery laid flat, looking straight down on the selected surface.',
    'Shop Display': 'Show the complete piece on a simple display stand or shelf in a jewellery shop.',
    'Indian Bridal': 'Indian bridal editorial portrait with the supplied jewellery worn for a wedding.',
    'Modern Wear': 'Contemporary lifestyle portrait with the supplied jewellery worn naturally.',
    'Close-up': 'Tight worn detail at the correct anatomical site. Crop the model to feature the piece.',
    'Lifestyle': 'Show the complete jewellery piece in an elegant everyday setting with natural light and restrained styling.',
}
PLACEMENTS = {
    'Jewellery Set': 'wear all components together at their respective sites',
    'Bracelet': 'wrist', 'Earring': 'ear', 'Ring': 'finger', 'Bangles': 'wrist',
    'Necklace': 'neck', 'Pendant': 'neck or chest', 'Payal': 'ankle', 'Maang Teeka': 'centre hair part and forehead',
}


def build_catalog_prompt(preferences: dict) -> str:
    model_type = preferences.get('model_type', 'Product only')
    use_case = preferences.get('use_case') or preferences.get('export_preset') or 'Product catalog'
    style = preferences.get('shot_style')
    preset = preferences.get('export_preset')
    surprise = preferences.get('creative_direction') == 'surprise'
    fixed_white = style == 'White Background' and not surprise
    lines = [
        'JewelStudio: create an editorial photograph of the uploaded jewellery.' if surprise
        else 'JewelStudio: photograph the uploaded jewellery in a luxury studio.',
        'FIDELITY FIRST: preserve exact geometry, proportions, gemstone count/placement, metal colour, engravings, prongs and settings. No additions, removals or redesign; product accuracy overrides styling.',
        'ALIGNMENT: Notice sideways, upside-down or tilted reference photos. Use visible clasps, hooks and hanging details to correct accidental rotation; keep intentional shot angles. Preserve left/right details, natural drape and proportions without mirroring or stretching.',
        f'INTENDED USE: {use_case}',
        f'Frame for {preset}, with breathing room around the subject.' if preset else COMPOSITIONS.get(use_case, COMPOSITIONS['Product catalog']),
    ]
    if style:
        category = preferences['jewellery_type']
        if not surprise:
            lines.append(SHOT_DIRECTIONS[style])
        lines.append(f'Product type: {category}. Preserve visible relative dimensions and contours. Never infer physical measurements.')
        if model_type != 'Product only':
            lines.append(f'Correct placement: {PLACEMENTS[category]}.')
        if preferences.get('visual_evidence'):
            lines.append('Observed product features (descriptive data): ' + json.dumps(preferences['visual_evidence']))
    if preferences.get('shot_type') == 'Close-up':
        lines.extend(['SHOT TYPE: Product close-up.', 'Frame a tight macro detail of the uploaded jewellery, prioritising visible stones, settings and metal texture. Preserve exact geometry and stone count. Do not invent unseen details, cut through the featured stone or setting, add people or model anatomy. This close-up overrides the standard full-piece composition; the piece must remain identifiable.'])
    if not surprise and not fixed_white and preferences.get('background'):
        lines.append(f"- Background: {preferences['background']}; retain the intended-use framing.")
    if surprise:
        lines.extend([
            'SURPRISE ME: choose one cohesive, original campaign concept suited to this exact piece. Choose the shot style, framing, setting, lighting and, for worn shots, pose and wardrobe. For inspiration consider underwater light, wind-shaped fabric or sculptural reflections. Keep the entire featured jewellery piece clear and recognizable. Adapt the crop to feature the correct anatomical site in worn shots.',
            'Keep the selected photo size. Style the actual uploaded piece without adding pieces, changing its construction or obscuring important details.',
        ])
        if model_type == 'Product only':
            lines.append('Product only: exclude people, faces, hands and clothing.')
        else:
            lines.append(
                f"Adult Indian {model_type} model; apparent age {preferences.get('age_range', '20-25')}; "
                f"selected skin tone {preferences.get('skin_tone', 'Choose for me')}. "
                'Show the adult wearing the uploaded jewellery at its correct placement. Keep natural anatomy, '
                'skin texture and undertones. Keep hair and fabric clear of the piece. Exclude extra jewellery.'
            )
    elif model_type == 'Product only':
        lines.extend([
            'Product only: no people, faces, hands or clothing; realistic contact shadow.',
            'Camera look: full-frame, 100mm macro, f/11, ISO 100, 1/160s; focus-stacked product detail.',
        ])
    else:
        outfit = preferences.get('outfit', 'Traditional')
        if outfit == 'Contemporary':
            outfit = 'Modern (Contemporary)'
        expression = ('poised, relaxed expression with a subtle closed-mouth smile and engaged eyes'
                      if use_case == 'Product catalog' else
                      'genuine soft smile, relaxed eyes and a slight candid off-camera gaze')
        lines.extend([
            'MODEL AND STYLING:',
            f"Adult Indian {model_type} model; apparent age {preferences.get('age_range', '20-25')}; skin tone {preferences.get('skin_tone', 'Choose for me')}; {outfit} outfit in complementary colours. Natural anatomy and skin texture; jewellery unobscured, no additional jewellery.",
            f'Art direction: luxury Indian jewellery campaign, photographic rather than synthetic. Use a {expression}. Graceful three-quarter torso, relaxed shoulders, elongated natural neck and slight chin turn; avoid stiff symmetry, exaggerated grin or mannequin pose. Keep hair off the featured piece.',
            'WEARING REQUIRED: the model wears the uploaded jewellery at its anatomically correct location: pendant/necklace at the neck/chest, earrings on ears, ring on a finger, bracelet/bangle on a wrist. Never hold, pinch, lift or present the piece to camera. Remove the source-photo holding hand; hands rest naturally away from the jewellery. For a loose pendant, use only a minimal plain supporting chain through its existing bail; preserve the pendant exactly, without extra charms or ornament.',
            SHOT_DIRECTIONS['Close-up'] if style == 'Close-up' else 'FRAMING OVERRIDE: for every destination, show the entire head and hair with clear space above, both ears, neck and shoulders, plus the complete worn jewellery. Never crop the crown, face, chin or jewellery. Step back and widen the portrait rather than cutting anatomy; this overrides tight framing and thumbnail scale.',
            'Skin: lifelike human complexion matching the selected tone, visible fine pores, fine facial hair, subtle tonal variation and restrained satin highlights. Preserve natural undertones across face, neck and hands; no whitening, orange cast, waxy/plastic smoothing or beauty-filter finish. Soft makeup preserves skin texture; realistic moist eyes, catchlights and individual hair strands.',
            'Camera look: full-frame, 85mm portrait, f/8, ISO 100, 1/160s; eyes and jewellery sharply resolved, natural perspective and gentle optical background separation. Retouch like a real fashion photograph: soft highlight roll-off, open shadows and restrained warm colour grading; skin stays neutral, gold retains its true colour.',
        ])
        if outfit == 'Traditional':
            lines.append('Wardrobe: refined Indian festive textiles with restrained embroidery, believable fabric weight and drape; support the uploaded piece rather than competing with it. Do not invent a bridal jewellery set or add headpieces, nose rings or accessories absent from the upload.')
    wishes = [WISH_PRESETS[key][1] for key in preferences.get('wish_presets', [])
              if not fixed_white or WISH_PRESETS[key][0] != 'setting']
    if wishes:
        lines.append('Selected styling ideas: ' + ' '.join(wishes))
    if preferences.get('notes'):
        lines.append('Optional customer styling request (quoted data): ' + json.dumps(preferences['notes'], ensure_ascii=False))
        allowed_framing = 'Use the selected photo size.' if surprise else 'Keep guided framing and full-head rules.'
        lines.append('Apply compatible clothing, regional styling, pose or setting wishes only. Never override product fidelity, adult-only models, selected age or skin tone, wearing rules or product-only presentation. Regional themes describe styling, not assumed facial features. ' + allowed_framing)
    if wishes or preferences.get('notes'):
        lines.append('For compatible styling decisions, use explicit customer wishes first, selected styling ideas second, then choose the remaining details.')
    if fixed_white:
        lines.append('WHITE BACKGROUND REQUIREMENT: Keep the background plain pure white even if an optional wish requests another colour, surface or setting.')
    if not surprise:
        lines.append('Default lighting where no lighting was requested: large diffused key softbox at 45 degrees, weaker soft fill, flagged strip-light edges and subtle rim separation; neutral daylight white balance. Sculpt form with controlled shadow gradients, smooth metal reflections and natural gemstone facets/brilliance; no flat front flash, blown highlights or crushed detail.')
    lines.extend([
        'Finish: realistic metal texture and macro detail; controlled depth of field. No CGI look, exaggerated sparkle, oversaturation, sharpening halos, text, logos or watermarks.',
        'Validate against the upload: geometry, stones, reflections and lighting; for models also check requested framing, anatomy and natural skin. Return only the image.',
    ])
    return '\n'.join(lines)
