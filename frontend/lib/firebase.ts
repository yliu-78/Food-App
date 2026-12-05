// Firebase in the browser: just sign-in (Firebase Auth). The frontend never talks
// to Firestore directly; all data goes through our FastAPI backend.
//
// Python analogy: this module is like a `get_client()` helper that builds one
// client lazily and reuses it.

import { getApp, getApps, initializeApp, type FirebaseApp } from "firebase/app";
import { getAuth, GoogleAuthProvider, type Auth } from "firebase/auth";

// process.env.NEXT_PUBLIC_* are replaced with literal strings at build time
// (from .env.local locally). See .env.example.
const firebaseConfig = {
  apiKey: process.env.NEXT_PUBLIC_FIREBASE_API_KEY,
  authDomain: process.env.NEXT_PUBLIC_FIREBASE_AUTH_DOMAIN,
  projectId: process.env.NEXT_PUBLIC_FIREBASE_PROJECT_ID,
  appId: process.env.NEXT_PUBLIC_FIREBASE_APP_ID,
};

// Created on first use, not at import. Next.js also runs page code on the server
// once (to prerender the HTML), where sign-in makes no sense; creating Auth
// lazily means only the browser ever does it.
let app: FirebaseApp | undefined;

export function getFirebaseAuth(): Auth {
  // Fail with a readable message instead of Firebase's cryptic auth/invalid-api-key.
  if (!firebaseConfig.apiKey || !firebaseConfig.appId) {
    throw new Error(
      "Firebase config missing: copy frontend/.env.example to frontend/.env.local, " +
        "fill in NEXT_PUBLIC_FIREBASE_API_KEY and NEXT_PUBLIC_FIREBASE_APP_ID, then restart `pnpm dev`.",
    );
  }
  app ??= getApps().length ? getApp() : initializeApp(firebaseConfig);
  return getAuth(app);
}

export const googleProvider = new GoogleAuthProvider();
