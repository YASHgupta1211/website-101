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
   (Superseded 14 December 2026: the brief no longer forces full-head framing or a
   fixed pose, gaze and lighting. See `docs/IMAGE_PROMPT.md`.)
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

Optional extra wishes are entered in a Save/Cancel dialog (100 characters).
For worn shots the dialog offers one group of regional outfit ideas: Kerala,
Tamil, Marathi, Bengali, Gujarati and Punjabi. Each shows the female or male
outfit for the chosen model. With "All shots" and a mix of worn and product-only
shots, the ideas still show and apply only to the worn shots. Product-only shots
get the free-text wish only. The
earlier lighting, setting, mood and pose presets are no longer offered, but saved
requests that used them still validate and rebuild.

"Surprise me" is a separate card below the extra wishes. When it is on, the studio
asks only for the photo, the jewellery type and the photo size. The shot tiles and
the look choices are hidden, and they are restored when it is turned off. The
request creates exactly one image (`shot_style: "Surprise me"`, one credit in real
mode). The backend rejects it alongside other shots and drops any other choices.
The photo check that already runs before real generation also returns a concept
for that piece (see `docs/IMAGE_PROMPT.md`). No extra API call is made. Notes are trimmed, validated, persisted with preferences
and shown in review/history. They are quoted as styling data in the image prompt;
product accuracy, adult-only models, age, skin tone and wearing rules remain higher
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
