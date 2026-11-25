export type Guide = {
  slug: string; title: string; description: string; category: string; published: string
  sections: { heading: string; paragraphs: string[]; points?: string[] }[]
}

export const guides: Guide[] = [
  {
    slug: 'prepare-jewellery-photos', title: 'How to prepare jewellery photos for AI catalog images',
    description: 'A practical photo checklist for jewellery sellers: lighting, framing, backgrounds and the details an AI catalog brief needs.',
    category: 'PHOTO PREPARATION', published: '2026-11-25', sections: [
      { heading: 'Start with a clear record of the real piece', paragraphs: [
        'An AI jewellery image starts with the photograph you provide. The original needs to show the information that matters: the outline, metal colour, stone positions and small details that distinguish your product. A blurry photograph or a hidden clasp leaves less information to work with.',
        'Before uploading, clean the lens, steady the phone and check focus on the jewellery itself. A large image is helpful only if the piece is sharp. Avoid screenshots with menus, captions or watermarks when you have the original photograph available.',
      ] },
      { heading: 'Use simple light and leave room around the jewellery', paragraphs: [
        'Soft, even light makes it easier to see stones and metal surfaces. Try indirect daylight and a plain surface rather than strong direct light that hides detail in reflections. Check that your phone has not shifted the metal colour or made stones appear brighter than they are.',
        'Keep the whole piece inside the frame. Leave a little space around earrings, pendants and chains, and separate overlapping parts where possible. Avoid tightly cropping a necklace or photographing one earring if the product is sold as a pair.',
      ], points: ['Keep the complete piece visible, including chains and fastenings.', 'Use an uncluttered background and check for heavy shadows.', 'Review focus and colour before uploading.', 'Keep the original photo so you can compare the result.'] },
      { heading: 'Choose a brief that matches how you will use the image', paragraphs: [
        'Jewel Studio accepts JPEG, PNG and WebP photographs up to 10 MB. Choose product-only presentation or an adult female or male model, then choose the intended image use. Model options also let you describe age, skin tone and outfit. Product-only requests do not need those model details.',
        'Use the optional wishes field for practical composition preferences, then review the brief before confirming. A generated image still needs a careful comparison with your original. If a stone, setting or shape changes, do not publish it as an accurate view of the product.',
        'The invited preview currently processes briefs in mock mode without making a new image. A completed real result is required before an image can be added to the shop catalog.',
      ] },
    ],
  },
  {
    slug: 'from-image-to-shop-catalog', title: 'From a jewellery image to a shop catalog customers can browse',
    description: 'Learn how to organise completed images into categories, preview a jewellery shop and share its published catalog through a QR code.',
    category: 'SHOP CATALOGS', published: '2026-11-25', sections: [
      { heading: 'Give each completed image a place in your shop', paragraphs: [
        'Generating a product image and helping a customer find it are two connected jobs. In Jewel Studio, the Generate image workspace is where you prepare a brief and review results. My shop catalog is where you choose which completed images belong in your shop and how customers will browse them.',
        'After checking a completed result, choose Add to my shop app. Give the product a clear name, choose or create a category and optionally enter a price. A descriptive category such as Rings, Earrings or Bridal sets helps customers find a relevant group of pieces.',
      ] },
      { heading: 'Arrange the catalog and preview before publishing', paragraphs: [
        'The catalog board lets you drag a finished image into the add form and rearrange product cards. Move earlier and Move later provide the same ordering controls on a phone or keyboard. New selections start as drafts so you can check the name, category and presentation before showing them to customers.',
        'Preview my shop opens the customer-style layout privately, including drafts and unpublished shops. A preview link after saving takes you to the selected category and highlights the saved piece. Previewing does not itself publish a product.',
      ], points: ['Use consistent category names across your products.', 'Check the whole image and its product name in private preview.', 'Arrange your strongest, clearest images first.', 'Publish only products you are ready for customers to browse.'] },
      { heading: 'Let the customer arrive through your shop QR', paragraphs: [
        'A published shop gives customers a landing page with its details, jewellery categories and the gold rates entered by the shopkeeper. The category menu opens the relevant photos. Customers can browse without creating an account; saving favourites or requesting a callback asks them to verify their phone and agree to share their details.',
        'The shop QR points to its published customer page. For it to work on another person’s phone, the website and API need reachable public HTTPS addresses. A localhost preview is for your own computer and is not a customer-ready QR destination.',
        'Keep shop information and gold-rate dates current. If a rate has not been updated today, the customer page labels it with its older date. These are shop-entered rates rather than an automatic market-price feed.',
      ] },
    ],
  },
  {
    slug: 'check-ai-jewellery-image-accuracy', title: 'What to check before publishing an AI jewellery image',
    description: 'Compare an AI jewellery image with the original: stones, settings, shape, proportions and colour before adding it to a customer catalog.',
    category: 'IMAGE ACCURACY', published: '2026-11-25', sections: [
      { heading: 'A beautiful image still needs a product check', paragraphs: [
        'A polished background or a well-styled model can make jewellery easier to present. It does not prove that the jewellery is represented accurately. Small changes to a stone arrangement, chain, clasp or outline can make an image unsuitable for a product catalog.',
        'Use the original/result comparison rather than reviewing the generated image alone. Look at the full piece first, then inspect individual details. The goal is a useful presentation of the jewellery you actually sell.',
      ] },
      { heading: 'Compare the details in a consistent order', paragraphs: [
        'Start with the shape and proportions. Check that a pendant, ring or pair of earrings has the same outline and that repeated elements have not multiplied or disappeared. Next compare settings, stones and attachments. Pay particular attention to areas where jewellery overlaps clothing or skin.',
        'Finally, compare metal and stone colours. Lighting can change their appearance, but an image that suggests a different material or colour is not a reliable product view. If you cannot confidently match a detail to the original, keep the image as a draft while you review it.',
      ], points: ['Check the number, position and shape of visible stones.', 'Compare the outline, proportions, chain and fastening.', 'Look for extra ornaments, missing details or distorted edges.', 'Inspect metal colour and the way the piece sits on a model.'] },
      { heading: 'Keep your review separate from publication', paragraphs: [
        'Jewel Studio asks you to confirm the image brief before generation and lets you decide whether a catalog product is a draft or published. Use private shop preview to see the image in context, including its name, category and neighbouring pieces.',
        'If the result does not match, revise the brief or start again with a clearer original photograph. An extra instruction is not a guarantee that a later result will be accurate, so review each completed image separately. Keep the original available when answering customer questions.',
        'Mock previews do not contain a generated result and cannot be published as products. The current invited preview is intended to help evaluate the workflow; real generation quality and hosted customer access still need deliberate verification.',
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

export const contentPaths = ['/about/', '/learn/', ...guides.map(guide => `/learn/${guide.slug}/`), ...productVideos.map(video => `/watch/${video.slug}/`)]
export function contentPath(path: string) {
  const normalized = path.replace(/\/+$/, '') + '/'
  return contentPaths.includes(normalized) ? normalized : null
}
