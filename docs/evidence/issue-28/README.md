# Account flow acceptance — #28

Captured from this branch against FastAPI and a separate, migrated PostgreSQL 17
database populated with the committed seed. Accounts are synthetic. The browser
test forwards real API requests/responses; it does not stub authentication or
account data. Screenshots contain no tokens or passwords.

## Changes

- Navbar sign-in preserves the current page and query through registration/login.
- Return paths reject login/register aliases (case, trailing slash and encoding)
  to prevent authentication redirect loops, in addition to external destinations.
- Form-link styling no longer overrides shared button text. The registration
  success action previously had blue text on blue; its contrast regression test
  failed at 1:1 before the CSS fix and now requires at least 4.5:1.

The existing account provider, storage policy and backend endpoints are retained.
No new dependencies, schema changes or booking mutations are introduced.

## Acceptance evidence

| #28 requirement                                 | Verification                                                                                                                                                                                                                                                            |
| ----------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Registration/login validation and useful errors | Real registration, duplicate email and invalid credentials; desktop/mobile tests also cover password byte limits and recovery after network failure. Existing client tests ensure validation input/password values are not exposed.                                     |
| Verified session restore and logout             | Real login calls `/auth/me`; reload restores the account. Logout clears session storage and remains signed out after reload. Mocked desktop/mobile tests cover blocked storage and restoration failure/retry.                                                           |
| Expiry/401 recovery                             | Real login followed by advancing only the browser clock past the token's expiry clears account state and prompts sign-in; signing in again succeeds. Existing desktop/mobile tests independently exercise protected API 401 responses. The server clock is not altered. |
| Safe return navigation                          | Navbar → registration → explicit login returns to the original path/query. Unit tests reject external destinations and auth-page aliases. The real smoke asserts that all POSTs are auth requests: sign-in never purchases or holds tickets.                            |
| Responsive, keyboard and isolated account state | Desktop/mobile browser tests cover Enter-to-submit, invalid credentials, expiry and logout; changing accounts does not retain the previous account's saved data. Real-API screenshots include desktop and 390px layouts.                                                |

## Results and reproduction

- `npm --prefix frontend run build`: passed (TypeScript and Vite).
- `npm --prefix frontend test`: **21 passed**.
- `npm --prefix frontend run test:e2e`: **60 passed**, with the two opt-in real-API tests skipped when no smoke target is provided.
- From `frontend`, with a **disposable migrated/seeded backend** running:

  ```sh
  SEATFREAK_SMOKE_API=http://127.0.0.1:8000/api npx playwright test --project=api-smoke
  ```

  **2 passed**. The account test attaches all six screenshots to its Playwright
  results. It creates synthetic users; do not target a database containing real
  accounts. Standard project/Playwright dependency setup is required.

## Screenshots

1. [Registration completed; explicit sign-in still required](01-registration-ready-desktop.png).
2. [Real API invalid-credentials error, with password cleared](02-invalid-login-desktop.png).
3. [Verified account restored after reload](03-restored-account-desktop.png).
4. [Signed-in mobile layout](04-restored-account-mobile.png).
5. [Expired session cleared; sign-in recovery offered](05-expired-session-mobile.png).
6. [Logout persists after reload on mobile](06-signed-out-mobile.png).

Seat selection, holds and My Tickets remain #32. Live provider imports and real
payments are outside this account-flow verification.
