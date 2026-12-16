export type Guide = {
  slug: string; title: string; description: string; category: string; published: string; updated?: string
  sections: { heading: string; paragraphs: string[]; points?: string[] }[]
}

export const guides: Guide[] = [
  {
    slug: 'prepare-jewellery-photos', title: 'How to prepare jewellery photos for AI catalog images',
    description: 'A practical photo checklist for jewellery sellers: lighting, framing, backgrounds and the details an AI catalog brief needs.',
    category: 'PHOTO PREPARATION', published: '2026-11-25', updated: '2026-12-06', sections: [
      { heading: 'Start with a clear record of the real piece', paragraphs: [
        'An AI jewellery image starts with the photograph you provide. The original needs to show the information that matters: the outline, metal colour, stone positions and small details that distinguish your product. A blurry photograph or a hidden clasp leaves less information to work with.',
        'Before uploading, clean the lens, steady the phone and check focus on the jewellery itself. A large image is helpful only if the piece is sharp. Avoid screenshots with menus, captions or watermarks when you have the original photograph available.',
      ] },
      { heading: 'Use simple light and leave room around the jewellery', paragraphs: [
        'Soft, even light makes it easier to see stones and metal surfaces. Try indirect daylight and a plain surface rather than strong direct light that hides detail in reflections. Check that your phone has not shifted the metal colour or made stones appear brighter than they are.',
        'Keep the whole piece inside the frame. Leave a little space around earrings, pendants and chains, and separate overlapping parts where possible. Avoid tightly cropping a necklace or photographing one earring if the product is sold as a pair.',
      ], points: ['Keep the complete piece visible, including chains and fastenings.', 'Use an uncluttered background and check for heavy shadows.', 'Review focus and colour before uploading.', 'Keep the original photo so you can compare the result.'] },
      { heading: 'Choose a brief that matches how you will use the image', paragraphs: [
        'Jewel Studio accepts JPG and PNG photographs up to 5 MB. Choose the jewellery type, pick one or more shots of the same piece, and select a photo size. For a worn shot, you can choose details such as age, skin tone and outfit.',
        'Use the optional wishes field for practical composition preferences, then review the brief before confirming. Compare the finished image carefully with your original. If a stone, setting or shape changes, do not publish it as an accurate view of the product.',
        'Check the credit total before you confirm. When your image is ready, open Recent creations to preview it, compare it with your original, or download the PNG.',
      ] },
    ],
  },
  {
    slug: 'choose-jewellery-shot-styles', title: 'How to choose a shot for your jewellery',
    description: 'Choose between a full product photo, a close-up, and a worn shot based on what you want customers to see.',
    category: 'SHOT STYLING', published: '2026-12-06', sections: [
      { heading: 'Show the whole piece first', paragraphs: [
        'Choose Studio for a clear view of the full piece. Flat Lay works well when the shape matters, such as a necklace with an intricate outline or a pair of earrings you want to show together.',
      ] },
      { heading: 'Use a detail shot to highlight the workmanship', paragraphs: [
        'Choose Macro when you want to emphasise a stone setting, engraving or metal texture. Keep a full product photo alongside it so customers can see where that detail sits on the piece.',
      ] },
      { heading: 'Show how the jewellery looks when worn', paragraphs: [
        'Choose Modern Wear for an everyday look, Indian Bridal for wedding styling, or Close-up to focus on the jewellery as it sits on the model. Compare the result with your original and check that the placement and proportions match what you sell.',
      ] },
    ],
  },
  {
    slug: 'check-ai-jewellery-image-accuracy', title: 'What to check before publishing an AI jewellery image',
    description: 'Compare an AI jewellery image with the original: stones, settings, shape, proportions and colour before adding it to a customer catalog.',
    category: 'IMAGE ACCURACY', published: '2026-11-25', updated: '2026-12-06', sections: [
      { heading: 'A beautiful image still needs a product check', paragraphs: [
        'A polished background or a well-styled model can make jewellery easier to present. Small changes to a stone arrangement, chain, clasp or outline can make an image unsuitable for a product catalog.',
        'Use the original/result comparison and look at the full piece first, then inspect individual details. The goal is a useful presentation of the jewellery you actually sell.',
      ] },
      { heading: 'Compare the details in a consistent order', paragraphs: [
        'Start with the shape and proportions. Check that a pendant, ring or pair of earrings has the same outline and that repeated elements appear in the right places. Next compare settings, stones and attachments. Pay particular attention to areas where jewellery overlaps clothing or skin.',
        'Finally, compare metal and stone colours. Lighting can change their appearance, so check that the result still represents the material and colour of the original.',
      ], points: ['Check the number, position and shape of visible stones.', 'Compare the outline, proportions, chain and fastening.', 'Look for extra ornaments, missing details or distorted edges.', 'Inspect metal colour and the way the piece sits on a model.'] },
      { heading: 'Review each image before sharing', paragraphs: [
        'If the result differs from the original, revise the brief or start again with a clearer photo. Review each completed image separately and keep the original available when answering customer questions.',
      ] },
    ],
  },
]

export type ProductVideo = {
  slug: string; title: string; description: string; youtubeId: string
  thumbnailUrl: string; uploadDate: string; transcript: string[]
}

// Add real, owned product videos with accurate metadata when they are available.
// Empty means the page shows an honest coming-soon section, never a fake player.
export const productVideos: ProductVideo[] = []

export const contentPaths = ['/about/', '/premium/', '/explore/', ...guides.map(guide => `/learn/${guide.slug}/`), ...productVideos.map(video => `/watch/${video.slug}/`)]
export function contentPath(path: string) {
  const normalized = path.replace(/\/+$/, '') + '/'
  return contentPaths.includes(normalized) ? normalized : null
}
