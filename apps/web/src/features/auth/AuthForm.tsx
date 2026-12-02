import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { Link, useLocation, useNavigate } from 'react-router'
import { api } from '../../api/client.ts'
import { queryKeys } from '../../app/queryKeys.ts'
import { Alert } from '../../components/ui/Alert.tsx'
import { Button } from '../../components/ui/Button.tsx'
import { TextField } from '../../components/ui/TextField.tsx'
import { validateCredentials, type CredentialErrors } from './validation.ts'

interface AuthFormProps {
  mode: 'login' | 'register'
}

export function AuthForm({ mode }: AuthFormProps) {
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [errors, setErrors] = useState<CredentialErrors>({})
  const queryClient = useQueryClient()
  const navigate = useNavigate()
  const location = useLocation()
  const from = (location.state as { from?: string } | null)?.from

  const submit = useMutation({
    mutationFn: () =>
      mode === 'login' ? api.login(username.trim(), password) : api.register(username.trim(), password),
    onSuccess: (learner) => {
      // A 401 only nulls `me`, so progress, documents and profile of the previous learner can still be cached.
      queryClient.removeQueries()
      queryClient.setQueryData(queryKeys.me, learner)
      void navigate(learner.has_profile ? (from ?? '/dashboard') : '/onboarding', { replace: true })
    },
  })

  function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const found = validateCredentials(username, password, mode)
    setErrors(found)
    if (Object.keys(found).length === 0) submit.mutate()
  }

  const isLogin = mode === 'login'
  return (
    <main className="mx-auto flex min-h-svh max-w-sm flex-col justify-center gap-6 px-4">
      <h1 className="text-2xl font-semibold text-foreground">{isLogin ? 'Log in' : 'Create your account'}</h1>
      <form noValidate onSubmit={onSubmit} className="flex flex-col gap-4">
        <TextField
          label="Username"
          name="username"
          autoComplete="username"
          value={username}
          onChange={(event) => setUsername(event.target.value)}
          error={errors.username}
        />
        <TextField
          label="Password"
          name="password"
          type="password"
          autoComplete={isLogin ? 'current-password' : 'new-password'}
          value={password}
          onChange={(event) => setPassword(event.target.value)}
          error={errors.password}
          hint={isLogin ? undefined : '8 to 72 characters.'}
        />
        {submit.isError && <Alert tone="error">{submit.error.message}</Alert>}
        <Button type="submit" loading={submit.isPending} loadingLabel={isLogin ? 'Logging in…' : 'Creating your account…'}>
          {isLogin ? 'Log in' : 'Create account'}
        </Button>
      </form>
      <p className="text-sm text-muted-foreground">
        {isLogin ? 'New here? ' : 'Already have an account? '}
        <Link to={isLogin ? '/register' : '/login'} state={location.state} className="inline-flex min-h-11 min-w-11 items-center justify-center text-primary-text underline">
          {isLogin ? 'Create an account' : 'Log in'}
        </Link>
      </p>
    </main>
  )
}
