export type ModelType = 'Product only' | 'Female' | 'Male'
export const WHITE_BACKGROUND_SHOT = 'White Background'
export const WISH_GROUPS = [
  ['Lighting', false, [['soft_daylight', 'Soft daylight'], ['dramatic_shadows', 'Dramatic shadows']]],
  ['Setting', false, [['minimal_studio', 'Minimal studio'], ['underwater', 'Underwater scene']]],
  ['Mood', false, [['clean_editorial', 'Clean editorial'], ['festive_campaign', 'Festive campaign']]],
  ['Wardrobe', true, [['bengali_festive', 'Bengali festive'], ['tamil_festive', 'Tamil festive'], ['kerala_festive', 'Kerala festive']]],
  ['Pose', true, [['natural_pose', 'Natural pose']]],
] as const
export type WishPreset = typeof WISH_GROUPS[number][2][number][0]

export function applicableWishes(wishes: readonly WishPreset[], allowModel: boolean, fixedWhite = false) {
  return WISH_GROUPS.flatMap(([group, modelOnly, ideas]) => {
    const selected = ideas.find(([id]) => wishes.includes(id))
    return selected && (!modelOnly || allowModel) && (!fixedWhite || group !== 'Setting') ? [selected] : []
  })
}

export type Preferences = {
  jewellery_type?: string
  shot_style?: string
  export_preset?: string
  shot_type?: 'Standard' | 'Close-up'
  model_type: ModelType
  background?: string
  use_case?: string
  age_range: string
  skin_tone: string
  outfit: string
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
  model_type: 'Product only', use_case: 'Product catalog', age_range: '20-25',
  skin_tone: 'Choose for me', outfit: 'Traditional',
}
