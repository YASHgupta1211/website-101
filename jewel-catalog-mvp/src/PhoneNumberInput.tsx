import { useId, useState, type Ref } from 'react'

// Country code and mobile number as two fields. The value passed in and out is one
// international number such as +919876543210, or '' when no number is entered.
const countries = [
  ['+91', 'India'], ['+971', 'UAE'], ['+1', 'USA / Canada'], ['+44', 'UK'], ['+65', 'Singapore'],
  ['+61', 'Australia'], ['+977', 'Nepal'], ['+880', 'Bangladesh'], ['+94', 'Sri Lanka'], ['+966', 'Saudi Arabia'],
] as const

function split(value: string) {
  const match = [...countries].sort((a, b) => b[0].length - a[0].length).find(([code]) => value.startsWith(code))
  return match ? { code: match[0] as string, national: value.slice(match[0].length) } : { code: '+91', national: value.replace(/^\+/, '') }
}

// Indian numbers read without +91 (98765 43210); other countries keep their code.
export function formatPhone(value?: string | null) {
  if (!value) return ''
  const indian = value.match(/^\+91(\d{10})$/)
  return indian ? indian[1].slice(0, 5) + ' ' + indian[1].slice(5) : value
}

function display(code: string, digits: string) {
  // Indian mobile numbers read as two groups of five: 98765 43210.
  if (code === '+91' && digits.length > 5) return digits.slice(0, 5) + ' ' + digits.slice(5)
  return digits
}

type Props = {
  value: string
  onChange: (value: string) => void
  label?: string
  disabled?: boolean
  required?: boolean
  invalid?: boolean
  describedBy?: string
  inputRef?: Ref<HTMLInputElement>
}

export function PhoneNumberInput({ value, onChange, label = 'Phone number', disabled, required, invalid, describedBy, inputRef }: Props) {
  const id = useId()
  const parsed = split(value)
  const [code, setCode] = useState(parsed.code)
  const national = value ? parsed.national : ''
  const maxDigits = 15 - (code.length - 1)

  function emit(nextCode: string, digits: string) {
    onChange(digits ? nextCode + digits : '')
  }

  function typeNumber(raw: string) {
    // A pasted full number (+91…) switches the country code to match.
    if (raw.trim().startsWith('+')) {
      const pasted = split('+' + raw.replace(/\D/g, ''))
      setCode(pasted.code)
      emit(pasted.code, pasted.national.slice(0, 15 - (pasted.code.length - 1)))
      return
    }
    let digits = raw.replace(/\D/g, '')
    if (code === '+91' && digits.length === 12 && digits.startsWith('91')) digits = digits.slice(2)
    if (code === '+91' && digits.length === 11 && digits.startsWith('0')) digits = digits.slice(1)
    emit(code, digits.slice(0, maxDigits))
  }

  return <div className="phone-number-field">
    <label htmlFor={id + '-number'}>{label}</label>
    <div className="phone-number-inputs">
      <select aria-label="Country code" value={code} disabled={disabled} onChange={event => { setCode(event.target.value); emit(event.target.value, national) }}>
        {countries.map(([dial, name]) => <option key={dial} value={dial}>{dial} {name}</option>)}
      </select>
      <input ref={inputRef} id={id + '-number'} type="tel" inputMode="tel" autoComplete="tel-national" required={required} disabled={disabled}
        placeholder={code === '+91' ? '98765 43210' : 'Mobile number'} value={display(code, national)}
        aria-invalid={invalid || undefined} aria-describedby={describedBy} onChange={event => typeNumber(event.target.value)} />
    </div>
  </div>
}
