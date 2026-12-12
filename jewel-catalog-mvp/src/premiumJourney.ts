// The shop owner's journey, shared by the Premium landing page and the in-app progress bar.
export const premiumJourney = [
  { label: 'Premium', title: 'Start Premium', text: 'Choose the monthly Premium plan from your Jewel Studio account.' },
  { label: 'Shop details', title: 'Add your shop details', text: 'Type your shop name. You can also add a logo, address, opening hours and a phone number for customers.' },
  { label: 'Photos', title: 'Add your photos', text: 'Pick photos you finished in Image Studio. Give each one a name, a type such as Rings or Necklaces, and a price if you like.' },
  { label: 'Check', title: 'Check your shop', text: 'Open your shop page and see exactly what customers will see. Change the order of photos or fix anything you want.' },
  { label: 'Go live', title: 'Make it live', text: 'One tap opens your shop to customers. You can hide it again any time.' },
  { label: 'Share', title: 'Share it', text: 'Copy your shop link or download the QR code. Send it on WhatsApp, add it to Instagram, or print it for your counter.' },
] as const

export const journeyStep = { premium: 0, details: 1, photos: 2, check: 3, live: 4, share: 5 } as const
