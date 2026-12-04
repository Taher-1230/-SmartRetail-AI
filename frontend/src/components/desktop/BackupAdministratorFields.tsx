import { useId } from 'react'
import { Input } from '@/components/ui/input'

export interface BackupAdministratorCredentials {
  email: string
  password: string
}

export function BackupAdministratorFields({
  value, onChange, disabled,
}: {
  value: BackupAdministratorCredentials
  onChange: (value: BackupAdministratorCredentials) => void
  disabled: boolean
}) {
  const fieldId = useId()
  return (
    <fieldset disabled={disabled} className="grid gap-2 sm:grid-cols-2">
      <legend className="mb-2 text-xs font-medium">Administrator account in the selected backup</legend>
      <div className="space-y-1">
        <label className="text-xs font-medium" htmlFor={fieldId + '-email'}>Email</label>
        <Input
          id={fieldId + '-email'}
          type="email"
          autoComplete="off"
          maxLength={254}
          value={value.email}
          onChange={(event) => onChange({ ...value, email: event.target.value })}
        />
      </div>
      <div className="space-y-1">
        <label className="text-xs font-medium" htmlFor={fieldId + '-password'}>Password</label>
        <Input
          id={fieldId + '-password'}
          type="password"
          autoComplete="off"
          maxLength={200}
          value={value.password}
          onChange={(event) => onChange({ ...value, password: event.target.value })}
        />
      </div>
    </fieldset>
  )
}
