import assert from 'node:assert/strict'
import { phoneAuthError } from '../src/phoneAuthErrors.ts'

assert.match(phoneAuthError({ code: 'auth/billing-not-enabled' }).message, /billing/)
assert.match(phoneAuthError({ code: 'auth/operation-not-allowed' }).message, /not enabled/)
assert.match(phoneAuthError({ code: 'auth/unauthorized-domain' }).message, /published shop link/)
assert.match(phoneAuthError({ code: 'auth/credential-already-in-use' }).message, /no accounts were merged/)
assert.equal(phoneAuthError({ code: 'auth/session-expired' }).expired, true)
assert.equal(phoneAuthError({ code: 'auth/invalid-verification-code' }).expired, false)
assert.equal(phoneAuthError({ code: 'auth/too-many-requests' }).limited, true)
const hidden = phoneAuthError({ code: 'private token value', message: 'sensitive phone/token response' })
assert.equal(hidden.code, '')
assert.ok(!hidden.message.includes('sensitive'))
console.log('Phone error checks passed (8 assertions).')
