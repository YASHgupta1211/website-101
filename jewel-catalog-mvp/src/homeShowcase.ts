import bridalGarden from './assets/home-showcase/bridal-garden.webp'
import bridalGardenPreview from './assets/home-showcase/bridal-garden-preview.jpg?inline'
import mensRing from './assets/home-showcase/mens-ring.webp'
import mensRingPreview from './assets/home-showcase/mens-ring-preview.jpg?inline'
import silverPayal from './assets/home-showcase/silver-payal.webp'
import silverPayalPreview from './assets/home-showcase/silver-payal-preview.jpg?inline'
import eveningEarrings from './assets/home-showcase/evening-earrings.webp'
import eveningEarringsPreview from './assets/home-showcase/evening-earrings-preview.jpg?inline'
import gardenPayal from './assets/home-showcase/showcase-4.webp'
import gardenPayalPreview from './assets/home-showcase/showcase-4-preview.jpg?inline'
import studioSari from './assets/home-showcase/studio-sari.webp'
import originalBlackJhumkas from './assets/home-showcase/original-black-jhumkas.webp'
import originalRing from './assets/home-showcase/original-ring.webp'
import originalOrnateRing from './assets/home-showcase/original-ornate-ring.jpg'
import ornateRing from './assets/home-showcase/showcase-5.webp'
import originalRoundPendant from './assets/home-showcase/original-round-pendant.webp'
import wornRoundPendant from './assets/home-showcase/worn-round-pendant.webp'
import studioRing from './assets/home-showcase/studio-ring.webp'
import payalIvory from './assets/home-showcase/showcase-1.webp'
import payalLehenga from './assets/home-showcase/showcase-2.webp'
import pendantPlum from './assets/home-showcase/showcase-7.webp'
import pendantTeal from './assets/home-showcase/showcase-8.webp'

export { bridalGarden, studioSari }

export const showcasePhotos = [
  { src: bridalGarden, preview: bridalGardenPreview, alt: 'Gold bridal set worn with a green outfit outdoors', position: 'center 49%' },
  { src: silverPayal, preview: silverPayalPreview, alt: 'Silver payal arranged on ivory fabric' },
  { src: eveningEarrings, preview: eveningEarringsPreview, alt: 'Drop earrings worn with a black sari', position: 'center 31%' },
  { src: mensRing, preview: mensRingPreview, alt: 'Gold ring worn with a dark shirt', position: 'center 66%' },
  { src: gardenPayal, preview: gardenPayalPreview, alt: 'Silver payal worn with a green sari in a courtyard', position: 'center 68%' },
]

// Each pair is the seller's own photo and the image Jewel Studio made from it.
export const photoComparisons = [
  {
    title: 'Black jhumkas', look: 'Worn with a black sari',
    original: originalBlackJhumkas, originalAlt: 'A pair of black hoop jhumkas held by hand',
    result: eveningEarrings, resultAlt: 'The black hoop jhumkas worn with a black sari',
  },
  {
    title: 'Necklace set', look: 'Worn with a silk sari in the studio',
    original: '/images/example-jewellery-upload.webp', originalAlt: 'Long gold necklace set with red and green stones on a display stand',
    result: studioSari, resultAlt: 'The necklace set worn by a model in a beige silk sari',
  },
  {
    title: 'Bridal ring', look: 'Close-up with mehndi',
    original: originalOrnateRing, originalAlt: 'Ornate gold ring with red stones photographed on a hand', originalPosition: 'center 70%',
    result: ornateRing, resultAlt: 'The ornate gold ring worn with mehndi and a burgundy outfit',
  },
  {
    title: 'Gold ring', look: 'Plain background for your listing',
    original: originalRing, originalAlt: 'Gold ring with a rectangular stone setting held between two fingers',
    result: studioRing, resultAlt: 'The rectangular gold ring on a plain ivory background',
  },
  {
    title: 'Gold ring', look: 'Worn by a model',
    original: originalRing, originalAlt: 'Gold ring with a rectangular stone setting held between two fingers',
    result: mensRing, resultAlt: 'The rectangular gold ring worn by a model in a dark shirt', resultPosition: 'center 66%',
  },
  {
    title: 'Round pendant', look: 'Styled with a sari',
    original: originalRoundPendant, originalAlt: 'Round gold pendant in a hand against green leaves',
    result: wornRoundPendant, resultAlt: 'The round gold pendant worn with a sari',
  },
]

// Different looks made in Jewel Studio for the same piece.
export const payalLooks = [
  { src: payalIvory, alt: 'Silver payal laid flat on ivory fabric', label: 'Plain background', note: 'Clean and simple for product listings.' },
  { src: payalLehenga, alt: 'Silver payal worn with a red bridal lehenga', label: 'Bridal look', note: 'Worn with a red lehenga on a carpet.', position: 'center 70%' },
  { src: gardenPayal, alt: 'Silver payal worn with a green sari in a courtyard', label: 'Outdoor courtyard', note: 'Daylight and a festive setting.', position: 'center 68%' },
]

export const pendantColours = [
  { src: pendantPlum, alt: 'Gold Ganesha pendant worn with a plum silk blouse' },
  { src: pendantTeal, alt: 'Gold heart pendant worn with a teal sari' },
]
