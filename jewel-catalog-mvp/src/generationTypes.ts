export type ModelType = 'Product only' | 'Female' | 'Male'
export const WHITE_BACKGROUND_SHOT = 'White Background'
// Surprise me: the seller gives only the jewellery type and photo size; keep in step with SURPRISE_SHOT in the backend.
export const SURPRISE_SHOT = 'Surprise me'
// Outfit ideas for worn shots; the backend's WARDROBE_LOOKS holds the full female and male wardrobe texts.
export const WISH_GROUPS = [
  ['Outfit ideas', true, [['kerala_festive', 'Kerala'], ['tamil_festive', 'Tamil'], ['marathi_festive', 'Marathi'],
    ['bengali_festive', 'Bengali'], ['gujarati_festive', 'Gujarati'], ['punjabi_festive', 'Punjabi']]],
] as const
export type WishPreset = typeof WISH_GROUPS[number][2][number][0]
// [female, male] outfit shown under each idea.
export const OUTFIT_DETAILS: Record<WishPreset, [string, string]> = {
  kerala_festive: ['Kasavu sari', 'Kasavu mundu'], tamil_festive: ['Kanjeevaram silk', 'Silk shirt & veshti'],
  marathi_festive: ['Nauvari sari', 'Dhoti-kurta & pheta'], bengali_festive: ['Red-border sari', 'Panjabi & dhuti'],
  gujarati_festive: ['Bandhani sari', 'Kediyu'], punjabi_festive: ['Phulkari suit', 'Kurta-pajama'],
}
// Ideas the studio offered before; older saved requests still show them.
const PAST_WISHES: Record<string, string> = {
  soft_daylight: 'Soft daylight', dramatic_shadows: 'Dramatic shadows', minimal_studio: 'Minimal studio',
  underwater: 'Underwater scene', clean_editorial: 'Clean editorial', festive_campaign: 'Festive campaign', natural_pose: 'Natural pose',
}

export function applicableWishes(wishes: readonly string[], allowModel: boolean) {
  return WISH_GROUPS.flatMap(([, modelOnly, ideas]) => {
    const selected = ideas.find(([id]) => wishes.includes(id))
    return selected && (!modelOnly || allowModel) ? [selected] : []
  })
}

export function wishLabels(wishes: readonly string[], allowModel: boolean) {
  return [...applicableWishes(wishes, allowModel).map(([, label]) => label + ' look'),
    ...wishes.filter(id => Object.hasOwn(PAST_WISHES, id)).map(id => PAST_WISHES[id])]
}

export type Preferences = {
  jewellery_type?: string
  shot_style?: string
  export_preset?: string
  shot_type?: 'Standard' | 'Close-up'
  model_type: ModelType
  background?: string
  use_case?: string
  age_range?: string
  skin_tone?: string
  outfit?: string
  notes?: string
  wish_presets?: WishPreset[]
  creative_direction?: 'guided' | 'surprise'
}
export type JobStatus = 'received' | 'queued' | 'processing' | 'completed' | 'failed' | 'mock_completed'
export const CREATION_STATUS: Record<JobStatus, string> = {
  received: 'Queued', queued: 'Queued', processing: 'Creating image',
  completed: 'Ready', failed: 'Image creation failed', mock_completed: 'Preview complete',
}
export function isPending(status: JobStatus) {
  return status === 'received' || status === 'queued' || status === 'processing'
}

export type SavedJob = {
  id: string
  batchId?: string
  filename: string
  createdAt: number
  status: JobStatus
  message?: string
  retryAfter?: number
  preferences: Preferences
}

function creationDescription(preferences: Preferences, fallbackStyle: string) {
  const style = preferences.shot_style || (preferences.shot_type === 'Close-up' ? 'Close-up' : fallbackStyle)
  return [preferences.jewellery_type || 'Jewellery', style]
}

export function creationTitle(preferences: Preferences) {
  if (preferences.creative_direction === 'surprise') return (preferences.jewellery_type || 'Jewellery') + ' · Surprise me'
  const fallbackStyle = preferences.model_type === 'Product only' ? 'Product photo' : preferences.model_type + ' model'
  return creationDescription(preferences, fallbackStyle).join(' · ')
}

/** The shot name alone, used inside a card that already names the piece. */
export function creationShot(preferences: Preferences) {
  if (preferences.creative_direction === 'surprise') return SURPRISE_SHOT
  const fallbackStyle = preferences.model_type === 'Product only' ? 'Product photo' : preferences.model_type + ' model'
  return creationDescription(preferences, fallbackStyle)[1]
}

export function creationSpecs(preferences: Preferences) {
  const background = preferences.shot_style === WHITE_BACKGROUND_SHOT ? 'Pure white' : preferences.background
  return [preferences.export_preset || preferences.use_case,
    preferences.creative_direction === 'surprise' ? undefined : background].filter(Boolean)
}

export function creationDownloadName({ id, preferences }: Pick<SavedJob, 'id' | 'preferences'>) {
  const description = (preferences.creative_direction === 'surprise'
    ? [preferences.jewellery_type || 'Jewellery', 'Creative']
    : creationDescription(preferences, 'Photo')).join(' ').toLowerCase()
    .replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '')
  const reference = id.toLowerCase().replace(/[^a-z0-9]/g, '').slice(-10)
  return ['jewel-studio', description, reference].filter(Boolean).join('-') + '.png'
}

export const DEFAULT_PREFERENCES: Preferences = {
  model_type: 'Product only', use_case: 'Product catalog',
}
