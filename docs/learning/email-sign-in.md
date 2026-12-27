# Email + password sign-in

Added 2026-12-27 after a tester asked for a way in without a Google account. Code: [frontend/components/SignIn.tsx](../../frontend/components/SignIn.tsx), used by [frontend/app/page.tsx](../../frontend/app/page.tsx).

## What changed, in plain English
- **Before:** the signed-out screen had one button, "Sign in with Google".
- **Now:** the Google button is still there, with an email + password form under it. The form has two modes, **Sign in** and **Create account** (a link swaps between them), plus **Forgot password?**.
- **Backend: no change.** Firebase gives every user a `uid` and an ID token whichever way they signed in. `lib/api.ts` sends that token, the backend checks it and reads the `uid`, and every route works the same. It's like swapping the LLM provider behind a LangChain chat model: the rest of the chain only sees the interface.

## What happens when someone creates an account
1. They type an email and password and press **Create account**. The `<form>`'s `onSubmit` calls `handleSubmit`, which calls `e.preventDefault()` (otherwise the browser would reload the page, as plain HTML forms do).
2. `createUserWithEmailAndPassword(auth, email, password)` sends the details **straight to Firebase Auth (Google's servers), not to our backend**. Firebase stores the password hash. We never see the password.
3. Firebase creates the user, signs them in and keeps the session in the browser, just as after the Google popup.
4. `onAuthStateChanged` in `app/page.tsx` fires with the new user (the same callback the Google sign-in triggers). It calls `GET /me`, which returns `profile: null` for a brand-new uid, so the user is sent to `/onboarding`.

Sign in is the same with `signInWithEmailAndPassword`. **Forgot password?** calls `sendPasswordResetEmail`. Firebase sends the email and hosts the "choose a new password" page itself.

`run()` in `SignIn.tsx` is the shared wrapper: it sets busy, clears old messages, `await`s the Firebase call and turns any error into a sentence. On success it does nothing more, because `onAuthStateChanged` takes over.

## Error messages
Firebase throws a `FirebaseError` with a `code` such as `auth/weak-password`. `signInErrorText` maps the common codes to sentences (like a `match` on an exception type in Python). Two codes are worth knowing:
- `auth/invalid-credential`: wrong email **or** wrong password. With *email enumeration protection* on (the default for new projects), Firebase won't say which one, so that attackers can't find out which emails have accounts. The password-reset notice is worded the same way for the same reason.
- `auth/operation-not-allowed`: the provider isn't enabled in the console. If you see this, the code is fine and the switch is off.

## Same email via Google and via password
The project setting **one account per email address** (the default) means one email maps to one `uid`:
- If you signed up with Google and then try **Create account** with the same Gmail address, you get `auth/email-already-in-use`, and the message tells you to sign in with Google.
- If you created an email + password account and **later** press "Sign in with Google" with the same address, Firebase treats Google as the more trusted provider. Because the email was never verified, Firebase **removes the password sign-in** and keeps the Google one. It's the same `uid`, so the profile and recipes stay, but that password stops working. This is fine for the pilot. If it matters later, send `sendEmailVerification(user)` after sign-up.

## How to check it
1. **Console:** Firebase console → Authentication → Sign-in method. "Email/Password" should be **Enabled** (the first toggle; leave "Email link" off). Authorized domains already include localhost and the App Hosting domain.
2. **Locally:** `cd frontend; pnpm dev` (with the backend running) and open http://localhost:3000.
   - Create an account with a test email → you should land on onboarding.
   - Sign out → sign in with the same email + wrong password → the "don't match" message.
   - Firebase console → Authentication → **Users**: the new user is listed with provider "Password" and the same `uid` that appears in Firestore under `users/{uid}`.
3. **Debugging:** in DevTools → Network, the sign-in call goes to `identitytoolkit.googleapis.com` (Firebase), **not** your backend. The next request to your backend (`/me`) carries `Authorization: Bearer …`, just as with Google. If something fails, the Console tab shows the `FirebaseError` with its `code`.
4. **Production:** push to `main` → App Hosting rebuilds → repeat step 2 on your phone. The password box should offer to save the password (that's what `autoComplete="new-password"` is for).

## Not included
- Phone-number (SMS) sign-in: billed per SMS, needs reCAPTCHA and an SMS region policy. Ask first if a tester really needs it.
- Email verification and "change password" on the profile page.
