import { useRef, useState } from 'react'
import type { ModelType, Preferences } from './generationTypes'

export function PreferenceSummary({ preferences }: { preferences: Preferences }) {
  return (
    <dl className="preference-summary">
      {preferences.shot_type === 'Close-up' && <div><dt>Photo type</dt><dd>Close-up</dd></div>}
      <div><dt>Presentation</dt><dd>{preferences.model_type === 'Product only' ? 'Product only' : `${preferences.model_type} model`}</dd></div>
      {preferences.use_case ? <div><dt>Image use</dt><dd>{preferences.use_case}</dd></div> : preferences.background && <div><dt>Background</dt><dd>{preferences.background}</dd></div>}
      {preferences.model_type !== 'Product only' && <>
        <div><dt>Age range</dt><dd>{preferences.age_range}</dd></div>
        <div><dt>Skin tone</dt><dd>{preferences.skin_tone}</dd></div>
        <div><dt>Outfit</dt><dd>{preferences.outfit}</dd></div>
      </>}
      {preferences.notes && <div><dt>Your wishes</dt><dd>{preferences.notes}</dd></div>}
    </dl>
  )
}

export function SelectField({ label, value, options, onChange, disabled = false }: {
  label: string; value: string; options: string[]; onChange: (value: string) => void; disabled?: boolean
}) {
  return (
    <label className="select-field">
      <span>{label}</span>
      <select value={disabled ? '' : value} disabled={disabled} onChange={event => onChange(event.target.value)}>
        {disabled ? <option value="">Not applicable for product-only</option> : options.map(option => <option key={option}>{option}</option>)}
      </select>
    </label>
  )
}

export function ExtraWishes({ value, onSave, modelType, disabled }: { value: string; onSave: (value: string) => void; modelType: ModelType; disabled: boolean }) {
  const dialog = useRef<HTMLDialogElement>(null)
  const [draft, setDraft] = useState(value)
  const suggestions = modelType === 'Product only'
    ? ['A plain cream background', 'Soft light with gentle shadows', 'A festive red backdrop']
    : modelType === 'Female'
      ? ['Bengali bridal styling with a red-and-white sari', 'Tamil festive styling with a silk sari and jasmine flowers', 'Kerala festive styling with a cream-and-gold sari', 'A graceful pose with a natural smile']
      : ['Bengali festive styling with a kurta', 'Tamil festive styling with a silk shirt and veshti', 'Kerala festive styling with a cream-and-gold mundu', 'A relaxed pose with a natural smile']
  return <div className="extra-wishes">
    <button type="button" className="text-button" disabled={disabled} aria-haspopup="dialog" onClick={() => { setDraft(value); dialog.current?.showModal() }}>{value ? 'Edit your extra wishes' : '+ Add extra wishes (optional)'}</button>
    <p className="field-help">{value || 'Want a regional look, a special colour or a different pose? Tell us here.'}</p>
    <dialog ref={dialog} className="profile-dialog wishes-dialog" aria-labelledby="wishes-title" aria-describedby="wishes-help">
      <div className="profile-dialog-heading"><h2 id="wishes-title">Tell us what you would like</h2><button type="button" className="text-button" onClick={() => dialog.current?.close()}>Cancel</button></div>
      <p id="wishes-help">Describe the outfit, regional style, colours, pose or setting. Your jewellery stays the same. Leave this blank if you have no extra wishes.</p>
      <p className="wishes-label">Try an idea below, then make it your own:</p>
      <div className="wishes-suggestions">{suggestions.map(idea => <button type="button" key={idea} onClick={() => setDraft(current => (current ? `${current}; ${idea}` : idea).slice(0, 400))}>{idea}</button>)}</div>
      <label className="wishes-label" htmlFor="wishes-input">Your wishes</label>
      <textarea autoFocus id="wishes-input" value={draft} maxLength={400} rows={5} placeholder="For example: a South Indian festive look, soft light and a gentle smile." onChange={event => setDraft(event.target.value)} />
      <p className="field-help">{draft.length}/400 characters. Ask for styling, not changes to the jewellery.</p>
      <div className="history-preview-actions"><button type="button" className="text-button" onClick={() => setDraft('')}>Clear text</button><button type="button" className="primary-button" onClick={() => { onSave(draft.trim()); dialog.current?.close() }}>Save wishes</button></div>
    </dialog>
  </div>
}
