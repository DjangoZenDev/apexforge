# Changelog

## 1.0.1 — 2027-01-01 (security release)

**Please upgrade.** Thanks to **kta1kri** for the responsible disclosure.

### Security
- Fan / Investor accounts (the role given to every public self-registration)
  could open, export and edit club data such as player records. Fan accounts
  are now limited to the fan portal, their own account and public pages
  (`core.middleware.FanAccessMiddleware`).
- Player views now check the role: viewing requires a staff role, creating and
  editing requires a manager or coach.
- The logout `next` parameter accepted external URLs such as `//example.com`
  (open redirect). Only same-site URLs are accepted now.

### Fixed
- The Free Edition lock for Pro modules did not take effect when a URL was
  opened directly. Locked modules now redirect to the upgrade page.
- Sidebar showed a light scrollbar (`scrollbar-hide` was not defined).
- Upgrade page title was white on a light background.

### Added
- Regression tests for role access (`core/tests.py`).
- `SECURITY.md`.
