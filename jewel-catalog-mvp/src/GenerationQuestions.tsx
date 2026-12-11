import { useRef, useState } from 'react'
import { applicableWishes, WHITE_BACKGROUND_SHOT, WISH_GROUPS, type Preferences, type WishPreset } from './generationTypes'

export function PreferenceSummary({ preferences }: { preferences: Preferences }) {
  const surprise = preferences.creative_direction === 'surprise'
  const fixedWhite = preferences.shot_style === WHITE_BACKGROUND_SHOT && !surprise
  const background = fixedWhite ? 'Pure white' : preferences.background
  const ideas = applicableWishes(preferences.wish_presets ?? [], preferences.model_type !== 'Product only', fixedWhite)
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
        <div><dt>Age range</dt><dd>{preferences.age_range}</dd></div>
        <div><dt>Skin tone</dt><dd>{preferences.skin_tone}</dd></div>
        {!surprise && <div><dt>Outfit</dt><dd>{preferences.outfit}</dd></div>}
      </>}
      {ideas.length > 0 && <div><dt>Styling ideas</dt><dd>{ideas.map(([, label]) => label).join(' · ')}</dd></div>}
      {preferences.notes && <div><dt>Your wishes</dt><dd>{preferences.notes}</dd></div>}
    </dl>
  )
}

type Wishes = Pick<Preferences, 'notes' | 'wish_presets' | 'creative_direction'>

export function ExtraWishes({ preferences, onSave, allowModelWishes, creativeAvailable, whiteBackground, disabled }: {
  preferences: Preferences; onSave: (value: Wishes) => void; allowModelWishes: boolean; creativeAvailable: boolean; whiteBackground: boolean; disabled: boolean
}) {
  const dialog = useRef<HTMLDialogElement>(null)
  const [draft, setDraft] = useState('')
  const [selected, setSelected] = useState<WishPreset[]>([])
  const [surprise, setSurprise] = useState(false)
  const chosenIdeas = applicableWishes(preferences.wish_presets ?? [], allowModelWishes)
  const savedSurprise = creativeAvailable && preferences.creative_direction === 'surprise'
  const visibleIdeas = applicableWishes(preferences.wish_presets ?? [], allowModelWishes, whiteBackground && !savedSurprise)
  const summary = [savedSurprise ? 'Surprise me' : '', ...visibleIdeas.map(([, label]) => label), preferences.notes].filter(Boolean).join(' · ')
  const modelType = allowModelWishes ? preferences.model_type : 'Product only'
  const suggestions = modelType === 'Product only'
    ? ['A plain cream background', 'Soft light with gentle shadows', 'A festive red backdrop']
    : modelType === 'Female'
      ? ['Bengali bridal styling with a red-and-white sari', 'Tamil festive styling with a silk sari and jasmine flowers', 'Kerala festive styling with a cream-and-gold sari', 'A graceful pose with a natural smile']
      : ['Bengali festive styling with a kurta', 'Tamil festive styling with a silk shirt and veshti', 'Kerala festive styling with a cream-and-gold mundu', 'A relaxed pose with a natural smile']
  return <div className="extra-wishes">
    <button type="button" className="text-button" disabled={disabled} aria-haspopup="dialog" onClick={() => {
      setDraft(preferences.notes ?? '')
      setSelected(chosenIdeas.map(([id]) => id))
      setSurprise(savedSurprise)
      dialog.current?.showModal()
    }}>{summary ? 'Edit your extra wishes' : '+ Add extra wishes (optional)'}</button>
    <p className="field-help">{summary || (creativeAvailable ? 'Pick styling ideas, add your own or let Jewel Studio choose the look.' : 'Add your own styling, colour or pose.')}</p>
    <dialog ref={dialog} className="profile-dialog wishes-dialog" aria-labelledby="wishes-title" aria-describedby="wishes-help">
      <div className="profile-dialog-heading"><h2 id="wishes-title">Extra wishes</h2><button type="button" className="text-button" autoFocus onClick={() => dialog.current?.close()}>Cancel</button></div>
      <div className="profile-dialog-body wishes-body">
        <p id="wishes-help">{creativeAvailable ? 'Pick one idea per group or add your own. Your jewellery stays the same.' : 'Describe the styling, colours, pose or setting you want.'}</p>
        {creativeAvailable ? <>
          <label className="wishes-surprise"><input type="checkbox" checked={surprise} onChange={event => setSurprise(event.target.checked)} /><span><strong>Surprise me</strong><small>Let Jewel Studio choose the shot style, framing and setting.</small></span></label>
          {WISH_GROUPS.map(([label, modelOnly, ideas]) => (!modelOnly || allowModelWishes) && (label !== 'Setting' || !whiteBackground || surprise) &&
            <fieldset key={label} className="wishes-group">
              <legend>{label}</legend>
              <div className="wishes-suggestions">{ideas.map(([id, text]) =>
                <button type="button" key={id} aria-pressed={selected.includes(id)} onClick={() => setSelected(current => {
                  const otherGroups = current.filter(value => !ideas.some(([idea]) => value === idea))
                  return current.includes(id) ? otherGroups : [...otherGroups, id]
                })}>{text}</button>)}</div>
            </fieldset>)}
        </> : <div className="wishes-suggestions">{suggestions.map(idea => <button type="button" key={idea} onClick={() => setDraft(current => (current ? `${current}; ${idea}` : idea).slice(0, 400))}>{idea}</button>)}</div>}
        <label className="wishes-label" htmlFor="wishes-input">Your wishes</label>
        <textarea id="wishes-input" value={draft} maxLength={400} rows={3} placeholder="A festive look with soft light and a gentle smile" onChange={event => setDraft(event.target.value)} />
        <p className="field-help">{draft.length}/400 characters</p>
        <div className="history-preview-actions"><button type="button" className="text-button" onClick={() => setDraft('')}>Clear text</button><button type="button" className="primary-button" onClick={() => {
          onSave(creativeAvailable
            ? { notes: draft.trim(), wish_presets: applicableWishes(selected, allowModelWishes).map(([id]) => id), creative_direction: surprise ? 'surprise' : 'guided' }
            : { notes: draft.trim() })
          dialog.current?.close()
        }}>Save wishes</button></div>
      </div>
    </dialog>
  </div>
}
