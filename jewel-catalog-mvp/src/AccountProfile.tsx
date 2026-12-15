import { type FormEvent, useEffect, useId, useRef, useState } from 'react'
import { formatPhone } from './PhoneNumberInput'
import { type Profile, type ProfileFields, useAuth } from './AuthContext'
import { apiFetch } from './api'
import { localTestGuest, sharedDemoMode } from './firebase'
import { PhoneVerification } from './PhoneVerification'

const roles = [
  ['shop_owner', 'Run a jewellery shop'], ['designer_maker', 'Design or make jewellery'],
  ['online_seller', 'Sell jewellery online'], ['personal', 'Explore for personal use'], ['other', 'Other'],
]

export function useProfilePicture(profile: Profile | null) {
  const key = profile?.avatar_version ? `${profile.uid}:${profile.avatar_version}` : ''
  const [picture, setPicture] = useState<{ key: string; url: string } | null>(null)
  useEffect(() => {
    if (!key) return
    const controller = new AbortController()
    let url = ''
    void apiFetch('/me/avatar', { signal: controller.signal }).then(async response => {
      if (!response.ok) return
      const blob = await response.blob()
      if (!controller.signal.aborted) {
        url = URL.createObjectURL(blob)
        setPicture({ key, url })
      }
    }).catch(() => { /* Keep the initials when the picture is unavailable. */ })
    return () => { controller.abort(); if (url) URL.revokeObjectURL(url) }
  }, [key])
  return picture?.key === key ? picture.url : ''
}

export function AccountAvatar({ name, picture, completion }: { name: string; picture: string; completion: number | undefined }) {
  const initials = name.trim().split(/\s+/).filter(Boolean).slice(0, 2).map(word => Array.from(word)[0]).join('').toUpperCase()
  return <span className={`account-avatar-art${completion === 100 ? ' account-avatar-complete' : ''}`} aria-hidden="true">
    <svg className="account-progress-ring" viewBox="0 0 48 48" fill="none">
      <circle className="account-progress-track" cx="24" cy="24" r="21" />
      {completion !== undefined && completion > 0 && <circle className="account-progress-value" cx="24" cy="24" r="21" pathLength="100" strokeDasharray={completion < 100 ? `${completion} 100` : undefined} transform="rotate(-90 24 24)" />}
    </svg>
    <span className="account-avatar-face">
      {picture ? <img src={picture} alt="" /> : initials || <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5"><circle cx="12" cy="8" r="3.5" /><path d="M5 21v-2a7 7 0 0 1 14 0v2" /></svg>}
    </span>
  </span>
}

export function AccountProfile({ picture }: { picture: string }) {
  const { user, profile, profileError, updateProfile, updateAvatar, account, remainingProfileCredits } = useAuth()
  const [draft, setDraft] = useState<Partial<ProfileFields>>({})
  const [editing, setEditing] = useState(false)
  const [feedback, setFeedback] = useState('')
  const [error, setError] = useState('')
  const [pictureMessage, setPictureMessage] = useState<{ text: string; error?: boolean } | null>(null)
  const [busy, setBusy] = useState<'profile' | 'picture' | null>(null)
  const [choice, setChoice] = useState<File | null>(null)
  const [preview, setPreview] = useState<{ file: File; url: string } | null>(null)
  const [showPhone, setShowPhone] = useState(false)
  const phoneFormId = useId()
  const profileHeadingId = useId()
  const focusAfterChange = useRef<'name' | 'edit' | null>(null)
  const name = profile?.name ?? user?.displayName ?? ''
  // Older profile responses omit the saved flag. A prefilled sign-in name alone does not count.
  const profileSaved = !!profile && (profile.profile_saved ?? Boolean(
    profile.city?.trim() || profile.business?.trim() || profile.studio_role
    || (profile.name?.trim() && profile.name.trim() !== user?.displayName?.trim()),
  ))
  const showForm = !profileSaved || editing
  const fields = { name, city: profile?.city ?? '', business: profile?.business ?? '', studio_role: profile?.studio_role ?? '', ...draft }
  const email = profile?.email || user?.email || ''
  const phone = profile?.phone || user?.phoneNumber || ''
  const emailVerified = profile?.email_verified ?? user?.emailVerified
  const phoneVerified = profile?.phone_verified ?? !!user?.phoneNumber
  const needsBusiness = !!fields.studio_role && fields.studio_role !== 'personal'
  const showCreditHint = account?.studio_access && profile?.onboarding_rewards_available
    && remainingProfileCredits > 0
  const canVerifyPhone = !!profile?.phone_verification_available && !phoneVerified
  const canEditPhoto = !!profile && (profile.email_verified || profile.phone_verified) && !localTestGuest && !sharedDemoMode

  useEffect(() => {
    if (!choice) return
    const url = URL.createObjectURL(choice)
    setPreview({ file: choice, url })
    return () => URL.revokeObjectURL(url)
  }, [choice])

  function edit(field: keyof ProfileFields, value: string) {
    setDraft(current => ({ ...current, [field]: value }))
    setFeedback('')
  }

  async function saveProfile(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!showForm || busy || !profile) return
    setBusy('profile'); setError(''); setFeedback('')
    try {
      await updateProfile({ ...fields, business: needsBusiness ? fields.business : profile.business })
      setDraft({})
      focusAfterChange.current = 'edit'
      setEditing(false)
      setFeedback('Profile saved.')
    } catch {
      setError('Your profile could not be saved. Try again.')
    } finally { setBusy(null) }
  }

  function choosePicture(file?: File) {
    if (!file) return
    setPictureMessage(null); setChoice(null)
    if (!['image/jpeg', 'image/png', 'image/webp'].includes(file.type) || file.size > 5 * 1024 * 1024) {
      setPictureMessage({ text: 'Choose a JPG or PNG up to 5 MB.', error: true })
      return
    }
    setChoice(file)
  }

  async function savePicture(file: File | null) {
    setBusy('picture'); setPictureMessage(null)
    try {
      await updateAvatar(file)
      setChoice(null)
      setPictureMessage({ text: file ? 'Profile picture saved.' : 'Profile picture removed.' })
    } catch (failure) {
      setPictureMessage({ text: failure instanceof Error ? failure.message : 'Your profile picture could not be updated.', error: true })
    } finally { setBusy(null) }
  }

  return <>
    <section className="profile-identity" aria-label="Profile picture and progress">
      <AccountAvatar name={name} picture={preview && preview.file === choice ? preview.url : picture} completion={profile?.completion} />
      <div>
        {name && <p className="profile-identity-name">{name}</p>}
        {profile && <span className={profile.completion === 100 ? 'profile-progress-complete' : 'profile-progress-label'}>{profile.completion}% complete</span>}
        {canEditPhoto && <div className="profile-picture-actions">
          {choice ? <>
            <button className="text-button" type="button" disabled={!!busy} onClick={() => void savePicture(choice)}>Save picture</button>
            <button className="text-button" type="button" disabled={!!busy} onClick={() => setChoice(null)}>Cancel</button>
          </> : <>
            <label className="profile-picture-picker"><span>{profile?.avatar_version ? 'Change picture' : 'Add picture'}</span><input type="file" accept="image/jpeg,image/png,image/webp" disabled={!!busy} onChange={event => { choosePicture(event.target.files?.[0]); event.target.value = '' }} /></label>
            {profile?.avatar_version && <button className="text-button" type="button" disabled={!!busy} onClick={() => void savePicture(null)}>Remove</button>}
          </>}
        </div>}
        {busy === 'picture' && <small role="status">Updating picture…</small>}
      </div>
    </section>
    {pictureMessage && <p className={pictureMessage.error ? 'error-message' : 'profile-feedback'} role={pictureMessage.error ? 'alert' : 'status'}>{pictureMessage.text}</p>}
    <section className="profile-contacts" aria-label="Contact details">
      <dl>
        <div className="profile-contact-row">
          <dt>Email</dt>
          <dd className="profile-contact-value">{email || 'Not added'}</dd>
          <dd className="profile-contact-status">
            {emailVerified ? <span className="profile-verified">Verified</span> : email && <span>Unverified</span>}
          </dd>
        </div>
        <div className="profile-contact-row">
          <dt>Phone number</dt>
          <dd className="profile-contact-value">{formatPhone(phone) || 'Not added'}</dd>
          <dd className="profile-contact-status">
            {phoneVerified ? <span className="profile-verified">Verified</span>
              : canVerifyPhone ? <button className="text-button profile-verify-phone" type="button" aria-label={showPhone ? 'Close phone verification' : 'Verify phone number'} aria-expanded={showPhone} aria-controls={phoneFormId} onClick={() => setShowPhone(value => !value)}>{showPhone ? 'Close' : 'Verify'}</button>
              : <span>{profile || profileError ? 'Verification temporarily unavailable' : 'Checking…'}</span>}
          </dd>
        </div>
      </dl>
      {canVerifyPhone && <div id={phoneFormId} className="profile-phone-form" hidden={!showPhone}>
        {showPhone && <PhoneVerification linkOnly onVerified={() => setShowPhone(false)} />}
      </div>}
    </section>
    {showCreditHint && <p className="profile-credit-hint">Get {remainingProfileCredits} more {remainingProfileCredits === 1 ? 'credit' : 'credits'} when you complete your profile.</p>}
    <form className="profile-form" onSubmit={saveProfile}>
      <div className="profile-form-heading">
        <h3 id={profileHeadingId}>About you</h3>
        {!showForm && <button className="secondary-button profile-edit-trigger" type="button" disabled={!!busy} ref={button => {
          if (button && !busy && focusAfterChange.current === 'edit') {
            focusAfterChange.current = null
            button.focus()
          }
        }} onClick={() => {
          focusAfterChange.current = 'name'
          setFeedback('')
          setEditing(true)
        }}>
          <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="m4 16-1 5 5-1L20 8l-4-4Z" /><path d="m13 7 4 4" /></svg>
          Edit
        </button>}
      </div>
      <fieldset aria-labelledby={profileHeadingId} disabled={!!busy || !profile}>
        {showForm ? <>
          <div className="profile-name-city">
            <label>Full name<input name="name" autoComplete="name" maxLength={80} value={fields.name} onChange={event => edit('name', event.target.value)} ref={input => {
              if (input && focusAfterChange.current === 'name') {
                focusAfterChange.current = null
                input.focus()
              }
            }} /></label>
            <label>City<input name="city" autoComplete="address-level2" maxLength={80} value={fields.city} onChange={event => edit('city', event.target.value)} /></label>
          </div>
          <label>How will you use Jewel Studio?<select name="studio_role" value={fields.studio_role} onChange={event => edit('studio_role', event.target.value)}><option value="">Select an option</option>{roles.map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label>
          {needsBusiness && <label>Business name<input name="business" autoComplete="organization" maxLength={120} value={fields.business} onChange={event => edit('business', event.target.value)} /></label>}
        </> : <dl className="profile-details">
          <div><dt>Full name</dt><dd>{fields.name || 'Not added'}</dd></div>
          <div><dt>City</dt><dd>{fields.city || 'Not added'}</dd></div>
          <div><dt>How you use Jewel Studio</dt><dd>{roles.find(([value]) => value === fields.studio_role)?.[1] || 'Not selected'}</dd></div>
          {needsBusiness && <div><dt>Business name</dt><dd>{fields.business || 'Not added'}</dd></div>}
        </dl>}
        {showForm && <div className="profile-form-actions">
          <button className="primary-button" type="submit">{busy === 'profile' ? 'Saving…' : profileSaved ? 'Save changes' : 'Save profile'}</button>
          {editing && <button className="secondary-button" type="button" onClick={() => {
            setDraft({})
            setError('')
            focusAfterChange.current = 'edit'
            setEditing(false)
          }}>Cancel</button>}
        </div>}
      </fieldset>
      {feedback && <p className="profile-feedback" role="status">{feedback}</p>}
      {(error || profileError) && <p className="error-message" role="alert" aria-live="polite">{error || profileError}</p>}
    </form>
  </>
}
