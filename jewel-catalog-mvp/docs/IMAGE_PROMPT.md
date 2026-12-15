# Image prompt

`backend/app/services/prompt_builder.py` turns one look's choices into the text
brief sent with the seller's photo to the image-edit API. Mock jobs save the same
brief as `prompt.txt`, so a free run shows exactly what a real run would send.

## Priority order

Each brief has these sections. A lower one never overrides a higher one.

1. **PRODUCT**: reproduce the piece exactly (stones, settings, links, charms,
   engravings, counts, spacing, metal colour, finish); keep true proportions and
   scale; never stretch or mirror; fix accidental photo rotation using clasps,
   hooks, bails and the hanging direction. The piece is the sharpest, best-lit
   subject and large enough for every detail to read. Real jobs add the photo
   check's observed features here.
2. **CUSTOMER CHOICES**: shot style, photo size, jewellery type and where it is
   worn (a ring always goes on the ring finger), setting, model gender, age and
   skin tone, outfit, wishes and the quoted customer note. Each tile becomes
   concrete direction. For example, Wedding becomes a mandap, a haveli courtyard
   or a flower-decked doorway, and Traditional becomes a specific sari, lehenga
   or kurta.
3. **ART DIRECTION**: filled per image, only where the customer left a choice
   open: light and mood, composition, pose, expression and gaze, hair and makeup,
   and lens.
4. **MODEL** (worn styles only): worn and never held, no extra jewellery, real
   skin, and clean crops that never cut through the face, hands or the piece.
5. **FINISH**: a real photograph, not CGI; no text, logos or watermarks.

## Variation

- The worker sets `variation_seed` to the job ID after loading the saved
  choices. Clients cannot send it, because `CatalogPreferences` rejects unknown
  fields, and it is never saved.
- Each aspect (light, pose, gaze and so on) is picked from its own list using
  the seed. Each job in a batch therefore looks different, while a retried job
  rebuilds the same brief.
- Direct calls without a seed, as in tests, use a stable hash of the choices.

## Choices win over the art direction

| Customer choice | What the brief does |
|---|---|
| Outfit idea (worn shots: Kerala, Tamil, Marathi, Bengali, Gujarati or Punjabi) | Replaces the outfit with that region's look, written separately for female and male models (`WARDROBE_LOOKS`) |
| Lighting, setting, mood or pose wish (no longer offered; older saved requests only) | Still honoured when such a request is rebuilt: lighting replaces the light pick, setting the background, underwater also removes the light, expression and hair picks, and natural pose the expression pick |
| No outfit chosen (the studio no longer asks) | An outfit is picked to suit the shot style: bridal for Indian Bridal; modern, fusion or formal for Modern Wear; traditional, modern or fusion for Lifestyle and Close-up |
| No background chosen (optional in the studio) | A setting that suits the shot style is picked under ART DIRECTION, so a customer note can still override it; for example wedding, festive or garden sets for Indian Bridal, marble or silk for Flat Lay |
| No model age chosen (optional; the studio offers 20-30, 30-40 and 40+) | One of those three bands is picked per image and marked "chosen for this image" |
| White Background | Stays pure white. Setting wishes are dropped, and the light picks use white-studio options only |
| Surprise me (the studio's mode: only the jewellery type and photo size) | Shot style `Surprise me`, always one image on its own. The brief keeps PRODUCT, the photo size, a placement-aware adult-model rule set ("IF A MODEL WEARS IT") and FINISH, and adds no seeded setting, outfit, model, light or pose lines. In a real run, the pre-generation photo check (the same single vision call) also writes a concept for this piece: worn or product-only, shot, setting, light and outfit. The concept is passed to the brief as quoted data. With no concept (mock runs, or an empty answer), the brief asks the image model to study the piece and decide these itself |
| Surprise me on an older request with a shot style | Picks one bold concept (underwater, suspended in mid-air, still reflection, jaali light, colour block, glass and light, monsoon, desert wind, night city or floating flowers) and steers away from generic beach, garden or empty-studio scenes. A chosen setting wish becomes the concept |

Worn poses are written for each placement so the piece stays large:

- a ring hand at the collarbone or chin;
- payals photographed seated with the feet forward, or from the knees down;
- earrings with the hair tucked away.

Front-facing pieces (necklace, pendant, maang teeka, set) never get a profile or
over-the-shoulder gaze.

## Verification

`backend/tests/test_prompt_variety.py` checks:

- seeds repeat exactly and vary between jobs;
- the gaze varies;
- rings are placed on the ring finger;
- the product rules appear for every type, style and size combination;
- the length caps hold: 260 words for product briefs and 390 for worn ones, without notes or wishes;
- choices replace the matching picks;
- White Background stays white;
- the underwater and Surprise me concepts appear;
- clients cannot send their own seed.

These are prompt checks only. Image quality still has to be judged on real,
billed generations.
