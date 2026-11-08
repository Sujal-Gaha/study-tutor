import { screen } from '@testing-library/react'
import { delay, http, HttpResponse } from 'msw'
import { expect, test } from 'vitest'
import { learner } from '../../test/fixtures.ts'
import { renderApp } from '../../test/render.tsx'
import { server } from '../../test/server.ts'

const hang = async () => {
  await delay('infinite')
  return HttpResponse.json(learner)
}

test('log in says what it is doing while the request runs', async () => {
  server.use(http.post('/api/auth/login', hang))
  const { user } = renderApp('/login')

  await user.type(screen.getByLabelText('Username'), 'ada')
  await user.type(screen.getByLabelText('Password'), 'correct horse')
  await user.click(screen.getByRole('button', { name: 'Log in' }))

  expect(await screen.findByRole('button', { name: 'Logging in…' })).toBeDisabled()
})

test('create account says what it is doing while the request runs', async () => {
  server.use(http.post('/api/auth/register', hang))
  const { user } = renderApp('/register')

  await user.type(screen.getByLabelText('Username'), 'ada')
  await user.type(screen.getByLabelText('Password'), 'correct horse')
  await user.click(screen.getByRole('button', { name: 'Create account' }))

  expect(await screen.findByRole('button', { name: 'Creating your account…' })).toBeDisabled()
})
