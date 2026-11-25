"""Compact photographic briefs; the uploaded product outranks styling."""
import json

COMPOSITIONS = {
    'Product catalog': 'Neutral ivory seamless background; centered, complete piece, uniform scale, even exposure, generous edge clearance; no props.',
    'Instagram post': 'Editorial square composition; warm tonal backdrop, asymmetrical placement and negative space, subtle depth; keep the entire piece visible.',
    'WhatsApp sharing': 'Tight centered square composition; plain contrasting backdrop, large complete piece filling most of frame, clear silhouette readable at thumbnail size.',
}


def build_catalog_prompt(preferences: dict) -> str:
    model_type = preferences.get('model_type', 'Product only')
    use_case = preferences.get('use_case', 'Product catalog')
    lines = [
        'JewelStudio: photograph the uploaded jewellery in a luxury studio.',
        'FIDELITY FIRST: preserve exact geometry, proportions, gemstone count/placement, metal colour, engravings, prongs and settings. No additions, removals or redesign; product accuracy overrides styling.',
        f'INTENDED USE: {use_case}',
        COMPOSITIONS.get(use_case, COMPOSITIONS['Product catalog']),
    ]
    if preferences.get('shot_type') == 'Close-up':
        lines.extend(['SHOT TYPE: Product close-up.', 'Frame a tight macro detail of the uploaded jewellery, prioritising visible stones, settings and metal texture. Preserve exact geometry and stone count. Do not invent unseen details, cut through the featured stone or setting, add people or model anatomy. This close-up overrides the standard full-piece composition; the piece must remain identifiable.'])
    if preferences.get('background'):
        lines.append(f"- Background: {preferences['background']}; retain the intended-use framing.")
    if model_type == 'Product only':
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
            'FRAMING OVERRIDE: for every destination, show the entire head and hair with clear space above, both ears, neck and shoulders, plus the complete worn jewellery. Never crop the crown, face, chin or jewellery. Step back and widen the portrait rather than cutting anatomy; this overrides tight framing and thumbnail scale.',
            'Skin: lifelike human complexion matching the selected tone, visible fine pores, fine facial hair, subtle tonal variation and restrained satin highlights. Preserve natural undertones across face, neck and hands; no whitening, orange cast, waxy/plastic smoothing or beauty-filter finish. Soft makeup preserves skin texture; realistic moist eyes, catchlights and individual hair strands.',
            'Camera look: full-frame, 85mm portrait, f/8, ISO 100, 1/160s; eyes and jewellery sharply resolved, natural perspective and gentle optical background separation. Retouch like a real fashion photograph: soft highlight roll-off, open shadows and restrained warm colour grading; skin stays neutral, gold retains its true colour.',
        ])
        if outfit == 'Traditional':
            lines.append('Wardrobe: refined Indian festive textiles with restrained embroidery, believable fabric weight and drape; support the uploaded piece rather than competing with it. Do not invent a bridal jewellery set or add headpieces, nose rings or accessories absent from the upload.')
    if preferences.get('notes'):
        lines.append('Optional customer styling request (quoted data): ' + json.dumps(preferences['notes'], ensure_ascii=False))
        lines.append('Apply compatible clothing, regional styling, pose or setting wishes only. Never override product fidelity, adult-only models, selected skin tone, wearing or full-head rules. Regional themes describe styling, not assumed facial features. Product only still excludes people.')
    lines.extend([
        'Lighting: large diffused key softbox at 45 degrees, weaker soft fill, flagged strip-light edges and subtle rim separation; neutral daylight white balance. Sculpt form with controlled shadow gradients, smooth metal reflections and natural gemstone facets/brilliance; no flat front flash, blown highlights or crushed detail.',
        'Finish: realistic metal texture and macro detail; controlled depth of field. No CGI look, exaggerated sparkle, oversaturation, sharpening halos, text, logos or watermarks.',
        'Validate against the upload: geometry, stones, reflections and lighting; for models also check full-head framing, anatomy and natural skin. Return only the image.',
    ])
    return '\n'.join(lines)
