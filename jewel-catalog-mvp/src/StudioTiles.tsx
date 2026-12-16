import type { ReactNode } from 'react'
import { WHITE_BACKGROUND_SHOT, type Preferences } from './generationTypes'

const jewellery = [
  ['Jewellery Set', 'Matching pieces', 'M4 5q2 17 12 19Q26 21 28 5M7 5q2 12 9 14 7-2 9-14M12 22l4 6 4-6M3 22v4m26-4v4'],
  ['Bracelet', 'Wrist jewellery', 'M8 23C-2 15 16 0 24 7s-7 24-16 16ZM7 19c0-7 9-14 15-13M10 23l3 1m1-3 3 1m1-4 3 1'],
  ['Earring', 'Single or pair', 'M9 4c-4 0-4 6 0 6s4-6 0-6Zm0 7s-8 8-5 13q5 6 10 0c3-5-5-13-5-13ZM23 4c-4 0-4 6 0 6s4-6 0-6Zm0 7s-8 8-5 13q5 6 10 0c3-5-5-13-5-13Z'],
  ['Ring', 'Finger jewellery', 'M11 12a9 9 0 1 0 10 0M10 8l3-4h6l3 4-6 7Zm0 0h12m-8-4 2 11 2-11'],
  ['Bangles', 'Stack or single', 'M9 25C-2 18 12 0 21 5s-3 26-12 20ZM14 27C4 21 19 3 26 8s-4 24-12 19Z'],
  ['Necklace', 'Neck jewellery', 'M3 4q2 18 13 23Q27 22 29 4M6 4q1 14 10 18Q25 18 26 4M10 21l-2 2m6 1-1 3m8-6 2 2'],
  ['Payal', 'Ankle jewellery', 'M3 10q12 14 26 0M3 7q12 13 26 0M7 14v4m5-2v5m5-4v6m5-8v5m5-8v5'],
  ['Maang Teeka', 'Forehead jewellery', 'M16 2q-3 2 0 4t0 4 0 4m0 0-2 4h4Zm0 4q-10 5-7 10 7 6 14 0 3-5-7-10Z'],
]

export const styles = [
  ['Macro', 'Stones, settings and texture'],
  ['Flat Lay', 'Top-down on a surface'],
  ['Studio', 'Clean, full product shot'],
  ['Shop Display', 'On a stand or shelf'],
  ['Indian Bridal', 'Traditional bridal portrait'],
  ['Modern Wear', 'Contemporary styling'],
  ['Close-up', 'Detail worn on a model'],
  ['Lifestyle', 'Worn in an everyday moment'],
] as const
// Shots that show the jewellery on a model; keep in step with WORN_STYLES in backend/app/services/preferences.py.
export const worn = (style: string) => ['Indian Bridal', 'Modern Wear', 'Close-up', 'Lifestyle'].includes(style)
export const sizes = [
  ['Catalogue', '3:4', '1080 × 1440'],
  ['Instagram Post', '1:1', '1080 × 1080'],
  ['Lookbook', '16:9', '1920 × 1080'],
  ['Instagram Story', '9:16', '1080 × 1920'],
  ['WhatsApp Catalog', '1:1', '1024 × 1024'],
]
export const skinTones = ['Fair', 'Medium', 'Deep']
export const backgrounds = ['Luxury studio', 'Wedding', 'Festive', 'Nature']
const colours = ['#847c6b', '#dcb4ac', '#a54847', '#687b54']

function Tile({ name, detail, selected, toggle, children }: {
  name: string; detail?: string; selected: boolean; toggle: () => void; children?: ReactNode
}) {
  return <button type="button" className="studio-tile" aria-pressed={selected} onClick={toggle}>
    {children}<span className="tile-caption"><strong>{name}</strong>{detail && <small>{detail}</small>}</span>
    {selected && <span aria-hidden="true" className="tile-check">✓</span>}
  </button>
}

export function ProductTiles({ value, select, prompt }: { value: string; select: (type: string) => void; prompt?: string }) {
  return <fieldset id="step-category" className={'tile-group' + (prompt ? ' needs-choice' : '')}><legend><span className="generation-step">02</span>What are you photographing?</legend>
    {prompt && <p className="step-prompt" role="status">{prompt}</p>}
    <div className="tile-grid piece-tiles">{jewellery.map(([name, detail, path]) =>
      <Tile key={name} name={name} detail={detail} selected={value === name} toggle={() => select(name)}>
        <svg viewBox="0 0 32 32" fill="none" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={path} /></svg>
      </Tile>)}</div></fieldset>
}

export function ShotTiles({ selected, summary, availableCredits, whiteBackgroundAvailable, toggle, prompt }: {
  selected: string[]; summary: string; availableCredits?: number; whiteBackgroundAvailable: boolean; toggle: (style: string) => void; prompt?: string
}) {
  const shots = styles.map(([name, detail]) => name === 'Studio' && whiteBackgroundAvailable && !selected.includes('Studio')
    ? [WHITE_BACKGROUND_SHOT, 'Full jewellery detail on pure white'] as const : [name, detail] as const)
  return <fieldset id="step-shots" className={'tile-group' + (prompt ? ' needs-choice' : '')}><legend><span className="generation-step">03</span>Choose your shots</legend>
    <p>Choose one or more looks. Each shot creates one image.</p>
    {prompt && <p className="step-prompt" role="status">{prompt}</p>}
    <div className="tile-grid shot-tiles">{shots.map(([name, detail], index) =>
      <Tile key={name} name={name} detail={detail} selected={selected.includes(name)} toggle={() => toggle(name)}>
        <span aria-hidden="true" className={'shot-photo ' + (name === WHITE_BACKGROUND_SHOT ? 'shot-white-background' : 'shot-' + index)} />
      </Tile>)}</div>
    <div className="shot-summary" role="status" aria-atomic="true">
      <strong>{summary}</strong>
      {availableCredits !== undefined && <span>{availableCredits.toLocaleString('en-IN')} {availableCredits === 1 ? 'credit' : 'credits'} available</span>}
    </div>
  </fieldset>
}

// Optional choices clear when their selected tile is clicked again; the prompt then picks a suitable value per image.
function Choices({ label, options, value, change, disabled = false, optional = false }: {
  disabled?: boolean; optional?: boolean; label: string; options: string[]; value?: string; change: (value: string | undefined) => void
}) {
  return <fieldset disabled={disabled} className="tile-group compact-tiles"><legend>{label}</legend><div>{options.map(option =>
    <Tile key={option} name={option} selected={value === option} toggle={() => change(optional && value === option ? undefined : option)} />)}</div></fieldset>
}
export const ages = ['20-30', '30-40', '40+']

export function DirectionTiles({ values, patch, model, fixedWhite, present, onlySize = false }: {
  values: Preferences; patch: (changes: Partial<Preferences>) => void; model: boolean; fixedWhite: boolean; present: (type: Preferences['model_type']) => void
  onlySize?: boolean
}) {
  // With Surprise me the step heading already reads "Photo size", so the legend is for screen readers only.
  const size = <fieldset className="tile-group"><legend className={onlySize ? 'sr-only' : undefined}>Photo size</legend><div className="tile-grid size-tiles">{sizes.map(([name, ratio, pixels]) =>
    <Tile key={name} name={name} detail={ratio + ' · ' + pixels + ' px'} selected={values.export_preset === name} toggle={() => patch({ export_preset: name })}>
      <span className="frame-sample"><i style={{ aspectRatio: ratio.replace(':', '/'), height: ratio === '16:9' ? 25 : 42 }} /></span>
    </Tile>)}</div></fieldset>
  // Surprise me asks only for the photo size here.
  if (onlySize) return size
  return <>
    <Choices label="How should we show your jewellery?" options={['Product only','Female','Male']} value={model ? values.model_type : 'Product only'} change={value => present(value as Preferences['model_type'])} />
    <Choices disabled={!model} optional label="Model age (optional)" options={!model ? ['Not applicable for product-only'] : ages} value={!model ? 'Not applicable for product-only' : values.age_range} change={age_range => patch({ age_range })} />
    <Choices disabled={!model} optional label="Skin tone (optional)" options={!model ? ['Not applicable for product-only'] : skinTones} value={!model ? 'Not applicable for product-only' : values.skin_tone} change={skin_tone => patch({ skin_tone })} />
    {fixedWhite ? <p className="field-help">This shot uses a pure white background.</p>
      : <fieldset className="tile-group"><legend>Background (optional)</legend><div className="tile-grid background-tiles">{backgrounds.map((name, index) =>
      <Tile key={name} name={name} selected={values.background === name} toggle={() => patch({ background: values.background === name ? undefined : name })}>
        <span className="background-swatch" style={{ background: colours[index] }} />
      </Tile>)}</div></fieldset>}
    {size}
  </>
}
