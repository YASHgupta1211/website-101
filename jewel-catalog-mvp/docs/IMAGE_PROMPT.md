# Image prompt

`backend/app/services/prompt_builder.py` turns one look's choices into the text
brief sent with the seller's photo to the image-edit API
(`backend/app/services/image_generation.py`). Mock jobs save their brief as
`prompt.txt`. It matches the real brief for the same job except for the parts
that come from the photo check, which mock runs skip:

- the observed features;
- the description of the piece: material light lines instead of the general
  line, named items to remove, scale, pair or set lines, and the filtered light,
  setting and outfit picks;
- the Surprise me concept.

The free preview script shows those parts.

To read the briefs without running the app, run the free preview from
`jewel-catalog-mvp/`. It makes no network or image calls:

```
backend/.venv/Scripts/python.exe scripts/preview_prompts.py
```

It prints the briefs for five sample pieces: a temple gold necklace, a diamond
ring, pearl earrings, a polki and kundan set, and an oxidised payal. Add
`--piece 2` for one sample, `--seed job-42` for other art direction, or
`--no-description` to see a brief without the photo check's description.

## Priority order

The brief opens by naming the result ("A high-end commercial photograph of the
exact jewellery in the reference image") and the priority order. A lower
section never overrides a higher one. The opening also says that MATERIALS AND
CAMERA works within the customer's choices.

1. **PRODUCT**:
   - Reproduce the piece exactly: stones, settings, links, charms, engravings,
     counts, spacing, metal colour and finish.
   - Keep its true proportions and scale; never stretch or mirror it. To show
     detail, frame closer; never enlarge the piece.
   - Fix accidental photo rotation using clasps, hooks, bails and the hanging
     direction.
   - Take only the piece from the reference. Replace its background, light,
     colour cast, glare and blur, and leave out everything else in that photo
     (tags, hands, boxes, stands, threads). Worn and Surprise me briefs add that
     the model's own hands stay.
   - Retouch to catalogue standard: remove dust, lint, fingerprints, smudges,
     light scratches and stray tarnish. Always keep any intentional oxidised,
     antique, matte or hammered finish, named first when the description lists
     it.
   - Real jobs add the photo check's observed features as quoted data. Where the
     note and the reference image differ, the image wins.
2. **CUSTOMER CHOICES**: shot style, photo size, jewellery type and where it is
   worn (a ring always goes on the ring finger), setting, model gender, age and
   skin tone, outfit, wishes and the quoted customer note. Each tile becomes
   concrete direction. For example, Wedding becomes a mandap, a haveli courtyard
   or a flower-decked doorway, and Traditional becomes a specific sari, lehenga
   or kurta.
3. **ART DIRECTION**: filled per image, only where the customer left a choice
   open: setting, light and mood, composition, pose, expression and gaze, hair
   and makeup.
4. **MATERIALS AND CAMERA**:
   - Light for what the piece is made of (see the table below).
   - Background tones that contrast with the metal. This line appears only when
     the setting was picked rather than chosen by the customer, and the piece has
     visible metal; never on White Background.
   - The camera:
     - product shots: a 100mm macro look with the whole piece sharp as if
       focus-stacked;
     - Macro: everything in frame sharp front to back;
     - worn shots: an 85, 105 or 135mm lens at about f/5.6, with the piece and
       nearby skin pin-sharp.
   - Gravity and contact for the jewellery type, worded so it never implies a
     shape, count or length the reference doesn't show:
     - a ring at the base of the finger;
     - earrings on the lobe as in the reference, anything dangling hanging
       straight down;
     - bangles exactly as many as in the reference;
     - a necklace at its own length;
     - a payal above the ankle bone;
     - soft contact shadows.

     Product shots rest with real weight. Underwater shots skip this line.
5. **MODEL** (worn styles only):
   - The piece is worn, never held, and the model wears no other jewellery. A
     hand holding it in the seller's photo is removed by the PRODUCT cleanup
     line.
   - Styling keeps the wearing site clear, for example the hem clear of the
     ankles or sleeves clear of the wrist, with neat, natural nails.
   - Real skin, and clean crops that never cut through the face, hands or the
     piece.
6. **FINISH**:
   - A real photograph, not CGI, with true metal colour and neutral whites.
   - No exaggerated sparkle, glow, HDR look, text, logos or watermarks.
   - No fused links, mismatched pairs, stray copies, warped stones or
     plastic-looking metal.

## The photo check describes the piece

The pre-generation photo check (`backend/app/services/recognition.py`, one
vision call per product) returns a description of the piece alongside its
decision. Each value comes from a fixed list (`PieceProfile`):

| Field | Values |
|---|---|
| metal | yellow gold, rose gold, white metal, mixed metals, oxidised silver, antique gold, no metal visible |
| finishes | high polish, matte or satin, textured or hammered, filigree or granulation, antique patina, oxidised recesses |
| stones | faceted clear stones, uncut polki, kundan, faceted coloured gems, cabochons, pearls, beads, enamel |
| style | temple, kundan or polki, antique, oxidised, diamond fine jewellery, pearl, minimal everyday, statement fashion, other |
| scale | delicate, everyday, statement |
| shown | single, pair, set, stack |
| remove | price tag or label, hand or fingers, box or packaging, stand or display card, thread or string |

- **Features text:** about 100 words, starting with the attachment (clasp, hook,
  bail or screw back) so the orientation cue comes first. It is saved up to 1,000
  characters, shortened at a word boundary.
- **Storage:** the description is saved with the check in the existing
  `photo_check` text, so there is no new column or migration. Every shot of the
  product shares it.
- **Server-side only:** the worker passes it to the brief as `piece_profile`.
  Clients cannot send it, because `CatalogPreferences` rejects unknown fields.
- **Fallback:** older checks, mock runs and unclear photos have no description.
  Their brief uses one general materials line instead.

How the description changes the brief:

| Description | What the brief does |
|---|---|
| Metal | One light line: long smooth highlights and the true karat yellow for gold; neutral white balance for white metal; a gentle pink, never copper, for rose gold; dark recesses kept for oxidised silver; the muted patina kept for antique gold |
| Stones | One line per kind: crisp point lights for diamonds or CZ; flat, glassy faces with no faceted sparkle for polki and kundan; colour glowing from within for coloured gems; soft wrapping light and lustre for pearls; glare kept off enamel |
| Pearls, polki, kundan, enamel or cabochons | Hard-light picks are skipped (the focused spotlight, dappled sun, a single warm spotlight) |
| Oxidised silver | Dark-light picks (low-key, single warm spotlight) and dark sets are skipped: the Midnight sets, the dark glossy plinth, dark green and black marble |
| Yellow, rose or antique gold | Sand sets are skipped: the Warm sand sets and the sandy Beach sets |
| Setting filters in general | An open setting drops whole families that only have clashing sets. A family the customer chose is kept, and only the set picked inside it is filtered; Midnight chosen for oxidised silver stays Midnight |
| Style | An open outfit is narrowed within the shot style: temple, kundan or polki and antique pieces get traditional looks; diamond and minimal pieces get modern, formal or fusion looks. Modern Wear never becomes a sari, and Indian Bridal stays bridal |
| Scale | Delicate pieces stay fine and small; statement pieces keep their bold size |
| Shown as a pair, set or stack | Both pieces of a pair match, and a stack keeps its count and order. "Every component appears" is added only for the Jewellery Set type: a necklace photographed with its earrings stays a necklace |
| Style temple, antique or oxidised | The retouch line also keeps the antique patina or oxidised recesses, even if the finishes list missed them |
| Remove | The cleanup line names the items to remove, for example "the price tag and the hand" |

A customer's chosen light, setting or outfit is never filtered.

## Image request

`generate_catalog_image` sends one `images.edit` call:

- **Model:** `IMAGE_MODEL`, default `gpt-image-2.5-sunburst`.
- **Quality:** `IMAGE_QUALITY`: low, medium, high, xhigh, max or auto. Empty
  means `high`, and startup (`validate_deployment`) rejects anything else.
- **Size:** each photo size is generated at or above its export size, in the same
  ratio and in multiples of 16. The result is then shrunk with LANCZOS, never
  enlarged:

  | Photo size | Generated | Delivered |
  |---|---|---|
  | Catalogue | 1152×1536 | 1080×1440 |
  | Instagram Post | 1152×1152 | 1080×1080 |
  | Lookbook | 2048×1152 | 1920×1080 |
  | Instagram Story | 1152×2048 | 1080×1920 |
  | WhatsApp Catalog | 1024×1024 | 1024×1024 |

- **Timeout:** 150 seconds, raised to 240 for xhigh and 300 for max. The worker
  renews its job lease meanwhile. No call is ever retried automatically.
- **Token log:** each real image writes one line to the `jewel.image_usage`
  logger. It holds the job ID, model, quality, size and token counts.
  - **Cost estimate:** added only for the exact model names in `LISTED_PRICES`
    (`gpt-image-2.5-sunburst`, its dated snapshot and `gpt-image-2.5-flare`).
    It uses the listed $5 per million text-input, $8 per million image-input and
    $30 per million output tokens. Any other model logs tokens without a guessed
    cost.
  - **Privacy:** the line never includes the prompt, the photo or seller
    details.

Estimated cost of one Catalogue image, including about $0.016 for the photo and
the prompt. These estimates come from a third-party token formula and need
checking against the token log:

| Quality | Before (960×1280) | Now (1152×1536) |
|---|---|---|
| high | about $0.058 | about $0.065 |
| xhigh | n/a | about $0.103 |
| max | n/a | about $0.212 |

## Variation

- The worker sets `variation_seed` to the job ID after loading the saved
  choices. Clients cannot send it, because `CatalogPreferences` rejects unknown
  fields, and it is never saved.
- Each aspect (light, pose, gaze and so on) is picked from its own list using
  the seed. Each job in a batch therefore looks different, while a retried job
  rebuilds the same brief.
- Picks that often look amateur or hide the piece were removed: a single hard
  spotlight, a mid-laugh expression, closed eyes and the 50mm lens.
- Direct calls without a seed, as in tests, use a stable hash of the choices.

## Choices win over the art direction

| Customer choice | What the brief does |
|---|---|
| Outfit idea (worn shots: Kerala, Tamil, Marathi, Bengali, Gujarati or Punjabi) | Replaces the outfit with that region's look, written separately for female and male models (`WARDROBE_LOOKS`) |
| Lighting, setting, mood or pose wish (no longer offered; older saved requests only) | Still honoured when such a request is rebuilt: lighting replaces the light pick, setting the background, underwater also removes the light, expression, hair and gravity lines, and natural pose the expression pick |
| No outfit chosen (the studio no longer asks) | An outfit is picked to suit the shot style, and then the piece's style when the photo check described it: bridal for Indian Bridal; modern, fusion or formal for Modern Wear; traditional, modern or fusion for Lifestyle and Close-up |
| No background chosen (optional in the studio) | A setting that suits the shot style, and contrasts with the metal, is picked under ART DIRECTION, so a customer note can still override it; for example wedding, festive or garden sets for Indian Bridal, marble or silk for Flat Lay |
| No model age chosen (optional; the studio offers 20-30, 30-40 and 40+) | One of those three bands is picked per image and marked "chosen for this image" |
| White Background | Stays pure white. Setting wishes are dropped, the light picks use white-studio options only, and there is no background-contrast line |
| Surprise me (the studio's mode: only the jewellery type and photo size) | Shot style `Surprise me`, always one image on its own. The brief keeps PRODUCT, the photo size, MATERIALS AND CAMERA (with a camera line for both product-only and worn results), a placement-aware adult-model rule set ("IF A MODEL WEARS IT", with styling) and FINISH. It adds no seeded setting, outfit, model, light or pose lines. In a real run, the photo check (the same single vision call) also writes a concept for this piece: worn or product-only, shot, setting, light and outfit. The concept is passed to the brief as quoted data. With no concept (mock runs, or an empty answer), the brief asks the image model to study the piece and decide these itself |
| Surprise me on an older request with a shot style | Picks one bold concept (underwater, suspended in mid-air, still reflection, jaali light, colour block, glass and light, monsoon, desert wind, night city or floating flowers) and steers away from generic beach, garden or empty-studio scenes. A chosen setting wish becomes the concept |

Worn poses are written for each placement so the piece reads clearly without
being enlarged:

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
- the product, cleanup, retouch and camera rules appear for every type, style
  and size combination;
- the length caps hold without notes, wishes or the photo check's description:
  430 words for product briefs, 580 for worn ones and 560 for Surprise me;
- each material gets only its own light line, and the general line appears
  without a description;
- pearls never get hard light, and oxidised silver never gets dark light or a
  dark set (checked with literal words, not the sets the code uses);
- gold never gets a picked sand set, and a background family the customer chose
  is kept;
- open outfits follow the piece's style within the shot style;
- the cleanup line never removes the model's own hands;
- the set line appears only for Jewellery Set;
- the retouch keeps the finishes a temple, antique or oxidised piece implies;
- the gravity lines never imply a stack, a dangle or a length;
- Macro gets its own camera line;
- the contrast line appears only for picked settings with metal;
- styling and the dropped picks behave as described;
- choices replace the matching picks;
- White Background stays white;
- the underwater and Surprise me concepts appear;
- clients cannot send their own seed or description.

`backend/tests/test_studio_exports.py` checks:

- the photo check returns the description in the same call, and only for clear
  photos;
- the strict schema;
- the features text is shortened at a word boundary;
- every canvas is at least its export size in the same ratio;
- the quality setting and its startup check;
- the token log line and its cost estimate, which never contains the prompt;
- an unknown model logs no estimate.

These are prompt checks only. Image quality, real token counts and whether the
provider accepts the larger sizes have to be confirmed on real, billed
generations on the personal computer.
