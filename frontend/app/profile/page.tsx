"use client";
// The Profile page at /profile (Slice 4, features 2, 4 and 5).
//
//   Preferences            → link to /onboarding (it pre-fills and doubles as "Edit profile")
//   What the assistant     → GET /profile/memories, grouped by section in the browser;
//   remembers                each note's "Delete" → DELETE /profile/memories/{id}
//   Data and privacy       → "Request download" (GET /profile/export → a .json file),
//                            "Clear history" (DELETE /profile/activity),
//                            "Delete profile" (DELETE /profile, then sign out)
// The two destructive buttons ask first with the browser's built-in confirm box.
// Walkthrough: docs/learning/library-pages.md

import { signOut } from "firebase/auth";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import NavBar from "@/components/NavBar";
import {
  clearActivity,
  deleteMemory,
  deleteProfile,
  downloadExport,
  getMe,
  listMemories,
  type MemoryEntry,
  type UserProfile,
  errorText,
} from "@/lib/api";
import { getFirebaseAuth } from "@/lib/firebase";
import { useSignedIn } from "@/lib/useSignedIn";

// [{section: "Tastes", notes: [...]}, ...], keeping the order sections first appear in.
// Python analogy: itertools.groupby, but without needing the list pre-sorted.
function groupBySection(notes: MemoryEntry[]): { section: string; notes: MemoryEntry[] }[] {
  const groups = new Map<string, MemoryEntry[]>(); // a Map keeps insertion order, like a dict
  for (const n of notes) groups.set(n.section, [...(groups.get(n.section) ?? []), n]);
  return [...groups].map(([section, notes]) => ({ section, notes }));
}

export default function ProfilePage() {
  const router = useRouter();
  const { user, error: authError } = useSignedIn();
  const [profile, setProfile] = useState<UserProfile | null>(null);
  const [memories, setMemories] = useState<MemoryEntry[] | null>(null);
  // Which action is running ("download", "history", "delete", or a memory id), so
  // only that button shows as busy and the others are disabled.
  const [busy, setBusy] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!user) return;
    // Two independent requests at once. Promise.all ≈ asyncio.gather.
    Promise.all([getMe(), listMemories()])
      .then(([me, notes]) => {
        if (me.profile === null) router.replace("/onboarding"); // no profile yet
        setProfile(me.profile);
        setMemories(notes);
      })
      .catch((e) => setError(errorText(e)));
  }, [user, router]);

  // One wrapper for every button: mark busy, run, show any error, unmark.
  async function run(key: string, action: () => Promise<void>) {
    setBusy(key);
    setError(null);
    setNotice(null);
    try {
      await action();
    } catch (e) {
      setError(errorText(e));
    } finally {
      setBusy(null);
    }
  }

  function handleDeleteMemory(id: string) {
    run(id, async () => {
      await deleteMemory(id);
      // Drop it from the list on screen only after the server confirmed.
      setMemories((prev) => (prev ?? []).filter((m) => m.id !== id));
    });
  }

  function handleClearHistory() {
    // confirm() shows the browser's OK / Cancel box and returns true for OK.
    if (!confirm("Clear your activity history? The app forgets what you viewed, saved, cooked and rated, and its learned tastes start again. Your profile, memory notes and saved recipes stay.")) return;
    run("history", async () => {
      await clearActivity();
      setNotice("Activity history cleared.");
    });
  }

  function handleDeleteProfile() {
    if (!confirm("Delete your profile and everything in it? This deletes your preferences, memory notes, chats, recipes and history, and your sign-in account. It can't be undone.")) return;
    run("delete", async () => {
      await deleteProfile();
      // The account no longer exists: sign out locally too. useSignedIn then sees
      // "signed out" and sends the browser to "/".
      await signOut(getFirebaseAuth());
    });
  }

  if (authError) return <main className="p-6 text-red-600">{authError}</main>;
  if (!user) return <main className="p-6">Loading…</main>;

  const button = "rounded border px-3 py-1 text-sm disabled:opacity-50";

  return (
    <main className="mx-auto max-w-2xl space-y-6 p-6">
      <NavBar disabled={busy !== null} />
      <h1 className="text-xl font-bold">Profile</h1>
      {error && <pre className="whitespace-pre-wrap text-red-600">{error}</pre>}
      {notice && <p className="text-green-700">{notice}</p>}

      <section className="space-y-2">
        <h2 className="font-semibold">You</h2>
        <p className="text-sm">
          {profile?.display_name ?? "No name set"} · {user.email ?? user.phoneNumber}
        </p>
        {profile?.about_me && (
          <p className="whitespace-pre-wrap text-sm text-neutral-600">About me: {profile.about_me}</p>
        )}
        <Link className="text-sm underline" href="/onboarding">
          Edit food rules and preferences
        </Link>
      </section>

      <section className="space-y-2">
        <h2 className="font-semibold">What the assistant remembers</h2>
        {memories === null && !error && <p className="text-sm">Loading…</p>}
        {memories !== null && memories.length === 0 && (
          <p className="text-sm text-neutral-500">
            Nothing yet. Tell the assistant things like “I always cook in grams” and it will note them here.
          </p>
        )}
        {memories !== null &&
          groupBySection(memories).map(({ section, notes }) => (
            <div key={section} className="space-y-1">
              <h3 className="text-sm font-medium text-neutral-500">{section}</h3>
              <ul className="space-y-1">
                {notes.map((m) => (
                  <li key={m.id} className="flex items-start justify-between gap-2 rounded border p-2 text-sm">
                    <span>{m.content}</span>
                    <button
                      className="shrink-0 text-red-700 underline disabled:opacity-50"
                      disabled={busy !== null}
                      onClick={() => handleDeleteMemory(m.id)}
                    >
                      {busy === m.id ? "Deleting…" : "Delete"}
                    </button>
                  </li>
                ))}
              </ul>
            </div>
          ))}
      </section>

      <section className="space-y-3">
        <h2 className="font-semibold">Data and privacy</h2>
        <div className="flex items-center justify-between gap-2">
          <p className="text-sm">Download everything the app stores about you.</p>
          <button
            className={button}
            disabled={busy !== null}
            onClick={() => run("download", downloadExport)}
          >
            {busy === "download" ? "Preparing…" : "Request download"}
          </button>
        </div>
        <div className="flex items-center justify-between gap-2">
          <p className="text-sm">Forget your activity (views, saves, ratings). Profile and saved recipes stay.</p>
          <button className={button} disabled={busy !== null} onClick={handleClearHistory}>
            {busy === "history" ? "Clearing…" : "Clear history"}
          </button>
        </div>
        <div className="flex items-center justify-between gap-2">
          <p className="text-sm">Delete your profile, all your data and your account.</p>
          <button
            className={`${button} border-red-700 text-red-700`}
            disabled={busy !== null}
            onClick={handleDeleteProfile}
          >
            {busy === "delete" ? "Deleting…" : "Delete profile"}
          </button>
        </div>
      </section>
    </main>
  );
}
