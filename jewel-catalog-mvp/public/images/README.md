# Studio editorial artwork

Asset: `studio-editorial.png` in this directory.
Created with the built-in image-generation tool for the decorative website hero.
It is an editorial concept, not a customer upload or a demonstrated generation result.

## Exact generation prompt

Use case: ads-marketing. Asset type: decorative hero photograph for Jewel Studio, a luxury Indian jewelry catalog creation website. Create one exquisite photorealistic still-life editorial photograph, portrait. A pair of gold earrings on a sculptural pedestal, deep olive backdrop, warm ivory and restrained gold palette, considered directional light and realistic material texture. No people, hands, flowers, typography, logos, watermarks, or website interface. The image is a decorative editorial concept, not a before-and-after result.

## User-supplied styling references

`reference-jewelry-gallery.png` and `reference-jewelry-styling.png` are copies of the screenshots supplied by the user on 2026-11-19. The website displays selected photograph regions using CSS clipping. The source screenshots are preserved unchanged. These photographs are labeled as styling references and are not represented as Jewel Studio generation results.

## Styling examples added 2026-11-23

`style-example-1.png` through `style-example-4.png` are user-supplied screenshots
from 2026-11-23 (105801, 105843, 105855, 105910 respectively). Source files are
unchanged. CSS shows the photo areas without screenshot controls. They illustrate
styling, not verified generated results, and are labelled accordingly. The
three-step walkthrough is illustrative, not a matching before-and-after pair.
Rights/permission for public reuse must be established before public launch.

## Upload/result examples added 2026-11-23

`example-jewellery-upload.webp` is the user-supplied jewellery display photo;
`example-model-result.png` is the supplied `ggg.png`. Both are copied unchanged
and were used in the original walkthrough.

## Homepage showcase and comparisons

The homepage assets live in `src/assets/home-showcase/`. The hero slideshow has
eight slides, one per jewellery type in the Studio picker: the uploader’s green
bridal portrait (set), bracelet, black-sari earrings, ring on a model, bangles,
necklace set with a beige sari, silver payal worn with a green sari, and maang
teeka. The bracelet, bangles and maang teeka images (`bracelet.webp`,
`bangles.webp`, `maang-teeka.webp`) were generated from text prompts with the
OpenAI image API on 14 December 2026; they show invented pieces, not customer work.

On 14 December 2026 the owner confirmed the comparison pairs are customer
creations and chose the heading “Sample creations by our customers”.

The “One photo. Many looks.” section shows `original-payal.webp` as the
uploaded photo: the seller’s real phone photo
`pictures/Raw/WhatsApp Image 2026-12-01 at 5.39.17 PM.jpeg` (outside the repo),
with its EXIF orientation applied (stored sideways, flag 8). The three looks were
made from that corrected photo on 14 December 2026 with the Jewel Studio pipeline
(`generate_catalog_image`, Catalogue 3:4). Six billed calls made two candidates
per look; the chosen ones, with the extra wish shown on the page:

| File | Shot style | Settings | Extra wish |
| --- | --- | --- | --- |
| `payal-closeup.webp` | Close-up | Female model, Traditional, Medium skin tone, Wedding | Natural daylight and real skin texture, red bridal lehenga with gold zari, mehndi on the feet, vintage carpet |
| `payal-modern.webp` | Modern Wear | Female model, Contemporary, Medium skin tone, Garden | One full-frame photo: sitting on old sandstone courtyard steps, feet forward near the camera, emerald kurta, marigold petals in soft morning sun |
| `payal-studio.webp` | Studio | Product only, Silk | Both payals draped in graceful curves over folds of deep green silk, angled view, soft spotlight |

Known limits: in the Modern Wear look the payals are small (the style frames the
whole model) and the teardrop charms are not visible; in the Studio look the
payals stay almost straight because the pipeline preserves the photographed
shape. Earlier payal looks (made from the AI flat lay `showcase-1.webp`, and
`showcase-2.webp`) were replaced. The unused `showcase-2` and `silver-payal`
files (a duplicate of `showcase-1.webp`) were removed on 15 December 2026.

| Comparison | Original | Studio result |
| --- | --- | --- |
| Black jhumkas | `Raw/na-black-loop-hoop-jhumka-earring-adhisha-original-imagkpxzfrn2fwqd.webp` | `WhatsApp Image 2026-12-06 at 2.20.15 PM.jpeg` |
| Gold ring on a model | `Raw/ring.jpeg` | `jewel-studio-catalog 6.png` |
| Bridal ring close-up | `Raw/WhatsApp Image 2026-12-01 at 5.39.18 PM.jpeg` | `Gemini_Generated_Image_jaeiyljaeiyljaei.png` |
| Round pendant | `images.jpeg` | `jewel-studio-catalog 4.png` |

The supplied jhumka original is copied as `original-black-jhumkas.webp`.
The larger source images were resized and re-encoded for the website.
How it works pairs `original-bridal-garden.webp`, re-encoded from
`Raw/12-Interesting--Unique-Jewellery-Clicks-which-will-make-you-fall-in-love-with-your-jewellery-11.jpg`,
with `bridal-garden.webp`, re-encoded from `jewel-studio-catalo.png`.

The previous walkthrough image, `walkthrough-flat-lay.webp`, is an illustrative ImageGen edit of
`example-jewellery-upload.webp`. The edit replaces the display stands and
printed pink backdrop with a warm ivory surface. The second edit retains the
jhumkas, choker, and long necklace worn in the sari portrait and removes the
waist belt and side chains.

> Use case precise-object-edit for Jewel Studio. Edit the supplied photograph of the ornate gold bridal jewellery set. Remove the brown display bust and side earring stands and replace the printed pink surroundings and fake flowers with one clean matte warm ivory surface. Present the same necklace set and matching earrings as a neatly arranged overhead flat lay. Keep the identifiable composition and design of the jewellery, including the peacocks, emerald centre of the choker, dotted pearls, ruby or pink settings, gold coin necklace, central ornamental piece, and matching earrings. Intent is an illustrative walkthrough upload, so make it look like a clear simple product photo in soft even daylight, no model or hands. Keep the jewellery sharp, complete, centered, with comfortable room at every edge. Do not add text, logos, props or extra pieces. A landscape 5:4 composition will fit the website card.

> Use case precise-object-edit. Edit the supplied warm ivory flat-lay image for Jewel Studio. Remove the wide horizontal gold waist belt (kardhani) at the bottom and both loose double-strand chain swags curving out to the sides below the earrings. Keep only these exact pieces from the input: the short gold choker with a green central stone at top centre, the long coin-and-pink-stone necklace down the middle including its peacock ornament and attached hanging centre piece, and the two freestanding matching dome jhumka earrings, one to each side. Keep the precise existing design and colour of those pieces. Reframe the remaining pieces as a balanced, spacious, centred overhead arrangement on the same matte warm ivory surface, all fully visible. Keep shadows soft and landscape 5:4. No further pieces, accessories, props, hands or writing.

## Macro shot tile

`macro-necklace-set.webp` is illustrative artwork made with the built-in image
generation tool. The tile displays the full image, including the necklace clasp
and both earrings.

> Use case: product-mockup. Photorealistic Macro sample for a jewellery photography website tile. One complete ornate Indian gold necklace with a shallow U-shaped design and two matching drop earrings arranged above it on matte charcoal velvet. Fine gold filigree and clear clustered stones, softly lit to show the setting and texture. Straight overhead landscape composition close to 1.7:1, with every part of the necklace, including both ends and its clasp, and both whole earrings inside the central 76% of the frame with generous dark margins on all four sides. Keep the design legible at thumbnail size. Deliver only the product photograph, with no text, branding, watermark, hands, or props.
