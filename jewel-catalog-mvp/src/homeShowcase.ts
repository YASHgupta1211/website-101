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

export { bridalGarden, studioSari }

export const showcasePhotos = [
  { src: bridalGarden, preview: bridalGardenPreview, alt: 'Gold bridal set worn with a green outfit outdoors', position: 'center 49%' },
  { src: silverPayal, preview: silverPayalPreview, alt: 'Silver payal arranged on ivory fabric' },
  { src: eveningEarrings, preview: eveningEarringsPreview, alt: 'Drop earrings worn with a black sari', position: 'center 31%' },
  { src: mensRing, preview: mensRingPreview, alt: 'Gold ring worn with a dark shirt', position: 'center 66%' },
  { src: gardenPayal, preview: gardenPayalPreview, alt: 'Silver payal worn with a green sari in a courtyard', position: 'center 68%' },
]

export const photoComparisons = [
  {
    title: 'Black jhumkas with a sari',
    original: originalBlackJhumkas, originalAlt: 'A pair of black hoop jhumkas held by hand',
    result: eveningEarrings, resultAlt: 'The black hoop jhumkas worn with a black sari',
  },
  {
    title: 'Gold ring on a model',
    original: originalRing, originalAlt: 'Gold ring with a rectangular stone setting held between two fingers',
    result: mensRing, resultAlt: 'The rectangular gold ring worn by a model in a dark shirt',
  },
  {
    title: 'Bridal ring close-up',
    original: originalOrnateRing, originalAlt: 'Ornate gold ring with red stones photographed on a hand', originalPosition: 'center 70%',
    result: ornateRing, resultAlt: 'The ornate gold ring worn with mehndi and a burgundy outfit', resultPosition: 'center',
  },
  {
    title: 'A pendant styled with a sari',
    original: originalRoundPendant, originalAlt: 'Round gold pendant in a hand against green leaves',
    result: wornRoundPendant, resultAlt: 'The round gold pendant worn with a sari',
  },
]
