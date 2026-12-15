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
| Lighting wish | Replaces the light-and-mood pick |
| Setting wish | Replaces the background |
| Underwater wish | Also removes the light, expression and hair picks |
| Wardrobe wish | Replaces the outfit |
| Natural pose wish | Replaces the expression pick |
| White Background | Stays pure white. Setting wishes are dropped, and the light picks use white-studio options only |
| Surprise me | Picks one bold concept (underwater, suspended in mid-air, still reflection, jaali light, colour block, glass and light, monsoon, desert wind, night city or floating flowers) and steers away from generic beach, garden or empty-studio scenes. A chosen setting wish becomes the concept |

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
