import { forwardRef, useRef, useState } from 'react'
import { applicableWishes, OUTFIT_DETAILS, SURPRISE_SHOT, WHITE_BACKGROUND_SHOT, WISH_GROUPS, wishLabels, type Preferences, type WishPreset } from './generationTypes'

export function PreferenceSummary({ preferences }: { preferences: Preferences }) {
  const surprise = preferences.creative_direction === 'surprise'
  const fixedWhite = preferences.shot_style === WHITE_BACKGROUND_SHOT && !surprise
  const background = fixedWhite ? 'Pure white' : preferences.background
  const ideas = wishLabels(preferences.wish_presets ?? [], preferences.model_type !== 'Product only')
  if (preferences.shot_style === SURPRISE_SHOT) return (
    <dl className="preference-summary">
      {preferences.jewellery_type && <div><dt>Jewellery</dt><dd>{preferences.jewellery_type}</dd></div>}
      <div><dt>Creative direction</dt><dd>Surprise me: Jewel Studio chooses the shot, setting and styling for your piece</dd></div>
      {preferences.export_preset && <div><dt>Photo size</dt><dd>{preferences.export_preset}</dd></div>}
    </dl>
  )
  return (
    <dl className="preference-summary">
      {preferences.jewellery_type && <div><dt>Jewellery</dt><dd>{preferences.jewellery_type}</dd></div>}
      {surprise ? <div><dt>Creative direction</dt><dd>Surprise me</dd></div>
        : preferences.shot_style && <div><dt>Shot style</dt><dd>{preferences.shot_style}</dd></div>}
      {preferences.export_preset && <div><dt>Photo size</dt><dd>{preferences.export_preset}</dd></div>}
      {preferences.shot_type === 'Close-up' && <div><dt>Photo type</dt><dd>Close-up</dd></div>}
      <div><dt>Presentation</dt><dd>{preferences.model_type === 'Product only' ? 'Product only' : `${preferences.model_type} model`}</dd></div>
      {preferences.use_case && !preferences.export_preset && <div><dt>Image use</dt><dd>{preferences.use_case}</dd></div>}
      {!surprise && background && <div><dt>Background</dt><dd>{background}</dd></div>}
      {preferences.model_type !== 'Product only' && <>
        {preferences.age_range && <div><dt>Age range</dt><dd>{preferences.age_range}</dd></div>}
        {preferences.skin_tone && preferences.skin_tone !== 'Choose for me' && <div><dt>Skin tone</dt><dd>{preferences.skin_tone}</dd></div>}
        {!surprise && preferences.outfit && <div><dt>Outfit</dt><dd>{preferences.outfit}</dd></div>}
      </>}
      {ideas.length > 0 && <div><dt>Styling ideas</dt><dd>{ideas.join(' · ')}</dd></div>}
      {preferences.notes && <div><dt>Your wishes</dt><dd>{preferences.notes}</dd></div>}
    </dl>
  )
}

type Wishes = Pick<Preferences, 'notes' | 'wish_presets'>
// Keep in step with the notes max_length in backend/app/services/preferences.py.
export const WISH_LIMIT = 100

export function ExtraWishes({ preferences, onSave, allowModelWishes, creativeAvailable, disabled }: {
  preferences: Preferences; onSave: (value: Wishes) => void; allowModelWishes: boolean; creativeAvailable: boolean; disabled: boolean
}) {
  const dialog = useRef<HTMLDialogElement>(null)
  const [draft, setDraft] = useState('')
  const [selected, setSelected] = useState<WishPreset[]>([])
  const chosenIdeas = applicableWishes(preferences.wish_presets ?? [], allowModelWishes)
  const outfits = creativeAvailable && allowModelWishes
  const summary = [...chosenIdeas.map(([, label]) => label + ' look'), preferences.notes].filter(Boolean).join(' · ')
  const modelType = allowModelWishes ? preferences.model_type : 'Product only'
  const suggestions = modelType === 'Product only'
    ? ['A plain cream background', 'Soft light with gentle shadows', 'A festive red backdrop']
    : modelType === 'Female'
      ? ['Bengali bridal styling with a red-and-white sari', 'Tamil festive styling with a silk sari and jasmine flowers', 'Kerala festive styling with a cream-and-gold sari', 'A graceful pose with a natural smile']
      : ['Bengali festive styling with a kurta', 'Tamil festive styling with a silk shirt and veshti', 'Kerala festive styling with a cream-and-gold mundu', 'A relaxed pose with a natural smile']
  return <div className="extra-wishes">
    <button type="button" className="text-button" disabled={disabled} aria-haspopup="dialog" onClick={() => {
      setDraft((preferences.notes ?? '').slice(0, WISH_LIMIT))
      setSelected(chosenIdeas.map(([id]) => id))
      dialog.current?.showModal()
    }}>{summary ? 'Edit your extra wishes' : '+ Add extra wishes (optional)'}</button>
    <p className="field-help">{summary || (outfits ? 'Pick a regional outfit or add your own idea.' : 'Add your own idea for the styling or colours.')}</p>
    <dialog ref={dialog} className="profile-dialog wishes-dialog" aria-labelledby="wishes-title">
      <div className="profile-dialog-heading"><h2 id="wishes-title">Extra wishes</h2><button type="button" className="text-button" autoFocus onClick={() => dialog.current?.close()}>Cancel</button></div>
      <div className="profile-dialog-body wishes-body">
        {creativeAvailable ? outfits && WISH_GROUPS.map(([label, , ideas]) =>
          <fieldset key={label} className="wishes-group">
            <legend>{label}</legend>
            <div className="wishes-suggestions">{ideas.map(([id, text]) =>
              <button type="button" key={id} aria-pressed={selected.includes(id)} onClick={() => setSelected(current => {
                const otherGroups = current.filter(value => !ideas.some(([idea]) => value === idea))
                return current.includes(id) ? otherGroups : [...otherGroups, id]
              })}>{text}<small>{OUTFIT_DETAILS[id][modelType === 'Male' ? 1 : 0]}</small></button>)}</div>
          </fieldset>) : <div className="wishes-suggestions">{suggestions.map(idea => <button type="button" key={idea} onClick={() => setDraft(current => (current ? `${current}; ${idea}` : idea).slice(0, WISH_LIMIT))}>{idea}</button>)}</div>}
        <label className="wishes-label" htmlFor="wishes-input">Your wishes</label>
        <textarea id="wishes-input" value={draft} maxLength={WISH_LIMIT} rows={3} aria-describedby="wishes-count" placeholder="e.g. a festive look with soft light and a gentle smile" onChange={event => setDraft(event.target.value)} />
        <div className="wishes-meta"><p id="wishes-count" className="field-help">{draft.length}/{WISH_LIMIT} characters</p>
          <button type="button" className="text-button" disabled={!draft} onClick={() => setDraft('')}>Clear text</button></div>
        <div className="history-preview-actions wishes-actions"><button type="button" className="primary-button" onClick={() => {
          onSave(creativeAvailable
            ? { notes: draft.trim(), wish_presets: applicableWishes(selected, allowModelWishes).map(([id]) => id) }
            : { notes: draft.trim() })
          dialog.current?.close()
        }}>Save wishes</button></div>
      </div>
    </dialog>
  </div>
}

// Surprise me sits below the extra wishes: the seller then answers only the jewellery type and photo size.
export const SurpriseMe = forwardRef<HTMLLabelElement, { on: boolean; disabled: boolean; change: (on: boolean) => void }>(
  function SurpriseMe({ on, disabled, change }, ref) {
    return <label ref={ref} className="wishes-surprise surprise-me">
      <input type="checkbox" checked={on} disabled={disabled} onChange={event => change(event.target.checked)} />
      <span><strong>Surprise me</strong>
        <small>{on ? 'Just pick what you’re photographing and image size. Jewel Studio studies your piece and chooses the shot, setting, light and styling that suit it best.'
          : 'Let Jewel Studio study your piece and choose everything except jewellery type and image size.'}</small></span>
    </label>
  })
