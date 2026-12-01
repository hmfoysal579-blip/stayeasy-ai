// Phase 10.5 — Unit tests for role-based permission logic.
// These validate the exact rules that Phase 10.2 uses for
// navigation filtering, route protection, and action gating.
import { describe, it, expect } from 'vitest'
import { hasPermission, ROLE_PERMISSIONS, PAGE_PERMISSIONS } from './permissions'

describe('hasPermission', () => {
  describe('admin role', () => {
    it('has report.view (Analytics/Audit access)', () => {
      expect(hasPermission('admin', 'report.view')).toBe(true)
    })
    it('has user.delete (only admin)', () => {
      expect(hasPermission('admin', 'user.delete')).toBe(true)
    })
    it('has every permission in its list', () => {
      for (const perm of ROLE_PERMISSIONS.admin) {
        expect(hasPermission('admin', perm)).toBe(true)
      }
    })
  })

  describe('manager role', () => {
    it('has report.view', () => {
      expect(hasPermission('manager', 'report.view')).toBe(true)
    })
    it('does NOT have user.delete', () => {
      expect(hasPermission('manager', 'user.delete')).toBe(false)
    })
    it('does NOT have room.delete', () => {
      expect(hasPermission('manager', 'room.delete')).toBe(false)
    })
  })

  describe('housekeeping role', () => {
    it('has housekeeping.view', () => {
      expect(hasPermission('housekeeping', 'housekeeping.view')).toBe(true)
    })
    it('does NOT have report.view', () => {
      expect(hasPermission('housekeeping', 'report.view')).toBe(false)
    })
    it('does NOT have reservation.view', () => {
      expect(hasPermission('housekeeping', 'reservation.view')).toBe(false)
    })
  })

  describe('maintenance role', () => {
    it('has maintenance.view/update', () => {
      expect(hasPermission('maintenance', 'maintenance.view')).toBe(true)
      expect(hasPermission('maintenance', 'maintenance.update')).toBe(true)
    })
    it('does NOT have housekeeping.update', () => {
      expect(hasPermission('maintenance', 'housekeeping.update')).toBe(false)
    })
  })

  describe('reception role', () => {
    it('has reservation.create/update', () => {
      expect(hasPermission('reception', 'reservation.create')).toBe(true)
      expect(hasPermission('reception', 'reservation.update')).toBe(true)
    })
    it('does NOT have report.view (no audit access)', () => {
      expect(hasPermission('reception', 'report.view')).toBe(false)
    })
  })

  describe('guest role', () => {
    it('has room.view only', () => {
      expect(hasPermission('guest', 'room.view')).toBe(true)
    })
    it('does NOT have report.view', () => {
      expect(hasPermission('guest', 'report.view')).toBe(false)
    })
    it('does NOT have reservation.view', () => {
      expect(hasPermission('guest', 'reservation.view')).toBe(false)
    })
    it('does NOT have housekeeping.view', () => {
      expect(hasPermission('guest', 'housekeeping.view')).toBe(false)
    })
  })

  describe('edge cases', () => {
    it('returns false for null role', () => {
      expect(hasPermission(null, 'report.view')).toBe(false)
    })
    it('returns false for undefined role', () => {
      expect(hasPermission(undefined, 'report.view')).toBe(false)
    })
    it('returns false for unknown role', () => {
      expect(hasPermission('hacker', 'report.view')).toBe(false)
    })
    it('returns false for empty permission string', () => {
      expect(hasPermission('admin', '')).toBe(false)
    })
    it('returns false for unknown permission', () => {
      expect(hasPermission('admin', 'nonexistent.permission')).toBe(false)
    })
  })
})

describe('PAGE_PERMISSIONS config', () => {
  it('dashboard requires no permission', () => {
    expect(PAGE_PERMISSIONS.dashboard).toBeNull()
  })
  it('chat requires no permission', () => {
    expect(PAGE_PERMISSIONS.chat).toBeNull()
  })
  it('analytics requires report.view', () => {
    expect(PAGE_PERMISSIONS.analytics).toBe('report.view')
  })
  it('audit requires report.view', () => {
    expect(PAGE_PERMISSIONS.audit).toBe('report.view')
  })
  it('housekeeping requires housekeeping.view', () => {
    expect(PAGE_PERMISSIONS.housekeeping).toBe('housekeeping.view')
  })
  it('maintenance requires maintenance.view', () => {
    expect(PAGE_PERMISSIONS.maintenance).toBe('maintenance.view')
  })

  it('every configured permission exists in at least one role', () => {
    const allRolePermissions = new Set()
    for (const perms of Object.values(ROLE_PERMISSIONS)) {
      for (const p of perms) allRolePermissions.add(p)
    }
    for (const [page, perm] of Object.entries(PAGE_PERMISSIONS)) {
      if (perm === null) continue
      expect(
        allRolePermissions.has(perm),
        `Page "${page}" requires "${perm}" which no role grants`
      ).toBe(true)
    }
  })
})

describe('Cross-role consistency', () => {
  it('every role can access dashboard (null permission)', () => {
    for (const role of Object.keys(ROLE_PERMISSIONS)) {
      const perm = PAGE_PERMISSIONS.dashboard
      expect(perm === null || hasPermission(role, perm)).toBe(true)
    }
  })

  it('only admin and manager can access analytics', () => {
    const allowed = []
    for (const role of Object.keys(ROLE_PERMISSIONS)) {
      if (hasPermission(role, PAGE_PERMISSIONS.analytics)) allowed.push(role)
    }
    expect(allowed.sort()).toEqual(['admin', 'manager'])
  })

  it('only admin and manager can access audit', () => {
    const allowed = []
    for (const role of Object.keys(ROLE_PERMISSIONS)) {
      if (hasPermission(role, PAGE_PERMISSIONS.audit)) allowed.push(role)
    }
    expect(allowed.sort()).toEqual(['admin', 'manager'])
  })

  it('guest cannot access any dept-specific page', () => {
    for (const [page, perm] of Object.entries(PAGE_PERMISSIONS)) {
      if (perm === null) continue
      expect(
        hasPermission('guest', perm),
        `Guest should not access "${page}" (requires "${perm}")`
      ).toBe(false)
    }
  })
})
