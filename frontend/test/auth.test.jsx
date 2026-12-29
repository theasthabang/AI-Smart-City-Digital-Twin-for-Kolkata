// @vitest-environment jsdom
// Signing in, and what a visitor is not offered.
import { afterEach, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import AccountMenu from '../src/components/AccountMenu.jsx'
import AlertList from '../src/components/AlertList.jsx'

afterEach(cleanup)

const ALERT = { id: 1, sensor_id: 1, sensor_name: 'S1', severity: 'warning', status: 'active', message: 'High AQI', created_at: new Date().toISOString() }

it('a visitor sees the alert but no Acknowledge button', () => {
  render(<AlertList alerts={[ALERT]} now={Date.now()} canAcknowledge={false} />)
  expect(screen.getByText('High AQI')).toBeTruthy()
  expect(screen.queryByRole('button', { name: 'Acknowledge' })).toBeNull()
  expect(screen.getByText(/Sign in as operator or admin/)).toBeTruthy()
})

it('shows the reason when sign-in fails', async () => {
  const signIn = vi.fn().mockResolvedValue('Invalid login credentials')
  render(<AccountMenu auth={{ email: null, signIn }} />)
  fireEvent.click(screen.getByRole('button', { name: 'Sign in' }))
  fireEvent.change(screen.getByLabelText('Email'), { target: { value: 'a@b.in' } })
  fireEvent.change(screen.getByLabelText('Password'), { target: { value: 'wrong' } })
  fireEvent.submit(screen.getByRole('form', { name: 'Sign in' }))
  expect(await screen.findByText('Invalid login credentials')).toBeTruthy()
  expect(signIn).toHaveBeenCalledWith('a@b.in', 'wrong')
})
