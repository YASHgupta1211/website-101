const MESSAGES: Record<string, string> = {
  'auth/operation-not-allowed': 'Phone verification is not enabled for this site. Please contact the studio operator.',
  'auth/billing-not-enabled': 'The SMS service needs billing setup by the studio operator. No code was sent.',
  'auth/quota-exceeded': 'The SMS service has reached its sending limit. Please try later or contact the studio operator.',
  'auth/too-many-requests': 'Too many verification attempts. Please wait before trying again.',
  'auth/unauthorized-domain': 'Phone verification is unavailable on this website address. Use the published shop link or contact the studio operator.',
  'auth/invalid-app-credential': 'The browser security check could not be verified. Refresh the page; for real SMS, use the published HTTPS site.',
  'auth/missing-app-credential': 'The browser security check did not finish. Refresh the page and try again.',
  'auth/captcha-check-failed': 'The browser security check expired or failed. Refresh the page and try again.',
  'auth/invalid-recaptcha-token': 'The browser security check expired. Refresh the page and try again.',
  'auth/invalid-phone-number': 'Check your mobile number. Choose the country code, then enter the number, for example 98765 43210.',
  'auth/invalid-verification-code': 'That SMS code is incorrect. Check the code and try again.',
  'auth/missing-verification-code': 'Enter the verification code from your SMS.',
  'auth/code-expired': 'This code has expired. Request a new code.',
  'auth/session-expired': 'The verification session expired. Request a new code.',
  'auth/invalid-verification-id': 'The verification session is no longer valid. Request a new code.',
  'auth/credential-already-in-use': 'This number belongs to another account. Sign in to that account instead; no accounts were merged.',
  'auth/account-exists-with-different-credential': 'This number belongs to another account. Sign in to that account instead; no accounts were merged.',
  'auth/provider-already-linked': 'A phone is already linked to this account. Refresh the page to see the verified number.',
  'auth/requires-recent-login': 'Sign in again before linking your phone, then return to shop setup.',
  'auth/network-request-failed': 'The verification service could not be reached. Check your connection and try again.',
  'auth/app-not-authorized': 'This app is not authorised for phone verification. Please contact the studio operator.',
}

export function phoneAuthError(error: unknown) {
  const value = error && typeof error === 'object' && 'code' in error ? error.code : ''
  // Never surface raw SDK responses: they can contain phone numbers or tokens.
  const code = typeof value === 'string' && /^auth\/[a-z0-9-]+$/.test(value) ? value : ''
  return {
    code,
    message: MESSAGES[code] || 'Phone verification could not finish. Please try again or share the error code with the studio operator.',
    expired: ['auth/code-expired', 'auth/session-expired', 'auth/invalid-verification-id'].includes(code),
    limited: ['auth/too-many-requests', 'auth/quota-exceeded'].includes(code),
  }
}
