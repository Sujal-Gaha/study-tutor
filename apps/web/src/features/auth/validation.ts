export interface CredentialErrors {
  username?: string
  password?: string
}

const USERNAME = /^[A-Za-z0-9_.-]{3,32}$/

export function validateCredentials(
  username: string,
  password: string,
  mode: 'login' | 'register',
): CredentialErrors {
  const errors: CredentialErrors = {}
  if (mode === 'login') {
    if (!username.trim()) errors.username = 'Enter your username.'
    if (!password) errors.password = 'Enter your password.'
    return errors
  }
  if (!USERNAME.test(username.trim())) errors.username = 'Use 3 to 32 letters, numbers, dots, dashes or underscores.'
  if (password.length < 8) errors.password = 'Use at least 8 characters.'
  else if (new TextEncoder().encode(password).length > 72) errors.password = 'Use at most 72 bytes (about 72 letters).'
  return errors
}
