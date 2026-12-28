# Section 2 manual acceptance

1. Open the loopback URL, select **Start free**, and register `owner@example.test` with a throwaway password. Retrieve the local synthetic OTP and verify. Check the existing installation page and one-time TEST key reveal.
2. Select **Continue setup** on installation. Confirm that the V3 brand wizard opens. Verify that the existing owner session can read `/v1/auth/session` and `/v1/desk/settings`.
3. Enter a brand name, `store.example.test`, `care@example.test`, an IANA timezone and optional tone and hours. Try an invalid URL first. The form must show an error and preserve the committed profile.
4. Select **Save and exit**. V3 home must show Brand details complete and provide **Continue setup** for policies. Refresh, sign out, and sign in again. The first incomplete step should be policies.
5. Open **Brand & widget**. Change greeting, accent and position. Watch the preview. Before saving, the public widget configuration should still show the previous committed values. Save and check the confirmation, then refresh and confirm the public values and saved form agree.
6. Open Brand & widget in two tabs at the same revision. Save in one tab, then submit from the other. The second save should report a conflict. Reload the second tab to retrieve the first tab’s revision.
7. Use a narrow window and navigate the labels, controls and discard action with the keyboard. Confirm that the logo control is unavailable and setup distinguishes an unchecked installation from an explicit skip.
8. Use a fresh browser profile to confirm private settings require credentials. With a second synthetic merchant, confirm its settings are independent. Observe the public config allowlist without exposing staff credentials or the owner email.

A normal fixture stop removes its temporary database. Restart persistence is qualified separately by stopping and starting the gateway against the same explicitly isolated database, then repeating the login and setup checks. [Setup commands](developer-setup.md)

## Deterministic two-tab retest

1. Open **Brand & widget** in two tabs and leave both open. If using DevTools, preserve the Network log and filter to `POST /app/brand`.
2. Edit the greeting in both tabs before saving either. Submit A, then check that the POST returns 303 and settings advance by one revision.
3. Submit B without refreshing. Confirm that its POST contains the original revision and returns 409. The page should display the conflict, and settings should still show A’s greeting and revision.
4. Open **Brand & widget** via a new GET or type its address again. Apply B’s change to this refreshed form. The successful POST should use A’s revision and advance it once.
5. Keep authentication cookies, CSRF, OTP, and test key material out of screenshots or shared network exports.
