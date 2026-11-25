export type ModelType = 'Product only' | 'Female' | 'Male'
export type Preferences = {
  shot_type?: 'Standard' | 'Close-up'
  model_type: ModelType
  background?: string
  use_case?: string
  age_range: string
  skin_tone: string
  outfit: string
  notes?: string
}
export type JobStatus = 'received' | 'queued' | 'processing' | 'completed' | 'failed' | 'mock_completed'
export type SavedJob = {
  id: string
  batchId?: string
  filename: string
  createdAt: number
  status: JobStatus
  preferences: Preferences
}
export const DEFAULT_PREFERENCES: Preferences = {
  model_type: 'Product only', use_case: 'Product catalog', age_range: '20-25',
  skin_tone: 'Choose for me', outfit: 'Traditional',
}
