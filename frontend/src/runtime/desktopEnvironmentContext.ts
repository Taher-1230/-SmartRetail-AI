import { createContext, useContext } from 'react'
import type { DesktopActiveEnvironment } from '@/runtime/desktopBridge'
import type { SystemStatus } from '@/types'

export interface DesktopEnvironmentContextValue {
  isDesktop: boolean
  activeEnvironment: DesktopActiveEnvironment
  systemStatus: SystemStatus | null
  refreshSystemStatus: () => Promise<SystemStatus | null>
  switchEnvironment: (target: DesktopActiveEnvironment) => Promise<void>
  remountApplicationState: () => Promise<void>
}

export const DesktopEnvironmentContext = createContext<DesktopEnvironmentContextValue>({
  isDesktop: false,
  activeEnvironment: 'production',
  systemStatus: null,
  refreshSystemStatus: async () => null,
  switchEnvironment: async () => undefined,
  remountApplicationState: async () => undefined,
})

export function useDesktopEnvironment(): DesktopEnvironmentContextValue {
  return useContext(DesktopEnvironmentContext)
}
