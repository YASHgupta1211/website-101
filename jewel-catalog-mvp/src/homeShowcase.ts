import bridalGarden from './assets/home-showcase/bridal-garden.webp'
import bridalGardenPreview from './assets/home-showcase/bridal-garden-preview.jpg?inline'
import mensRing from './assets/home-showcase/mens-ring.webp'
import mensRingPreview from './assets/home-showcase/mens-ring-preview.jpg?inline'
import eveningEarrings from './assets/home-showcase/evening-earrings.webp'
import eveningEarringsPreview from './assets/home-showcase/evening-earrings-preview.jpg?inline'
import gardenPayal from './assets/home-showcase/showcase-4.webp'
import gardenPayalPreview from './assets/home-showcase/showcase-4-preview.jpg?inline'
import studioSari from './assets/home-showcase/studio-sari.webp'
import studioSariPreview from './assets/home-showcase/studio-sari-preview.jpg?inline'
import bracelet from './assets/home-showcase/bracelet.webp'
import braceletPreview from './assets/home-showcase/bracelet-preview.jpg?inline'
import bangles from './assets/home-showcase/bangles.webp'
import banglesPreview from './assets/home-showcase/bangles-preview.jpg?inline'
import maangTeeka from './assets/home-showcase/maang-teeka.webp'
import maangTeekaPreview from './assets/home-showcase/maang-teeka-preview.jpg?inline'
import originalBlackJhumkas from './assets/home-showcase/original-black-jhumkas.webp'
import originalRing from './assets/home-showcase/original-ring.webp'
import originalOrnateRing from './assets/home-showcase/original-ornate-ring.jpg'
import ornateRing from './assets/home-showcase/showcase-5.webp'
import originalRoundPendant from './assets/home-showcase/original-round-pendant.webp'
import wornRoundPendant from './assets/home-showcase/worn-round-pendant.webp'
import studioRing from './assets/home-showcase/studio-ring.webp'
import payalCloseup from './assets/home-showcase/payal-closeup.webp'
import payalModern from './assets/home-showcase/payal-modern.webp'
import originalPayal from './assets/home-showcase/original-payal.webp'
import payalStudio from './assets/home-showcase/payal-studio.webp'
import pendantPlum from './assets/home-showcase/showcase-7.webp'
import pendantTeal from './assets/home-showcase/showcase-8.webp'

export { bridalGarden, studioSari }

// One slide for each type in the Studio's "What are you photographing?" picker.
export const showcasePhotos = [
  { label: 'Jewellery set', src: bridalGarden, preview: bridalGardenPreview, alt: 'Gold bridal set worn with a green outfit outdoors', position: 'center 49%' },
  { label: 'Bracelet', src: bracelet, preview: braceletPreview, alt: 'Gold kundan bracelet worn on a wrist over an olive silk sari' },
  { label: 'Earring', src: eveningEarrings, preview: eveningEarringsPreview, alt: 'Drop earrings worn with a black sari', position: 'center 31%' },
  { label: 'Ring', src: mensRing, preview: mensRingPreview, alt: 'Gold ring worn with a dark shirt', position: 'center 66%' },
  { label: 'Bangles', src: bangles, preview: banglesPreview, alt: 'Stack of gold and green glass bangles worn with an ivory sari' },
  { label: 'Necklace', src: studioSari, preview: studioSariPreview, alt: 'Gold necklace set worn with a beige silk sari', position: 'center 55%' },
  { label: 'Payal', src: gardenPayal, preview: gardenPayalPreview, alt: 'Silver payal worn with a green sari in a courtyard', position: 'center 68%' },
  { label: 'Maang teeka', src: maangTeeka, preview: maangTeekaPreview, alt: 'Gold kundan maang teeka with a pearl drop worn by a bride', position: 'center 40%' },
]

// Each pair is the seller's own photo and the image Jewel Studio made from it.
type ComparisonResult = { src: string; alt: string; position?: string; label?: string }
type Comparison = { title: string; look: string; original: string; originalAlt: string; originalPosition?: string; results: ComparisonResult[] }

export const photoComparisons: Comparison[] = [
  {
    title: 'Black jhumkas', look: 'Worn with a black sari',
    original: originalBlackJhumkas, originalAlt: 'A pair of black hoop jhumkas held by hand',
    results: [{ src: eveningEarrings, alt: 'The black hoop jhumkas worn with a black sari' }],
  },
  {
    title: 'Necklace set', look: 'Worn with a silk sari in the studio',
    original: '/images/example-jewellery-upload.webp', originalAlt: 'Long gold necklace set with red and green stones on a display stand',
    results: [{ src: studioSari, alt: 'The necklace set worn by a model in a beige silk sari' }],
  },
  {
    title: 'Bridal ring', look: 'Close-up with mehndi',
    original: originalOrnateRing, originalAlt: 'Ornate gold ring with red stones photographed on a hand', originalPosition: 'center 70%',
    results: [{ src: ornateRing, alt: 'The ornate gold ring worn with mehndi and a burgundy outfit' }],
  },
  {
    title: 'Gold ring', look: 'One photo, two looks: plain background and on a model',
    original: originalRing, originalAlt: 'Gold ring with a rectangular stone setting held between two fingers',
    results: [
      { src: studioRing, alt: 'The rectangular gold ring on a plain ivory background', label: 'Plain background' },
      { src: mensRing, alt: 'The rectangular gold ring worn by a model in a dark shirt', position: 'center 66%', label: 'On a model' },
    ],
  },
  {
    title: 'Round pendant', look: 'Styled with a sari',
    original: originalRoundPendant, originalAlt: 'Round gold pendant in a hand against green leaves',
    results: [{ src: wornRoundPendant, alt: 'The round gold pendant worn with a sari' }],
  },
]

// One uploaded photo and three looks Jewel Studio made from it, each with the extra wish used.
export const payalSource = { src: originalPayal, alt: 'Phone photo of two silver payals with pink stone flowers and small bells on a striped cloth' }

export const payalLooks = [
  {
    src: payalCloseup, label: 'Close-up', detail: 'Worn on a model',
    wish: 'Natural daylight and real skin texture, red bridal lehenga with gold zari, mehndi on the feet, vintage carpet',
    alt: 'The same silver payals worn on hennaed feet with a red bridal lehenga on a vintage carpet',
  },
  {
    src: payalModern, label: 'Modern Wear', detail: 'Contemporary styling',
    wish: 'One full-frame photo: sitting on old sandstone courtyard steps, feet forward near the camera, emerald kurta, marigold petals in soft morning sun',
    alt: 'A woman in an emerald kurta sitting on sandstone steps, wearing the same silver payals',
  },
  {
    src: payalStudio, label: 'Studio', detail: 'Clean product shot',
    wish: 'Both payals draped in graceful curves over folds of deep green silk, angled view, soft spotlight',
    alt: 'The same silver payals laid on folds of deep green silk under a soft spotlight',
  },
]

export const pendantColours = [
  { src: pendantPlum, alt: 'Gold Ganesha pendant worn with a plum silk blouse' },
  { src: pendantTeal, alt: 'Gold heart pendant worn with a teal sari' },
]
