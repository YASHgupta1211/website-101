# Questionnaire and photography plan

## Implemented

1. Preserve the five-question flow and conditional model fields. Offer adult age
   bands from 20-25 through 55-60 and 60+, and label outfit styling Modern.
   Continue accepting legacy Young adult, Mature adult, and Contemporary API values.
2. Give each image-use choice a distinct brief: neutral full-product catalog,
   warm asymmetrical editorial Instagram, and tight high-contrast WhatsApp preview.
   Keep square PNG delivery; these are composition choices, not aspect-ratio controls.
3. Use one compact fidelity/lighting brief with a conditional product or model
   section. Include diffused key/fill/strip lighting, plausible gemstone optics,
   macro/portrait lens, aperture, ISO and shutter-speed cues. Camera settings are
   simulated visual instructions, not EXIF or a guarantee of product identity.
   Model portraits require the full head/hair, ears, neck, shoulders and complete
   jewellery in frame; this takes priority over destination-specific tight crops.
   Preserve selected skin tone, pores and natural undertones. Use a 45-degree
   diffused key, weaker fill, flagged edge light and neutral white balance.
   Campaign direction adds relaxed three-quarter posing, subtle catalog smiles
   or candid social expressions, textured satin skin and restrained warm grading.
   Traditional outfits use refined festive fabrics without inventing extra bridal
   jewellery. Modern/Formal choices retain their selected wardrobe direction.
   Supplied visual examples inform prose art direction; they are not sent as
   additional reference images by the current API integration.
4. Verify schema acceptance, persisted worker prompts, legacy compatibility,
   product-only filtering, and the production frontend build without paid calls.

## Model selection and visual acceptance

Optional extra wishes are entered in a Save/Cancel dialog (400 characters).
Clickable suggestions cover Bengali, Tamil and Kerala festive clothing, poses,
and product backdrops. Notes are trimmed, validated, persisted with preferences
and shown in review/history. They are quoted as styling data in the image prompt;
product accuracy, adult-only models, wearing and full-head framing remain higher
priority. Blank notes preserve the existing preference payload shape.

Keep the existing `gpt-image-2.5-sunburst` model for initial precision-focused
jewellery edits. OpenAI recommends it where editing precision matters most:
https://developers.openai.com/api/docs/models/gpt-image-2.5-sunburst
Flare is a candidate for a speed comparison, not an assumed cost saving:
https://developers.openai.com/api/docs/models/gpt-image-2.5-flare

Next, run an explicitly approved small comparison with the same ring, necklace
and earrings, identical input resolution, quality and settings. Judge stone count,
settings, geometry and engravings first, then composition differences, latency
and actual billed cost. Reject inaccurate outputs regardless of visual quality.
Prompt brevity alone does not predict total cost; image input/output also counts.
No paid calls are part of routine regression verification.

Restart the backend after code changes and submit new jobs. Saved jobs retain
their original preferences/results. Mock completion only demonstrates prompt
routing; it does not demonstrate visual quality or preference adherence.
