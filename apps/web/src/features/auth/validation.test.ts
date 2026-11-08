import { expect, test } from 'vitest'
import { validateCredentials } from './validation.ts'

test('registration rules mirror the API', () => {
  expect(validateCredentials('ada', 'correct horse', 'register')).toEqual({})
  expect(validateCredentials('a', 'correct horse', 'register').username).toMatch(/3 to 32/)
  expect(validateCredentials('has space', 'correct horse', 'register').username).toBeDefined()
  expect(validateCredentials('ada', 'short', 'register').password).toMatch(/at least 8/)
  expect(validateCredentials('ada', 'é'.repeat(37), 'register').password).toMatch(/72 bytes/)
})

test('login only requires something in each field', () => {
  expect(validateCredentials('ada', 'x', 'login')).toEqual({})
  expect(validateCredentials('', '', 'login')).toEqual({
    username: 'Enter your username.', password: 'Enter your password.',
  })
})
