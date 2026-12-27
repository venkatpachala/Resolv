# Batch 1B manual acceptance checklist

Use the disposable browser fixture with a synthetic `@example.test` account. Keep the fixture state path and captured secrets local. [Startup and synthetic inbox commands](developer-setup.md)

1. Open the V3 landing page and select **Start free**. Check the brand, email, password and password visibility controls using the keyboard. Submit invalid input and check that validation identifies the field.
2. Submit valid details. Expect **Verify your email**, a masked address and the resend timer. Refresh the page, then try opening `/app/account` in the pending browser context. The protected page should require login. Return to verification.
3. Retrieve the local synthetic code. Submit a different six-digit value and check that an error appears while the registration remains pending. When resend becomes available, request a new code. The previous code should fail. Paste the latest code into the labeled field and verify.
4. Expect the account-created confirmation and the installation screen. The test widget key appears once there. Open `/app/account` and check **Verified** beside Email. Refresh to confirm the session persists.
5. Open a second browser profile or private window. Submit a duplicate signup and expect the same generic pending screen. Check that it has no merchant session. Complete normal password login with the verified account, then log it out.
6. From a separate context request recovery for an unknown synthetic address and for the verified account. Both should show the same confirmation. Open the known account's captured reset link with the fixture helper. Confirm that the fields appear after the fragment is removed. Refresh and confirm the request-link message. Reopen the full captured link, including in the existing tab if you have the original, then set a new password. Confirm that the original password and older sessions fail, and that logging in with the new password succeeds. Reopen the consumed link and expect an expired or invalid message.
7. Change the password from `/app/account`. Confirm that a fresh login is required. Review the Google identity status and verify that the Google sign-in button explains its unavailable state in the default fixture.
8. Repeat signup and verification on a narrow screen. Check that email text fits, the code field can be reached and submitted with the keyboard, and the error and ready-to-resend messages are announced.

## Owner approval for external checks

- Approve the migration/grant proposal and the hosted test database before execution. Confirm backup and isolated synthetic restore. Keep a separate restricted runtime role. [Migration proposal](database-migration.md)
- Select an approved sender domain and transactional provider or SMTP relay. Have the owner configure verified sender DNS and server secrets, then authorize a test recipient. Record the provider event and inbox receipt as distinct checks for verification and password recovery. [Email delivery setup](email-delivery.md)
- Provide a separate Resolv-owned Google OAuth client and approve its exact redirect origin and a test Google account. Verify consent, callback, first-time creation, returning login and account collision handling using approved test identities. [Google OAuth setup](google-oauth.md)
- Review the local commits and qualification statuses before authorizing a push, hosted workflows, or any deployment. [Qualification report](qualification-report.md)
