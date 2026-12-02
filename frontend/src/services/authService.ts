import type { DemoUser } from '@/types'

export const DEMO_ACCOUNTS: DemoUser[] = [
  {
    id: 'demo-owner-1',
    name: 'Rajesh Sharma',
    email: 'owner@smartretail.demo',
    role: 'Store Owner',
  },
  {
    id: 'demo-manager-1',
    name: 'Neha Kapoor',
    email: 'manager@smartretail.demo',
    role: 'Store Manager',
  },
  {
    id: 'demo-cashier-1',
    name: 'Amit Verma',
    email: 'cashier@smartretail.demo',
    role: 'POS Cashier',
  },
]

/**
 * Demo-only authentication service.
 * Day 2 FastAPI integration will replace this with OAuth2/JWT endpoints (POST /api/v1/auth/login).
 */
export const authService = {
  signInDemo(email: string, role?: DemoUser['role']): DemoUser {
    const trimmed = email.trim().toLowerCase()
    const matched = DEMO_ACCOUNTS.find((account) => account.email === trimmed)
    if (matched) return matched

    const fallbackName = trimmed.split('@')[0]?.replace(/[._-]/g, ' ') || 'Demo User'
    const formattedName = fallbackName
      .split(' ')
      .filter(Boolean)
      .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
      .join(' ')

    return {
      id: `demo-${Date.now()}`,
      name: formattedName || 'Demo User',
      email: trimmed || 'demo@smartretail.demo',
      role: role ?? 'Store Owner',
    }
  },
}
